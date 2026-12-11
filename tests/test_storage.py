from datetime import date
import pytest

from moneywise.storage import LocalStorage
from moneywise.reports import make_monthly_report, read_report, save_report


def test_expense_crud_and_isolation(tmp_path):
    db = tmp_path / "test.db"
    store = LocalStorage(db)
    first = store.add_expense("user-a", "2026-12-05", "식비", 10000, "점심")
    second = store.add_expense("user-a", "2026-11-30", "교통", 2000, "버스")
    store.add_expense("user-b", "2026-12-05", "식비", 99999, "다른 사용자")
    assert len(store.list_expenses("user-a")) == 2
    assert len(store.list_expenses("user-a", "2026-12")) == 1
    assert len(store.list_expenses("user-b", "2026-12")) == 1
    with pytest.raises(KeyError):
        store.delete_expense("user-b", first["RowKey"])
    changed = store.update_expense("user-a", first["RowKey"], date(2026, 11, 28), "쇼핑", 20000, "수정")
    assert changed["RowKey"].startswith("20261128#")
    assert len(store.list_expenses("user-a", "2026-12")) == 0
    assert len(store.list_expenses("user-a", "2026-11")) == 2
    store.delete_expense("user-a", changed["RowKey"])
    assert len(store.list_expenses("user-a")) == 1
    assert LocalStorage(db).list_expenses("user-a")[0]["RowKey"] == second["RowKey"]


def test_budget_and_monthly_report(tmp_path, monkeypatch):
    store = LocalStorage(tmp_path / "test.db")
    store.set_budget("demo-user", "2026-12", 100000)
    store.add_expense("demo-user", "2026-12-01", "식비", 50000, "밥")
    store.add_expense("demo-user", "2026-12-02", "쇼핑", 40000, "물건")
    report = make_monthly_report(store, "demo-user", "2026-12")
    assert report["total_krw"] == 90000
    assert report["budget_status"] == "주의"
    assert report["by_category_krw"]["쇼핑"] == 40000
    monkeypatch.setenv("STORAGE_BACKEND", "sqlite")
    monkeypatch.setenv("LOCAL_REPORT_DIR", str(tmp_path / "reports"))
    save_report(report)
    assert read_report("demo-user", "2026-12")["total_krw"] == 90000
    save_report(report)  # Idempotent path
    assert len(list((tmp_path / "reports" / "demo-user").glob("*.json"))) == 1
