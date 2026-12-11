from datetime import date
import pytest

from moneywise.core import CATEGORIES, month_bounds, new_expense, previous_month, summarize, validate_expense, as_csv


def test_validation():
    item = validate_expense(date(2026, 12, 3), "식비", 12000, " 점심 ")
    assert item == {"spent_on": "2026-12-03", "category": "식비", "amount": 12000, "note": "점심"}
    with pytest.raises(ValueError):
        validate_expense("2026-02-31", "식비", 100, "")
    with pytest.raises(ValueError):
        validate_expense(date.today(), "식비", 0, "")
    with pytest.raises(ValueError):
        validate_expense(date.today(), "미분류", 100, "")
    with pytest.raises(ValueError):
        validate_expense(date.today(), "식비", 100, "a" * 161)


def test_month_boundary():
    assert month_bounds("2026-12") == ("20261201", "20270101")
    assert previous_month("2026-01") == "2025-12"
    assert len(new_expense("demo-user", "2026-12-01", "식비", 100, "")["RowKey"].split("#")[1]) == 32


def test_budget_thresholds_and_forecast():
    expenses = [
        {"spent_on": "2026-12-01", "category": "식비", "amount": 60000},
        {"spent_on": "2026-12-10", "category": "교통", "amount": 20000},
    ]
    summary = summarize(expenses, 100000, month="2026-12", as_of=date(2026, 12, 10))
    assert summary["status"] == "주의"
    assert summary["usage_pct"] == 80
    assert summary["remaining"] == 20000
    assert summary["forecast"] == 248000
    assert summarize(expenses, 80000)["status"] == "초과"
    assert summarize(expenses, 1000000)["status"] == "정상"
    assert summarize([], None)["usage_pct"] is None
    assert summarize([], None)["by_day"] == {}


def test_csv_bom_and_columns():
    content = as_csv([{"spent_on": "2026-12-01", "category": "식비", "amount": 100, "note": "테스트"}])
    assert content.startswith(b"\xef\xbb\xbf")
    assert "테스트" in content.decode("utf-8-sig")
