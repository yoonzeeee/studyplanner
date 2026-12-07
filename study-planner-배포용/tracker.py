"""tracker 모듈 — 저장된 계획과 수행 기록으로 진도율과 미달성 분량을 계산한다."""
from datetime import date

import pandas as pd

from planner import base_title


def _to_date(text):
    return date.fromisoformat(str(text))


def analyze_subject(log, subject, exam_date, today=None):
    """과목 하나의 학습 분석 결과를 사전(dict)으로 돌려준다."""
    today = today or date.today()
    mine = log[log["subject"] == subject]
    is_review = mine["chapter_title"].str.endswith("(복습)")
    main = mine[~is_review]                          # [수정] 진도율은 원래 목차만으로 계산 (복습은 따로 센다)
    # [수정] 여러 날에 나눠진 목차(1/3, 2/3 …)는 조각이 모두 끝나야 목차 하나 완료로 센다
    done_by_chapter = (main["is_completed"] == "Y").groupby(main["chapter_title"].map(base_title)).all()
    total = len(done_by_chapter)
    done = int(done_by_chapter.sum())
    todo_left = int((mine["is_completed"] != "Y").sum())   # 복습까지 포함해 아직 남은 할 일
    overdue = mine[(mine["is_completed"] != "Y") & (mine["plan_date"] < today.isoformat())]
    understanding = pd.to_numeric(mine["understanding"], errors="coerce")
    low = mine[understanding <= 2]
    low = low[~low["chapter_title"].str.endswith("(복습)")]
    reviewed = set(mine["chapter_title"])
    low_need_review = list(dict.fromkeys(base_title(c) for c in low["chapter_title"]))
    low_need_review = [c for c in low_need_review if f"{c} (복습)" not in reviewed]
    return {
        "subject": subject,
        "total": total,
        "done": done,
        "progress": round(done / total * 100) if total else 0,
        "overdue": list(overdue["chapter_title"]),
        "todo_left": todo_left,
        "review_total": int(is_review.sum()),
        "review_done": int((mine[is_review]["is_completed"] == "Y").sum()),
        "days_left": (exam_date - today).days,
        "minutes": int(mine["actual_time"].sum()),
        "avg_understanding": round(float(understanding.mean()), 1) if understanding.notna().any() else None,
        "low_understanding": low_need_review,
    }


def analyze_all(log, subjects, today=None):
    """등록된 모든 과목을 분석한다."""
    result = []
    for _, row in subjects.iterrows():
        s = analyze_subject(log, row["subject"], _to_date(row["exam_date"]), today)
        s["kind"] = row.get("kind") or "시험"          # [추가] 시험 / 과제
        result.append(s)
    return result


def today_tasks(log, today=None):
    """오늘 해야 할 목차 목록."""
    today = today or date.today()
    return log[(log["plan_date"] == today.isoformat())]


def daily_summary(log):
    """날짜별 계획한 목차 수와 완료한 목차 수 (시각화용)."""
    if log.empty:
        return pd.DataFrame(columns=["계획", "완료"])
    g = log.groupby("plan_date")
    return pd.DataFrame({
        "계획": g.size(),
        "완료": g["is_completed"].apply(lambda s: int((s == "Y").sum())),
    })
