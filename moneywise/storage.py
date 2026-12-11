"""A storage interface with local SQLite and Azure Table Storage implementations."""
from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from .core import month_bounds, new_expense, valid_month, validate_expense


class LocalStorage:
    """SQLite is for development only; Azure deployment must use AzureStorage."""

    def __init__(self, db_path: str | Path = ".local/moneywise.db"):
        self.db_path = str(db_path)
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as con:
            con.executescript("""
                CREATE TABLE IF NOT EXISTS expenses (
                    user_id TEXT NOT NULL, row_key TEXT NOT NULL,
                    spent_on TEXT NOT NULL, category TEXT NOT NULL,
                    amount INTEGER NOT NULL, note TEXT NOT NULL,
                    created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                    PRIMARY KEY(user_id, row_key)
                );
                CREATE INDEX IF NOT EXISTS ix_expenses_month
                    ON expenses(user_id, spent_on);
                CREATE TABLE IF NOT EXISTS budgets (
                    user_id TEXT NOT NULL, month TEXT NOT NULL,
                    amount INTEGER NOT NULL, updated_at TEXT NOT NULL,
                    PRIMARY KEY(user_id, month)
                );
            """)

    def _connect(self):
        con = sqlite3.connect(self.db_path, timeout=10)
        con.row_factory = sqlite3.Row
        return con

    @staticmethod
    def _to_entity(row):
        if row is None:
            return None
        d = dict(row)
        return {"PartitionKey": d.pop("user_id"), "RowKey": d.pop("row_key"), **d}

    def list_expenses(self, user_id: str, month: str | None = None) -> list[dict]:
        sql = "SELECT * FROM expenses WHERE user_id=?"
        params = [user_id]
        if month:
            valid_month(month)
            sql += " AND spent_on>=? AND spent_on<?"
            year, mo = map(int, month.split("-"))
            next_month = f"{year+1:04d}-01" if mo == 12 else f"{year:04d}-{mo+1:02d}"
            params.extend([month + "-01", next_month + "-01"])
        sql += " ORDER BY spent_on DESC, row_key DESC"
        with self._connect() as con:
            return [self._to_entity(row) for row in con.execute(sql, params).fetchall()]

    def add_expense(self, user_id: str, spent_on, category: str, amount: int, note: str) -> dict:
        entity = new_expense(user_id, spent_on, category, amount, note)
        with self._connect() as con:
            con.execute("INSERT INTO expenses VALUES(?,?,?,?,?,?,?,?)", (
                user_id, entity["RowKey"], entity["spent_on"], entity["category"],
                entity["amount"], entity["note"], entity["created_at"], entity["updated_at"]
            ))
        return entity

    def update_expense(self, user_id: str, row_key: str, spent_on, category, amount, note) -> dict:
        data = validate_expense(spent_on, category, amount, note)
        now = datetime.now(timezone.utc).isoformat()
        # Azure RowKey begins with the date. On a date change, a delete+insert is needed;
        # SQLite mimics the same behaviour, preserving the UUID suffix.
        new_key = data["spent_on"].replace("-", "") + "#" + row_key.split("#")[-1]
        with self._connect() as con:
            cur = con.execute("UPDATE expenses SET row_key=?,spent_on=?,category=?,amount=?,note=?,updated_at=? WHERE user_id=? AND row_key=?", (
                new_key, data["spent_on"], data["category"], data["amount"], data["note"], now, user_id, row_key
            ))
            if cur.rowcount != 1:
                raise KeyError("해당 지출 내역을 찾을 수 없습니다.")
            row = con.execute("SELECT * FROM expenses WHERE user_id=? AND row_key=?", (user_id, new_key)).fetchone()
        return self._to_entity(row)

    def delete_expense(self, user_id: str, row_key: str) -> None:
        with self._connect() as con:
            cur = con.execute("DELETE FROM expenses WHERE user_id=? AND row_key=?", (user_id, row_key))
            if cur.rowcount != 1:
                raise KeyError("해당 지출 내역을 찾을 수 없습니다.")

    def get_budget(self, user_id: str, month: str) -> int | None:
        valid_month(month)
        with self._connect() as con:
            row = con.execute("SELECT amount FROM budgets WHERE user_id=? AND month=?", (user_id, month)).fetchone()
        return int(row["amount"]) if row else None

    def set_budget(self, user_id: str, month: str, amount: int) -> None:
        valid_month(month)
        if isinstance(amount, bool) or not isinstance(amount, int) or amount < 1:
            raise ValueError("예산은 1원 이상의 정수여야 합니다.")
        with self._connect() as con:
            con.execute("""INSERT INTO budgets(user_id,month,amount,updated_at) VALUES(?,?,?,?)
                ON CONFLICT(user_id,month) DO UPDATE SET amount=excluded.amount,updated_at=excluded.updated_at""",
                (user_id, month, amount, datetime.now(timezone.utc).isoformat()))


class AzureStorage:
    """Azure Table Storage implementation; credentials remain outside source control."""

    def __init__(self):
        from azure.data.tables import TableServiceClient
        conn_str = os.getenv("AZURE_STORAGE_CONNECTION_STRING")
        if conn_str:
            svc = TableServiceClient.from_connection_string(conn_str)
        else:
            from azure.identity import DefaultAzureCredential
            url = os.getenv("AZURE_TABLE_URL")
            if not url:
                raise RuntimeError("AZURE_TABLE_URL 또는 AZURE_STORAGE_CONNECTION_STRING을 설정하세요.")
            svc = TableServiceClient(endpoint=url, credential=DefaultAzureCredential())
        # Create tables in advance in Azure, not at every web request.
        self.expenses = svc.get_table_client(table_name="Expenses")
        self.budgets = svc.get_table_client(table_name="Budgets")

    def list_expenses(self, user_id: str, month: str | None = None) -> list[dict]:
        if month:
            start, end = month_bounds(month)
            query = "PartitionKey eq @user and RowKey ge @start and RowKey lt @end"
            params = {"user": user_id, "start": start, "end": end}
        else:
            query = "PartitionKey eq @user"
            params = {"user": user_id}
        entities = [dict(x) for x in self.expenses.query_entities(query_filter=query, parameters=params)]
        return sorted(entities, key=lambda x: (x["spent_on"], x["RowKey"]), reverse=True)

    def add_expense(self, user_id, spent_on, category, amount, note) -> dict:
        entity = new_expense(user_id, spent_on, category, amount, note)
        self.expenses.create_entity(entity=entity)
        return entity

    def update_expense(self, user_id, row_key, spent_on, category, amount, note) -> dict:
        data = validate_expense(spent_on, category, amount, note)
        old = dict(self.expenses.get_entity(partition_key=user_id, row_key=row_key))
        new_key = data["spent_on"].replace("-", "") + "#" + row_key.split("#")[-1]
        updated = {"PartitionKey": user_id, "RowKey": new_key, **data,
                   "created_at": old.get("created_at", datetime.now(timezone.utc).isoformat()),
                   "updated_at": datetime.now(timezone.utc).isoformat()}
        if new_key == row_key:
            from azure.data.tables import UpdateMode
            self.expenses.update_entity(mode=UpdateMode.REPLACE, entity=updated)
        else:
            # Safely create replacement before deleting the old entity.
            self.expenses.create_entity(entity=updated)
            try:
                self.expenses.delete_entity(partition_key=user_id, row_key=row_key)
            except Exception:
                # Replacement exists and can be reconciled. Don't hide the error.
                raise
        return updated

    def delete_expense(self, user_id, row_key) -> None:
        self.expenses.delete_entity(partition_key=user_id, row_key=row_key)

    def get_budget(self, user_id, month) -> int | None:
        from azure.core.exceptions import ResourceNotFoundError
        valid_month(month)
        try:
            entity = self.budgets.get_entity(partition_key=user_id, row_key=month)
            return int(entity["amount"])
        except ResourceNotFoundError:
            return None

    def set_budget(self, user_id, month, amount) -> None:
        from azure.data.tables import UpdateMode
        valid_month(month)
        if isinstance(amount, bool) or not isinstance(amount, int) or amount < 1:
            raise ValueError("예산은 1원 이상의 정수여야 합니다.")
        self.budgets.upsert_entity(mode=UpdateMode.REPLACE, entity={
            "PartitionKey": user_id, "RowKey": month, "amount": amount,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        })


def get_storage():
    backend = os.getenv("STORAGE_BACKEND", "sqlite").strip().lower()
    if backend == "sqlite":
        if os.getenv("APP_ENV", "local").strip().lower() == "production":
            raise RuntimeError("운영 환경에서 SQLite는 사용할 수 없습니다. STORAGE_BACKEND=azure로 설정하세요.")
        return LocalStorage(db_path=os.getenv("LOCAL_DB_PATH", ".local/moneywise.db"))
    if backend == "azure":
        return AzureStorage()
    raise ValueError("STORAGE_BACKEND는 sqlite 또는 azure여야 합니다.")
