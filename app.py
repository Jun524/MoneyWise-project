"""MoneyWise | Streamlit personal expense dashboard."""
from __future__ import annotations

import json
from datetime import date

import pandas as pd
import plotly.express as px
import streamlit as st

from moneywise.auth import current_user
from moneywise.core import CATEGORIES, as_csv, previous_month, summarize
from moneywise.reports import make_monthly_report, read_report, save_report
from moneywise.storage import get_storage

st.set_page_config(page_title="MoneyWise | 소비 분석", page_icon="💳", layout="wide")
st.markdown("""
<style>
.block-container {padding-top: 1.8rem; max-width: 1200px;}
[data-testid="stMetric"] {background:#f3f7fd;padding:1rem;border-radius:12px;}
.title-note {color:#61708c;font-size:0.96rem;margin-bottom:1.4rem;}
</style>
""", unsafe_allow_html=True)


def money(amount: int | float | None) -> str:
    return "미설정" if amount is None else f"{int(amount):,}원"


@st.cache_resource
def storage_provider():
    return get_storage()


try:
    user_id = current_user(st.context.headers)
    storage = storage_provider()
except (PermissionError, RuntimeError, ValueError) as exc:
    st.error(f"서비스 설정 또는 인증 오류: {exc}")
    st.stop()

st.title("MoneyWise")
st.markdown('<div class="title-note">개인 소비 분석 및 스마트 예산 관리 서비스</div>', unsafe_allow_html=True)

with st.sidebar:
    st.subheader("소비 관리")
    section = st.radio("메뉴", ["대시보드", "지출 내역", "예산 관리", "월간 보고서"], label_visibility="collapsed")
    date_choice = st.date_input("조회할 월", value=date.today().replace(day=1), format="YYYY-MM-DD")
    selected_month = date_choice.strftime("%Y-%m")
    st.caption("월 선택에서는 날짜의 '월'만 사용합니다.")
    st.divider()
    st.caption("단일 사용자 학습용 프로토타입 · 통화 KRW")

try:
    all_expenses = storage.list_expenses(user_id)
    month_expenses = [x for x in all_expenses if x["spent_on"].startswith(selected_month)]
    month_budget = storage.get_budget(user_id, selected_month)
    summary = summarize(month_expenses, month_budget, month=selected_month)
except Exception as exc:
    st.error(f"데이터를 불러올 수 없습니다. 클라우드 연결과 권한을 확인하세요. ({type(exc).__name__})")
    st.stop()


if section == "대시보드":
    st.subheader(f"{selected_month} 소비 대시보드")
    prior_month = previous_month(selected_month)
    last_total = sum(int(e["amount"]) for e in all_expenses if e["spent_on"].startswith(prior_month))
    diff = summary["total"] - last_total
    a, b, c, d = st.columns(4)
    a.metric("이번 달 총지출", money(summary["total"]), delta=f"전월 대비 {diff:+,}원", delta_color="inverse")
    b.metric("거래 건수", f"{summary['count']:,}건")
    c.metric("설정 예산", money(month_budget))
    d.metric("잔여 예산", money(summary["remaining"]))

    if month_budget:
        st.progress(min(summary["total"] / month_budget, 1.0), text=f"예산 사용률 {summary['usage_pct']:.1f}%")
        if summary["status"] == "초과":
            st.error("이번 달 예산을 초과했습니다. 지출 내역을 확인해 주세요.")
        elif summary["status"] == "주의":
            st.warning("이번 달 예산의 80% 이상을 사용했습니다.")
    else:
        st.info("예산 관리 메뉴에서 이번 달 예산을 설정해 보세요.")

    left, right = st.columns(2)
    if month_expenses:
        with left:
            st.markdown("#### 카테고리별 지출")
            categories = pd.DataFrame([{"카테고리": k, "금액": v} for k, v in summary["by_category"].items()])
            fig = px.pie(categories, names="카테고리", values="금액", hole=0.55)
            fig.update_layout(margin=dict(l=8, r=8, t=8, b=8), legend=dict(orientation="h", y=-0.1))
            st.plotly_chart(fig, use_container_width=True)
        with right:
            st.markdown("#### 일별 지출 추이")
            days = pd.DataFrame([{"날짜": k, "지출": v} for k, v in summary["by_day"].items()])
            days["날짜"] = pd.to_datetime(days["날짜"])
            fig = px.bar(days, x="날짜", y="지출")
            fig.update_layout(margin=dict(l=8, r=8, t=8, b=8))
            st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("선택한 월의 지출 내역이 없습니다. 지출 내역 메뉴에서 먼저 등록해 주세요.")

    if summary["forecast"] is not None:
        st.caption(f"현재까지의 일평균 소비가 유지되면 월말 예상 지출은 약 {money(summary['forecast'])}입니다. 단순 추정치입니다.")
    st.markdown("#### 최근 지출")
    if month_expenses:
        st.dataframe(pd.DataFrame([{"날짜": e["spent_on"], "카테고리": e["category"], "금액(원)": e["amount"], "메모": e["note"]} for e in month_expenses[:10]]), hide_index=True, use_container_width=True)

elif section == "지출 내역":
    st.subheader("지출 등록 및 관리")
    with st.form("new_expense", clear_on_submit=True):
        c1, c2, c3 = st.columns([1.1, 1, 1])
        spent_on = c1.date_input("지출 날짜", value=date.today())
        category = c2.selectbox("카테고리", CATEGORIES)
        amount = c3.number_input("금액 (원)", min_value=1, max_value=1_000_000_000, value=5000, step=1000)
        note = st.text_input("사용 내역 / 메모", max_chars=160, placeholder="예: 점심 식사")
        submitted = st.form_submit_button("지출 등록", type="primary")
    if submitted:
        try:
            storage.add_expense(user_id, spent_on, category, int(amount), note)
            st.success("지출 내역이 저장되었습니다.")
            st.rerun()
        except Exception as exc:
            st.error(f"저장 실패: {exc}")

    st.markdown("#### 지출 내역 조회")
    filter_category = st.selectbox("카테고리 필터", ["전체", *CATEGORIES])
    visible = [e for e in month_expenses if filter_category == "전체" or e["category"] == filter_category]
    if not visible:
        st.info("조건에 맞는 지출 내역이 없습니다.")
    else:
        st.dataframe(pd.DataFrame([{
            "날짜": e["spent_on"], "카테고리": e["category"], "금액(원)": e["amount"], "메모": e["note"]
        } for e in visible]), hide_index=True, use_container_width=True)
        st.download_button("현재 월 지출 CSV 다운로드", data=as_csv(visible),
                           file_name=f"moneywise_{selected_month}.csv", mime="text/csv")
        names = {e["RowKey"]: f"{e['spent_on']} | {e['category']} | {money(e['amount'])} | {e['note'][:28]}" for e in visible}
        target_key = st.selectbox("수정·삭제할 내역 선택", options=list(names), format_func=lambda k: names[k])
        target = next(e for e in visible if e["RowKey"] == target_key)
        st.markdown("#### 선택 항목 수정")
        with st.form(f"edit_{target_key}"):
            e1, e2, e3 = st.columns(3)
            edit_date = e1.date_input("날짜", value=date.fromisoformat(target["spent_on"]))
            edit_category = e2.selectbox("카테고리", CATEGORIES, index=CATEGORIES.index(target["category"]))
            edit_amount = e3.number_input("금액", min_value=1, max_value=1_000_000_000, value=int(target["amount"]))
            edit_note = st.text_input("메모", value=target["note"], max_chars=160)
            if st.form_submit_button("수정 사항 저장"):
                try:
                    storage.update_expense(user_id, target_key, edit_date, edit_category, int(edit_amount), edit_note)
                    st.success("수정되었습니다.")
                    st.rerun()
                except Exception as exc:
                    st.error(f"수정 실패: {exc}")
        confirmed = st.checkbox("선택한 지출 내역을 삭제하겠습니다.", key=f"confirm_{target_key}")
        if st.button("선택 내역 삭제", disabled=not confirmed):
            try:
                storage.delete_expense(user_id, target_key)
                st.success("삭제되었습니다.")
                st.rerun()
            except Exception as exc:
                st.error(f"삭제 실패: {exc}")

elif section == "예산 관리":
    st.subheader(f"{selected_month} 예산 설정")
    with st.form("budget"):
        new_budget = st.number_input("월별 전체 예산 (원)", min_value=1, max_value=10_000_000_000,
                                     value=month_budget if month_budget else 500000, step=50000)
        if st.form_submit_button("예산 저장", type="primary"):
            try:
                storage.set_budget(user_id, selected_month, int(new_budget))
                st.success("예산이 저장되었습니다.")
                st.rerun()
            except Exception as exc:
                st.error(f"예산 저장 실패: {exc}")
    if month_budget:
        st.metric("월 예산", money(month_budget))
        st.metric("지출 합계", money(summary["total"]))
        st.metric("잔여 예산", money(summary["remaining"]))
        st.progress(min(summary["total"] / month_budget, 1.0), text=f"예산 소진율 {summary['usage_pct']:.1f}%")
        st.write("상태:", summary["status"])
        st.caption("80% 이상 주의, 100% 이상 초과로 표시합니다. 예산을 초과해도 지출 등록은 가능합니다.")

elif section == "월간 보고서":
    st.subheader("월간 소비 보고서")
    st.caption("보고서는 JSON 파일로 보관됩니다. 로컬 개발에서는 .local/reports, Azure에서는 비공개 Blob 컨테이너를 사용합니다.")
    if st.button(f"{selected_month} 보고서 생성/갱신", type="primary"):
        try:
            report = make_monthly_report(storage, user_id, selected_month)
            saved = save_report(report)
            st.success(f"보고서를 저장했습니다: {saved}")
        except Exception as exc:
            st.error(f"보고서 생성에 실패했습니다: {type(exc).__name__}: {exc}")
    try:
        report = read_report(user_id, selected_month)
    except Exception as exc:
        st.error(f"보고서 조회 실패: {type(exc).__name__}")
        report = None
    if report:
        st.metric("보고서 총지출", money(report["total_krw"]))
        st.metric("보고서 거래 건수", f"{report['transactions']:,}건")
        st.json(report, expanded=False)
        st.download_button("JSON 보고서 다운로드", data=json.dumps(report, ensure_ascii=False, indent=2).encode("utf-8"),
                           file_name=f"report_{selected_month}.json", mime="application/json")
        st.download_button("지출 CSV 다운로드", data=as_csv(month_expenses),
                           file_name=f"expenses_{selected_month}.csv", mime="text/csv")
    else:
        st.info("저장된 월간 보고서가 없습니다. 생성 버튼을 눌러 주세요.")

st.divider()
st.caption("MoneyWise · 클라우드 응용SW개발 개인 프로젝트 · 예시 데이터로 테스트하며 실제 금융 계좌와 연결하지 않습니다.")
