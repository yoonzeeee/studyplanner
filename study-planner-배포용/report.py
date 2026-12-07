"""report 모듈 — 분석 결과로 요약 문장, AI 제안 카드, 학습 일정 조정표를 만든다.

AI 응답은 5주차 실습의 'A · 예시 응답' 방식이다.
실제 AI API 대신 기록 데이터와 규칙으로 계산한 문장을 보여 준다(비용·오류 없음).
나중에 실제 AI로 바꿀 때는 이 파일의 함수만 고치면 된다.
"""


def fmt_minutes(minutes):
    h, m = divmod(int(minutes), 60)
    if h and m == 0:
        return f"{h}시간"
    return f"{h}시간 {m}분" if h else f"{m}분"


def summary_lines(stats):
    """홈 화면의 3줄 요약."""
    if not stats:
        return ["아직 등록된 과목이 없습니다. 과목 추가에서 과목을 등록해 주세요."]
    total = sum(s["total"] for s in stats)
    done = sum(s["done"] for s in stats)
    minutes = sum(s["minutes"] for s in stats)
    overdue = sum(len(s["overdue"]) for s in stats)
    nearest = min(stats, key=lambda s: s["days_left"])
    lines = [
        f"지금까지 {fmt_minutes(minutes)} 공부했고, 전체 {total}개 목차 중 {done}개를 끝냈습니다.",
        f"가장 가까운 일정은 {nearest['subject']}, D-{max(nearest['days_left'], 0)}이고 진도율은 {nearest['progress']}%입니다.",
    ]
    if overdue:
        lines.append(f"밀린 목차가 {overdue}개 있습니다. 위의 제안 카드에서 다시 나눌지 정해 주세요.")
    else:
        lines.append("밀린 목차가 없습니다. 계획대로 잘 진행되고 있습니다.")
    return lines


def _names(items, limit=2):
    """[추가] 밀린 항목 이름을 문장에 넣는다: 「A」, 「B」 외 N개가"""
    shown = ", ".join(f"「{x}」" for x in items[:limit])
    rest = len(items) - limit
    if rest > 0:
        return shown + f" 외 {rest}개가"
    last = str(items[-1]).strip()[-1:] if items else ""
    has_final = "가" <= last <= "힣" and (ord(last) - 0xAC00) % 28 > 0   # 받침이 있으면 '이', 없으면 '가'
    return shown + ("이" if has_final else "가")


def make_suggestions(stats):
    """규칙에 맞는 상황마다 AI 제안을 하나씩 만든다.
    규칙 1: 시험 전인데 밀린 목차가 있으면 → 남은 날에 다시 나누기 제안
    규칙 2: 이해도 2점 이하인 목차가 있으면 → 복습 일정 추가 제안
    ※ 할 일을 다 끝냈는데 날이 남은 경우는 묻지 않고 자동으로 복습 계획을 넣는다 (app.py auto_final_review)"""
    suggestions = []
    for s in stats:
        task = s.get("kind") == "과제"
        left = s["days_left"] + (1 if task else 0)    # 과제는 마감 당일까지 쓸 수 있다
        if left <= 0:
            continue
        import planner                                 # [수정] 쉬는 요일은 빼고 센 '남은 공부일'
        from datetime import date, timedelta
        rest = planner.REST.get(s["subject"], ())
        left = sum(1 for i in range(left) if (date.today() + timedelta(days=i)).weekday() not in rest) or left
        if s["overdue"]:
            n = len(s["overdue"])
            unit = "단계" if task else "목차"
            suggestions.append({
                "id": f"reschedule|{s['subject']}|{'/'.join(s['overdue'])}",
                "kind": "reschedule",
                "subject": s["subject"],
                "chapter": None,
                "text": f"{s['subject']}: {_names(s['overdue'])} 밀렸어요. 남은 {left}일에 다시 나눌까요?",
                "evidence": (
                    f"밀린 {unit}: {', '.join(s['overdue'])}\n"
                    f"남은 날짜: 오늘부터 {'마감일' if task else '시험 전날'}까지 {left}일\n"
                    f"현재 진도율: {s['progress']}% ({s['done']}/{s['total']})\n"
                    "계산 방식: 끝내지 않은 목차를 원래 순서대로 남은 날에 고르게 다시 배분"
                ),
            })
        if s["todo_left"] == 0:          # 다 끝낸 과목은 복습 계획을 자동으로 넣으므로 제안하지 않음
            continue
        if s.get("kind") == "과제":       # 과제는 이해도 복습 제안을 하지 않음
            continue
        for chapter in s["low_understanding"]:
            suggestions.append({
                "id": f"review|{s['subject']}|{chapter}",
                "kind": "review",
                "subject": s["subject"],
                "chapter": chapter,
                "text": f"{s['subject']}: 「{chapter}」 이해도가 낮습니다. 복습 일정을 하루 추가할까요?",
                "evidence": (
                    f"기록된 이해도: 2점 이하 (5점 척도)\n"
                    "계산 방식: 남은 날 중 배정된 목차가 가장 적은 날에 복습 1회 추가"
                ),
            })
    return suggestions


def schedule_table(log, subject, today=None):
    """과목 하나의 일정 조정표: 날짜별 목차와 상태. [수정] 밀린 목차 · 오늘 표시 추가"""
    mine = log[log["subject"] == subject].sort_values("plan_date", kind="stable")
    rows = []
    for _, r in mine.iterrows():
        if r["is_completed"] == "Y":
            status = "완료"
        elif today and r["plan_date"] < today:                       # [추가] 지난 날짜인데 안 끝냄
            status = "밀림"
        elif r["remaining_amount"]:
            status = f"진행 중 (남은 {r['remaining_amount']})"
        else:
            status = "예정"
        day = r["plan_date"] + ("  ← 오늘" if today and r["plan_date"] == today else "")
        rows.append({"날짜": day, "목차": r["chapter_title"], "상태": status,
                     "학습 시간": fmt_minutes(r["actual_time"]) if r["actual_time"] else ""})
    return rows


# ---------- [추가] 주간 피드백 — 13주차 report_module 의 규칙을 이 앱 데이터에 맞게 옮김 ----------
GOAL_MINUTES = 900      # 주간 목표 (분)
FOCUS_RATIO = 0.5       # 한 과목이 그 주 공부 시간의 50% 이상이면 쏠림 (앱은 과목 2~4개 기준)
GAP_DAYS = 3            # 마지막 기록 후 이만큼 지나면 흐름이 끊긴 것으로 본다


def week_range(today, offset=0):
    """[추가] 월요일 기준 한 주: offset 0 이번 주, -1 지난주 … (월요일, 일요일)"""
    from datetime import timedelta
    mon = today - timedelta(days=today.weekday()) + timedelta(weeks=offset)
    return mon, mon + timedelta(days=6)


def week_label(today, offset=0):
    mon, sun = week_range(today, offset)
    name = {0: "이번 주", -1: "지난주"}.get(offset, f"{mon.month}/{mon.day} 주")
    return name, f"{mon.month}/{mon.day}(월) ~ {sun.month}/{sun.day}(일)"


def studied_rows(log):
    """[추가] 공부 시간이 있는 기록 + 실제로 공부한 날(day) 열. 예전 기록처럼 비어 있으면 계획된 날로."""
    studied = log[log["actual_time"] > 0].copy()
    if studied.empty:
        studied["day"] = []
        return studied
    sd = studied["study_date"].astype(str).str.strip() if "study_date" in studied else studied["plan_date"]
    studied["day"] = sd.where(sd.str.match(r"\d{4}-\d{2}-\d{2}"), studied["plan_date"])
    return studied


def week_minutes(log, today, offset=0):
    """[추가] 월~일 한 주 동안 과목별 공부 시간(분)."""
    mon, sun = week_range(today, offset)
    st_ = studied_rows(log)
    if st_.empty:
        return st_.groupby("subject")["actual_time"].sum() if "subject" in st_ else {}
    week = st_[(st_["day"] >= mon.isoformat()) & (st_["day"] <= sun.isoformat())]
    return week.groupby("subject")["actual_time"].sum()


def weekly_feedback(log, stats, today, offset=0):
    """[수정] 월요일 기준 한 주(이번 주 / 지난주 …) 기록으로 한 줄짜리 피드백 문장 목록을 만든다."""
    from datetime import date
    msgs = []
    studied = studied_rows(log)
    if studied.empty:
        return ["아직 공부 기록이 없습니다. 홈 화면에서 첫 기록을 남겨 보세요."]
    name = week_label(today, offset)[0]
    mon, sun = week_range(today, offset)
    week = studied[(studied["day"] >= mon.isoformat()) & (studied["day"] <= sun.isoformat())]
    total = int(week["actual_time"].sum())
    if total < GOAL_MINUTES:                                                     # 규칙 1 목표 달성률
        msgs.append(f"{name} {fmt_minutes(total)} — 주간 목표 {fmt_minutes(GOAL_MINUTES)}의 "
                    f"{round(total / GOAL_MINUTES * 100)}%예요." +
                    (f" {fmt_minutes(GOAL_MINUTES - total)} 남았어요." if offset == 0 else ""))
    else:
        msgs.append(f"{name} {fmt_minutes(total)} — 주간 목표를 달성했어요!")
    for s in stats:                                                              # 규칙 2 이해도 경고
        if s.get("kind") != "과제" and s["avg_understanding"] is not None and s["avg_understanding"] <= 2:
            msgs.append(f"'{s['subject']}' 평균 이해도 {s['avg_understanding']}점 — 복습이 필요해요.")
    if offset == 0:                                                              # 규칙 3 공백 감지 (이번 주만)
        gap = (today - date.fromisoformat(studied["day"].max())).days
        if gap >= GAP_DAYS:
            msgs.append(f"마지막 기록 후 {gap}일 — 학습 흐름이 끊겼어요. 오늘 하나만이라도 기록해 보세요.")
    by_subject = week.groupby("subject")["actual_time"].sum()                    # 규칙 4 과목 쏠림
    if total and len(stats) >= 2 and not by_subject.empty and by_subject.max() >= total * FOCUS_RATIO:
        top = by_subject.idxmax()
        msgs.append(f"{name} 공부의 {round(by_subject.max() / total * 100)}%가 '{top}'에 몰렸어요. "
                    "다른 과목도 챙겨 주세요.")
    avg_min = sum(s["minutes"] for s in stats) / len(stats) if stats else 0     # 규칙 5 시간 대비 이해도
    for s in stats:
        if s["avg_understanding"] is not None and s["minutes"] >= avg_min and s["avg_understanding"] <= 2:
            msgs.append(f"'{s['subject']}'은 오래 했지만 이해도가 낮아요 — 문제 풀이 · 요약으로 방법을 바꿔 보세요.")
    return msgs
