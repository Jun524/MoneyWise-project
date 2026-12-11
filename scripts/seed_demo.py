"""Opt-in sample transactions for screenshots. Run only with local SQLite.

Usage: python -m scripts.seed_demo
"""
import os
from datetime import date

from moneywise.storage import get_storage


def main():
    if os.getenv("STORAGE_BACKEND", "sqlite").lower() != "sqlite":
        raise SystemExit("예시 데이터는 SQLite 로컬 환경에서만 추가할 수 있습니다.")
    store = get_storage()
    user = "demo-user"
    month = date.today().strftime("%Y-%m")
    if store.list_expenses(user, month):
        print("선택한 월에 기존 데이터가 있어 예시 데이터 추가를 건너뜁니다.")
        return
    records = [(1, "식비", 12500, "점심"), (2, "교통", 4500, "버스"),
               (3, "쇼핑", 27900, "생활용품"), (5, "식비", 9800, "저녁"),
               (8, "문화", 15000, "영화"), (9, "통신", 31000, "휴대폰"),
               (11, "식비", 11000, "카페/간식")]
    today = date.today().day
    for day, category, amount, note in records:
        if day <= today:
            store.add_expense(user, f"{month}-{day:02d}", category, amount, note)
    store.set_budget(user, month, 200000)
    print(f"{month}: 테스트 데이터 생성 완료. 앱을 실행해 대시보드를 확인하세요.")


if __name__ == "__main__":
    main()
