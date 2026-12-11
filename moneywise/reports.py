"""Monthly report generation using the selected expense backend and Blob Storage."""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

from .core import summarize, valid_month


def make_monthly_report(storage, user_id: str, month: str) -> dict:
    valid_month(month)
    expenses = storage.list_expenses(user_id, month)
    budget = storage.get_budget(user_id, month)
    summary = summarize(expenses, budget, month=month)
    # No real spending details or private notes are printed in application logs.
    return {
        "schema_version": 1,
        "user_id": user_id,
        "month": month,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "total_krw": summary["total"],
        "transactions": summary["count"],
        "by_category_krw": summary["by_category"],
        "budget_krw": budget,
        "remaining_krw": summary["remaining"],
        "usage_pct": summary["usage_pct"],
        "budget_status": summary["status"],
    }


def _blob_container():
    from azure.storage.blob import BlobServiceClient
    conn_str = os.getenv("AZURE_STORAGE_CONNECTION_STRING")
    if conn_str:
        client = BlobServiceClient.from_connection_string(conn_str)
    else:
        from azure.identity import DefaultAzureCredential
        url = os.getenv("AZURE_BLOB_URL")
        if not url:
            raise RuntimeError("AZURE_BLOB_URL 또는 AZURE_STORAGE_CONNECTION_STRING을 설정하세요.")
        client = BlobServiceClient(account_url=url, credential=DefaultAzureCredential())
    return client.get_container_client(os.getenv("AZURE_REPORT_CONTAINER", "reports"))


def save_report(report: dict) -> str:
    month = valid_month(report["month"])
    # The authenticated Azure user id is a UUID; local sample id is a fixed slug.
    user_id = report["user_id"]
    if not user_id or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for c in user_id):
        raise ValueError("보고서 사용자 ID 형식이 올바르지 않습니다.")
    filename = f"{user_id}/{month}.json"
    data = json.dumps(report, ensure_ascii=False, indent=2).encode("utf-8")
    if os.getenv("STORAGE_BACKEND", "sqlite").lower() == "azure":
        from azure.storage.blob import ContentSettings
        container = _blob_container()
        container.upload_blob(name=filename, data=data, overwrite=True,
                              content_settings=ContentSettings(content_type="application/json"))
        return f"reports/{filename}"
    directory = Path(os.getenv("LOCAL_REPORT_DIR", ".local/reports")) / user_id
    directory.mkdir(parents=True, exist_ok=True)
    (directory / f"{month}.json").write_bytes(data)
    return str(directory / f"{month}.json")


def read_report(user_id: str, month: str) -> dict | None:
    valid_month(month)
    if os.getenv("STORAGE_BACKEND", "sqlite").lower() == "azure":
        from azure.core.exceptions import ResourceNotFoundError
        try:
            raw = _blob_container().download_blob(f"{user_id}/{month}.json").readall()
        except ResourceNotFoundError:
            return None
    else:
        path = Path(os.getenv("LOCAL_REPORT_DIR", ".local/reports")) / user_id / f"{month}.json"
        if not path.exists():
            return None
        raw = path.read_bytes()
    return json.loads(raw)
