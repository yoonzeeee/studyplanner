"""planner 모듈 (코어) — 목차와 기간으로 일별 학습 계획을 만들고, 밀린 분량을 다시 배분한다."""
import re
from datetime import date, timedelta

import pandas as pd

from storage import LOG_COLUMNS


REST = {}   # [추가] 과목별 공부 안 하는 요일 {과목: {5, 6}} (0=월 … 6=일). app 이 subjects.csv 에서 채운다.


def study_days(start_date, exam_date, rest=()):
    """공부할 날짜 목록: 시작일부터 시험 전날까지.
    [추가] rest 에 든 요일(예: 토 · 일)은 뺀다. 다 빠져 버리면 요일 설정을 무시한다."""
    days = []
    d = start_date
    while d < exam_date:
        days.append(d)
        d += timedelta(days=1)
    kept = [x for x in days if x.weekday() not in set(rest)]
    return kept if kept else days


def spread(items, days):
    """목차 목록을 날짜에 고르게 나눈다.
    목차가 날짜보다 많으면 하루에 여러 개, 적으면 사이사이 쉬는 날(복습일)이 생긴다."""
    return [days[i * len(days) // len(items)] for i in range(len(items))]


def make_plan(subject, chapters, start_date, exam_date):
    """새 과목의 일별 학습 계획표를 만든다. (과제는 마감 당일까지 쓰도록 exam_date 에 마감일 다음 날을 넘긴다)"""
    days = study_days(start_date, exam_date, REST.get(subject, ()))
    if not chapters or not days:
        return pd.DataFrame(columns=LOG_COLUMNS)
    rows = []
    for chapter, day in zip(chapters, spread(chapters, days)):
        rows.append({
            "subject": subject, "chapter_title": chapter, "plan_date": day.isoformat(),
            "actual_time": 0, "is_completed": "N", "remaining_amount": "",
            "achievement": "", "understanding": "", "memo": "",
        })
    return pd.DataFrame(rows, columns=LOG_COLUMNS)


def reschedule(log, subject, exam_date, today=None):
    """아직 끝내지 못한 목차(밀린 것 포함)를 오늘(또는 고른 날)부터 시험 전날까지 다시 나눈다.
    끝낸 목차는 건드리지 않는다. 남은 날이 없으면 그대로 돌려준다."""
    today = today or date.today()
    days = study_days(today, exam_date, REST.get(subject, ()))
    todo = log[(log["subject"] == subject) & (log["is_completed"] != "Y")]
    if todo.empty or not days:
        return log
    todo = todo.sort_values("plan_date", kind="stable")   # 원래 순서(날짜순)를 지킨다
    new_dates = spread(list(todo.index), days)
    log = log.copy()
    for idx, day in zip(todo.index, new_dates):
        log.loc[idx, "plan_date"] = day.isoformat()
    return log


def add_review(log, subject, chapter, exam_date, today=None):
    """이해도가 낮은 목차의 복습을 남은 날 중 가장 한가한 날에 추가한다.
    [수정] 내일부터 찾는다 (오늘 할 일이 갑자기 늘어 스마일을 못 받는 일이 없게),
    한가한 날은 모든 과목의 할 일 수로 따진다 (다른 과목이 몰린 날을 피함)."""
    today = (today or date.today()) + timedelta(days=1)
    days = study_days(today, exam_date, REST.get(subject, ()))
    if not days:
        return log
    todo = log[log["is_completed"] != "Y"]
    load = {d.isoformat(): (todo["plan_date"] == d.isoformat()).sum() for d in days}
    easiest = min(load, key=load.get)          # 할 일이 가장 적은 날 (같으면 빠른 날)
    review = {
        "subject": subject, "chapter_title": f"{chapter} (복습)", "plan_date": easiest,
        "actual_time": 0, "is_completed": "N", "remaining_amount": "",
        "achievement": "", "understanding": "", "memo": "",
    }
    return pd.concat([log, pd.DataFrame([review], columns=LOG_COLUMNS)], ignore_index=True)


def plan_final_review(log, subject, exam_date, today=None):
    """[추가] 목차를 다 끝냈는데 시험까지 날이 남았을 때, 남은 날을 복습으로 채운다.
    - 이해도가 낮은 목차부터 먼저 복습한다 (기록이 없으면 보통 3점으로 본다)
    - 남은 날이 목차보다 많으면 한 바퀴 더 돌려서 빈 날이 없게 한다
    - 시험 전날은 전체 범위 최종 점검
    - [수정] 항상 내일부터 짠다: 다 끝낸 날에 복습이 생겨 그날 스마일 도장을 못 받는 일이 없도록"""
    today = (today or date.today()) + timedelta(days=1)
    mine = log[log["subject"] == subject]
    days = study_days(today, exam_date, REST.get(subject, ()))
    if not days:
        return log
    main = mine[~mine["chapter_title"].str.endswith("(복습)")]
    score = pd.to_numeric(main["understanding"], errors="coerce").fillna(3)
    order = main.assign(_score=score.values).sort_values(["_score", "plan_date"], kind="stable")
    chapters = list(order["chapter_title"])
    rows = [_review_row(subject, "전체 범위 최종 점검 (복습)", days[-1])]
    review_days = days[:-1]
    if chapters and review_days:
        items = chapters * (-(-len(review_days) // len(chapters)))   # 날이 더 많으면 반복
        items = items[:max(len(chapters), len(review_days))]
        for chapter, day in zip(items, spread(items, review_days)):
            rows.append(_review_row(subject, f"{chapter} (복습)", day))
    return pd.concat([log, pd.DataFrame(rows, columns=LOG_COLUMNS)], ignore_index=True)


def _review_row(subject, title, day):
    return {"subject": subject, "chapter_title": title, "plan_date": day.isoformat(),
            "actual_time": 0, "is_completed": "N", "remaining_amount": "",
            "achievement": "", "understanding": "", "memo": ""}


PART = re.compile(r"( · \d+~\d+쪽)?( \(\d+/\d+\))?$")   # "3장 (2/3)", "3장 · 1~15쪽 (1/2)" 처럼 나눠진 목차 표시


def base_title(title):
    """나눠진 목차 이름에서 (2/3) 표시를 뗀 원래 목차 이름."""
    return PART.sub("", str(title))


def split_overdue(log, subject, exam_date, parts, today=None, start=None, days=None):
    """[추가] 밀린 목차 하나를 여러 날에 나눠서 배분한다.
    예: parts=3 이면 '3장'을 '3장 (1/3)', '3장 (2/3)', '3장 (3/3)'으로 나눠 오늘부터 3일에 하나씩.
    start 를 주면 그날부터 연달아 배정한다 (기본: 오늘).
    days 로 날짜 목록을 직접 주면 연속이 아니어도 그 날짜에만 하나씩 배정한다 (예: 월 · 수 · 금).
    이미 기록한 학습 시간 · 메모는 첫 번째 조각에 그대로 남긴다."""
    today = today or date.today()
    picked = days is not None
    if picked:
        days = sorted(d for d in days if today <= d < exam_date)
        parts = len(days)
    else:
        days = study_days(max(start or today, today), exam_date, REST.get(subject, ()))
    overdue = log[(log["subject"] == subject) & (log["is_completed"] != "Y")
                  & (log["plan_date"] < today.isoformat())].sort_values("plan_date", kind="stable")
    if overdue.empty or not days:
        return log
    parts = max(1, min(int(parts), len(days)))
    log = log.copy()
    new_rows = []
    for k, (idx, row) in enumerate(overdue.iterrows()):
        base = re.sub(r" \(\d+/\d+\)$", "", str(row["chapter_title"]))   # 쪽 범위는 남기고 (2/3) 만 뗌
        first = 0 if picked else min(k, len(days) - parts)   # 연달아일 때 밀린 목차가 여러 개면 하루씩 엇갈려 시작
        log.loc[idx, "chapter_title"] = f"{base} (1/{parts})" if parts > 1 else base
        log.loc[idx, "plan_date"] = days[first].isoformat()
        for j in range(2, parts + 1):
            new_rows.append({
                "subject": subject, "chapter_title": f"{base} ({j}/{parts})",
                "plan_date": days[first + j - 1].isoformat(), "actual_time": 0, "is_completed": "N",
                "remaining_amount": "", "achievement": "", "understanding": "", "memo": "",
            })
    if new_rows:
        log = pd.concat([log, pd.DataFrame(new_rows, columns=LOG_COLUMNS)], ignore_index=True)
    return log


def make_plan_pages(subject, chapters, pages, start_date, exam_date, starts=None):
    """[추가] 9주차 목적 정의서 v2: 목차마다 쪽수를 받아 '하루 몇 쪽'으로 나눈다.
    - 전체 쪽수 ÷ 공부일 수 = 하루 분량 (올림)
    - 한 목차가 하루 분량보다 길면 여러 날에 나눔: '1장 · 1~15쪽 (1/2)', '1장 · 16~30쪽 (2/2)'
    - 짧은 목차 여러 개가 하루에 같이 들어갈 수 있음"""
    days = study_days(start_date, exam_date, REST.get(subject, ()))
    if not days:
        return make_plan(subject, chapters, start_date, exam_date)
    per_day = max(1, -(-sum(pages) // len(days)))
    pieces = []                                       # (목차, 시작쪽, 끝쪽, 날짜 순번)
    day_i, room = 0, per_day
    for ch, pg in zip(chapters, pages):
        done = 0
        if room < per_day * 0.3 and room != per_day and day_i < len(days) - 1:
            day_i, room = day_i + 1, per_day          # 하루에 몇 쪽 안 남았으면 새 단원은 다음 날부터 (1쪽짜리 조각 방지)
        while done < pg:
            take = min(room, pg - done)
            pieces.append((ch, done + 1, done + take, min(day_i, len(days) - 1)))
            done += take
            room -= take
            if room == 0:
                day_i, room = day_i + 1, per_day
    rows = []
    starts = starts or [None] * len(chapters)
    for ch, pg, first in zip(chapters, pages, starts):
        mine = [p for p in pieces if p[0] == ch]
        off = (first - 1) if first else 0              # 시작 쪽을 적었으면 실제 쪽 번호로 (예: 12~26쪽)
        for k, (_, a, b, di) in enumerate(mine, 1):
            a, b = a + off, b + off
            if len(mine) == 1:
                title = f"{ch} · {a}~{b}쪽" if first else ch
            else:
                title = f"{ch} · {a}~{b}쪽 ({k}/{len(mine)})"
            rows.append({"subject": subject, "chapter_title": title, "plan_date": days[di].isoformat(),
                         "actual_time": 0, "is_completed": "N", "remaining_amount": "",
                         "achievement": "", "understanding": "", "memo": ""})
    return pd.DataFrame(rows, columns=LOG_COLUMNS).sort_values("plan_date", kind="stable").reset_index(drop=True)


def prioritize(log, end_of, limit=3, today=None):
    """[추가] 9주차 Should 12: 하루 할 일이 limit 개를 넘는 날은, 시험(마감)이 먼 과목의 할 일부터
    여유 있는 다음 날로 미룬다. 시험이 가까운 과목은 그날 그대로 둔다. 옮긴 목록도 돌려준다."""
    today = today or date.today()
    log = log.copy()
    moved = []
    todo = lambda: log[(log["is_completed"] != "Y") & (log["plan_date"] >= today.isoformat())]
    last = max(end_of.values()) if end_of else today
    d = today
    while d < last:
        rows = todo()
        day_rows = rows[rows["plan_date"] == d.isoformat()]
        while len(day_rows) > limit:
            far = sorted(day_rows.index, key=lambda i: end_of.get(log.loc[i, "subject"], d), reverse=True)
            placed = False
            for i in far:
                subj = log.loc[i, "subject"]
                for nd in study_days(d + timedelta(days=1), end_of.get(subj, d), REST.get(subj, ())):
                    if (todo()["plan_date"] == nd.isoformat()).sum() < limit:
                        moved.append((subj, log.loc[i, "chapter_title"], d, nd))
                        log.loc[i, "plan_date"] = nd.isoformat()
                        placed = True
                        break
                if placed:
                    break
            if not placed:
                break
            rows = todo()
            day_rows = rows[rows["plan_date"] == d.isoformat()]
        d += timedelta(days=1)
    return log, moved


def push_today(log, end_of, today=None):
    """[추가] 쉬는 날 쿠폰: 오늘 안 끝낸 할 일을 각 과목의 남은 날 중 가장 한가한 날로 옮긴다."""
    today = today or date.today()
    log = log.copy()
    for i in log[(log["plan_date"] == today.isoformat()) & (log["is_completed"] != "Y")].index:
        subj = log.loc[i, "subject"]
        days = study_days(today + timedelta(days=1), end_of.get(subj, today), REST.get(subj, ()))
        if not days:
            continue                                      # 시험 · 마감이 내일이면 옮길 곳이 없음
        todo = log[log["is_completed"] != "Y"]
        load = {d.isoformat(): (todo["plan_date"] == d.isoformat()).sum() for d in days}
        log.loc[i, "plan_date"] = min(load, key=load.get)
    return log
