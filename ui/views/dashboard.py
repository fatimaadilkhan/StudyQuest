"""
dashboard.py  -  "Home Base": the first screen. Greets the player and shows
level, XP, streak, quests, the exam boss, the coach's next move, and a weekly chart.
"""
from datetime import date, datetime

import streamlit as st

from ui import ai_bridge, config, game, theme
from ui.theme import esc, html
from ui.views.trophies import render_quest_list


def _load_demo():
    game.seed_demo_data()
    st.session_state["flash"] = "Demo adventure loaded!"
    st.session_state["celebrate"] = True


def _boss_panel(goals):
    """The nearest deadline becomes the 'exam boss'. Its HP drops as you finish units."""
    active = [g for g in goals if not g["completed"]]
    if not active:
        return theme.panel("👹 Exam Boss", '<div class="sq-muted">No boss yet. Add a quest with a '
                           'deadline and it will appear here!</div>', "red")
    g = active[0]
    days = (date.fromisoformat(g["deadline"]) - date.today()).days
    emoji = "🐉" if days <= 3 else "👹" if days <= 10 else "👾"
    when = "Deadline is TODAY!" if days == 0 else f"{days} days left" if days > 0 else f"{-days} days overdue"
    hp_left = g["units_total"] - g["units_done"]
    hp_text = f"{hp_left} {g['unit_label']} left"
    body = (f'<div class="sq-boss"><div class="e">{emoji}</div><h4>{esc(g["title"])}</h4>'
            f'<div>{theme.pill(when, "red")}</div>'
            f'{theme.bar(hp_left, g["units_total"], "red", "Boss HP", hp_text)}'
            f'<div class="sq-muted">Finish units to defeat it!</div></div>')
    return theme.panel("Exam Boss", body, "red")


def render():
    p = game.load_player()
    hour = datetime.now().hour
    hello = "Good morning" if hour < 12 else "Good afternoon" if hour < 18 else "Good evening"
    theme.hero(f"{hello}, {p['name']}!", game.motivation(p), p["avatar"])

    # --- brand-new player: show a friendly start screen ---
    if not p["goals"] and not p["sessions"]:
        html(theme.panel("Your adventure begins!",
                         "<p>Create your first quest (a goal with a deadline), or load a demo "
                         "adventure to see how StudyQuest looks with real data.</p>", "gold"))
        c1, c2 = st.columns(2)
        c1.button("🗺️ Create my first quest", key="home_first", type="primary",
                  on_click=theme.go_to, args=("quests",))
        c2.button("🎲 Load demo adventure", key="home_demo", on_click=_load_demo)
        return

    week_eff = sum(v for _, v in p["week"])
    theme.tiles([
        theme.tile("⭐", f"Lv {p['level']}", p["title"], "gold"),
        theme.tile("💎", p["total_xp"], "Total XP", "purple"),
        theme.tile("🔥", p["streak"], "Day streak", "red"),
        theme.tile("⚡", f"{week_eff:.0f}", "Effective min this week", "green"),
    ])

    span = max(1, p["level_next"] - p["level_start"])
    got = p["total_xp"] - p["level_start"]
    html(theme.panel(f"Level {p['level']} → Level {p['level'] + 1}",
                     theme.bar(got, span, "gold", "XP to next level", f"{got} / {span}"), "gold"))

    today_eff = sum(game.effective_minutes(s["minutes"], s["score"]) for s in p["today_sessions"])
    html(theme.panel("Today's goal", theme.bar(today_eff, p["daily_target"], "blue", "Effective minutes",
                                                 f"{today_eff:.0f} / {p['daily_target']}"), "blue"))

    left, right = st.columns([3, 2])
    with left:
        theme.section("📜 Today's Quests")
        render_quest_list(p, "home")
    with right:
        html(_boss_panel(p["goals"]))
        rec = ai_bridge.recommend_slot(p["sessions"])
        h = rec["hour"]
        html(theme.panel("Coach's next move",
                         f'<p><b>{esc(rec["method"])}</b> for about <b>{int(rec["length"])} min</b> '
                         f'around <b>{(h % 12) or 12} {"AM" if h < 12 else "PM"}</b>.</p>'
                         f'<div class="sq-muted">{esc(rec["reason"])}</div>', "purple"))
        st.button("⚔️ Start a study session", key="home_start", type="primary",
                  on_click=theme.go_to, args=("arena",))

    theme.section("📊 Your week")
    html(theme.panel("Effective minutes per day", theme.column_chart(p["week"], "green"), "green"))

    theme.section("🕹️ Recent adventures")
    recent = list(reversed(p["sessions"][-5:]))
    if not recent:
        theme.speech("No sessions yet. Head to the Study Arena and start your first one!", "🦉")
    for s in recent:
        score_pill = theme.pill("score %.0f" % s["score"], "blue")
        xp_pill = theme.pill("+%d XP" % s["xp"], "gold")
        icon = config.TASK_ICONS.get(s.get("task_type"), "📘")
        html(f'<div class="sq-card"><div class="sq-row"><div style="font-size:30px">{icon}</div>'
             f'<div style="flex:1"><h4>{esc(s.get("goal_title") or "Free study")}</h4>'
             f'<div class="sq-muted">{esc(game.fmt_when(s["started_at"]))} · {s["minutes"]:.0f} min · '
             f'{esc(s["method"])}</div></div>'
             f'<div>{score_pill}{xp_pill}</div>'
             f'</div></div>')
