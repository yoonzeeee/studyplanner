"""main 모듈 — 화면(메뉴)을 만들고 input → planner → storage → tracker → report 를 순서대로 연결한다.

[수정] 15주차 개선: 메뉴를 '모듈' 기준(데이터 관리 · 분석 · 시각화)에서
       '사용자가 하는 일' 기준(오늘 · 내 계획 · 과목·과제 추가 · 주간 리포트)으로 바꿨다.
       아침 확인 · 밤 기록 · 재조정 승인을 홈 화면 하나에서 끝낼 수 있다.

실행: python app.py   (브라우저가 자동으로 열립니다)
"""
import sys
import subprocess
import threading
import webbrowser
from datetime import date, datetime, timedelta

import pandas as pd
import streamlit as st

import input_form   # 입력
import planner      # 일별 계획 · 재조정 (코어)
import storage      # 저장 (코어)
import tracker      # 진도율 · 미달성 분석
import report       # 요약 · AI 제안 · 조정표 · 주간 피드백

APP_TITLE = "학습 일정 관리 시스템"
st.set_page_config(page_title=APP_TITLE, page_icon=":material/menu_book:", layout="wide")
# [추가] 글꼴: 고운돋움(구글 무료 글꼴) — 둥글고 따뜻한 학습 앱 느낌. 인터넷이 없으면 Mac 기본 한글 글꼴로 보인다
st.markdown("""<style>
@import url('https://fonts.googleapis.com/css2?family=Gowun+Dodum&display=swap');
html, body, [class*="css"], .stApp, .stMarkdown, button, input, textarea, label, p, li, span, div, h1, h2, h3 {
  font-family: "Gowun Dodum", "Apple SD Gothic Neo", "Malgun Gothic", "맑은 고딕", sans-serif;
}
code, pre { font-family: Menlo, Consolas, monospace; }
[data-testid="stIconMaterial"], .material-symbols-rounded { font-family: "Material Symbols Rounded" !important; }
</style>""", unsafe_allow_html=True)

# [추가] 테마 — Streamlit 기본(라이트 · 다크) 말고도 색 조합을 골라 쓸 수 있게 한다. 고른 테마는 data/theme.txt 에 기억
THEMES = {
    # 밝은 테마 — 무지개 색 순서
    "기본":   {"bg": "#FAFAFA", "side": "#EEEEEE", "card": "#FFFFFF", "ink": "#1A1A1A", "muted": "#666666", "accent": "#222222", "accent2": "#9A9A9A", "line": "#DDDDDD"},
    "빨강":   {"bg": "#FFF5F5", "side": "#FCE1E1", "card": "#FFFFFF", "ink": "#3B1818", "muted": "#7D5555", "accent": "#C62F2F", "accent2": "#3C6E91", "line": "#F2CDCD"},
    "주황":   {"bg": "#FFF6F1", "side": "#FDE6DA", "card": "#FFFFFF", "ink": "#3A2620", "muted": "#7A5F55", "accent": "#D9643A", "accent2": "#2F7A78", "line": "#F3D2C2"},
    "노랑":   {"bg": "#FFFCEB", "side": "#FDF3C4", "card": "#FFFFFF", "ink": "#33300F", "muted": "#6E6A45", "accent": "#B38A00", "accent2": "#3F7D5A", "line": "#EEE2A8"},
    "초록":   {"bg": "#F4FAF8", "side": "#E3F1ED", "card": "#FFFFFF", "ink": "#1F2A2E", "muted": "#5F6F73", "accent": "#1D4E4A", "accent2": "#E8A33D", "line": "#C9DDD9"},
    "파랑":   {"bg": "#F3F8FD", "side": "#DFEDFA", "card": "#FFFFFF", "ink": "#16283D", "muted": "#566A80", "accent": "#2E6FB7", "accent2": "#F2A541", "line": "#CFE0F2"},
    "보라":   {"bg": "#F7F5FD", "side": "#E9E4FA", "card": "#FFFFFF", "ink": "#29224A", "muted": "#68608A", "accent": "#5B4BC4", "accent2": "#E58FB0", "line": "#DAD3F3"},
    "분홍":   {"bg": "#FFF8FB", "side": "#FCE8F1", "card": "#FFFFFF", "ink": "#3A2230", "muted": "#7C6070", "accent": "#D16B9A", "accent2": "#6A8E5B", "line": "#F3D6E3"},
    # 어두운 테마
    "다크": {"bg": "#0E0E0E", "side": "#161616", "card": "#1E1E1E", "ink": "#F0F0F0", "muted": "#A0A0A0", "accent": "#E6E6E6", "accent2": "#8A8A8A", "line": "#333333"},
}
DEFAULT_THEME = "기본"
CUSTOM = "직접 고르기"


def _mix(hex1, hex2, t):
    """두 색을 t 비율로 섞는다 (t=0 이면 hex1, 1 이면 hex2)."""
    a = [int(hex1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(hex2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02X}" for x, y in zip(a, b))


def custom_theme(accent, dark):
    """[추가] 고른 색 하나로 테마 전체 색을 만든다."""
    if dark:
        return {"bg": _mix(accent, "#000000", 0.88), "side": _mix(accent, "#000000", 0.82),
                "card": _mix(accent, "#000000", 0.76), "ink": "#EEF1F4", "muted": "#A9B3BC",
                "accent": _mix(accent, "#FFFFFF", 0.25), "accent2": "#F2C46D", "line": _mix(accent, "#000000", 0.65)}
    return {"bg": _mix(accent, "#FFFFFF", 0.95), "side": _mix(accent, "#FFFFFF", 0.86),
            "card": "#FFFFFF", "ink": "#1F2328", "muted": "#5F6670",
            "accent": accent, "accent2": "#E8A33D", "line": _mix(accent, "#FFFFFF", 0.75)}


THEME_FILE = storage.DATA_DIR / "theme.txt"


def load_theme():
    """저장된 테마를 읽는다. 형식: 테마 이름 | 직접 고른 색 | 어둡게 여부"""
    try:
        name, color, dark = (THEME_FILE.read_text(encoding="utf-8").strip().split("|") + ["", "", ""])[:3]
    except OSError:
        name, color, dark = DEFAULT_THEME, "", ""
    if name not in THEMES and name != CUSTOM:
        name = DEFAULT_THEME
    return name, (color if color.startswith("#") else "#1D4E4A"), dark == "1"


def save_theme():
    storage.DATA_DIR.mkdir(exist_ok=True)
    THEME_FILE.write_text(f"{st.session_state['theme']}|{st.session_state.get('my_color', '#1D4E4A')}|"
                          f"{'1' if st.session_state.get('my_dark') else ''}", encoding="utf-8")


def is_dark(t, key="bg"):
    """바탕색(또는 key 색)이 어두운지 확인한다."""
    h = t[key].lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return (0.299 * r + 0.587 * g + 0.114 * b) < 128


def _gray(hex_color):
    """무채색(흑백 계열)인지."""
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return max(r, g, b) - min(r, g, b) <= 40


def apply_theme(t):
    """고른 테마의 색을 화면 전체에 입힌다."""
    btn = "#FFFFFF" if is_dark(t, "accent") else "#111111"   # 포인트 색이 밝으면 버튼 글씨는 검정
    band = ("#2A2A2A" if is_dark(t) else "#1F1F1F") if _gray(t["accent"]) else (
        t["accent"] if is_dark(t, "accent") else _mix(t["accent"], "#000000", 0.35))   # 위쪽 띠 색 (흰 글씨가 읽히게)
    st.markdown(f"""<style>
.stApp {{ background: {t['bg']}; color: {t['ink']}; }}
[data-testid="stHeader"] {{ background: transparent; }}
[data-testid="stSidebar"] > div {{ background: {t['side']}; }}
.stApp h1, .stApp h2, .stApp h3, .stApp p, .stApp li, .stApp label, .stApp span,
[data-testid="stMarkdownContainer"], [data-testid="stCaptionContainer"] {{ color: {t['ink']}; }}
[data-testid="stCaptionContainer"] {{ color: {t['muted']} !important; }}
[data-testid="stMetricValue"] {{ color: {t['accent']}; }}
[data-testid="stVerticalBlockBorderWrapper"] {{ background: {t['card']}; border-color: {t['line']} !important; border-radius: 14px; }}
[data-testid="stExpander"] details {{ background: {t['card']}; border-color: {t['line']}; }}
button[kind="primary"], [data-testid="stBaseButton-primary"], [data-testid="stBaseButton-primaryFormSubmit"] {{
  background: {t['accent']} !important; border-color: {t['accent']} !important; color: {btn} !important; }}
button[kind="secondary"], [data-testid="stBaseButton-secondary"] {{
  background: {t['card']} !important; border-color: {t['line']} !important; color: {t['ink']} !important; }}
.stApp input, .stApp textarea, [data-baseweb="select"] > div, [data-baseweb="input"] {{
  background: {t['card']} !important; color: {t['ink']} !important; border-color: {t['line']} !important; }}
/* [수정] 날짜 · 입력칸이 Streamlit 어두운 설정을 따라 검게 나오지 않도록 테마 색으로 고정 */
[data-baseweb="input"], [data-baseweb="input"] > div, [data-baseweb="base-input"], [data-baseweb="textarea"],
[data-testid="stDateInput"] div[data-baseweb] {{ background: {t['card']} !important; border-color: {t['line']} !important; }}
.stApp input, .stApp textarea {{ -webkit-text-fill-color: {t['ink']} !important; caret-color: {t['ink']}; }}
.stApp input::placeholder, .stApp textarea::placeholder {{ color: {t['muted']} !important; -webkit-text-fill-color: {t['muted']} !important; opacity: .8; }}
[data-baseweb="input"]:focus-within, [data-baseweb="textarea"]:focus-within {{ border-color: {t['ink']} !important; }}
[data-baseweb="calendar"], [data-baseweb="calendar"] div {{ background: {t['card']} !important; color: {t['ink']} !important; }}
.stApp button p {{ white-space: nowrap; }}
.hb-total {{ font-size:.92rem; color:{t['muted']}; margin:0 0 .5rem 0; }}
.hb-total b {{ color:{t['ink']}; }}
.stApp .st-key-del_subject.st-key-del_subject button {{ background: #E5484D !important; border-color: #E5484D !important; }}
.stApp .st-key-del_subject.st-key-del_subject button:hover {{ background: #C93A3F !important; border-color: #C93A3F !important; }}
.stApp .st-key-del_subject.st-key-del_subject button p {{ color: #FFFFFF !important; font-weight: 700; }}
[data-testid="stSidebar"] button p {{ white-space: normal; word-break: keep-all; }}
[data-testid="stSidebar"] button {{ height: auto; min-height: 2.5rem; }}
[data-testid="stProgress"] [role="progressbar"] > div > div {{ background: {t['accent']} !important; }}
.stApp hr {{ border-color: {t['line']}; }}
/* [수정] Streamlit 설정(밝게/어둡게)과 상관없이 글씨 색을 테마 색으로 고정 */
.stApp {{ color-scheme: {'dark' if is_dark(t) else 'light'}; }}
.stApp p, .stApp li, .stApp h1, .stApp h2, .stApp h3, .stApp h4, .stApp label, .stApp label p,
.stApp strong, .stApp td, .stApp th, .stApp summary, .stApp summary p,
[data-testid="stSidebar"] p, [data-testid="stSidebar"] label, [data-testid="stSidebar"] h1,
[data-testid="stWidgetLabel"] p, [data-testid="stMetricLabel"] p, [data-testid="stMetricLabel"] div,
[role="radiogroup"] p, [data-baseweb="select"] div, [data-baseweb="select"] span,
.stApp input, .stApp textarea, [data-testid="stMarkdownContainer"] {{ color: {t['ink']} !important; }}
.stApp [data-testid="stCaptionContainer"], .stApp [data-testid="stCaptionContainer"] p {{ color: {t['muted']} !important; }}
.stApp [data-testid="stMetricValue"], .stApp [data-testid="stMetricValue"] div {{ color: {t['accent']} !important; }}
button[kind="primary"] p, button[kind="primary"] [data-testid="stMarkdownContainer"] p,
[data-testid="stBaseButton-primary"] p, [data-testid="stBaseButton-primary"] [data-testid="stMarkdownContainer"] p,
[data-testid="stBaseButton-primaryFormSubmit"] p {{ color: {btn} !important; }}
/* [추가] 위쪽 색 띠 (제목 · 메뉴 · 설정 · D-day) — 안의 글씨는 모두 흰색 */
.stApp .st-key-topbar.st-key-topbar p, .stApp .st-key-topbar.st-key-topbar span,
.stApp .st-key-topbar.st-key-topbar div, .stApp .st-key-topbar.st-key-topbar strong,
.stApp .st-key-topbar.st-key-topbar [data-testid="stMarkdownContainer"] {{ color: #FFFFFF !important; }}
.stApp .st-key-topbar.st-key-topbar {{ background: {band}; border-radius: 22px; padding: 1.1rem 1.4rem .9rem; margin-bottom: 1.2rem; gap: .7rem; }}
.stApp .st-key-topbar.st-key-topbar .app-title {{ color: #FFFFFF !important; }}
.stApp .st-key-topbar.st-key-topbar .app-date {{ color: rgba(255,255,255,.72) !important; }}
.stApp .st-key-topbar.st-key-topbar button[kind="secondary"] {{ background: transparent !important; border-color: transparent !important; }}
.stApp .st-key-topbar.st-key-topbar button[kind="secondary"] p {{ color: #FFFFFF !important; }}
.stApp .st-key-topbar.st-key-topbar button[kind="secondary"]:hover {{ background: rgba(255,255,255,.14) !important; }}
.stApp .st-key-topbar.st-key-topbar button[kind="primary"] {{ background: #FFFFFF !important; border-color: #FFFFFF !important; }}
.stApp .st-key-topbar.st-key-topbar button[kind="primary"] p {{ color: {band} !important; font-weight: 700; }}
.stApp .st-key-topbar.st-key-topbar [data-testid="stPopover"] button {{ background: rgba(255,255,255,.12) !important;
    border: 1px solid rgba(255,255,255,.35) !important; }}
.stApp .st-key-topbar.st-key-topbar [data-testid="stPopover"] button p, .stApp .st-key-topbar.st-key-topbar [data-testid="stPopover"] svg {{ color: #FFFFFF !important; fill: #FFFFFF; }}
.stApp .st-key-topbar.st-key-topbar .st-key-dday {{ border-bottom: none; padding-bottom: 0; margin: .2rem 0 0; }}
.stApp .st-key-topbar.st-key-topbar .st-key-dday button {{ background: rgba(255,255,255,.14) !important; border: none !important; }}
.stApp .st-key-topbar.st-key-topbar .st-key-dday button:hover {{ background: rgba(255,255,255,.26) !important; }}
.stApp .st-key-topbar.st-key-topbar .st-key-dday button p {{ color: #FFFFFF !important; }}
.stApp .st-key-topbar.st-key-topbar .st-key-dday button strong {{ color: #FFE08A !important; }}
/* [추가] 위쪽 메뉴 바 · 사이드바와 Deploy 버튼 숨김 */
[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"], [data-testid="stAppDeployButton"] {{ display: none; }}
header[data-testid="stHeader"] {{ background: transparent; }}
.block-container {{ padding-top: 1.6rem; }}
.app-title {{ font-size: 1.45rem; font-weight: 700; color: {t['ink']}; line-height: 1.2; }}
.app-date {{ font-size: .9rem; color: {t['muted']}; }}
.st-key-nav {{ justify-content: center; }}
.st-key-nav button {{ border-radius: 999px !important; padding: .45rem 1.2rem !important; min-height: 2.6rem; }}
.st-key-nav button[kind="secondary"] {{ background: transparent !important; border-color: transparent !important; }}
.st-key-nav button[kind="secondary"]:hover {{ background: {t['card']} !important; border-color: {t['line']} !important; }}
.st-key-dday {{ flex-wrap: wrap; margin: .1rem 0 .6rem; padding-bottom: .9rem; border-bottom: 1px solid {t['line']}; }}
.st-key-dday button {{ border-radius: 999px !important; min-height: 2.1rem; padding: .15rem .9rem !important;
    background: {t['card']} !important; border: 1px solid {t['line']} !important; }}
.st-key-dday button:hover {{ border-color: {t['accent']} !important; }}
.st-key-dday button p {{ font-size: .9rem; }}
.st-key-dday button strong {{ color: {t['accent']}; margin-right: .2rem; }}
/* [추가] 색을 채운 네모 제목 */
.box-title {{ display: inline-block; font-size: 1.6rem; font-weight: 700; padding: .35rem 1rem;
    border-radius: 12px; margin: .3rem 0 .8rem; }}
.box-section {{ display: inline-block; font-size: 1.05rem; font-weight: 700; padding: .3rem .85rem;
    border-radius: 10px; margin: 1rem 0 .5rem; }}
/* [추가] 팝업(dialog)도 테마 색으로 */
div[role="dialog"] {{ background: {t['bg']} !important; color: {t['ink']}; border: none; border-radius: 20px !important; }}
div[role="dialog"] p, div[role="dialog"] label, div[role="dialog"] h2, div[role="dialog"] summary {{ color: {t['ink']}; }}
.stApp button[kind="secondary"] p, .stApp [data-testid="stBaseButton-secondary"] p {{ color: {t['ink']} !important; }}
[data-baseweb="popover"] li, [data-baseweb="popover"] ul {{ background: {t['card']} !important; color: {t['ink']} !important; }}
/* ===== [추가] 실생활 앱처럼: 테두리 대신 그림자 카드, 큰 제목, 작은 구역 이름 ===== */
[data-testid="stVerticalBlockBorderWrapper"] {{ border: none !important; border-radius: 18px !important;
    box-shadow: 0 1px 2px rgba(0,0,0,{'.35' if is_dark(t) else '.04'}), 0 6px 20px rgba(0,0,0,{'.35' if is_dark(t) else '.06'}); }}
.stApp button {{ border-radius: 12px !important; }}
[data-testid="stExpander"] details {{ border: none !important; border-radius: 14px !important;
    box-shadow: 0 1px 2px rgba(0,0,0,.04); }}
.pg-title {{ font-size: 2rem; font-weight: 700; color: {t['ink']}; letter-spacing: -.02em; margin-top: .4rem; }}
.pg-sub {{ font-size: .98rem; color: {t['muted']}; margin: .1rem 0 1.1rem; }}
.sec {{ display: flex; align-items: center; gap: .5rem; font-size: 1.05rem; font-weight: 700; color: {t['ink']};
    margin: 1.4rem 0 .55rem; }}
.sec .cnt {{ font-size: .8rem; font-weight: 700; padding: .05rem .55rem; border-radius: 999px;
    background: {_mix(t['accent'], t['card'], 0.85 if not is_dark(t) else 0.6)}; color: {t['ink']}; }}
.sec .cnt.warn {{ background: #FDE4E4; color: #B42318; }}
.stats {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: .8rem; margin-bottom: .6rem; }}
.stat {{ background: {t['card']}; border-radius: 18px; padding: 1rem 1.2rem;
    box-shadow: 0 1px 2px rgba(0,0,0,.04), 0 6px 20px rgba(0,0,0,{'.35' if is_dark(t) else '.06'}); }}
.stat .lb {{ font-size: .85rem; color: {t['muted']}; }}
.stat .num {{ font-size: 2rem; font-weight: 700; color: {t['ink']}; line-height: 1.25; }}
.stat .num.acc {{ color: {t['accent'] if not _gray(t['accent']) else t['ink']}; }}
.stat .sm {{ font-size: .85rem; color: {t['muted']}; }}
.bar {{ height: 6px; background: {t['line']}; border-radius: 99px; margin-top: .5rem; overflow: hidden; }}
.bar > i {{ display: block; height: 100%; background: {t['accent']}; border-radius: 99px; }}
.task-title {{ font-size: 1.06rem; font-weight: 700; color: {t['ink']}; }}
.task-title.done {{ text-decoration: line-through; color: {t['muted']}; font-weight: 500; }}
.task-meta {{ font-size: .86rem; color: {t['muted']}; margin-top: .15rem; display: flex; gap: .45rem; align-items: center; flex-wrap: wrap; }}
.dot {{ display: inline-block; width: .6rem; height: .6rem; border-radius: 50%; }}
.pill {{ font-size: .75rem; font-weight: 700; padding: .05rem .5rem; border-radius: 999px; }}
.pill.late {{ background: #FDE4E4; color: #B42318; }}
.pill.ok {{ background: #DDF3E4; color: #1E7B45; }}
/* [추가] 리포트 그래프 (HTML 막대) */
.viz {{ background: {t['card']}; border-radius: 18px; padding: 1rem 1.2rem;
    box-shadow: 0 1px 2px rgba(0,0,0,.04), 0 6px 20px rgba(0,0,0,{'.35' if is_dark(t) else '.06'}); }}
.pr-row + .pr-row {{ margin-top: .85rem; }}
.pr-top {{ display: flex; justify-content: space-between; font-size: .95rem; color: {t['ink']}; }}
.pr-val {{ color: {t['muted']}; font-size: .88rem; }} .pr-val b {{ color: {t['ink']}; }}
.pr-bar {{ height: 8px; background: {t['line']}; border-radius: 99px; margin-top: .35rem; overflow: hidden; }}
.pr-bar i {{ display: block; height: 100%; border-radius: 99px; }}
.hb-row {{ display: grid; grid-template-columns: 11rem 1fr; align-items: center; gap: .6rem; }}
.hb-row + .hb-row {{ margin-top: .6rem; }}
.hb-name {{ font-size: .9rem; color: {t['ink']}; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }}
.hb-track {{ display: flex; align-items: center; gap: .5rem; }}
.hb-track i {{ display: block; height: 18px; border-radius: 0 4px 4px 0; }}
.hb-val {{ font-size: .85rem; color: {t['muted']}; white-space: nowrap; }}
.viz-legend {{ display: flex; gap: 1rem; font-size: .82rem; color: {t['muted']}; margin-bottom: .6rem; }}
.viz-legend span {{ display: flex; align-items: center; gap: .35rem; }}
.lg {{ display: inline-block; width: .7rem; height: .7rem; border-radius: 3px; }}
.lg.plan {{ background: {t['line']}; }} .lg.done {{ background: {t['accent']}; }}
.vb-wrap {{ display: flex; align-items: flex-end; gap: 4px; height: 170px; }}
.vb-col {{ flex: 1; display: flex; flex-direction: column; align-items: center; height: 100%; }}
.vb-num {{ font-size: .7rem; color: {t['muted']}; height: 1rem; }}
.vb-track {{ flex: 1; width: 100%; max-width: 26px; display: flex; align-items: flex-end; }}
.vb-plan {{ width: 100%; background: {t['line']}; border-radius: 4px 4px 0 0; display: flex; align-items: flex-end;
    overflow: hidden; min-height: 0; }}
.vb-done {{ width: 100%; background: {t['accent']}; }}
.vb-day {{ font-size: .72rem; color: {t['muted']}; margin-top: .3rem; white-space: nowrap; }}
.vb-col.today .vb-day {{ color: {t['ink']}; font-weight: 700; }}
.vb-col.today .vb-day {{ background: {t['ink']}; color: {t['card']}; border-radius: 99px; padding: 0 .45rem; }}
/* [추가] 월별 달력 */
.cal {{ display: grid; grid-template-columns: repeat(7, 1fr); gap: 4px; padding: .8rem; }}
.cal-h {{ text-align: center; font-size: .8rem; color: {t['muted']}; padding: .2rem 0 .4rem; }}
.cal-h.sun {{ color: #D64545; }} .cal-h.sat {{ color: #2F6FD6; }}
.cal-d {{ min-height: 96px; border-radius: 10px; padding: .3rem .35rem; background: {t['bg']}; overflow: hidden; }}
.cal-d.other {{ opacity: .35; }}
.cal-d.today {{ box-shadow: inset 0 0 0 2px {t['ink']}; }}
.cal-n {{ font-size: .8rem; font-weight: 700; color: {t['ink']}; margin-bottom: .2rem; }}
.cal-d.today .cal-n {{ display: inline-block; background: {t['ink']}; color: {t['card']}; border-radius: 99px; padding: 0 .4rem; }}
.cal-item {{ font-size: .72rem; color: {t['ink']}; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
    display: flex; align-items: center; gap: .25rem; line-height: 1.45; }}
.cal-item .dot {{ width: .45rem; height: .45rem; flex: none; }}
.cal-item.done {{ color: {t['muted']}; text-decoration: line-through; }}
.cal-item.late {{ color: #B42318; }}
.cal-exam {{ font-size: .7rem; font-weight: 700; color: #FFFFFF; border-radius: 6px; padding: .05rem .35rem; margin-bottom: .15rem;
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
.cal-top {{ display: flex; justify-content: space-between; align-items: flex-start; }}
.stk {{ width: 26px; height: 26px; flex: none; transform: rotate(-8deg); opacity: .92; }}
.cal-d.miss {{ background: {'#3A2020' if is_dark(t) else '#FFF1F1'}; }}
.stk-sum {{ display: grid; grid-template-columns: auto 1fr; align-items: center; gap: .3rem 1rem; margin-bottom: .8rem; }}
.stk-sum .stk {{ width: 52px; height: 52px; }}
.stk-big {{ font-size: 1.3rem; font-weight: 700; color: {t['ink']}; }}
.stk-sub {{ font-size: .9rem; color: {t['muted']}; }}
.stk-bar {{ grid-column: 1 / -1; }}
.rv-head {{ display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: .8rem; }}
.rv-row {{ display: grid; grid-template-columns: 11rem 1fr 2.6rem; align-items: center; gap: .8rem; height: 2rem; }}
.rv-name {{ font-size: .9rem; color: {t['ink']}; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
.rv-track {{ position: relative; height: 100%; margin: 0 9px; }}
.rv-line {{ position: absolute; left: 0; right: 0; top: 50%; height: 2px; background: {t['line']}; }}
.rv-seg {{ position: absolute; top: calc(50% - 2px); height: 4px; border-radius: 4px; opacity: .55; }}
.rv-dot {{ position: absolute; top: 50%; width: 14px; height: 14px; border-radius: 50%; transform: translate(-50%, -50%);
    box-shadow: 0 0 0 2px {t['card']}; }}
.rv-dot.before {{ background: {t['card']}; border: 2px solid {t['muted']}; }}
.rv-diff {{ font-size: .85rem; font-weight: 700; color: {t['muted']}; text-align: right; }}
.rv-diff.up {{ color: #1E7B45; }}
.rv-ticks {{ position: relative; height: 1.1rem; margin: 0 9px; }}
.rv-ticks span {{ position: absolute; transform: translateX(-50%); font-size: .72rem; color: {t['muted']}; }}
.lg.rv-b {{ background: {t['card']}; border: 2px solid {t['muted']}; border-radius: 50%; }}
.lg.rv-a {{ background: {t['ink']}; border-radius: 50%; }}
/* [추가] 도장 스타일 그림 요소 */
.hero {{ display: flex; align-items: center; gap: 1rem; margin: .4rem 0 1.1rem; }}
.hero .face {{ transform: rotate(-8deg); flex: none; }}
.hero-txt {{ flex: 1; }}
.face-legend {{ display: flex; flex-wrap: wrap; gap: .35rem .9rem; margin-top: .45rem; }}
.lg-face {{ display: inline-flex; align-items: center; gap: .3rem; font-size: .8rem; color: {t['muted']}; opacity: .75; }}
.lg-face.on {{ opacity: 1; color: {t['ink']}; font-weight: 700; }}
.lg-face svg {{ transform: none !important; }}
.streak {{ display: flex; align-items: center; gap: .5rem; background: {t['card']}; border-radius: 16px;
    padding: .4rem .9rem .4rem .5rem; font-size: .85rem; color: {t['muted']}; line-height: 1.3;
    box-shadow: 0 1px 2px rgba(0,0,0,.04), 0 6px 20px rgba(0,0,0,.06); }}
.streak b {{ color: #FF7A45; font-size: 1rem; }}
.medal {{ vertical-align: middle; margin: -.6rem 0 -.5rem .25rem; transform: rotate(-6deg); }}
.upstamp {{ flex: none; }}
.race {{ position: relative; display: flex; align-items: center; gap: .4rem; margin-top: .35rem; height: 22px; }}
.race-track {{ position: relative; flex: 1; height: 8px; background: {t['line']}; border-radius: 99px; }}
.race-track i {{ display: block; height: 100%; border-radius: 99px; }}
.runner {{ position: absolute; top: 50%; width: 20px; height: 20px; border-radius: 50%; background: {t['card']};
    border: 2px solid; transform: translate(-50%, -50%); display: flex; align-items: center; justify-content: center; }}
.flag {{ flex: none; }}
.card-stamp {{ margin-bottom: .8rem; }}
.cs-head {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: .7rem; }}
.cs-count {{ font-size: 1.8rem; font-weight: 800; color: #E5484D; }}
.cs-count span {{ font-size: 1rem; color: {t['muted']}; font-weight: 600; }}
.cs-grid {{ display: grid; grid-template-columns: repeat(10, 1fr); gap: .5rem; }}
.slot {{ aspect-ratio: 1; border: 2px dashed {t['line']}; border-radius: 50%; display: flex; align-items: center;
    justify-content: center; font-size: .75rem; color: {t['muted']}; max-width: 56px; }}
.slot.on {{ border: none; }}
.slot.on .stk {{ width: 100%; height: 100%; transform: none; }}
/* [추가] 표 (앱 글꼴 그대로) */
.tbl-wrap {{ background: {t['card']}; border-radius: 16px; overflow: auto; max-height: 520px;
    box-shadow: 0 1px 2px rgba(0,0,0,.04), 0 6px 20px rgba(0,0,0,{'.35' if is_dark(t) else '.06'}); }}
.tbl {{ width: 100%; border-collapse: collapse; font-size: .92rem; }}
.tbl th {{ position: sticky; top: 0; background: {t['card']}; text-align: left; font-weight: 700; color: {t['muted']} !important;
    padding: .65rem .9rem; border-bottom: 2px solid {t['line']}; white-space: nowrap; }}
.tbl td {{ padding: .55rem .9rem; border-bottom: 1px solid {t['line']}; color: {t['ink']}; }}
.tbl tr:last-child td {{ border-bottom: none; }}
.tbl tr.today td {{ background: {_mix(t['accent'], t['card'], 0.88 if not is_dark(t) else 0.7)}; font-weight: 700; }}
/* [추가] 쉬는 날 쿠폰 */
.coupon {{ display: inline-block; margin-top: .3rem; background: #FFF6D6; color: #7A5B00; border: 1.5px dashed #E5A92A;
    border-radius: 10px; padding: .15rem .6rem; font-size: .85rem; }}
.coupon b {{ font-size: 1rem; }}
.cal-d.rest {{ background: {'#2A2A2A' if is_dark(t) else '#F1F1EF'}; }}
.rest-tag {{ font-size: .68rem; background: #9A9A9A; color: #FFFFFF; border-radius: 99px; padding: .05rem .45rem; }}
.cal-more {{ font-size: .68rem; color: {t['muted']}; }}
.warn-box {{ background: {'#3A2020' if is_dark(t) else '#FFF1F1'}; color: {t['ink']}; border-left: 5px solid #E5484D;
    border-radius: 12px; padding: .7rem 1rem; margin: .3rem 0 .8rem; font-size: .93rem; }}
.warn-box b {{ color: #C0362C; }}
.note-box {{ padding: .8rem 1.1rem; border-radius: 14px; margin: .3rem 0 .8rem; font-size: .95rem; }}
</style>""", unsafe_allow_html=True)


MENUS = ["홈", "내 계획", "과목·과제 추가", "주간 리포트"]
WEEKDAYS = "월화수목금토일"
TODAY = date.today()

# ---------- 데이터 불러오기 (storage) → 분석 (tracker) ----------
log = storage.load_log()
subjects = storage.load_subjects()
stats = tracker.analyze_all(log, subjects)
exam_of = {r["subject"]: date.fromisoformat(r["exam_date"]) for _, r in subjects.iterrows()}
kind_of = {r["subject"]: (r["kind"] or "시험") for _, r in subjects.iterrows()}   # [추가] 시험 / 과제
planner.REST = {r["subject"]: {int(x) for x in str(r.get("rest_days", "")).split(",") if x.strip().isdigit()}
                for _, r in subjects.iterrows()}                               # [추가] 공부 안 하는 요일


def end_of(subject):
    """[추가] 계획을 배정할 수 있는 마지막 날의 다음 날. 시험은 시험일(전날까지 공부), 과제는 마감 다음 날(마감 당일까지)."""
    return exam_of[subject] + timedelta(days=1 if kind_of.get(subject) == "과제" else 0)

FINAL_CHECK = "전체 범위 최종 점검 (복습)"


def auto_final_review():
    """[추가] 목차를 다 끝냈는데 시험까지 날이 남았으면, 묻지 않고 남은 날에 복습 계획을 넣는다.
    한 과목에 한 번만 넣는다 (최종 점검이 이미 있으면 건너뜀)."""
    global log, stats
    added = []
    for s in stats:
        mine = log[log["subject"] == s["subject"]]
        if s["kind"] == "시험" and s["todo_left"] == 0 and s["total"] > 0 and s["days_left"] > 0 \
                and not (mine["chapter_title"] == FINAL_CHECK).any():
            new_log = planner.plan_final_review(log, s["subject"], exam_of[s["subject"]])
            if len(new_log) > len(log):
                log = new_log
                added.append(s["subject"])
                storage.add_ai_log(datetime.now().strftime("%Y-%m-%d %H:%M"), s["subject"],
                                   f"{s['subject']}: 목차를 모두 끝내서 남은 날에 복습 계획 자동 추가",
                                   "이해도가 낮은 목차부터 배치 / 날이 남으면 한 바퀴 더 / 시험 전날 최종 점검", "자동")
    if added:
        storage.save_log(log)
        stats = tracker.analyze_all(log, subjects)
    return added


auto_added = auto_final_review()


def go(menu):
    """버튼으로 다른 메뉴로 이동한다."""
    st.session_state["menu"] = menu


def load_sample():
    for subject, chapters, start, exam, records, *opt in input_form.sample_subjects():   # [수정] 예시 과목 2개 + 과제 1개
        opt = opt[0] if opt else {}
        kind = opt.get("kind", "시험")
        end = opt.get("plan_end") or (exam + timedelta(days=1) if kind == "과제" else exam)
        if opt.get("pages"):                           # 쪽수로 나눈 예시
            plan = planner.make_plan_pages(subject, chapters, opt["pages"], start, end, opt.get("starts"))
            plan = input_form.apply_past(plan, opt.get("past", {}))
        else:
            plan = input_form.apply_records(planner.make_plan(subject, chapters, start, end), records)
        if opt.get("dates"):                           # [추가] 예시용: 단계별 날짜를 직접 지정 (오늘 기준 며칠)
            plan = plan.reset_index(drop=True)
            for i, off in enumerate(opt["dates"][:len(plan)]):
                plan.loc[i, "plan_date"] = (date.today() + timedelta(days=off)).isoformat()
        plan = input_form.add_extra(plan, subject, opt.get("extra", []))
        storage.save_subject(subject, start, exam, plan, kind)
    go("홈")


# ---------- [수정] 위쪽 메뉴 바 — 왼쪽 사이드바 대신 앱처럼 위에서 고른다 ----------
LIVE = st.runtime.exists()                          # python app.py 첫 실행(화면 없음)에서는 위젯 상태가 없다
if LIVE:
    st.session_state.setdefault("menu", MENUS[0])
    if "theme" not in st.session_state:
        st.session_state["theme"], st.session_state["my_color"], st.session_state["my_dark"] = load_theme()

topbar = st.container(key="topbar")                # [추가] 위쪽 영역을 색 띠로 묶어 본문과 분리
bar_title, bar_menu, bar_set = topbar.columns([2.2, 5.6, 1.2], vertical_alignment="center")
with bar_title:
    st.markdown(f"<div class='app-title'>학습 일정 관리</div>"
                f"<div class='app-date'>{TODAY.month}월 {TODAY.day}일 {WEEKDAYS[TODAY.weekday()]}요일</div>",
                unsafe_allow_html=True)
menu = st.session_state.get("menu", MENUS[0]) if LIVE else MENUS[0]
with bar_menu:                                      # [수정] 메뉴는 간격을 둔 버튼 4개 (한 번 누르면 바로 이동)
    try:
        nav = st.container(key="nav", horizontal=True, gap="medium")
    except TypeError:
        nav = st.container(key="nav")
    with nav:
        for i, m in enumerate(MENUS):
            st.button(m, key=f"nav_{i}", on_click=go, args=(m,),
                      type="primary" if m == menu else "secondary")
with bar_set:
    with st.popover("설정", use_container_width=True):
        if LIVE:
            st.selectbox("테마", list(THEMES) + [CUSTOM], key="theme", on_change=save_theme)
            if st.session_state["theme"] == CUSTOM:     # 원하는 색 하나만 고르면 나머지 색은 자동으로
                c1, c2 = st.columns([1, 1])
                c1.color_picker("포인트 색", key="my_color", on_change=save_theme)
                c2.toggle("어둡게", key="my_dark", on_change=save_theme)
        st.button("예시 불러오기", on_click=load_sample, use_container_width=True)
        if st.button("전부 지우기", use_container_width=True):
            storage.reset_all()
            st.rerun()

if st.session_state.get("theme") == CUSTOM:
    THEME = custom_theme(st.session_state.get("my_color", "#1D4E4A"), st.session_state.get("my_dark", False))
else:
    THEME = THEMES.get(st.session_state.get("theme"), THEMES[DEFAULT_THEME])
apply_theme(THEME)

def open_plan(subject):
    """[추가] D-day 칩을 누르면 그 과목의 내 계획으로 이동한다."""
    st.session_state["menu"] = "내 계획"
    st.session_state["plan_view"] = "과목별 목록"
    st.session_state["plan_subject"] = subject


if stats:                                           # D-day 는 메뉴 바로 아래 한 줄 칩(버튼)으로
    try:
        chip_box = topbar.container(key="dday", horizontal=True, gap="small")
    except TypeError:                               # 옛 버전 Streamlit 대비
        chip_box = topbar.container(key="dday")
    with chip_box:
        for s in sorted(stats, key=lambda s: s["days_left"]):
            d = s["days_left"]
            dd = "D-day" if d == 0 else (f"D-{d}" if d > 0 else "종료")
            st.button(f"**{dd}** {s['subject']} · {s['kind']}", key="dday_" + s["subject"],
                      on_click=open_plan, args=(s["subject"],), help="이 과목의 계획 보기")


# 과목 색: 깔끔한 파스텔 톤 8색 (이웃한 색끼리 색약에서도 구분되는지 검사 통과)
SUBJECT_COLORS = ["#6C9EF8", "#FF9466", "#45C4A0", "#E5A92A", "#A78BFA", "#F472B6", "#38BDF8", "#7CBF1A"]
SUBJECT_COLORS_DARK = SUBJECT_COLORS


def color_of(subject):
    """[추가] 과목마다 고정 색 하나 (실제 일정 앱처럼 과목을 색 점으로 구분). 등록 순서대로 정해져 바뀌지 않는다."""
    names = list(subjects["subject"])
    i = names.index(subject) if subject in names else 0
    pal = SUBJECT_COLORS_DARK if is_dark(THEME) else SUBJECT_COLORS
    return pal[i % len(pal)]


STICKER = ("<svg class='stk' viewBox='0 0 40 40' aria-label='스마일'>"     # 빨간 도장 스마일
           "<circle cx='20' cy='20' r='17' fill='none' stroke='#E5484D' stroke-width='2.6'/>"
           "<circle cx='20' cy='20' r='13.5' fill='none' stroke='#E5484D' stroke-width='1.2'/>"
           "<circle cx='15.5' cy='17' r='1.8' fill='#E5484D'/><circle cx='24.5' cy='17' r='1.8' fill='#E5484D'/>"
           "<path d='M14 22.5 Q20 28.5 26 22.5' stroke='#E5484D' stroke-width='2.4' fill='none' stroke-linecap='round'/>"
           "</svg>")


MISSED = storage.load_missed()
REST_USED = storage.load_rest_used()                 # [추가] 쉬는 날 쿠폰을 쓴 날


def day_status(day):
    """[추가] 그날 계획을 다 지켰는지: 'star'(다 함) · 'miss'(지난 날인데 못 한 게 있음) · ''(예정) · None(계획 없음)."""
    if day.isoformat() in REST_USED:              # 쉬는 날 쿠폰을 쓴 날 (실패로 세지 않음)
        return "rest"
    if day < TODAY and day.isoformat() in MISSED:  # 밀린 걸 다른 날로 옮겼어도 그날은 못 지킨 날
        return "miss"
    rows = log[log["plan_date"] == day.isoformat()]
    if rows.empty:
        return None
    if (rows["is_completed"] == "Y").all():
        return "star"
    return "miss" if day < TODAY else ""


def face_svg(mood, size=56):
    """[추가] 도장 스타일 얼굴: happy(빨강 웃음) · meh(노랑 무표정) · worry(파랑 땀)."""
    c = {"happy": "#E5484D", "meh": "#E5A92A", "worry": "#6C9EF8"}[mood]
    mouth = {"happy": "<path d='M14 22.5 Q20 28.5 26 22.5' stroke='{c}' stroke-width='2.4' fill='none' stroke-linecap='round'/>",
             "meh": "<path d='M14.5 24.5 L25.5 24.5' stroke='{c}' stroke-width='2.4' stroke-linecap='round'/>",
             "worry": "<path d='M14 27 Q20 21.5 26 27' stroke='{c}' stroke-width='2.4' fill='none' stroke-linecap='round'/>"
                      "<path d='M28 9 q2.2 3.2 0 5.4 q-2.2-2.2 0-5.4z' fill='{c}'/>"}[mood].format(c=c)
    return (f"<svg class='face' width='{size}' height='{size}' viewBox='0 0 40 40'>"
            f"<circle cx='20' cy='20' r='17' fill='none' stroke='{c}' stroke-width='2.6'/>"
            f"<circle cx='20' cy='20' r='13.5' fill='none' stroke='{c}' stroke-width='1.1' opacity='.6'/>"
            f"<circle cx='15.5' cy='17' r='1.8' fill='{c}'/><circle cx='24.5' cy='17' r='1.8' fill='{c}'/>{mouth}</svg>")


def flame_svg(n, size=46):
    """[추가] 연속 기록 불꽃 도장 (안에 숫자)."""
    return (f"<svg class='flame' width='{size}' height='{size}' viewBox='0 0 40 40'>"
            "<path d='M20 3 C26 11 31 15 31 24 a11 11 0 0 1 -22 0 C9 17 14 13 16 7 C18 13 22 14 20 3z' "
            "fill='#FFF3EC' stroke='#FF7A45' stroke-width='2.4' stroke-linejoin='round'/>"
            f"<text x='20' y='30' font-size='12' font-weight='800' fill='#FF7A45' text-anchor='middle'>{n}</text></svg>")


MEDAL = ("<svg class='medal' width='38' height='44' viewBox='0 0 40 46'>"   # [수정] 완주 메달은 금색
         "<path d='M13 26 L9 44 L15 40 L19 45 L20 30z M27 26 L31 44 L25 40 L21 45 L20 30z' fill='#E0A100'/>"
         "<circle cx='20' cy='18' r='14' fill='#FFD54A' stroke='#C98A00' stroke-width='2.6'/>"
         "<circle cx='20' cy='18' r='10' fill='#FFE58A' stroke='#C98A00' stroke-width='1.2'/>"
         "<text x='20' y='22.5' font-size='11' font-weight='800' fill='#8A5A00' text-anchor='middle'>완주</text></svg>")

UP_STAMP = ("<svg class='upstamp' width='62' height='46' viewBox='0 0 44 32'>"
            "<rect x='3' y='4' width='38' height='24' rx='6' fill='none' stroke='#2FAE85' stroke-width='2.6' transform='rotate(-8 22 16)'/>"
            "<text x='22' y='21.5' font-size='12' font-weight='800' fill='#2FAE85' text-anchor='middle' transform='rotate(-8 22 16)'>UP!</text></svg>")


def streak_days():
    """[추가] 오늘(또는 어제)부터 거꾸로, 계획을 다 지킨 날이 며칠 이어졌는지 (계획 없던 날은 건너뜀)."""
    streak, d = 0, TODAY if day_status(TODAY) == "star" else TODAY - timedelta(days=1)
    while d >= TODAY - timedelta(days=90):
        stt = day_status(d)
        if stt == "star":
            streak += 1
        elif stt == "miss":
            break
        d -= timedelta(days=1)
    return streak


def total_smiles():
    """[추가] 지금까지 받은 스마일(계획을 다 지킨 날) 전체 개수."""
    if log.empty:
        return 0
    days = sorted(set(log["plan_date"]))
    return sum(1 for d in days if d <= TODAY.isoformat() and day_status(date.fromisoformat(d)) == "star")


def coupons_left():
    """[추가] 쉬는 날 쿠폰: 도장판 한 판(스마일 10개)마다 1장, 쓴 만큼 빠진다."""
    return max(total_smiles() // 10 - len(REST_USED), 0)


def stamp_card_html():
    """[추가] 도장판: 카페 쿠폰처럼 10칸. 다 채우면 내가 정한 보상 + 쉬는 날 쿠폰 1장."""
    n = total_smiles()
    full, cur = divmod(n, 10)
    if n and cur == 0:                                 # 방금 한 판을 채운 경우 꽉 찬 판을 보여 줌
        full, cur = full - 1, 10
    slots = "".join(
        f"<div class='slot on' style='transform:rotate({(i * 7) % 15 - 7}deg)'>{STICKER}</div>" if i < cur
        else f"<div class='slot'><span>{i + 1}</span></div>" for i in range(10))
    reward = storage.load_reward()
    if cur == 10:
        msg = "한 판 완성! 쉬는 날 쿠폰 1장을 받았어요." + (f" 약속한 보상: <b>{reward}</b>" if reward else "")
    else:
        msg = f"{10 - cur}개 더 모으면 한 판 완성 · 쉬는 날 쿠폰 1장" + (f" + <b>{reward}</b>" if reward else "")
    done = f" · 완성한 판 {full}개" if full else ""
    cp = coupons_left()
    coupon = f"<div class='coupon'>쉬는 날 쿠폰 <b>{cp}</b>장</div>" if (cp or full or cur == 10) else ""
    return (f"<div class='viz card-stamp'><div class='cs-head'><div><div class='stk-big'>스마일 도장판</div>"
            f"<div class='stk-sub'>{msg}{done}</div></div><div style='text-align:right'>"
            f"<div class='cs-count'>{cur}<span>/10</span></div>{coupon}</div></div>"
            f"<div class='cs-grid'>{slots}</div></div>")


def month_summary(first):
    """[추가] 이번 달 스마일 수 · 계획 지킨 비율 · 연속 기록."""
    days = [first + timedelta(days=i) for i in range(31) if (first + timedelta(days=i)).month == first.month]
    past = [d for d in days if d <= TODAY]
    status = {d: day_status(d) for d in past}
    planned = [d for d in past if status[d] in ("star", "miss")]   # 쉬는 날 · 계획 없는 날은 빼고
    stars = [d for d in planned if status[d] == "star"]
    streak = streak_days()
    rate = round(len(stars) / len(planned) * 100) if planned else 0
    return len(stars), len(planned), rate, streak


def review_effect():
    """[추가] 복습 효과: 처음 공부할 때 이해도 → 복습한 뒤 이해도 (복습을 끝낸 목차만)."""
    nums = pd.to_numeric(log["understanding"], errors="coerce")
    done_rev = log[(log["chapter_title"].str.endswith(" (복습)")) & (log["is_completed"] == "Y") & nums.notna()]
    out = []
    for (subject, title), g in done_rev.groupby(["subject", "chapter_title"]):
        base = title[:-len(" (복습)")]
        first = log[(log["subject"] == subject) & (log["chapter_title"].map(planner.base_title) == base)
                    & ~log["chapter_title"].str.endswith(" (복습)")].sort_values("plan_date")   # 쪽수로 나눈 조각도 포함
        b = pd.to_numeric(first["understanding"], errors="coerce").dropna()
        if b.empty:
            continue
        after = pd.to_numeric(g.sort_values("plan_date")["understanding"], errors="coerce").iloc[-1]
        out.append({"subject": subject, "chapter": base, "before": float(b.iloc[0]), "after": float(after)})
    return out


def review_effect_html(items):
    """[추가] 이해도 변화 그래프: 1~5점 줄 위에 복습 전(빈 원) → 복습 후(과목 색 원)."""
    pos = lambda v: (v - 1) / 4 * 100
    ticks = "".join(f"<span style='left:{pos(v)}%'>{v}</span>" for v in range(1, 6))
    rows = []
    for it in sorted(items, key=lambda x: -(x["after"] - x["before"])):
        c = color_of(it["subject"])
        lo, hi = sorted([pos(it["before"]), pos(it["after"])])
        diff = it["after"] - it["before"]
        sign = f"+{diff:g}" if diff > 0 else f"{diff:g}"
        rows.append(
            f"<div class='rv-row' title='{it['chapter']}: {it['before']:g}점 → {it['after']:g}점'>"
            f"<div class='rv-name'><span class='dot' style='background:{c}'></span> {it['chapter']}</div>"
            f"<div class='rv-track'><div class='rv-line'></div>"
            f"<div class='rv-seg' style='left:{lo}%;width:{hi - lo}%;background:{c}'></div>"
            f"<div class='rv-dot before' style='left:{pos(it['before'])}%'></div>"
            f"<div class='rv-dot after' style='left:{pos(it['after'])}%;background:{c}'></div></div>"
            f"<div class='rv-diff{' up' if diff > 0 else ''}'>{sign}</div></div>")
    avg_b = sum(i["before"] for i in items) / len(items)
    avg_a = sum(i["after"] for i in items) / len(items)
    up = UP_STAMP if avg_a > avg_b else ""
    head = (f"<div class='rv-head'><div style='display:flex;align-items:center;gap:.6rem'><div>"
            f"<div class='stk-big'>{avg_b:.1f}점 → {avg_a:.1f}점</div>"
            f"<div class='stk-sub'>복습한 {len(items)}개 목차의 평균 이해도</div></div>{up}</div>"
            "<div class='viz-legend'><span><i class='lg rv-b'></i>복습 전</span><span><i class='lg rv-a'></i>복습 후</span></div></div>")
    axis = f"<div class='rv-row rv-axis'><div></div><div class='rv-ticks'>{ticks}</div><div></div></div>"
    return "<div class='viz'>" + head + "".join(rows) + axis + "</div>"


def show_table(df, highlight_today=False):
    """[수정] 표를 앱 글꼴(고운돋움)로 그린다. st.dataframe 은 자체 글꼴로 그려져서 혼자 달라 보였다."""
    import html as _h
    head = "".join(f"<th>{_h.escape(str(c))}</th>" for c in df.columns)
    rows = []
    for _, r in df.iterrows():
        cells = [str(v) if str(v) not in ("nan", "None") else "" for v in r.values]
        today = highlight_today and any("← 오늘" in c for c in cells)
        rows.append(f"<tr class='{'today' if today else ''}'>" +
                    "".join(f"<td>{_h.escape(c)}</td>" for c in cells) + "</tr>")
    st.markdown(f"<div class='tbl-wrap'><table class='tbl'><thead><tr>{head}</tr></thead>"
                f"<tbody>{''.join(rows)}</tbody></table></div>", unsafe_allow_html=True)


def month_shift(first, n):
    """그 달 1일에서 n달 이동한 달의 1일."""
    y, m = first.year, first.month - 1 + n
    return date(y + m // 12, m % 12 + 1, 1)


def calendar_html(first):
    """[추가] 한 달 달력: 날짜 칸마다 그날 할 일을 과목 색 점과 함께, 시험일 · 마감일은 뱃지로."""
    import calendar as _cal
    exams = {}
    for sub, d in exam_of.items():
        exams.setdefault(d, []).append(sub)
    month_rows = log[log["plan_date"].str.startswith(first.strftime("%Y-%m"))]
    by_day = {}
    for _, r in month_rows.iterrows():
        by_day.setdefault(r["plan_date"], []).append(r)
    head = "".join(f"<div class='cal-h{' sun' if i == 0 else (' sat' if i == 6 else '')}'>{w}</div>"
                   for i, w in enumerate("일월화수목금토"))
    cells = []
    for week in _cal.Calendar(firstweekday=6).monthdatescalendar(first.year, first.month):
        for d in week:
            other = d.month != first.month
            items, tips = [], []
            for sub in exams.get(d, []):
                kind = "마감" if kind_of.get(sub) == "과제" else "시험"
                items.append(f"<div class='cal-exam' style='background:{color_of(sub)}'>{kind} · {sub}</div>")
                tips.append(f"[{kind}] {sub}")
            rows = by_day.get(d.isoformat(), []) if not other else []
            for r in rows[:3]:
                cls = "done" if r["is_completed"] == "Y" else ("late" if d < TODAY else "")
                items.append(f"<div class='cal-item {cls}'><span class='dot' style='background:{color_of(r['subject'])}'>"
                             f"</span>{r['chapter_title']}</div>")
            for r in rows:
                tips.append(f"{r['subject']} · {r['chapter_title']}" + (" (완료)" if r["is_completed"] == "Y" else ""))
            if len(rows) > 3:
                items.append(f"<div class='cal-more'>+{len(rows) - 3}개 더</div>")
            stt = day_status(d) if not other and d <= TODAY else None
            klass = "cal-d" + (" other" if other else "") + (" today" if d == TODAY else "") + \
                (" miss" if stt == "miss" else "") + (" rest" if stt == "rest" else "")
            if stt == "star":
                tips.insert(0, "계획을 다 지켰어요!")
            tip = "&#10;".join(tips).replace("'", "&#39;")
            sticker = STICKER if stt == "star" else ("<span class='rest-tag'>쉬는 날</span>" if stt == "rest" else "")
            cells.append(f"<div class='{klass}' title='{tip}'><div class='cal-top'><span class='cal-n'>{d.day}</span>"
                         f"{sticker}</div>{''.join(items)}</div>")
    return f"<div class='viz cal'>{head}{''.join(cells)}</div>"


def progress_html(stats_list):
    """[수정] 과목별 진도: 작은 얼굴이 진도만큼 달려가고 끝에는 시험 깃발. 다 끝내면 완주 메달."""
    rows = []
    for s in stats_list:
        d = max(s["days_left"], 0)
        c = color_of(s["subject"])
        p = s["progress"]
        medal = MEDAL if p >= 100 else ""
        flag_c = "#E5484D" if s["kind"] != "과제" else "#8E8E8E"
        rows.append(
            f"<div class='pr-row' title='{s['subject']} {s['done']}/{s['total']} 완료'>"
            f"<div class='pr-top'><span><span class='dot' style='background:{c}'></span> {s['subject']} {medal}</span>"
            f"<span class='pr-val'><b>{p}%</b> · D-{d}</span></div>"
            f"<div class='race'><div class='race-track'><i style='width:{max(p, 2)}%;background:{c}'></i></div>"
            f"<div class='runner' style='left:{min(max(p, 3), 97)}%;border-color:{c}'>"
            f"<svg viewBox='0 0 20 20' width='16' height='16'><circle cx='7' cy='8.5' r='1.3' fill='{c}'/>"
            f"<circle cx='13' cy='8.5' r='1.3' fill='{c}'/><path d='M6.5 12 Q10 15 13.5 12' stroke='{c}' stroke-width='1.6' "
            f"fill='none' stroke-linecap='round'/></svg></div>"
            f"<svg class='flag' viewBox='0 0 14 24' width='12' height='22'><path d='M2 2 v21' stroke='{flag_c}' stroke-width='2'/>"
            f"<path d='M2 3 h9 l-2.5 3.5 2.5 3.5 h-9z' fill='{flag_c}'/></svg></div></div>")
    return "<div class='viz'>" + "".join(rows) + "</div>"


def time_bars_html(stats_list, week_min):
    """[수정] 과목별 학습 시간 (월~일 한 주): 가로 막대 + 주간 목표 대비 합계."""
    mins = {s["subject"]: int(week_min.get(s["subject"], 0)) for s in stats_list}
    total = sum(mins.values())
    top = max(list(mins.values()) + [1])
    rows = [f"<div class='hb-total'>합계 <b>{report.fmt_minutes(total)}</b> · 주간 목표 "
            f"{report.fmt_minutes(report.GOAL_MINUTES)}의 {round(total / report.GOAL_MINUTES * 100)}%</div>"]
    for subj, m in sorted(mins.items(), key=lambda x: -x[1]):
        w = m / top * 100
        rows.append(
            f"<div class='hb-row' title='{subj} {report.fmt_minutes(m)}'>"
            f"<div class='hb-name'>{subj}</div>"
            f"<div class='hb-track'><i style='width:{max(w, 1.5) if m else 0}%;background:{color_of(subj)}'></i>"
            f"<span class='hb-val'>{report.fmt_minutes(m) if m else '0분'}</span></div></div>")
    return "<div class='viz'>" + "".join(rows) + "</div>"


def daily_html(log_df, monday):
    """[수정] 날짜별 계획 vs 완료 (월~일 한 주): 회색 막대(계획) 안에 색 막대(완료). 오늘 칸 강조."""
    daily = tracker.daily_summary(log_df)
    cols = []
    dates = [monday + timedelta(days=i) for i in range(7)]
    top = max([int(daily["계획"].get(d.isoformat(), 0)) for d in dates] + [1])
    for d in dates:
        plan = int(daily["계획"].get(d.isoformat(), 0))
        done = int(daily["완료"].get(d.isoformat(), 0))
        is_today = d == TODAY
        cols.append(
            f"<div class='vb-col{' today' if is_today else ''}' title='{d.month}/{d.day} 계획 {plan}개 · 완료 {done}개'>"
            f"<div class='vb-num'>{f'{done}/{plan}' if plan else ''}</div>"
            f"<div class='vb-track'><div class='vb-plan' style='height:{plan / top * 100}%'>"
            f"<div class='vb-done' style='height:{(done / plan * 100) if plan else 0}%'></div></div></div>"
            f"<div class='vb-day'>{'오늘' if is_today else f'{d.month}/{d.day}'}</div></div>")
    legend = ("<div class='viz-legend'><span><i class='lg plan'></i>계획</span>"
              "<span><i class='lg done'></i>완료</span></div>")
    return "<div class='viz'>" + legend + "<div class='vb-wrap'>" + "".join(cols) + "</div></div>"


def page_title(text, sub=""):
    """[수정] 화면 제목: 크고 굵은 글씨 + 아래 한 줄 설명 (색 네모 없이)."""
    st.markdown(f"<div class='pg-title'>{text}</div>" + (f"<div class='pg-sub'>{sub}</div>" if sub else
                "<div style='height:.8rem'></div>"), unsafe_allow_html=True)


def section_title(text, tone="accent", count=None):
    """[수정] 구역 이름: 작은 굵은 글씨 + 개수 배지."""
    badge = f"<span class='cnt{' warn' if tone == 'warn' else ''}'>{count}</span>" if count is not None else ""
    st.markdown(f"<div class='sec'>{text}{badge}</div>", unsafe_allow_html=True)


def note(text):
    """[수정] 안내 상자: 은은한 회색 카드 (메모 앱의 안내처럼)."""
    bg = "#262626" if is_dark(THEME) else "#EFEFEC"
    st.markdown(f"<div class='note-box' style='background:{bg};color:{THEME['ink']}'>{text}</div>",
                unsafe_allow_html=True)


def empty_state():
    """과목이 하나도 없을 때 보여 주는 첫 화면."""
    note("아직 등록된 과목이 없어요. 시험 과목이나 과제를 넣으면 매일 할 분량을 나눠 드려요.")
    c1, c2, _ = st.columns([1, 1, 2])
    c1.button("과목·과제 추가하기", type="primary", on_click=go, args=("과목·과제 추가",), use_container_width=True)
    c2.button("예시로 둘러보기", on_click=load_sample, use_container_width=True)


def pending_suggestions():
    """아직 승인 · 거절하지 않은 제안 목록."""
    ai = storage.load_ai_log()
    no = ai[ai["decision"] == "거절"]
    keys, texts = set(no["key"].astype(str)), set(no["suggestion"])   # [수정] 날짜가 바뀌어 문장이 달라져도 같은 제안이면 다시 안 물음
    return [s for s in report.make_suggestions(stats) if s["id"] not in keys and s["text"] not in texts]


def render_suggestion(sug):
    """[수정] 제안 하나를 짧고 크게: 무엇이 → 어떻게 할까요? → 버튼 두 개. 사람이 승인해야 일정이 바뀐다."""
    is_task = kind_of.get(sug["subject"]) == "과제"
    badge = "과제" if is_task else "시험"
    lines = []
    if sug["kind"] == "reschedule":
        late = log[(log["subject"] == sug["subject"]) & (log["is_completed"] != "Y")
                   & (log["plan_date"] < TODAY.isoformat())].sort_values("plan_date")
        for _, r in late.iterrows():
            d = date.fromisoformat(r["plan_date"])
            half = " · 반쯤 함" if str(r["remaining_amount"]).startswith("50") else ""
            lines.append((r["chapter_title"], f"{d.month}/{d.day}({WEEKDAYS[d.weekday()]})에 못 했어요{half}"))
        question = "남은 날에 다시 넣을까요?"
    else:
        und = log[(log["subject"] == sug["subject"]) & (log["chapter_title"] == sug["chapter"])]["understanding"]
        score = pd.to_numeric(und, errors="coerce").min()
        lines.append((sug["chapter"], f"이해도 {int(score)}점" if pd.notna(score) else "이해도가 낮아요"))
        question = "복습을 하루 넣을까요?"
    items = "".join(
        f"<div style='font-size:1.35rem;font-weight:700;margin-top:.35rem'>{name}</div>"
        f"<div style='color:{THEME['muted']};font-size:.95rem'>{sub}</div>" for name, sub in lines)
    st.markdown(
        f"<div style='background:{THEME['card']};border-left:6px solid {THEME['accent']};border-radius:12px;"
        f"padding:1rem 1.2rem;margin-bottom:.6rem'>"
        f"<span style='background:{THEME['accent']};color:{'#FFFFFF' if is_dark(THEME, 'accent') else '#111111'};"
        f"border-radius:999px;padding:.1rem .6rem;font-size:.8rem'>{badge}</span>"
        f"<span style='margin-left:.5rem;color:{THEME['muted']}'>{sug['subject']}</span>{items}</div>"
        f"<div style='font-size:1.15rem;font-weight:700;margin:.4rem 0 .2rem'>{question}</div>",
        unsafe_allow_html=True)
    how, parts, start, chosen_days = "하루에", 1, TODAY, None
    if sug["kind"] == "reschedule":               # [추가] 밀린 목차를 하루에 할지, 여러 날에 나눌지 고른다
        exam_day = end_of(sug["subject"])
        unit = "단계" if kind_of.get(sug["subject"]) == "과제" else "목차"
        all_days = planner.study_days(TODAY, exam_day, planner.REST.get(sug["subject"], ()))
        how = st.radio("배분 방식", ["하루에", "여러 날에 나눠서"], horizontal=True, key="how_" + sug["id"],
                       label_visibility="collapsed")
        with st.expander("날짜 직접 정하기"):    # [수정] 방식은 바로 고르고, 날짜는 원할 때만 조정
            st.caption("그냥 두면 오늘부터 알아서 배정해요"
                       + (f" ({min(3, len(all_days))}일 연속)." if how == "여러 날에 나눠서" else "."))
            pick = "연달아"
            if how == "여러 날에 나눠서" and len(all_days) >= 2:   # [추가] 연달아 할지, 날짜를 직접 고를지
                pick = st.radio("날짜 정하기", ["연달아", "날짜 직접 고르기"], horizontal=True,
                                key="pick_" + sug["id"],
                                captions=["시작일부터 며칠 연속으로", "띄엄띄엄 원하는 날만 골라서"])
            if pick == "날짜 직접 고르기":
                chosen = st.multiselect(
                    "공부할 날짜 (2일 이상)", all_days, default=all_days[:2], key="days_" + sug["id"],
                    format_func=lambda d: f"{d.month}/{d.day} ({WEEKDAYS[d.weekday()]})")
                chosen_days = sorted(chosen) or None
                parts = len(chosen_days or [])
                if parts < 2:
                    st.caption("날짜를 2일 이상 골라 주세요. 1일만 고르면 그날 하루에 배정해요.")
                    start = chosen_days[0] if chosen_days else TODAY
            else:
                if len(all_days) >= 2:                  # [추가] 언제부터 다시 배정할지 고른다 (기본: 오늘)
                    start = st.date_input("언제부터 배정할까요?", TODAY, min_value=TODAY,
                                          max_value=exam_day - timedelta(days=1), key="from_" + sug["id"])
                left = len(planner.study_days(start, exam_day, planner.REST.get(sug["subject"], ())))
                if how == "여러 날에 나눠서" and left >= 2:
                    parts = st.number_input("며칠 연속으로 나눌까요?", 2, min(left, 7), min(3, left),
                                            key="parts_" + sug["id"])
    c1, c2 = st.columns(2)
    label = {"reschedule": "다시 넣기", "review": "복습 넣기"}[sug["kind"]]
    if c1.button(label,
                 key="ok_" + sug["id"], type="primary", use_container_width=True):
        exam = end_of(sug["subject"])
        if sug["kind"] == "reschedule":                 # [추가] 옮겨도 원래 날은 '못 지킨 날'로 남김 (스마일 X)
            late_days = log[(log["subject"] == sug["subject"]) & (log["is_completed"] != "Y")
                            & (log["plan_date"] < TODAY.isoformat())]["plan_date"]
            storage.add_missed(late_days)
        if sug["kind"] == "reschedule" and (parts > 1 or chosen_days):
            new_log = planner.split_overdue(log, sug["subject"], exam, parts, start=start, days=chosen_days)
        elif sug["kind"] == "reschedule":
            new_log = planner.reschedule(log, sug["subject"], exam, start)
        else:
            new_log = planner.add_review(log, sug["subject"], sug["chapter"], exam)
        storage.save_log(new_log)
        choice = ""
        if sug["kind"] == "reschedule":
            if chosen_days:
                choice = " / 선택: " + ", ".join(d.isoformat() for d in chosen_days) + "에 나눠서"
            else:
                choice = f" / 선택: {start}부터 " + (f"{parts}일 연속 나눠서" if parts > 1 else "하루에")
        storage.add_ai_log(datetime.now().strftime("%Y-%m-%d %H:%M"), sug["subject"],
                           sug["text"], sug["evidence"].replace("\n", " / ") + choice, "승인", sug["id"])
        st.toast("계획을 다시 짰어요. 내 계획에서 확인할 수 있어요.")
        st.session_state["popup_off"] = False
        st.rerun()
    if c2.button("그대로 둘게요" if sug["kind"] == "reschedule" else "괜찮아요",
                 key="no_" + sug["id"], use_container_width=True):
        storage.add_ai_log(datetime.now().strftime("%Y-%m-%d %H:%M"), sug["subject"],
                           sug["text"], sug["evidence"].replace("\n", " / "), "거절", sug["id"])
        st.session_state["popup_off"] = False           # 다음 제안이 있으면 이어서 보여 줌
        st.rerun()
    with st.expander("왜 이런 제안을 하나요?"):              # 근거는 접어 두고 궁금할 때만
        for line in sug["evidence"].split("\n"):
            st.markdown(f"- {line}")


def _make_dialog():
    try:
        return st.dialog("확인해 주세요", width="medium", dismissible=False)
    except TypeError:                                   # 옛 버전 Streamlit 대비
        return st.dialog("확인해 주세요", width="medium")


@_make_dialog()
def suggestion_popup(suggestions):
    """[추가] 앱을 열면 확인할 제안을 팝업으로 하나씩 보여 준다."""
    if len(suggestions) > 1:
        st.caption(f"1 / {len(suggestions)}")
    render_suggestion(suggestions[0])
    if st.button("나중에", key="popup_later", type="tertiary"):
        st.rerun()


def suggestion_cards():
    """[수정] 제안은 앱을 열 때 팝업으로 띄우고, 화면에는 다시 열기 버튼만 남긴다."""
    suggestions = pending_suggestions()
    if not suggestions:
        return
    if not st.runtime.exists():                          # 브라우저 없이 실행할 때는 카드로
        for sug in suggestions:
            with st.container(border=True):
                render_suggestion(sug)
        return
    with st.container(border=True):
        c1, c2 = st.columns([4, 1.4])
        c1.markdown(f"**확인할 제안이 {len(suggestions)}개 있어요.** 밀린 일정이나 복습을 어떻게 할지 골라 주세요.")
        if c2.button("지금 보기", key="popup_open", type="primary", use_container_width=True):
            st.session_state["popup_off"] = False
    if not st.session_state.get("popup_off"):
        st.session_state["popup_off"] = True             # 닫았다가 다른 걸 눌러도 다시 뜨지 않게
        suggestion_popup(suggestions)


def record_box(idx, row, is_task, edit=False):
    """기록 창 (edit=True 면 이미 한 기록을 고치는 창: 원래 값이 채워져 있고, 시간은 더하지 않고 바꾼다)."""
    k = ("e" if edit else "r") + f"_{idx}"
    old_min = int(pd.to_numeric(row["actual_time"], errors="coerce") or 0) if edit else 60
    old_und = pd.to_numeric(row["understanding"], errors="coerce")
    with st.form(f"form_{k}", border=False):
        result = st.radio("결과", ["다 끝냈어요", "반쯤 했어요", "못 했어요"], key=f"res_{k}")
        st.markdown("<div style='font-size:.875rem;margin-bottom:.2rem'>공부 시간</div>", unsafe_allow_html=True)
        h_col, m_col = st.columns(2)                     # 시간 + 분
        hours = h_col.number_input("시간", 0, 12, min(old_min // 60, 12), step=1, key=f"hr_{k}")
        mins = m_col.number_input("분", 0, 55, (old_min % 60) // 5 * 5, step=5, key=f"min_{k}")
        minutes = int(hours) * 60 + int(mins)
        if is_task:                                      # 과제는 이해도 대신 결과만
            understanding = ""
            memo_hint = "예: 자료 조사 절반 정도 함"
        else:
            understanding = st.select_slider("이해도", options=[1, 2, 3, 4, 5],
                                             value=int(old_und) if edit and pd.notna(old_und) else 3, key=f"und_{k}",
                                             format_func=lambda v: {1: "1 모름", 3: "3 보통", 5: "5 완벽"}.get(v, str(v)))
            memo_hint = "예: 실습 부분이 어려웠음"
        memo = st.text_input("메모 (선택)", value=str(row["memo"]) if edit and str(row["memo"]) != "nan" else "",
                             key=f"memo_{k}", placeholder=memo_hint)
        if st.form_submit_button("고친 내용 저장" if edit else "저장", type="primary", use_container_width=True):
            done = result == "다 끝냈어요"
            remaining = 0 if done else (50 if result == "반쯤 했어요" else 100)
            achievement = {"다 끝냈어요": 5, "반쯤 했어요": 3, "못 했어요": 1}[result]
            if edit:                                     # [추가] 9주차 Could 13: 기록 고치기
                storage.edit_record(idx, minutes, done, remaining, achievement, understanding, memo.strip())
                st.toast("기록을 고쳤어요!")
            else:
                storage.record_study(idx, minutes, done, remaining, achievement, understanding, memo.strip())
                st.toast("기록했어요!")
            st.rerun()


def task_card(idx, row, overdue):
    """[수정] 할 일 한 줄: 왼쪽은 제목 · 과목 색 점, 오른쪽 '기록' 버튼(끝낸 일은 '수정')을 누르면 작은 창이 열린다."""
    is_task = kind_of.get(row["subject"]) == "과제"
    with st.container(border=True):
        left, right = st.columns([5, 1.25], vertical_alignment="center")
        meta = (f"<span class='dot' style='background:{color_of(row['subject'])}'></span>{row['subject']}"
                f"<span>·</span>{'과제' if is_task else '시험'}")
        if row["is_completed"] == "Y":
            left.markdown(f"<div class='task-title done'>{row['chapter_title']}</div>"
                          f"<div class='task-meta'>{meta}<span class='pill ok'>완료</span>"
                          f"<span>{report.fmt_minutes(row['actual_time'])}</span></div>", unsafe_allow_html=True)
            with right.popover("수정", use_container_width=True):
                record_box(idx, row, is_task, edit=True)
            return
        if overdue:
            d = date.fromisoformat(row["plan_date"])
            meta += f"<span class='pill late'>{d.month}/{d.day} 못 함</span>"
        left.markdown(f"<div class='task-title'>{row['chapter_title']}</div><div class='task-meta'>{meta}</div>",
                      unsafe_allow_html=True)
        with right.popover("기록", use_container_width=True):
            record_box(idx, row, is_task)


# ==================== 오늘 — 아침 1분 확인 + 밤 2분 기록 ====================
if menu == "홈":
    today_rows = tracker.today_tasks(log) if stats else log.head(0)
    overdue_rows = log[(log["is_completed"] != "Y") & (log["plan_date"] < TODAY.isoformat())]
    near = lambda df: df.assign(_e=df["subject"].map(lambda x: exam_of.get(x, TODAY))).sort_values(
        ["_e", "plan_date"], kind="stable").drop(columns="_e")   # [추가] 시험이 가까운 과목부터 보여 줌
    today_rows, overdue_rows = near(today_rows), near(overdue_rows)
    left_today = int((today_rows["is_completed"] != "Y").sum())
    sub = f"남은 할 일 {left_today}개" + \
          (f" · 밀린 일 {len(overdue_rows)}개" if len(overdue_rows) else "")
    if stats:                                        # [추가] 오늘의 표정 도장 + 연속 기록 불꽃
        late_n, total_n = len(overdue_rows), len(today_rows)
        done_n = int((today_rows["is_completed"] == "Y").sum())
        if late_n:
            mood, line = "worry", "밀린 일이 있어요. 오늘 조금만 챙겨 봐요"
        elif total_n and done_n == total_n:
            mood, line = "happy", "오늘 할 일을 다 했어요!"
        elif done_n:
            mood, line = "meh", "좋아요, 조금만 더!"
        else:
            mood, line = "meh", "오늘도 시작해 볼까요?"
        if day_status(TODAY) == "rest":
            mood, line = "happy", "오늘은 쉬는 날이에요. 푹 쉬어요!"
        stk = streak_days()
        fire = (f"<div class='streak'>{flame_svg(stk)}<div><b>{stk}일 연속</b><br>계획 달성 중</div></div>"
                if stk >= 1 else "")
        legend = "".join(                              # [추가] 표정 도장 설명
            f"<span class='lg-face{' on' if m == mood else ''}'>{face_svg(m, 20)}{txt}</span>"
            for m, txt in (("happy", "오늘 다 했어요"), ("meh", "진행 중"), ("worry", "밀린 일 있음")))
        st.markdown(f"<div class='hero'>{face_svg(mood)}<div class='hero-txt'><div class='pg-title' style='margin:0'>"
                    f"오늘 할 일</div><div class='pg-sub' style='margin:0'>{line} · {sub}</div>"
                    f"<div class='face-legend'>{legend}</div></div>{fire}</div>",
                    unsafe_allow_html=True)
    else:
        page_title("오늘 할 일", sub)
    if not stats:
        empty_state()
    else:
        total = sum(s["total"] for s in stats)
        done = sum(s["done"] for s in stats)
        pct = round(done / total * 100) if total else 0
        today_done = int((today_rows["is_completed"] == "Y").sum())
        nearest = min(stats, key=lambda s: s["days_left"] if s["days_left"] >= 0 else 999)
        st.markdown(f"""<div class='stats'>
<div class='stat'><div class='lb'>할 일</div><div class='num'>{today_done}<span style='font-size:1.1rem'> / {len(today_rows)}</span></div>
<div class='sm'>완료한 할 일</div></div>
<div class='stat'><div class='lb'>전체 진도</div><div class='num'>{pct}%</div><div class='bar'><i style='width:{pct}%'></i></div></div>
<div class='stat'><div class='lb'>가장 가까운 일정</div><div class='num acc'>D-{max(nearest['days_left'], 0)}</div>
<div class='sm'><span class='dot' style='background:{color_of(nearest['subject'])}'></span> {nearest['subject']}</div></div>
</div>""", unsafe_allow_html=True)

        if day_status(TODAY) == "rest":                              # [추가] 쉬는 날이면 눈에 띄는 안내 상자
            st.markdown("<div class='note-box' style='background:#E6F7F1;color:#145C47;margin:0 0 .6rem 0;"
                        "border:1.5px solid #9FDCC7;font-size:1.02rem'><b>오늘은 쉬는 날이에요</b><br>"
                        "쉬는 날 쿠폰 1장을 썼어요. 오늘 할 일은 남은 날로 옮겼고, 연속 기록은 그대로 이어져요. "
                        "달력에는 '쉬는 날'로 남아요.</div>", unsafe_allow_html=True)

        DAILY_LIMIT = 3                                # [추가] 9주차 Should 10: 하루 할 일이 이보다 많으면 경고
        ahead = log[(log["is_completed"] != "Y") & (log["plan_date"] >= TODAY.isoformat())
                    & (log["plan_date"] <= (TODAY + timedelta(days=14)).isoformat())]
        busy = ahead.groupby("plan_date").size()
        busy = busy[busy > DAILY_LIMIT]
        if not busy.empty:
            days_txt = ", ".join(f"{date.fromisoformat(d).month}/{date.fromisoformat(d).day}"
                                 f"({WEEKDAYS[date.fromisoformat(d).weekday()]}) {n}개" for d, n in busy.items())
            st.markdown(f"<div class='warn-box'><b>빠듯한 날이 있어요</b> · {days_txt}<br>"
                        f"하루 {DAILY_LIMIT}개가 넘어요. 시험이 가까운 과목은 그대로 두고, 먼 과목을 여유 있는 날로 미룰 수 있어요.</div>",
                        unsafe_allow_html=True)
            if st.button("시험 먼 과목 미루기", key="prioritize"):   # [추가] 9주차 Should 12: 가까운 시험 우선
                ends = {sub: end_of(sub) for sub in exam_of}
                new_log, moved = planner.prioritize(log, ends, DAILY_LIMIT)
                if moved:
                    storage.save_log(new_log)
                    detail = " / ".join(f"{m[1]} {m[2].month}/{m[2].day}→{m[3].month}/{m[3].day}" for m in moved)
                    storage.add_ai_log(datetime.now().strftime("%Y-%m-%d %H:%M"), "전체",
                                       f"빠듯한 날 정리: {len(moved)}개를 미룸", detail, "승인")
                    st.toast(f"시험이 먼 과목 할 일 {len(moved)}개를 여유 있는 날로 옮겼어요.")
                    st.rerun()
                else:
                    st.toast("옮길 수 있는 여유 있는 날이 없어요.")
        for s_ in stats:                               # [추가] 자동으로 복습 계획이 들어간 과목 안내
            finals = log[(log["subject"] == s_["subject"]) & (log["chapter_title"] == FINAL_CHECK)]
            if not finals.empty and s_["days_left"] > 0 and (finals["is_completed"] != "Y").all():
                note(f"<b>{s_['subject']}</b> 목차를 모두 끝내서 시험까지 남은 날은 복습으로 채워 뒀어요. "
                        "이해도가 낮았던 목차부터예요.")
        suggestion_cards()

        todo_today = today_rows[today_rows["is_completed"] != "Y"]
        if not todo_today.empty and day_status(TODAY) != "rest":     # [수정] 오늘 쉬기 버튼은 항상 보이게
            cp = coupons_left()
            need = 10 - total_smiles() % 10
            r1, r2 = st.columns([4, 1.4], vertical_alignment="center")
            if cp:
                msg = (f"쉬는 날 쿠폰이 <b>{cp}장</b> 있어요. 쓰면 오늘 할 일 {len(todo_today)}개가 남은 날로 옮겨지고, "
                       "오늘은 실패가 아니라 쉬는 날로 남아요. 연속 기록도 안 끊겨요.")
            else:
                msg = (f"오늘 쉬려면 쉬는 날 쿠폰이 필요해요. 스마일 <b>{need}개</b>를 더 모으면 "
                       "도장판 한 판이 완성돼서 쿠폰 1장을 받아요.")
            r1.markdown(f"<div class='note-box' style='background:#FFF6D6;color:#4A3A00;margin:0'>{msg}</div>",
                        unsafe_allow_html=True)
            if r2.button("오늘 쉬기", key="use_coupon", type="primary" if cp else "secondary",
                         disabled=not cp, use_container_width=True, help=None if cp else "쿠폰이 있어야 쓸 수 있어요"):
                storage.save_log(planner.push_today(log, {sub: end_of(sub) for sub in exam_of}))
                storage.add_rest_used(TODAY.isoformat())
                storage.add_ai_log(datetime.now().strftime("%Y-%m-%d %H:%M"), "전체", "쉬는 날 쿠폰 사용",
                                   f"오늘 할 일 {len(todo_today)}개를 남은 날로 옮김", "승인", "rest|" + TODAY.isoformat())
                st.toast("오늘은 쉬는 날! 할 일은 남은 날로 옮겼어요.")
                st.rerun()
        if not overdue_rows.empty:
            section_title("밀린 일", "warn", len(overdue_rows))
            for idx, row in overdue_rows.sort_values("plan_date").iterrows():
                task_card(idx, row, overdue=True)
        section_title("할 일", count=len(today_rows))
        if today_rows.empty:
            future = log[(log["is_completed"] != "Y") & (log["plan_date"] > TODAY.isoformat())]
            nxt = future["plan_date"].min() if not future.empty else None
            note("오늘 배정된 목차가 없어요." + (f" 다음 공부일은 {nxt}이에요." if nxt else " 모든 목차를 끝냈어요!"))
        elif (today_rows["is_completed"] == "Y").all():  # [추가] 오늘 계획을 다 지키면 스마일
            st.markdown(f"<div class='viz stk-sum'>{STICKER}<div><div class='stk-big'>오늘 계획 완료!</div>"
                        "<div class='stk-sub'>스마일을 받았어요. 내 계획 달력에서 모아 볼 수 있어요.</div></div></div>",
                        unsafe_allow_html=True)
        for idx, row in today_rows.iterrows():
            task_card(idx, row, overdue=False)

        with st.expander("학습 요약 보기"):
            for line in report.summary_lines(stats):
                st.write("• " + line)


# ==================== 내 계획 — 과목별 일정표 ====================
elif menu == "내 계획":
    page_title("내 계획")
    if not stats:
        empty_state()
    else:
        export = log.assign(종류=log["subject"].map(kind_of)).rename(columns={
            "subject": "과목", "plan_date": "날짜", "chapter_title": "할 일", "is_completed": "완료",
            "actual_time": "공부 시간(분)", "understanding": "이해도", "memo": "메모"})[
            ["과목", "종류", "날짜", "할 일", "완료", "공부 시간(분)", "이해도", "메모"]].sort_values(["날짜", "과목"])
        try:                                           # [추가] 9주차 Could 15: 계획표를 엑셀로 내보내기
            import io
            buf = io.BytesIO()
            export.to_excel(buf, index=False, sheet_name="학습 계획")
            data, fname, mime = buf.getvalue(), "학습계획.xlsx", \
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        except Exception:                              # 엑셀 라이브러리가 없으면 엑셀에서 열리는 CSV 로
            data, fname, mime = export.to_csv(index=False).encode("utf-8-sig"), "학습계획.csv", "text/csv"
        st.download_button("엑셀로 내보내기", data, file_name=fname, mime=mime, key="export_plan")
        view = st.radio("보기", ["달력", "과목별 목록"], horizontal=True, key="plan_view",
                        label_visibility="collapsed")
        if view == "달력":                                 # [추가] 월별 달력으로 한눈에
            first = st.session_state.get("cal_month", TODAY.replace(day=1))
            b1, b2, b3, _ = st.columns([0.6, 2.2, 0.6, 3], vertical_alignment="center")
            if b1.button("‹", key="cal_prev", use_container_width=True):
                first = month_shift(first, -1)
            if b3.button("›", key="cal_next", use_container_width=True):
                first = month_shift(first, 1)
            st.session_state["cal_month"] = first
            b2.markdown(f"<div style='text-align:center;font-size:1.25rem;font-weight:700'>"
                        f"{first.year}년 {first.month}월</div>", unsafe_allow_html=True)
            stars, planned, rate, streak = month_summary(first)
            st.markdown(
                f"<div class='viz stk-sum'>{STICKER}<div><div class='stk-big'>이번 달 스마일 {stars}개</div>"
                f"<div class='stk-sub'>계획 있던 {planned}일 중 {stars}일 다 지켰어요 · {rate}%"
                + (f" · {streak}일 연속" if streak >= 2 else "") + "</div></div>"
                f"<div class='pr-bar stk-bar'><i style='width:{max(rate, 2)}%;background:#E5484D'></i></div></div>",
                unsafe_allow_html=True)
            st.markdown(stamp_card_html(), unsafe_allow_html=True)       # [추가] 도장판
            if LIVE:                                      # [추가] 다 채우면 받을 내 보상
                st.text_input("다 채우면 나에게 줄 보상", value=storage.load_reward(), key="reward_in",
                              placeholder="예: 치킨 먹기, 영화 보기", max_chars=30,
                              on_change=lambda: storage.save_reward(st.session_state["reward_in"]))
            st.markdown(calendar_html(first), unsafe_allow_html=True)
            st.caption("그날 계획을 다 지키면 스마일이 붙어요. 못 지킨 지난 날은 연한 빨강이에요. "
                       "칸에 마우스를 올리면 그날 할 일이 모두 보여요.")
        else:
            names = [s["subject"] for s in stats]
            if st.session_state.get("plan_subject") not in names:
                st.session_state["plan_subject"] = names[0]
            subject = st.radio("과목", names, horizontal=True, key="plan_subject")
            s = next(x for x in stats if x["subject"] == subject)
            st.progress(s["progress"] / 100,
                        text=f"진도율 {s['progress']}% ({s['done']}/{s['total']} {'단계' if s['kind'] == '과제' else '목차'}) · "
                             f"{'마감' if s['kind'] == '과제' else '시험'} {exam_of[subject]} (D-{max(s['days_left'], 0)})")
            show_table(pd.DataFrame(report.schedule_table(log, subject, TODAY.isoformat())), highlight_today=True)
            st.caption("상태: 완료 · 진행 중 · 밀림 · 예정 — 밀린 목차는 홈 화면에서 다시 나눌 수 있어요")
            with st.expander("과목 삭제"):
                if st.button(f"'{subject}' 과목과 기록 모두 삭제", key="del_subject"):   # [수정] 빨간 위험 버튼
                    storage.delete_subject(subject)
                    st.rerun()


# ==================== 과목·과제 추가 — input → planner → storage ====================
elif menu == "과목·과제 추가":
    page_title("과목 · 과제 추가")
    st.caption("시험은 목차를 시험 전날까지, 과제는 단계를 마감일까지 하루에 할 만큼 나눠 드려요.")
    new = input_form.subject_form()
    if new:
        end = new["exam"] + timedelta(days=1) if new["kind"] == "과제" else new["exam"]
        rest = {int(x) for x in new["rest"].split(",") if x}
        planner.REST[new["subject"]] = rest
        if new.get("pages"):                           # [추가] 쪽수로 나누기
            plan = planner.make_plan_pages(new["subject"], new["chapters"], new["pages"], new["start"], end,
                                           new.get("starts"))
        else:
            plan = planner.make_plan(new["subject"], new["chapters"], new["start"], end)
        storage.save_subject(new["subject"], new["start"], new["exam"], plan, new["kind"], new["rest"])
        for k in ("page_df", "page_ver"):              # 다음 과목을 위해 쪽수 표 비우기
            st.session_state.pop(k, None)
        days = len(planner.study_days(new["start"], end, rest))
        unit = "단계" if new["kind"] == "과제" else "목차"
        if new.get("pages"):
            per = -(-sum(new["pages"]) // max(days, 1))
            note(f"'{new['subject']}' 전체 {sum(new['pages'])}쪽을 {days}일 동안 하루 약 {per}쪽씩 나눠 저장했어요."
                 + (f" {new['page_note']}" if new.get("page_note") else ""))
        else:
            note(f"'{new['subject']}' {unit} {len(plan)}개를 {days}일에 나눠 저장했어요.")
        show_table(plan[["plan_date", "chapter_title"]].rename(columns={"plan_date": "날짜", "chapter_title": unit}))
        st.button("홈으로 가기", type="primary", on_click=go, args=("홈",))


# ==================== 주간 리포트 — tracker → report ====================
elif menu == "주간 리포트":
    page_title("주간 리포트")
    if not stats:
        empty_state()
    else:
        wk = st.session_state.get("week_off", 0)       # [추가] 월요일 기준 한 주씩 넘겨 보기
        w_name, w_range = report.week_label(TODAY, wk)
        w1, w2, w3, _ = st.columns([0.6, 3.4, 0.6, 2.4], vertical_alignment="center")
        if w1.button("‹", key="wk_prev", use_container_width=True, help="이전 주"):
            st.session_state["week_off"] = wk - 1
            st.rerun()
        w2.markdown(f"<div style='text-align:center;font-size:1.15rem;font-weight:700'>{w_name} "
                    f"<span style='font-weight:500;font-size:.95rem;opacity:.7'>{w_range}</span></div>",
                    unsafe_allow_html=True)
        if w3.button("›", key="wk_next", use_container_width=True, disabled=wk >= 0, help="다음 주"):
            st.session_state["week_off"] = wk + 1
            st.rerun()
        week_min = report.week_minutes(log, TODAY, wk)

        section_title(f"{w_name} 피드백")
        with st.container(border=True):
            for m in report.weekly_feedback(log, stats, TODAY, wk):
                st.write("▶ " + m)
        c1, c2 = st.columns(2)
        with c1:
            section_title("과목별 진도 (지금까지)")
            st.markdown(progress_html(stats), unsafe_allow_html=True)
            section_title(f"과목별 학습 시간 ({w_name})")
            st.markdown(time_bars_html(stats, week_min), unsafe_allow_html=True)
        with c2:
            section_title(f"날짜별 계획 · 완료 ({w_name})")
            st.markdown(daily_html(log, report.week_range(TODAY, wk)[0]), unsafe_allow_html=True)
            section_title("복습 효과 · 이해도 변화")      # [추가] 복습 전후 이해도
            effect = review_effect()
            if effect:
                st.markdown(review_effect_html(effect), unsafe_allow_html=True)
            else:
                note("아직 복습을 끝낸 목차가 없어요. 복습을 기록하면 이해도가 얼마나 올랐는지 여기 보여요.")
            section_title("과목별 요약")
            table = pd.DataFrame([{
                "과목": s["subject"], "진도율": f"{s['progress']}%", "밀린 목차": len(s["overdue"]),
                f"{w_name} 학습": report.fmt_minutes(int(week_min.get(s["subject"], 0))),
                "총 학습 시간": report.fmt_minutes(s["minutes"]),
                "평균 이해도": s["avg_understanding"] if s["avg_understanding"] is not None else "-",
            } for s in stats])
            show_table(table)
        with st.expander("제안 승인 · 거절 기록"):
            ai_log = storage.load_ai_log()
            if ai_log.empty:
                st.write("아직 기록이 없습니다.")
            else:
                show_table(ai_log.rename(columns={"time": "시각", "subject": "과목", "suggestion": "제안",
                                                  "evidence": "근거", "decision": "결정"}))


# ---------- python app.py 로 실행하면 streamlit 을 대신 켜 준다 ----------
if __name__ == "__main__" and not st.runtime.exists():
    PORT = 8501
    threading.Timer(3, lambda: webbrowser.open(f"http://localhost:{PORT}")).start()
    subprocess.run(
        [
            sys.executable, "-m", "streamlit", "run", __file__,
            "--server.port", str(PORT),
            "--server.headless", "true",
            "--server.runOnSave", "true",
            "--browser.gatherUsageStats", "false",
        ]
    )
    sys.exit()
