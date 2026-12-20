"""
chat.py  -  "Guild Chat": the lightweight assistant.

The message is turned into a SMALL set of validated actions
(log_session, create_goal, replan, status). The chat NEVER edits data by
itself: this file checks every value first. Subject questions are politely declined.
"""
from datetime import date, timedelta

import streamlit as st

from ui import ai_bridge, game, theme
from ui import database as db

EXAMPLES = ["I did 50 minutes of OS notes", "New goal: Learn SQL", "Replan my week", "What is my streak?"]
WELCOME = ("Hi hero! Tell me what you studied, like **\"I did 50 minutes of OS notes\"**, "
           "and I will log it for you. I can also create goals, replan your week and show your stats.")


def _log_session(args, p):
    active = [g for g in p["goals"] if not g["completed"]]
    if not active:
        return "You have no active quests yet. Say **new goal: <name>** to create one!"
    minutes = args.get("minutes")
    if not isinstance(minutes, (int, float)) or not 1 <= minutes <= 600:
        return "I need a study time between 1 and 600 minutes."
    goal_id = args.get("goal_id")
    if goal_id not in {g["id"] for g in active}:
        if len(active) == 1:
            goal_id = active[0]["id"]
        else:
            names = ", ".join(g["title"] for g in active)
            return f"Which quest was it? Your active quests: {names}."
    title = next(g["title"] for g in active if g["id"] == goal_id)
    r = game.record_session(goal_id, minutes, 0, 3, 1, 3, "Reading")
    text = (f"Logged **{minutes:.0f} min** on *{title}*. Fruitfulness **{r['score']:.0f}/100**, "
            f"**+{r['xp']} XP**! I assumed an average check-in. Use the Study Arena for exact scores.")
    if r["leveled_up"]:
        text += f"\n\nLEVEL UP! You are level {r['level']}!"
        st.session_state["celebrate"] = True
    return text


def _create_goal(args):
    title = str(args.get("title", "")).strip()[:80]
    if not title:
        return "What should the goal be called? Try **new goal: Learn SQL**."
    db.add_goal(title, "Reading", 5, "units", date.today() + timedelta(days=14), 10)
    st.session_state["celebrate"] = True
    return (f"Quest created: **{title}** (5 units, due in 14 days, 10h estimate). "
            "Fine-tune it on the Quest Map.")


def _status(p):
    return (f"You are **level {p['level']}** ({p['title']}) with **{p['total_xp']} XP** and a "
            f"**{p['streak']}-day streak**. Best streak: {p['best_streak']} days.")


def handle(message):
    """Understand the message, run the safe action, return the reply text."""
    p = game.load_player()
    action = ai_bridge.parse_chat(message, p["goals"])
    tool, args = action["tool"], action.get("args", {})
    if tool == "log_session":
        return _log_session(args, p)
    if tool == "create_goal":
        return _create_goal(args)
    if tool == "replan":
        if not [g for g in p["goals"] if not g["completed"]]:
            return "There is nothing to plan yet. Create a quest first!"
        return f"Done! I built a new plan with **{game.replan_week()} blocks**. See the Weekly Plan page."
    if tool == "status":
        return _status(p)
    if tool == "decline":
        return ("I am your study planner, not a tutor, so I cannot answer subject questions. "
                "Ask your teacher or textbook, then tell me how long you studied!")
    return "I did not catch that. Try: **I did 40 minutes of AI notes**, **new goal: ...**, or **replan**."


def _queue(text):
    st.session_state["chat_pending"] = text


def render():
    theme.hero("Guild Chat", "Tell the guild what you did. I will do the paperwork!", "💬")
    if "chat" not in st.session_state:
        st.session_state["chat"] = [{"role": "assistant", "content": WELCOME}]

    cols = st.columns(2)
    for i, text in enumerate(EXAMPLES):
        cols[i % 2].button(text, key=f"chat_ex_{i}", on_click=_queue, args=(text,), use_container_width=True)

    typed = st.chat_input("Tell me what you studied...")
    message = typed or st.session_state.pop("chat_pending", None)
    if message:
        st.session_state["chat"].append({"role": "user", "content": message})
        st.session_state["chat"].append({"role": "assistant", "content": handle(message)})

    for m in st.session_state["chat"]:
        with st.chat_message(m["role"], avatar="🙂" if m["role"] == "user" else "🦉"):
            st.markdown(m["content"])