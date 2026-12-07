"""storage 모듈 (코어) — 학습 계획과 학습 수행 기록을 CSV 파일로 저장하고 불러온다.

저장 파일 (data 폴더 안)
- study_log.csv : 4주차 데이터 사전의 9개 항목. 한 줄 = 목차 하나의 계획 + 수행 기록
- subjects.csv  : 과목(과제)별 시작일, 시험일(마감일), 종류 (input 모듈이 만든 '과목 상세 정보')
- ai_log.csv    : AI 제안과 사람의 결정(승인/거절) 기록 — 5주차 'AI 사용 기록'
"""
from pathlib import Path

from datetime import date

import pandas as pd

DATA_DIR = Path(__file__).parent / "data"
LOG_FILE = DATA_DIR / "study_log.csv"
SUBJECT_FILE = DATA_DIR / "subjects.csv"
AI_LOG_FILE = DATA_DIR / "ai_log.csv"

# 4주차 데이터 사전 항목 그대로 (actual_time 은 '분' 단위 숫자로 통일해 저장)
LOG_COLUMNS = [
    "subject",           # 학습 과목명 (필수)
    "chapter_title",     # 과목 목차명 (필수)
    "plan_date",         # 배정 목표 학습일 YYYY-MM-DD (필수)
    "actual_time",       # 실제 학습 시간, 분 (필수)
    "is_completed",      # 목표 달성 여부 Y/N (필수)
    "remaining_amount",  # 미달성 분량 % (선택)
    "achievement",       # 목표 달성도 1~5 (선택)
    "understanding",     # 학습 이해도 1~5 (선택)
    "memo",              # 기타 기록, 미달성 사유 등 (선택)
    "study_date",        # [추가] 실제로 공부하고 기록한 날짜 — 밀린 걸 나중에 해도 리포트가 그날로 센다
]
SUBJECT_COLUMNS = ["subject", "start_date", "exam_date", "kind", "rest_days"]   # kind: 시험 / 과제, rest_days: 공부 안 하는 요일 "5,6" ([추가])
AI_LOG_COLUMNS = ["time", "subject", "suggestion", "evidence", "decision", "key"]   # key: 같은 제안인지 알아보는 표시 ([추가])


def _read(path, columns):
    """CSV 파일을 읽는다. 파일이 없으면 빈 표를 돌려준다."""
    if not path.exists():
        return pd.DataFrame(columns=columns)
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    for col in columns:          # 빠진 열이 있으면 빈칸으로 채운다
        if col not in df.columns:
            df[col] = ""
    return df[columns]


def _write(df, path):
    DATA_DIR.mkdir(exist_ok=True)
    df.to_csv(path, index=False, encoding="utf-8-sig")  # 엑셀에서 한글이 안 깨지게


# ---------- 학습 기록 (study_log.csv) ----------
def load_log():
    df = _read(LOG_FILE, LOG_COLUMNS)
    df["actual_time"] = pd.to_numeric(df["actual_time"], errors="coerce").fillna(0).astype(int)
    df["is_completed"] = df["is_completed"].replace("", "N")
    return df


def save_log(df):
    _write(df[LOG_COLUMNS], LOG_FILE)


# ---------- 과목 정보 (subjects.csv) ----------
def load_subjects():
    return _read(SUBJECT_FILE, SUBJECT_COLUMNS)


def save_subject(subject, start_date, exam_date, plan_df, kind="시험", rest_days=""):
    """과목을 등록한다. 같은 과목이 있으면 계획을 새로 덮어쓴다."""
    subjects = load_subjects()
    subjects = subjects[subjects["subject"] != subject]
    new_row = pd.DataFrame([[subject, str(start_date), str(exam_date), kind, rest_days]], columns=SUBJECT_COLUMNS)
    _write(pd.concat([subjects, new_row], ignore_index=True), SUBJECT_FILE)

    log = load_log()
    log = log[log["subject"] != subject]
    save_log(pd.concat([log, plan_df[LOG_COLUMNS]], ignore_index=True))


def delete_subject(subject):
    subjects = load_subjects()
    _write(subjects[subjects["subject"] != subject], SUBJECT_FILE)
    log = load_log()
    save_log(log[log["subject"] != subject])


# ---------- 하루 학습 기록 입력 ----------
def record_study(row_index, minutes, completed, remaining, achievement, understanding, memo):
    """계획표의 한 줄(목차 하나)에 오늘 공부한 결과를 기록한다. 학습 시간은 누적된다."""
    log = load_log()
    log.loc[row_index, "actual_time"] = int(log.loc[row_index, "actual_time"]) + int(minutes)
    log.loc[row_index, "study_date"] = date.today().isoformat()      # 실제로 공부한 날
    log.loc[row_index, "is_completed"] = "Y" if completed else "N"
    log.loc[row_index, "remaining_amount"] = "" if completed else f"{int(remaining)}%"
    log.loc[row_index, "achievement"] = str(achievement)
    log.loc[row_index, "understanding"] = str(understanding)
    log.loc[row_index, "memo"] = memo
    save_log(log)


def edit_record(row_index, minutes, completed, remaining, achievement, understanding, memo):
    """[추가] 9주차 Could 13: 이미 한 기록을 고친다. 학습 시간은 더하지 않고 새 값으로 바꾼다."""
    log = load_log()
    log.loc[row_index, "actual_time"] = int(minutes)
    if not str(log.loc[row_index, "study_date"]).strip() or str(log.loc[row_index, "study_date"]) == "nan":
        log.loc[row_index, "study_date"] = date.today().isoformat()  # 공부한 날은 처음 기록한 날 그대로
    log.loc[row_index, "is_completed"] = "Y" if completed else "N"
    log.loc[row_index, "remaining_amount"] = "" if completed else f"{int(remaining)}%"
    log.loc[row_index, "achievement"] = str(achievement)
    log.loc[row_index, "understanding"] = str(understanding)
    log.loc[row_index, "memo"] = memo
    save_log(log)


# ---------- AI 사용 기록 (ai_log.csv) ----------
def load_ai_log():
    return _read(AI_LOG_FILE, AI_LOG_COLUMNS)


def add_ai_log(time, subject, suggestion, evidence, decision, key=""):
    log = load_ai_log()
    row = pd.DataFrame([[time, subject, suggestion, evidence, decision, key]], columns=AI_LOG_COLUMNS)
    _write(pd.concat([log, row], ignore_index=True), AI_LOG_FILE)


MISSED_FILE = DATA_DIR / "missed_days.txt"


def load_missed():
    """[추가] 밀린 할 일을 다른 날로 옮긴 '원래 날짜'들. 옮겨도 그날은 못 지킨 날로 남긴다."""
    if not MISSED_FILE.exists():
        return set()
    return {x.strip() for x in MISSED_FILE.read_text(encoding="utf-8").split() if x.strip()}


def add_missed(dates):
    DATA_DIR.mkdir(exist_ok=True)
    MISSED_FILE.write_text("\n".join(sorted(load_missed() | set(dates))), encoding="utf-8")


REST_USED_FILE = DATA_DIR / "rest_coupon_days.txt"      # [추가] 쉬는 날 쿠폰을 쓴 날짜들
REWARD_FILE = DATA_DIR / "reward.txt"                   # [추가] 도장판을 채우면 받을 내 보상


def load_rest_used():
    if not REST_USED_FILE.exists():
        return set()
    return {x.strip() for x in REST_USED_FILE.read_text(encoding="utf-8").split() if x.strip()}


def add_rest_used(day):
    DATA_DIR.mkdir(exist_ok=True)
    REST_USED_FILE.write_text("\n".join(sorted(load_rest_used() | {day})), encoding="utf-8")


def load_reward():
    return REWARD_FILE.read_text(encoding="utf-8").strip() if REWARD_FILE.exists() else ""


def save_reward(text):
    DATA_DIR.mkdir(exist_ok=True)
    REWARD_FILE.write_text(text.strip(), encoding="utf-8")


def reset_all():
    """모든 데이터를 지운다."""
    for path in (LOG_FILE, SUBJECT_FILE, AI_LOG_FILE, MISSED_FILE, REST_USED_FILE):
        if path.exists():
            path.unlink()
