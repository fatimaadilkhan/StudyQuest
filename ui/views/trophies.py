"""
trophies.py  -  Daily quests + badge collection ("Trophy Room").
`render_quest_list` is also reused on the Home Base page.
"""
import streamlit as st

from ui import game, theme
from ui.theme import esc, html


def _claim(quest_id, xp, title):
    """Button callback: give the bonus XP (runs BEFORE the page redraws)."""
    game.claim_quest(quest_id, xp)
    st.session_state["flash"] = f"Quest '{title}' claimed: +{xp} XP!"
    st.session_state["celebrate"] = True


def render_quest_list(player, prefix):
    """Draw today's 3 quests. `prefix` keeps button keys unique per page."""
    for q in game.daily_quests(player["sessions"]):
        cls = "done" if q["claimed"] else "ready" if q["done"] else ""
        status = ("✅ Claimed" if q["claimed"] else "🎁 Ready to claim!" if q["done"]
                  else f"{q['progress']:.0f} / {q['target']}")
        html(f'<div class="sq-card {cls}"><div class="sq-row"><div style="font-size:34px">{q["icon"]}</div>'
             f'<div style="flex:1"><h4>{esc(q["title"])} <span class="sq-muted">(+{q["xp"]} XP)</span></h4>'
             f'<div class="sq-muted">{esc(q["desc"])}</div>'
             f'{theme.bar(q["progress"], q["target"], "orange", "", status)}</div></div></div>')
        if q["done"] and not q["claimed"]:
            st.button(f"🎁 Claim +{q['xp']} XP", key=f"{prefix}_claim_{q['id']}", type="primary",
                      on_click=_claim, args=(q["id"], q["xp"], q["title"]))


def render():
    p = game.load_player()
    theme.hero("Trophy Room", "Quests, badges and bragging rights!", "🏆")
    tab_quests, tab_badges = st.tabs(["📜 Daily Quests", "🏅 Badges"])

    with tab_quests:
        theme.speech("New quests appear every day. Finish them, then claim your bonus XP!", "🧙")
        render_quest_list(p, "trophy")

    with tab_badges:
        earned = sum(1 for b in p["badges"] if b["earned"])
        html(theme.panel("Badge collection", theme.bar(earned, len(p["badges"]), "gold",
                                                       "Unlocked", f"{earned}/{len(p['badges'])}"), "gold"))
        cards = "".join(
            f'<div class="sq-card {"" if b["earned"] else "locked"}" style="text-align:center">'
            f'<div style="font-size:44px">{b["icon"]}</div><h4>{esc(b["title"])}</h4>'
            f'<div class="sq-muted">{esc(b["desc"])}</div>'
            f'<div>{theme.pill("Unlocked!", "green") if b["earned"] else theme.pill("Locked")}</div></div>'
            for b in p["badges"])
        html(f'<div class="sq-grid">{cards}</div>')
