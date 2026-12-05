"""
planner.py  -  "Weekly Plan": free-time settings, the timetable (built by
a reason for every block, and the Replan button.
"""
import json
from datetime import date, timedelta

import streamlit as st

from ui import config, game, theme
from ui import database as db
from ui.theme import esc, html


def _replan():
    n = game.replan_week()
    st.session_state["flash"] = f"New plan ready: {n} study blocks!"
    st.session_state["celebrate"] = True


def _done(block_id):
    db.set_block_done(block_id, True)
    st.session_state["flash"] = "Block checked off. Great job!"


def _availability_form():
    hours = game.get_availability()
    with st.expander("🕒 My free study hours per day"):
        with st.form("availability"):
            cols = st.columns(7)
            new = [cols[i].number_input(config.DAY_NAMES[i], min_value=0.0, max_value=12.0,
                                        value=float(hours[i]), step=0.5) for i in range(7)]
            if st.form_submit_button("💾 Save my free time", type="primary"):
                db.set_profile(availability=json.dumps(new))
                st.session_state["flash"] = "Free time saved. Now hit Replan!"
                st.rerun()


def render():
    p = game.load_player()
    theme.hero("Weekly Plan", "Your timetable, built around deadlines and your best habits.", "📅")
    active = [g for g in p["goals"] if not g["completed"]]
    if not active:
        theme.speech("Add an active quest first, then I can plan your week!", "🧙")
        st.button("🗺️ Go to Quest Map", key="plan_to_map", type="primary", on_click=theme.go_to, args=("quests",))
        return

    _availability_form()
    plan = db.get_plan()
    today = date.today().isoformat()
    missed = [b for b in plan if b["day"] < today and not b["done"]]
    if missed:
        theme.speech(f"You missed {len(missed)} block(s). No stress, press Replan and I will fix your week!", "🦉")
    st.button("🪄 BUILD / REPLAN MY WEEK", key="plan_replan", type="primary", on_click=_replan)

    if not plan:
        theme.speech("No plan yet. Press the big button and I will build one!", "🦉")
        return

    days = sorted({b["day"] for b in plan})
    # overview cards
    cards = ""
    for d in days:
        blocks = [b for b in plan if b["day"] == d]
        dt = date.fromisoformat(d)
        total = sum(b["minutes"] for b in blocks)
        cards += (f'<div class="sq-card {"ready" if d == today else ""}" style="text-align:center">'
                  f'<h4>{config.DAY_NAMES[dt.weekday()]} {dt.day}</h4>'
                  f'<div style="font-size:28px">{"⭐" if d == today else "📘"}</div>'
                  f'<div class="sq-muted">{len(blocks)} blocks · {total} min</div></div>')
    html(f'<div class="sq-grid">{cards}</div>')

    labels = [("⭐ " if d == today else "") + f"{config.DAY_NAMES[date.fromisoformat(d).weekday()]} "
              f"{date.fromisoformat(d).day}" for d in days]
    for tab, d in zip(st.tabs(labels), days):
        with tab:
            for b in [x for x in plan if x["day"] == d]:
                icon = config.TASK_ICONS.get(b.get("task_type"), "📘")
                end = b["start_min"] + b["minutes"]
                state = theme.pill("Done ✅", "green") if b["done"] else theme.pill("To do", "blue")
                html(f'<div class="sq-card {"done" if b["done"] else ""}"><div class="sq-row">'
                     f'<div style="font-size:34px">{icon}</div><div style="flex:1">'
                     f'<h4>{esc(b.get("goal_title") or "Free study")}</h4>'
                     f'<div class="sq-muted">{game.fmt_clock(b["start_min"])} to {game.fmt_clock(end)} '
                     f'· {b["minutes"]} min</div><div class="sq-muted">💡 {esc(b["reason"])}</div></div>'
                     f'<div>{state}</div></div></div>')
                if not b["done"]:
                    st.button("✅ Mark done", key=f"blk_{b['id']}", on_click=_done, args=(b["id"],))
