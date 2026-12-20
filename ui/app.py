"""
app.py  -  the front door of StudyQuest.

Run it from the StudyQuest folder with:

    streamlit run ui/app.py

What this file does:
  1. sets up the page and the game theme,
  2. draws the wooden sidebar (player card + menu),
  3. shows the page the student picked,
  4. plays celebrations (balloons / toast) requested by the pages.
"""
import sys
import traceback
from datetime import date
from pathlib import Path

# Make `import ui...` and `import ai_core` work no matter where Streamlit starts.
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st  # noqa: E402

st.set_page_config(page_title="StudyQuest", page_icon="🎮", layout="wide",
                   initial_sidebar_state="expanded")

from ui import database as db, game, theme  # noqa: E402
from ui.theme import esc, html  # noqa: E402
from ui.views import (camp, chat, dashboard, goals, insights, planner,  # noqa: E402
                      session, trophies)

# (page key, icon, menu text, function that draws the page)
PAGES = [
    ("home", "🏠", "Home Base", dashboard.render),
    ("quests", "🗺️", "Quest Map", goals.render),
    ("arena", "⚔️", "Study Arena", session.render),
    ("plan", "📅", "Weekly Plan", planner.render),
    ("insights", "💡", "Coach Insights", insights.render),
    ("trophies", "🏆", "Trophy Room", trophies.render),
    ("chat", "💬", "Guild Chat", chat.render),
    ("camp", "⚙️", "Hero Camp", camp.render),
]

TIPS = [
    "Short, focused sessions earn more XP than long, distracted ones.",
    "Check in honestly. Honest scores make smarter plans.",
    "Claim your daily quests for bonus XP!",
    "Missed a day? Hit Replan and the coach rebuilds your week.",
    "Streaks grow one day at a time. Just start!",
]


def render_sidebar(player):
    """Player card + menu buttons."""
    with st.sidebar:
        span = max(1, player["level_next"] - player["level_start"])
        got = player["total_xp"] - player["level_start"]
        html(
            f'<div class="sq-player"><div class="sq-avatar">{player["avatar"]}</div>'
            f'<div class="sq-pname">{esc(player["name"])}</div>'
            f'<div class="sq-ptitle2">Lv {player["level"]} · {esc(player["title"])}</div>'
            f'{theme.bar(got, span, "gold", "XP", f"{got}/{span}")}'
            f'<div style="margin-top:8px;font-weight:700">🔥 {player["streak"]}-day streak</div></div>'
        )
        current = st.session_state.get("page", "home")
        for key, icon, label, _ in PAGES:
            st.button(f"{icon}  {label}", key=f"nav_{key}", on_click=theme.go_to, args=(key,), use_container_width=True,
                      type="primary" if key == current else "secondary")
        tip = TIPS[date.today().toordinal() % len(TIPS)]
        html(f'<div style="margin-top:18px;color:#fff3d1;font-size:15px">💡 <b>Tip:</b> {esc(tip)}</div>')


def main():
    db.init_db()
    theme.inject_css()
    if "page" not in st.session_state:
        st.session_state["page"] = "home"

    render_sidebar(game.load_player())

    draw = {key: fn for key, _, _, fn in PAGES}[st.session_state["page"]]
    try:
        draw()
    except Exception:  # show a friendly message instead of a scary red wall
        theme.html(theme.panel("Oops! A monster ate the page", "<p>Something went wrong on this page. "
                               "Try another page, or tell Abeer what you clicked.</p>", "red"))
        with st.expander("Technical details (for the team)"):
            st.code(traceback.format_exc())

    # Celebrations requested by buttons/forms on the page that just ran.
    message = st.session_state.pop("flash", None)
    if message:
        st.toast(message, icon="🎉")
    if st.session_state.pop("celebrate", False):
        st.balloons()


main()