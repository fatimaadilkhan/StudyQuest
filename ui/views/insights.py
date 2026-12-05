"""
insights.py  -  "Coach Insights": plain-language findings plus pixel charts of
what works for THIS student (time of day, session length, method) and how
long tasks really take compared with the plan.
"""
import streamlit as st

from ui import ai_bridge, game, theme
from ui.theme import esc, html


def _average_by(sessions, key_fn, order):
    groups = {}
    for s in sessions:
        groups.setdefault(key_fn(s), []).append(s["score"])
    return [(k, sum(groups[k]) / len(groups[k]), len(groups[k])) for k in order if k in groups]


def _bars(rows, tone):
    return "".join(theme.bar(avg, 100, tone, name, f"{avg:.0f}/100 · {n} sessions") for name, avg, n in rows)


def render():
    p = game.load_player()
    theme.hero("Coach Insights", "What really works for YOU, found by the AI coach.", "💡")
    sessions = p["sessions"]
    if not sessions:
        theme.speech("I need data first! Finish a few sessions in the Study Arena, or load the demo "
                     "adventure in Hero Camp.", "🦉")
        st.button("⚔️ Go to Study Arena", key="ins_arena", type="primary", on_click=theme.go_to, args=("arena",))
        return

    theme.section("🦉 Coach says")
    for line in ai_bridge.get_insights(sessions, p["goals"]):
        theme.speech(line, "🦉")

    rec = ai_bridge.recommend_slot(sessions)
    h = rec["hour"]
    html(theme.panel("Coach's pick for your next session",
                     f'<p><b>{esc(rec["method"])}</b> · <b>{int(rec["length"])} min</b> · around '
                     f'<b>{(h % 12) or 12} {"AM" if h < 12 else "PM"}</b></p>'
                     f'<div class="sq-muted">{esc(rec["reason"])}</div>', "purple"))

    theme.section("📈 Your last sessions")
    last = sessions[-10:]
    html(theme.panel("Fruitfulness score per session",
                     theme.column_chart([(f"#{i}", s["score"]) for i, s in enumerate(last, 1)], "purple"), "purple"))

    c1, c2, c3 = st.columns(3)
    with c1:
        rows = _average_by(sessions, lambda s: ai_bridge.bucket_hour(ai_bridge.session_hour(s)), ai_bridge.HOUR_BUCKETS)
        html(theme.panel("Time of day", _bars(rows, "blue"), "blue"))
    with c2:
        rows = _average_by(sessions, lambda s: ai_bridge.bucket_length(s["minutes"]), ai_bridge.LENGTH_BUCKETS)
        html(theme.panel("Session length", _bars(rows, "orange"), "gold"))
    with c3:
        methods = sorted({s["method"] for s in sessions})
        rows = _average_by(sessions, lambda s: s["method"], methods)
        html(theme.panel("Study method", _bars(rows, "green"), "green"))

    theme.section("⏱️ Planned vs real time")
    table = ai_bridge.calibration_table(p["goals"], sessions)
    if not table:
        theme.speech("Complete some units so I can compare your estimates with reality.", "🦉")
    body = ""
    for row in table:
        verdict = (f"takes {(row['ratio'] - 1) * 100:.0f}% longer than planned" if row["ratio"] > 1.05
                   else "is faster than planned" if row["ratio"] < 0.95 else "matches your plan")
        body += theme.bar(row["ratio"], 2, "red" if row["ratio"] > 1.15 else "green",
                          f"{row['task_type']} {verdict}", f"x{row['ratio']:.2f}")
    if body:
        html(theme.panel("Your time-estimate calibration", body, "red"))
