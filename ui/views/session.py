"""
session.py  -  "Study Arena": the session logger.

Flow (stored in st.session_state["arena_stage"]):
    setup  ->  running (live timer)  ->  checkin (10-second form)  ->  result (XP!)
"""
import time
from datetime import datetime

import streamlit as st

from ui import ai_bridge, config, game, theme
from ui.theme import esc, html

CHEERS = ["Stay in the zone!", "You are doing great!", "Phone away. Eyes on the prize!",
          "Every minute is XP!", "Deep breath, keep going!", "Almost there, hero!"]


# ---- callbacks ----
def _start():
    goal_id = st.session_state.get("arena_goal")
    if goal_id is None:
        return
    st.session_state["arena"] = {
        "goal_id": goal_id, "method": st.session_state.get("arena_method", config.METHODS[0]),
        "minutes": st.session_state.get("arena_len", 25), "start": time.time()}
    st.session_state["arena_stage"] = "running"


def _finish():
    a = st.session_state["arena"]
    a["done_min"] = round((time.time() - a["start"]) / 60, 1)
    st.session_state["arena_stage"] = "checkin"


def _reset():
    st.session_state["arena_stage"] = "setup"


# ---- screens ----
def _setup(p, active, rec):
    titles = {g["id"]: g["title"] for g in active}
    methods = config.METHODS
    default_method = methods.index(rec["method"]) if rec["method"] in methods else 0
    default_len = int(max(5, min(120, round(rec["length"] / 5) * 5)))

    html(theme.panel("Coach's tip", f'<p>Try <b>{esc(rec["method"])}</b> for about '
                     f'<b>{int(rec["length"])} min</b>.</p><div class="sq-muted">{esc(rec["reason"])}</div>', "purple"))
    if st.session_state.get("arena_goal") not in titles:      # quest was deleted/finished
        st.session_state.pop("arena_goal", None)
    html('<div class="sq-ptitle">Choose your mission</div>')
    st.selectbox("Quest", list(titles), key="arena_goal", format_func=lambda gid: titles[gid])
    c1, c2 = st.columns(2)
    c1.selectbox("Study method", methods, index=default_method, key="arena_method")
    c2.slider("Session length (minutes)", 5, 120, default_len, step=5, key="arena_len")
    st.button("⚔️ START THE TIMER!", key="arena_start", type="primary", on_click=_start)

    with st.expander("📝 I already studied. Log a past session"):
        with st.form("manual_log", clear_on_submit=True):
            m_goal = st.selectbox("Quest", list(titles), format_func=lambda gid: titles[gid])
            m1, m2 = st.columns(2)
            m_method = m1.selectbox("Method", methods)
            m_min = m2.number_input("Minutes studied", min_value=1, max_value=600, value=45)
            m3, m4, m5, m6 = st.columns(4)
            m_units = m3.number_input("Units done", min_value=0, max_value=100, value=1)
            m_focus = m4.slider("Focus", 1, 5, 3)
            m_dist = m5.slider("Distractions", 0, 10, 1)
            m_energy = m6.slider("Energy", 1, 5, 3)
            if st.form_submit_button("💾 Save session", type="primary"):
                st.session_state["arena_result"] = game.record_session(
                    m_goal, m_min, m_units, m_focus, m_dist, m_energy, m_method)
                st.session_state["arena_stage"] = "result"
                st.session_state["celebrate"] = True
                st.rerun()


def _clock():
    """Redraws every second (see st.fragment below). No page reload needed."""
    a = st.session_state["arena"]
    elapsed = time.time() - a["start"]
    target = a["minutes"] * 60
    left = target - elapsed
    secs = int(abs(left))
    text = f"{secs // 60:02d}:{secs % 60:02d}"
    caption = "TIME LEFT" if left >= 0 else "BONUS TIME! You passed your goal"
    html(f'<div class="sq-clock">{"" if left >= 0 else "+"}{text}<small>{caption}</small></div>')
    html(theme.bar(min(elapsed, target), target, "green" if left >= 0 else "gold", "Progress",
                   f"{min(100, elapsed / target * 100):.0f}%"))
    html(f'<div class="sq-bubble" style="text-align:center;margin-top:14px">{CHEERS[int(elapsed // 60) % len(CHEERS)]}</div>')


def _running(active):
    a = st.session_state["arena"]
    title = next((g["title"] for g in active if g["id"] == a["goal_id"]), "your quest")
    html(theme.panel("Quest in progress", f'<h4>{esc(title)}</h4><div class="sq-muted">{esc(a["method"])} · '
                     f'goal {a["minutes"]} min</div>', "blue"))
    if hasattr(st, "fragment"):
        st.fragment(run_every=1)(_clock)()      # live ticking clock
    else:
        _clock()
        st.caption("Click any button to refresh the clock.")
    c1, c2 = st.columns(2)
    c1.button("🏁 FINISH & CHECK IN", key="arena_finish", type="primary", on_click=_finish)
    c2.button("❌ Abandon", key="arena_abandon", on_click=_reset)


def _checkin(active):
    a = st.session_state["arena"]
    goal = next((g for g in active if g["id"] == a["goal_id"]), None)
    html(theme.panel("10-second check-in", f'<p>You studied for <b>{a["done_min"]:.1f} min</b>. '
                     'Answer honestly. Honest data builds smarter plans!</p>', "gold"))
    with st.form("checkin"):
        label = goal["unit_label"] if goal else "units"
        minutes = st.number_input("Minutes studied (fix it if you forgot to press Finish)",
                                  min_value=0.1, max_value=600.0, value=float(max(a["done_min"], 0.1)), step=1.0)
        units = st.number_input(f"How many {label} did you complete?", min_value=0, max_value=100, value=1)
        focus = st.slider("Focus (1 = scattered, 5 = laser)", 1, 5, 3)
        dist = st.slider("Distractions (phone checks, interruptions)", 0, 10, 1)
        energy = st.slider("Energy (1 = exhausted, 5 = full power)", 1, 5, 3)
        if st.form_submit_button("💎 COLLECT MY XP!", type="primary"):
            started = datetime.fromtimestamp(a["start"]).replace(microsecond=0).isoformat()
            st.session_state["arena_result"] = game.record_session(
                a["goal_id"], minutes, units, focus, dist, energy, a["method"], started,
                planned_minutes=a["minutes"])
            st.session_state["arena_stage"] = "result"
            st.session_state["celebrate"] = True
            st.rerun()


def _result():
    r = st.session_state.get("arena_result")
    if not r:
        _reset()
        return
    html(theme.panel("Session complete!", f'<div class="sq-bigxp">+{r["xp"]} XP</div>'
                     f'<p style="text-align:center">{esc(game.cheer(r["score"]))}</p>'
                     + theme.bar(r["score"], 100, "green" if r["score"] >= 70 else "gold",
                                 "Fruitfulness score", f'{r["score"]:.0f} / 100'), "gold"))
    if r["leveled_up"]:
        html(f'<div class="sq-levelup">LEVEL UP!<br>You are now level {r["level"]} · {esc(game.title_for_level(r["level"]))}</div>')
    for b in r["new_badges"]:
        html(f'<div class="sq-card ready"><div class="sq-row"><div style="font-size:40px">{b["icon"]}</div>'
             f'<div><h4>New badge: {esc(b["title"])}</h4><div class="sq-muted">{esc(b["desc"])}</div></div></div></div>')
    c1, c2 = st.columns(2)
    c1.button("⚔️ Study again", key="arena_again", type="primary", on_click=_reset)
    c2.button("🏠 Back to Home Base", key="arena_home", on_click=theme.go_to, args=("home",))


def render():
    theme.hero("Study Arena", "Start the timer, focus hard, collect your XP!", "⚔️")
    p = game.load_player()
    active = [g for g in p["goals"] if not g["completed"]]
    stage = st.session_state.get("arena_stage", "setup")
    if stage == "result":
        _result()
        return
    if not active:
        theme.speech("You need an active quest first. Create one on the Quest Map!", "🧙")
        st.button("🗺️ Go to Quest Map", key="arena_to_map", type="primary", on_click=theme.go_to, args=("quests",))
        return
    if stage == "running" and "arena" in st.session_state:
        _running(active)
    elif stage == "checkin" and "arena" in st.session_state:
        _checkin(active)
    else:
        _setup(p, active, ai_bridge.recommend_slot(p["sessions"]))
