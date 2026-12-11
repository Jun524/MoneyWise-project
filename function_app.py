"""Azure Functions Python v2 Timer Trigger; deploy from repository root.

Schedule: 00:00 UTC on the first day of each month (09:00 KST).
"""
import logging
import os
from datetime import datetime, timedelta, timezone

import azure.functions as func

from moneywise.reports import make_monthly_report, save_report
from moneywise.storage import get_storage

app = func.FunctionApp()


@app.timer_trigger(schedule="0 0 0 1 * *", arg_name="timer", run_on_startup=False, use_monitor=True)
def monthly_report(timer: func.TimerRequest) -> None:
    if os.getenv("STORAGE_BACKEND") != "azure":
        raise RuntimeError("Azure Functions는 STORAGE_BACKEND=azure로 실행해야 합니다.")
    user_id = os.getenv("REPORT_USER_ID", "").strip()
    if not user_id:
        raise RuntimeError("REPORT_USER_ID를 설정해야 합니다.")
    today = datetime.now(timezone.utc).date()
    last_month = (today.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
    storage = get_storage()
    report = make_monthly_report(storage, user_id, last_month)
    location = save_report(report)
    logging.info("Monthly report completed: month=%s, path=%s", last_month, location)
