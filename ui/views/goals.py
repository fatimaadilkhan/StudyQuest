"""
goals.py  -  "Quest Map": the goal tracker. Each goal is a quest card with
progress, deadline, planned vs actual hours, and buttons to update it.
"""
from datetime import date, timedelta

import streamlit as st

from ui import ai_bridge, config, game, theme
from ui import database as db
from ui.theme import esc, html


# ---- button callbacks (they run before the page redraws) ----
def _plus_unit(goal_id):
    db.add_units(goal_id, 1)
    st.session_state["flash"] = "+1 unit done. Nice!"


def _finish(goal_id):
    db.complete_goal(goal_id)
    st.session_state["flash"] = "Quest complete! You are unstoppable!"
    st.session_state["celebrate"] = True


def _ask_delete(goal_id, yes):
    st.session_state[f"del_{goal_id}"] = yes


def _delete(goal_id):
    db.delete_goal(goal_id)
    st.session_state.pop(f"del_{goal_id}", None)
    st.session_state["flash"] = "Quest deleted."


def _goal_card(g, goals, sessions, stage, is_boss):
    days = (date.fromisoformat(g["deadline"]) - date.today()).days
    actual_h = sum(s["minutes"] for s in sessions if s["goal_id"] == g["id"]) / 60
    smart_h = ai_bridge.calibrated_hours(g, goals, sessions)
    if g["completed"]:
        status = theme.pill("Completed ✅", "green")
    elif days < 0:
        status = theme.pill(f"{-days} days overdue", "red")
    elif days <= 3:
        status = theme.pill(f"Due in {days} days", "red")
    else:
        status = theme.pill(f"Due in {days} days", "blue")
    boss = theme.pill("👹 BOSS", "red") if is_boss else ""
    icon = config.TASK_ICONS.get(g["task_type"], "📘")
    label = f"{g['units_done']} / {g['units_total']} {g['unit_label']}"
    html(f'<div class="sq-card {"done" if g["completed"] else ""}">'
         f'<div class="sq-row"><div style="font-size:38px">{icon}</div><div style="flex:1">'
         f'<div class="sq-muted">STAGE {stage} · {esc(g["task_type"])}</div><h4>{esc(g["title"])}</h4>'
         f'<div>{status}{boss}</div>'
         f'{theme.bar(g["units_done"], g["units_total"], "green", "Progress", label)}'
         f'<div class="sq-muted" style="margin-top:8px">⏱️ You planned <b>{g["est_hours"]:.1f}h</b> · '
         f'StudyQuest estimate <b>{smart_h:.1f}h</b> · Studied so far <b>{actual_h:.1f}h</b></div>'
         f'</div></div></div>')
    if g["completed"]:
        return
    c1, c2, c3 = st.columns(3)
    c1.button("➕ +1 unit", key=f"plus_{g['id']}", on_click=_plus_unit, args=(g["id"],))
    c2.button("🏁 Complete", key=f"fin_{g['id']}", on_click=_finish, args=(g["id"],))
    if st.session_state.get(f"del_{g['id']}"):
        c3.button("⚠️ Sure? Delete", key=f"del_yes_{g['id']}", type="primary", on_click=_delete, args=(g["id"],))
        c3.button("Keep it", key=f"del_no_{g['id']}", on_click=_ask_delete, args=(g["id"], False))
    else:
        c3.button("🗑️ Delete", key=f"del_{g['id']}_btn", on_click=_ask_delete, args=(g["id"], True))


def _tree(p):
    """Skill-tree view: one branch per type of work, one leaf per quest."""
    goals = p["goals"]
    if not goals:
        theme.speech("Your tree grows when you add quests. Plant your first one!", "🧙")
        return
    branches = ""
    for task_type in config.TASK_TYPES:
        group = [g for g in goals if g["task_type"] == task_type]
        if not group:
            continue
        done_units = sum(g["units_done"] for g in group)
        total_units = sum(g["units_total"] for g in group)
        pct = 100 * done_units / max(1, total_units)
        leaves = ""
        for g in group:
            state = "done" if g["completed"] else "active" if g["units_done"] > 0 else ""
            mark = "✅" if g["completed"] else "🌱" if g["units_done"] > 0 else "🌰"
            leaves += (f'<div class="sq-leaf {state}">{mark} {esc(g["title"])}'
                       f'{theme.bar(g["units_done"], g["units_total"], "green", "", "%d/%d" % (g["units_done"], g["units_total"]))}</div>')
        branches += (f'<div class="sq-branch"><div class="sq-bhead">{config.TASK_ICONS[task_type]} {esc(task_type)}'
                     f'<br>{pct:.0f}% grown</div>{leaves}</div>')
    finished = sum(1 for g in goals if g["completed"])
    html(f'<div class="sq-tree"><div class="sq-root">🎓 {esc(p["name"])}\'s Skill Tree</div><div class="sq-stem"></div>'
         f'<div class="sq-branches">{branches}</div></div>')
    theme.speech(f"{finished} of {len(goals)} quests fully grown. 🌰 = not started, 🌱 = growing, ✅ = done!", "🧙")


def _new_quest_form():
    with st.form("new_quest", clear_on_submit=True):
        st.markdown("**Create a new quest**")
        title = st.text_input("Quest name", placeholder="e.g. Operating Systems notes")
        c1, c2 = st.columns(2)
        task_type = c1.selectbox("Type of work", config.TASK_TYPES)
        unit_label = c2.text_input("What is one unit?", value="chapters")
        c3, c4, c5 = st.columns(3)
        units = c3.number_input("How many units?", min_value=1, max_value=500, value=5, step=1)
        hours = c4.number_input("Your time estimate (hours)", min_value=0.5, max_value=500.0, value=10.0, step=0.5)
        deadline = c5.date_input("Deadline", value=date.today() + timedelta(days=14), min_value=date.today())
        go = st.form_submit_button("🚀 Start this quest!", type="primary")
    if go:
        if not title.strip():
            st.warning("Give your quest a name first!")
            return
        db.add_goal(title, task_type, units, unit_label, deadline, hours)
        st.session_state["flash"] = f"New quest accepted: {title.strip()}"
        st.session_state["celebrate"] = True
        st.rerun()


def render():
    p = game.load_player()
    theme.hero("Quest Map", "Every goal is a level. Clear them before the deadline!", "🗺️")
    tab_map, tab_tree, tab_new = st.tabs(["🗺️ My Quests", "🌳 Goal Tree", "➕ New Quest"])
    with tab_map:
        goals, sessions = p["goals"], p["sessions"]
        if not goals:
            theme.speech("Your map is empty. Open the 'New Quest' tab and add your first goal!", "🧙")
        first_active = next((g["id"] for g in goals if not g["completed"]), None)
        for i, g in enumerate(goals, start=1):
            near = (date.fromisoformat(g["deadline"]) - date.today()).days <= 7
            _goal_card(g, goals, sessions, i, g["id"] == first_active and near)
    with tab_tree:
        _tree(p)
    with tab_new:
        _new_quest_form()
