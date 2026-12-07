"""input 모듈 — 과목·목차·목표 기간, 그리고 하루 학습 기록을 입력받는다."""
import re
from datetime import date, timedelta

import pandas as pd
import streamlit as st


def parse_chapters(text):
    """한 줄에 목차 하나씩 적은 글을 목록으로 바꾼다. 빈 줄과 앞뒤 공백은 지운다."""
    return [line.strip() for line in text.splitlines() if line.strip()]


UNIT = r"(?:쪽|페이지|page|pages|pg|pp?|면)"
NUM_TAIL = re.compile(                                   # 줄 끝의 쪽수 · 쪽 범위
    r"^(?P<title>.*?)[\s,:;|/\\\-–—~·.…_\[\](){}<>=]*"
    r"(?:총|약|분량|page|pp?\.?|쪽수)?\s*"
    r"(?:(?P<a>\d{1,4})\s*" + UNIT + r"?\s*(?:[-–—~]|to|부터)\s*" + UNIT + r"?\.?\s*(?P<b>\d{1,4})"
    r"|(?P<n>\d{1,4}))\s*" + UNIT + r"?\s*(?:분량|까지)?[\s\])}>]*$", re.I)
NUM_HEAD = re.compile(r"^\s*[\[(]?\s*(?P<n>\d{1,4})\s*" + UNIT + r"\s*[\])]?[\s,:|/\-–—·]+(?P<title>.+)$", re.I)
NOT_PAGES = re.compile(r"(?:^|\s)(chapter|part|section|unit|lesson|week|ch\.?|제|단원)\s*$", re.I)   # 숫자 앞에 오는 단원 표시


def parse_pages(line):
    """[추가] 목차 한 줄에서 (제목, 쪽수)를 뽑는다. 쪽수를 못 찾으면 (제목, None).
    알아듣는 예: '1장 개념 30' · '1장 개념 30쪽' · '(30쪽)' · '[30p]' · '30 pages' · '30페이지' · '총 30쪽'
               '1장 개념 ...... 30' · '1장 개념 - 30쪽' · '1장 개념: 30' · '1장 개념 | 30' · 전각 숫자 '３０'
               쪽 범위 '1장 개념 12-40' · 'p.12~40' · 'pp. 12–40' · '12쪽~40쪽' · '(12 - 40)' → 29쪽
               앞에 적은 쪽수 '30쪽 1장 개념'
    'Chapter 3' 처럼 끝 숫자가 단원 번호인 경우와 0쪽 · 2000쪽 넘는 값은 쪽수로 보지 않는다."""
    import unicodedata
    t = unicodedata.normalize("NFKC", str(line)).strip()
    m = NUM_TAIL.match(t)
    if m:
        title = m.group("title").strip(" \t,:;|/-–—·.…_")
        if m.group("n") is not None:
            pages = int(m.group("n"))
            if not title or NOT_PAGES.search(title):        # 'Chapter 3', '3' 처럼 끝 숫자가 단원 번호
                pages = None
        else:
            a, b = int(m.group("a")), int(m.group("b"))
            pages = abs(b - a) + 1                          # 40-12 처럼 거꾸로 적어도 29쪽
        if pages is not None and 0 < pages <= 2000 and title:
            return title, pages
    h = NUM_HEAD.match(t)
    if h and 0 < int(h.group("n")) <= 2000:
        return h.group("title").strip(), int(h.group("n"))
    return t, None


# [추가] 과제 유형별 예시 단계 — 고르면 채워지고, 사용자가 자유롭게 고칠 수 있다
TASK_TEMPLATES = {
    "직접 입력": "",
    "보고서": "주제 정하기\n자료 조사\n초안 작성\n수정\n최종 확인 및 제출",
    "발표": "내용 구성\n슬라이드 제작\n대본 작성\n리허설\n최종 확인",
    "실습·코딩": "요구사항 확인\n구현\n실행 · 캡처\n보고서 정리\n제출",
    "문제 풀이": "1~5번 풀기\n6~10번 풀기\n검토\n제출",
}


WEEK = {"월": 0, "화": 1, "수": 2, "목": 3, "금": 4, "토": 5, "일": 6}


PAGE_COLS = ["목차", "시작 쪽", "끝 쪽", "쪽수"]


def _fill_pages(df):
    """시작 쪽 · 끝 쪽이 둘 다 있는 줄은 쪽수를 계산해 채운다 (거꾸로 적어도 바로잡음)."""
    df = df.copy()
    for i, r in df.iterrows():
        a, b = pd.to_numeric(r["시작 쪽"], errors="coerce"), pd.to_numeric(r["끝 쪽"], errors="coerce")
        if pd.notna(a) and pd.notna(b):
            a, b = sorted((int(a), int(b)))
            df.at[i, "시작 쪽"], df.at[i, "끝 쪽"], df.at[i, "쪽수"] = a, b, b - a + 1
    return df


def _on_table_edit():
    """표를 고칠 때마다: 고친 내용을 원본에 반영하고 쪽수를 다시 계산한 뒤 표를 새로 그린다."""
    base = st.session_state["page_df"]
    delta = st.session_state.get(f"page_ed_{st.session_state['page_ver']}", {})
    for i, changes in delta.get("edited_rows", {}).items():
        for col, val in changes.items():
            base.at[base.index[int(i)], col] = val
    for row in delta.get("added_rows", []):
        base.loc[len(base)] = {c: row.get(c) for c in PAGE_COLS}
    drop = [base.index[int(i)] for i in delta.get("deleted_rows", [])]
    base = base.drop(index=drop).reset_index(drop=True)
    st.session_state["page_df"] = _fill_pages(base)
    st.session_state["page_ver"] += 1                     # 새 key 로 다시 그려야 계산된 쪽수가 보임


def page_table():
    """[추가] 목차 · 시작 쪽 · 끝 쪽 · 쪽수 표. 시작 · 끝 쪽을 적으면 쪽수가 바로 채워진다."""
    if "page_df" not in st.session_state:
        st.session_state["page_df"] = pd.DataFrame({"목차": [""] * 3, "시작 쪽": [None] * 3,
                                                    "끝 쪽": [None] * 3, "쪽수": [None] * 3})
        st.session_state["page_ver"] = 0
    df = st.data_editor(
        st.session_state["page_df"], num_rows="dynamic", use_container_width=True, hide_index=True,
        key=f"page_ed_{st.session_state['page_ver']}", on_change=_on_table_edit,
        column_config={
            "목차": st.column_config.TextColumn("목차", width="large"),
            "시작 쪽": st.column_config.NumberColumn("시작 쪽", min_value=1, max_value=5000, step=1, format="p.%d"),
            "끝 쪽": st.column_config.NumberColumn("끝 쪽", min_value=1, max_value=5000, step=1, format="p.%d"),
            "쪽수": st.column_config.NumberColumn("쪽수 (자동)", min_value=1, max_value=2000, step=1, format="%d쪽"),
        })
    df = _fill_pages(df)
    total = pd.to_numeric(df["쪽수"], errors="coerce").sum()
    if total:
        st.caption(f"전체 {int(total)}쪽")
    return df


def subject_form():
    """과목(시험) 또는 과제 등록 폼. 저장 버튼을 누르면 입력값을 사전으로 돌려주고, 아니면 None."""
    kind = st.radio("무엇을 추가할까요?", ["시험", "과제"], horizontal=True, key="add_kind",
                    captions=["목차를 시험 전날까지 나눠요", "단계를 마감일까지 나눠요"])
    template = ""
    if kind == "과제":
        tpl = st.radio("과제 유형 (예시 단계를 채워 줘요 · 자유롭게 고쳐도 돼요)", list(TASK_TEMPLATES),
                       horizontal=True, key="add_tpl")
        template = TASK_TEMPLATES[tpl]
    else:
        tpl = ""
    use_pages = st.toggle("쪽수로 나누기 (목차마다 쪽수나 쪽 범위를 표에 적으면 하루 몇 쪽씩으로 나눠요)",
                          key="add_pages") if kind == "시험" else False   # [추가] 9주차 목적 v2: 쪽수 단위
    table = None
    if use_pages:                                         # [수정] 표는 폼 밖에 둬서, 쪽을 고르는 즉시 쪽수가 계산되게
        subject = st.text_input("과목명", placeholder="예: 디지털 플랫폼의 이해", key="add_name_p")
        st.caption("시작 쪽과 끝 쪽을 적으면 쪽수가 자동으로 계산돼요. 범위를 모르면 쪽수만 적어도 돼요. 줄은 표 아래 + 로 추가해요.")
        table = page_table()
    with st.form("subject_form", clear_on_submit=False):
        if kind == "시험":
            if use_pages:
                chapters_text = ""
            else:
                subject = st.text_input("과목명", placeholder="예: 디지털 플랫폼의 이해")
                chapters_text = st.text_area(
                    "목차 (한 줄에 하나씩)", height=180,
                    placeholder="1장 플랫폼의 개념\n2장 양면시장과 네트워크 효과\n3장 모듈과 인터페이스",
                )
        else:
            subject = st.text_input("과제명", placeholder="예: 13주차 과제")
            chapters_text = st.text_area("단계 (한 줄에 하나씩)", value=template, height=180,
                                         key=f"steps_{tpl}", placeholder="예: 모듈 작성\n실행 · 캡처\n워드 보고서")
        c1, c2 = st.columns(2)
        start = c1.date_input("시작일", value=date.today())
        exam = c2.date_input("시험일" if kind == "시험" else "마감일", value=date.today() + timedelta(days=7))
        rest = st.multiselect("공부 안 하는 요일 (선택)", list(WEEK), placeholder="예: 토, 일 — 고르면 그 요일은 빼고 나눠요",
                              key="add_rest")                                      # [추가] 9주차 Should 03
        submitted = st.form_submit_button("일별 계획 만들기", type="primary")

    if not submitted:
        return None
    chapters = parse_chapters(chapters_text)
    pages, starts, page_note = None, None, ""
    if use_pages:                                         # 표에서 목차 · 쪽수 · 범위를 읽는다
        chapters, pages, starts, missing = [], [], [], []
        for _, r in table.iterrows():
            name = str(r["목차"] or "").strip()
            if not name or name == "nan":
                continue
            a, b, n = (pd.to_numeric(r[c], errors="coerce") for c in ("시작 쪽", "끝 쪽", "쪽수"))
            if pd.notna(a) and pd.notna(b):
                a, b = sorted((int(a), int(b)))
                pg, st_pg = b - a + 1, a
            elif pd.notna(n) and n > 0:
                pg, st_pg = int(n), None
            else:
                pg, st_pg = None, None
                missing.append(name)
            chapters.append(name)
            pages.append(pg)
            starts.append(st_pg)
        found = [p for p in pages if p]
        if chapters and not found:
            st.error("쪽수나 시작 · 끝 쪽을 한 줄 이상 적어 주세요.")
            return None
        if found:
            avg = round(sum(found) / len(found))
            pages = [p or avg for p in pages]               # 비워 둔 줄은 다른 목차 평균으로
            if missing:
                page_note = f"쪽수를 비워 둔 {len(missing)}개({', '.join(missing[:3])}{' …' if len(missing) > 3 else ''})는 평균 {avg}쪽으로 계산했어요."
    word = "과목명" if kind == "시험" else "과제명"
    if not subject.strip():
        st.error(f"{word}을 입력해 주세요.")
        return None
    if not chapters:
        st.error("목차를 한 줄 이상 입력해 주세요." if kind == "시험" else "단계를 한 줄 이상 입력해 주세요.")
        return None
    if exam < start or (kind == "시험" and exam == start):
        st.error("시험일은 시작일보다 뒤여야 합니다." if kind == "시험" else "마감일은 시작일보다 앞설 수 없습니다.")
        return None
    return {"subject": subject.strip(), "chapters": chapters, "start": start, "exam": exam, "kind": kind,
            "rest": ",".join(str(WEEK[w]) for w in rest), "pages": pages, "starts": starts,
            "page_note": page_note}


def record_form(log):
    """하루 학습 기록 폼. 끝내지 않은 목차 중 하나를 골라 결과를 적는다."""
    todo = log[log["is_completed"] != "Y"]
    if todo.empty:
        st.info("기록할 목차가 없습니다. 먼저 과목을 등록하거나, 모든 목차를 끝냈어요!")
        return None

    subject = st.selectbox("과목", sorted(todo["subject"].unique()))
    mine = todo[todo["subject"] == subject].sort_values("plan_date", kind="stable")
    labels = {idx: f"{r['plan_date']} · {r['chapter_title']}" for idx, r in mine.iterrows()}
    today = date.today().isoformat()
    default = next((i for i, idx in enumerate(labels) if mine.loc[idx, "plan_date"] >= today), 0)

    with st.form("record_form", clear_on_submit=True):
        row = st.selectbox("목차 (배정일 · 목차명)", list(labels), index=default,
                           format_func=lambda idx: labels[idx])
        c1, c2 = st.columns(2)
        hours = c1.number_input("공부 시간 (시간)", 0, 12, 1)
        minutes = c2.number_input("공부 시간 (분)", 0, 59, 0, step=5)
        completed = st.radio("목표 달성 여부", ["Y (다 끝냄)", "N (덜 끝냄)"], horizontal=True)
        remaining = st.slider("덜 끝냈다면, 남은 분량 (%)", 0, 100, 50, step=10)
        c3, c4 = st.columns(2)
        achievement = c3.slider("목표 달성도 (1~5)", 1, 5, 3)
        understanding = c4.slider("이해도 (1~5)", 1, 5, 3)
        memo = st.text_input("메모 (미달성 사유 등)", placeholder="예: 실습 부분이 어려웠음")
        submitted = st.form_submit_button("기록 저장", type="primary")

    if not submitted:
        return None
    return {
        "row": row, "minutes": hours * 60 + minutes, "completed": completed.startswith("Y"),
        "remaining": remaining, "achievement": achievement, "understanding": understanding,
        "memo": memo.strip(),
    }


def sample_data(today=None):
    """발표·시연용 예시: 중간고사 8일 전부터 시작해 3일차에 3장을 절반만 공부한 상황."""
    today = today or date.today()
    start = today - timedelta(days=3)
    exam = today + timedelta(days=5)
    chapters = [
        "1장 플랫폼의 개념", "2장 양면시장과 네트워크 효과", "3장 모듈과 인터페이스",
        "4장 데이터, 플랫폼의 연료", "5장 DX에서 AX로", "6장 AX 전환 사례",
        "7장 경량 AI 모델", "8장 AI 아바타 발표 시스템",
    ]
    records = {
        0: (90, "Y", "", "4", "4", "개념 정리 완료"),
        1: (80, "Y", "", "4", "3", ""),
        2: (40, "N", "50%", "2", "2", "실습 부분이 어려워서 절반만 함"),
    }
    return "디지털 플랫폼의 이해", chapters, start, exam, records


def sample_subjects(today=None):
    """[추가] 예시 과목 2개 + 과제 1개 — 세 개만으로 모든 기능을 볼 수 있게 상황을 나눠 담았다.
    협상과 갈등해결: 교재 1~160쪽을 하루 11쪽씩 나눈 예시. 1장은 이해도 2 → 어제 복습해서 4로 오름 (복습 효과)
                    3장은 이해도 2 → 복습 추가 제안 카드
    마케팅원론: 시험 3주 전부터 공부해 목차를 일찍 끝냄, 시험까지 10일 → 남은 날 복습 계획 자동
    협상과 갈등해결 기말과제: 과제, 일주일 전 슬라이드 제작이 밀림 → 다시 나누기 제안 (하루에 / 여러 날에 나눠서)
    그 뒤로 매일 다 해서 불꽃 연속 기록이 보이고, 스마일 10개로 쉬는 날 쿠폰 1장이 있다 (시연에서 [오늘 쉬기])
    맨 뒤 사전(선택): kind 시험/과제, plan_end 목차를 이 날 전까지 끝내도록 배분, extra 추가 기록(복습 등)"""
    today = today or date.today()
    d = lambda n: today + timedelta(days=n)
    return [
        ("협상과 갈등해결", [                          # [수정] 쪽수(쪽 범위)로 나눈 예시
            "1장 협상의 개념", "2장 분배적 협상", "3장 통합적 협상", "4장 협상 전략과 계획",
            "5장 갈등의 원인과 유형", "6장 갈등 해결 방법",
        ], d(-6), d(9), {}, {
            "starts": [1, 29, 55, 85, 111, 139], "pages": [28, 26, 30, 26, 28, 22],   # 교재 1~160쪽
            "past": {                                   # 오늘 전에 계획된 조각은 이렇게 기록돼 있다고 가정
                "1장 협상의 개념": (40, "Y", "", "3", "2", "BATNA 개념이 헷갈림"),
                "2장 분배적 협상": (45, "Y", "", "4", "4", ""),
                "3장 통합적 협상": (50, "Y", "", "3", "2", "통합적 협상 사례가 잘 이해 안 됨"),
            },
            "extra": [("1장 협상의 개념 (복습)", -1, (40, "Y", "", "5", "4", "복습하니까 BATNA 이해됨"))]}),
        ("마케팅원론", [
            "1장 마케팅의 이해", "2장 시장 환경 분석", "3장 소비자 행동", "4장 STP 전략",
            "5장 제품 전략", "6장 가격 전략", "7장 유통과 촉진",
        ], d(-14), d(10), {
            0: (50, "Y", "", "5", "5", ""),
            1: (60, "Y", "", "4", "4", ""),
            2: (70, "Y", "", "4", "3", ""),
            3: (90, "Y", "", "3", "2", "STP 단계 순서가 헷갈림"),
            4: (60, "Y", "", "4", "4", ""),
            5: (80, "Y", "", "3", "2", "가격 전략 종류 다시 보기"),
            6: (60, "Y", "", "4", "3", ""),
        }, {"plan_end": d(0), "extra": [
            ("4장 STP 전략 (복습)", -2, (50, "Y", "", "4", "4", "순서 정리하니까 이해됨")),
            ("6장 가격 전략 (복습)", -1, (40, "Y", "", "4", "3", "")),
        ]}),
        ("협상과 갈등해결 기말과제", [
            "내용 구성", "슬라이드 제작", "대본 작성", "리허설", "최종 확인",
        ], d(-9), d(4), {
            0: (60, "Y", "", "5", "", "발표할 협상 사례 정함"),
        }, {"kind": "과제", "dates": [-9, -7, 0, 2, 3]}),   # [수정] 슬라이드 제작은 일주일 전에 밀림 → 그 뒤로 연속 기록이 보이게
    ]


def apply_records(plan, records):
    """예시 기록을 계획표에 채운다."""
    plan = plan.copy()
    for i, (minutes, done, remain, ach, und, memo) in records.items():
        idx = plan.index[i]
        plan.loc[idx, ["actual_time", "is_completed", "remaining_amount",
                       "achievement", "understanding", "memo"]] = [minutes, done, remain, ach, und, memo]
    return plan


def apply_past(plan, past, today=None):
    """[추가] 오늘 전에 계획된 조각(목차 · 쪽 범위)에 기록을 채운다. past: {원래 목차: 기록}"""
    from planner import base_title
    today = today or date.today()
    plan = plan.copy()
    for i, r in plan.iterrows():
        rec = past.get(base_title(r["chapter_title"]))
        if rec and r["plan_date"] < today.isoformat():
            (plan.at[i, "actual_time"], plan.at[i, "is_completed"], plan.at[i, "remaining_amount"],
             plan.at[i, "achievement"], plan.at[i, "understanding"], plan.at[i, "memo"]) = rec
    return plan


def add_extra(plan, subject, extra, today=None):
    """[추가] 예시용 추가 기록(복습 등)을 계획표 끝에 붙인다. extra: (목차명, 오늘 기준 며칠, 기록)"""
    today = today or date.today()
    rows = []
    for title, offset, (minutes, done, remain, ach, und, memo) in extra:
        rows.append({"subject": subject, "chapter_title": title,
                     "plan_date": (today + timedelta(days=offset)).isoformat(), "actual_time": minutes,
                     "is_completed": done, "remaining_amount": remain, "achievement": ach,
                     "understanding": und, "memo": memo})
    if not rows:
        return plan
    return pd.concat([plan, pd.DataFrame(rows, columns=plan.columns)], ignore_index=True)

