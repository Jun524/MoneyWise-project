"""Pure expense validation and statistics, free of UI and cloud dependencies."""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timezone
from calendar import monthrange
from uuid import uuid4

CATEGORIES = ("식비", "교통", "쇼핑", "주거", "통신", "문화", "의료", "기타")


def valid_month(month: str) -> str:
    if not isinstance(month, str) or len(month) != 7:
        raise ValueError("월은 YYYY-MM 형식으로 입력해야 합니다.")
    try:
        parsed = datetime.strptime(month, "%Y-%m")
    except ValueError as exc:
        raise ValueError("올바른 월을 선택해 주세요.") from exc
    if parsed.strftime("%Y-%m") != month:
        raise ValueError("월은 YYYY-MM 형식이어야 합니다.")
    return month


def validate_expense(spent_on: date | str, category: str, amount: int, note: str) -> dict:
    if isinstance(spent_on, date):
        date_string = spent_on.isoformat()
    elif isinstance(spent_on, str):
        try:
            date_string = date.fromisoformat(spent_on).isoformat()
        except ValueError as exc:
            raise ValueError("지출 날짜가 올바르지 않습니다.") from exc
    else:
        raise ValueError("지출 날짜가 올바르지 않습니다.")
    if category not in CATEGORIES:
        raise ValueError("지원하지 않는 지출 카테고리입니다.")
    if isinstance(amount, bool) or not isinstance(amount, int) or amount < 1 or amount > 1_000_000_000:
        raise ValueError("금액은 1원 이상 10억 원 이하의 정수여야 합니다.")
    note = (note or "").strip()
    if len(note) > 160:
        raise ValueError("메모는 160자 이내로 입력해 주세요.")
    return {"spent_on": date_string, "category": category, "amount": amount, "note": note}


def new_expense(user_id: str, spent_on: date | str, category: str, amount: int, note: str) -> dict:
    fields = validate_expense(spent_on, category, amount, note)
    now = datetime.now(timezone.utc).isoformat()
    return {
        "PartitionKey": user_id,
        "RowKey": f"{fields['spent_on'].replace('-', '')}#{uuid4().hex}",
        **fields,
        "created_at": now,
        "updated_at": now,
    }


def month_bounds(month: str) -> tuple[str, str]:
    valid_month(month)
    year, mo = (int(part) for part in month.split("-"))
    start = f"{year:04d}{mo:02d}01"
    if mo == 12:
        end = f"{year+1:04d}0101"
    else:
        end = f"{year:04d}{mo+1:02d}01"
    return start, end


def summarize(expenses: list[dict], budget: int | None = None, *, month: str | None = None,
              as_of: date | None = None) -> dict:
    total = sum(int(x["amount"]) for x in expenses)
    categories = {c: 0 for c in CATEGORIES}
    days = defaultdict(int)
    for x in expenses:
        categories[x["category"]] += int(x["amount"])
        days[x["spent_on"]] += int(x["amount"])
    categories = {k: v for k, v in categories.items() if v}
    budget = None if budget is None else int(budget)
    if budget is not None and budget <= 0:
        raise ValueError("예산은 양의 정수여야 합니다.")
    rate = (total / budget * 100) if budget else None
    status = "미설정" if rate is None else ("초과" if rate >= 100 else "주의" if rate >= 80 else "정상")
    forecast = None
    if month:
        valid_month(month)
        today = as_of or date.today()
        if today.strftime("%Y-%m") == month:
            days_elapsed = today.day
            days_total = monthrange(today.year, today.month)[1]
            forecast = round(total / days_elapsed * days_total) if days_elapsed else None
    return {
        "total": total,
        "count": len(expenses),
        "by_category": categories,
        "by_day": dict(sorted(days.items())),
        "budget": budget,
        "remaining": None if budget is None else budget - total,
        "usage_pct": rate,
        "status": status,
        "forecast": forecast,
    }


def previous_month(month: str) -> str:
    valid_month(month)
    year, mo = (int(part) for part in month.split("-"))
    return f"{year-1:04d}-12" if mo == 1 else f"{year:04d}-{mo-1:02d}"


def as_csv(expenses: list[dict]) -> bytes:
    import csv
    from io import StringIO
    buf = StringIO()
    writer = csv.writer(buf)
    writer.writerow(["날짜", "카테고리", "금액(원)", "메모"])
    for item in expenses:
        writer.writerow([item["spent_on"], item["category"], item["amount"], item["note"]])
    return ("\ufeff" + buf.getvalue()).encode("utf-8")
