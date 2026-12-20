"""
camp.py  -  "Hero Camp": hero profile, demo data and reset.
"""
import streamlit as st

from ui import config, game, theme
from ui import database as db


def _load_demo():
    game.seed_demo_data()
    st.session_state["flash"] = "Demo adventure loaded!"
    st.session_state["celebrate"] = True


def _reset():
    db.reset_all()
    for key in ("arena", "arena_stage", "arena_result", "chat"):
        st.session_state.pop(key, None)
    st.session_state["camp_sure"] = False
    st.session_state["flash"] = "Fresh start! Everything was erased."


def render():
    theme.hero("Hero Camp", "Customize your hero and manage your adventure.", "⛺")
    prof = db.get_profile()

    with st.form("profile"):
        st.markdown("**Your hero**")
        name = st.text_input("Hero name", value=prof["name"], max_chars=20)
        avatar = st.radio("Avatar", config.AVATARS, horizontal=True,
                          index=config.AVATARS.index(prof["avatar"]) if prof["avatar"] in config.AVATARS else 0)
        target = st.slider("Daily goal (effective minutes)", 15, 240, int(float(prof["daily_target"])), step=5)
        if st.form_submit_button("💾 Save hero", type="primary"):
            db.set_profile(name=name.strip() or "Hero", avatar=avatar, daily_target=target)
            st.session_state["flash"] = "Hero saved!"
            st.rerun()

    top1, _ = st.columns(2)
    with top1:
        theme.section("🎲 Adventure data", wide=True)
    c1, c2 = st.columns(2)
    c1.button("🎲 Load demo adventure", key="camp_demo", on_click=_load_demo, use_container_width=True)
    with c2:
        sure = st.checkbox("I understand this erases everything", key="camp_sure")
        if sure:
            st.button("🗑️ Erase all data", key="camp_reset", type="primary", on_click=_reset)