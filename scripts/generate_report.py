"""Manual report job for local testing or Azure Function troubleshooting.
Run as: python -m scripts.generate_report YYYY-MM
"""
import os
import sys

from moneywise.reports import make_monthly_report, save_report
from moneywise.storage import get_storage


def main():
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python -m scripts.generate_report YYYY-MM")
    uid = os.getenv("REPORT_USER_ID") or ("demo-user" if os.getenv("APP_ENV", "local") != "production" else "")
    if not uid:
        raise SystemExit("REPORT_USER_ID is required in production.")
    report = make_monthly_report(get_storage(), uid, sys.argv[1])
    print("보고서 저장 위치:", save_report(report))


if __name__ == "__main__":
    main()
