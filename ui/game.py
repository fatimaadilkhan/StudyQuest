"""
game.py  -  the GAME LAYER of StudyQuest (Abeer's part).

XP, levels, streaks, daily quests, badges, and the one function that saves a
finished study session (`record_session`). No Streamlit code in here, so it
can be tested alone.

XP rule (easy to explain in the report):
    effective minutes = minutes x (fruitfulness score / 100)
    XP                = 2 x effective minutes
So a focused 45-minute session earns far more than 45 distracted minutes.
"""
import json
import math
import random
from datetime import date, datetime, timedelta

from ui import ai_bridge, config
from ui import database as db


# ------------------------------------------------------------ XP & levels ----
def effective_minutes(minutes, score):
    return minutes * score / 100.0


def xp_for_session(minutes, score):
    return int(round(2 * effective_minutes(minutes, score)))


def level_from_xp(xp):
    """Level 1 at 0 XP, level 2 at 60, level 3 at 240, level 4 at 540 ..."""
    return 1 + int(math.sqrt(max(xp, 0) / 60.0))


def level_start_xp(level):
    return 60 * (level - 1) ** 2


TITLES = ["Newbie Explorer", "Page Turner", "Note Ninja", "Focus Knight",
          "Scholar Mage", "Quiz Slayer", "Grand Sage", "Study Legend"]


def title_for_level(level):
    return TITLES[min((level - 1) // 2, len(TITLES) - 1)]


# ---------------------------------------------------------------- streaks ----
def _study_days(sessions):
    return {s["started_at"][:10] for s in sessions}


def streaks(sessions):
    """Returns (current streak, best streak) in days."""
    days = sorted(date.fromisoformat(d) for d in _study_days(sessions))
    if not days:
        return 0, 0
    best = run = 1
    for a, b in zip(days, days[1:]):
        run = run + 1 if (b - a).days == 1 else 1
        best = max(best, run)
    current = 0
    cursor = date.today()
    if cursor not in set(days):          # today not studied yet? yesterday still counts
        cursor -= timedelta(days=1)
    have = set(days)
    while cursor in have:
        current += 1
        cursor -= timedelta(days=1)
    return current, max(best, current)


# ------------------------------------------------------------ daily quests ----
# (id, icon, title, description, target, xp reward, how to measure progress)
QUEST_POOL = [
    ("eff30", "⚡", "Study Sprint", "Earn 30 effective minutes", 30, 40,
     lambda ss: sum(effective_minutes(s["minutes"], s["score"]) for s in ss)),
    ("two", "✌️", "Double Dash", "Finish 2 study sessions", 2, 30, lambda ss: len(ss)),
    ("focus4", "🎯", "Laser Focus", "Log a session with focus 4 or 5", 1, 35,
     lambda ss: sum(1 for s in ss if s["focus"] >= 4)),
    ("units3", "🧱", "Unit Crusher", "Complete 3 units of work", 3, 35,
     lambda ss: sum(s["units_done"] for s in ss)),
    ("long45", "🏃", "Endurance", "Do one session of 45+ minutes", 1, 40,
     lambda ss: sum(1 for s in ss if s["minutes"] >= 45)),
    ("quality", "💎", "Quality Time", "Reach a fruitfulness score of 70+", 1, 45,
     lambda ss: sum(1 for s in ss if s["score"] >= 70)),
]


def daily_quests(sessions):
    """Today's 3 quests (same 3 all day), with progress and claimed flag."""
    today = date.today()
    picks = random.Random(today.toordinal()).sample(QUEST_POOL, 3)
    todays = [s for s in sessions if s["started_at"][:10] == today.isoformat()]
    claimed = db.claimed_quests(today)
    out = []
    for qid, icon, title, desc, target, xp, measure in picks:
        progress = min(float(measure(todays)), target)
        out.append({"id": qid, "icon": icon, "title": title, "desc": desc,
                    "target": target, "progress": progress, "xp": xp,
                    "done": progress >= target, "claimed": qid in claimed})
    return out


def claim_quest(quest_id, xp):
    db.add_bonus_xp(date.today(), f"quest:{quest_id}", xp)


# ----------------------------------------------------------------- badges ----
BADGES = [
    ("first", "🌱", "First Steps", "Finish your first session", lambda s: s["sessions"] >= 1),
    ("ten", "📚", "Dedicated", "Log 10 sessions", lambda s: s["sessions"] >= 10),
    ("streak3", "🔥", "On Fire", "Reach a 3-day streak", lambda s: s["best_streak"] >= 3),
    ("streak7", "☄️", "Week Warrior", "Reach a 7-day streak", lambda s: s["best_streak"] >= 7),
    ("laser", "🎯", "Laser Focus", "Score 85+ in one session", lambda s: s["best_score"] >= 85),
    ("marathon", "🏃", "Marathoner", "Study 90+ minutes in one session", lambda s: s["max_minutes"] >= 90),
    ("goal", "🏰", "Quest Complete", "Finish a quest", lambda s: s["goals_done"] >= 1),
    ("owl", "🦉", "Night Owl", "Study after 9 pm", lambda s: s["night"]),
    ("bird", "🐦", "Early Bird", "Study before 8 am", lambda s: s["early"]),
    ("hundred", "💯", "Century", "Earn 100 effective minutes", lambda s: s["eff_total"] >= 100),
    ("hunter", "📜", "Quest Hunter", "Claim 5 daily quests", lambda s: s["claims"] >= 5),
    ("royal", "👑", "Royal Scholar", "Reach level 5", lambda s: s["level"] >= 5),
]


def _stats(sessions, goals, level, claims):
    hours = [ai_bridge.session_hour(s) for s in sessions]
    cur, best = streaks(sessions)
    return {
        "sessions": len(sessions), "streak": cur, "best_streak": best,
        "eff_total": sum(effective_minutes(s["minutes"], s["score"]) for s in sessions),
        "best_score": max([s["score"] for s in sessions], default=0),
        "max_minutes": max([s["minutes"] for s in sessions], default=0),
        "goals_done": sum(1 for g in goals if g["completed"]),
        "night": any(h >= 21 for h in hours), "early": any(h < 8 for h in hours),
        "level": level, "claims": claims,
    }


def daily_effective(sessions, days=7):
    """[(weekday name, effective minutes)] for the last `days` days."""
    out = []
    for back in range(days - 1, -1, -1):
        d = date.today() - timedelta(days=back)
        total = sum(effective_minutes(s["minutes"], s["score"])
                    for s in sessions if s["started_at"][:10] == d.isoformat())
        out.append((config.DAY_NAMES[d.weekday()], total))
    return out


# ------------------------------------------------------- player snapshot ----
def get_availability():
    try:
        hours = [float(h) for h in json.loads(db.get_profile()["availability"])]
        if len(hours) == 7:
            return hours
    except (ValueError, TypeError):
        pass
    return list(config.DEFAULT_AVAILABILITY)


def load_player():
    """Everything the pages need to know about the player, in one dict."""
    sessions, goals, profile = db.get_sessions(), db.get_goals(), db.get_profile()
    bonus_xp, claims = db.bonus_totals()
    total_xp = sum(s["xp"] for s in sessions) + bonus_xp
    level = level_from_xp(total_xp)
    start, nxt = level_start_xp(level), level_start_xp(level + 1)
    stats = _stats(sessions, goals, level, claims)
    badges = [{"id": b[0], "icon": b[1], "title": b[2], "desc": b[3], "earned": bool(b[4](stats))}
              for b in BADGES]
    today = date.today().isoformat()
    try:
        target = int(float(profile["daily_target"]))
    except ValueError:
        target = config.DEFAULT_DAILY_TARGET_MIN
    return {
        "name": profile["name"], "avatar": profile["avatar"], "daily_target": target,
        "sessions": sessions, "goals": goals, "total_xp": total_xp, "level": level,
        "title": title_for_level(level), "level_start": start, "level_next": nxt,
        "streak": stats["streak"], "best_streak": stats["best_streak"], "stats": stats,
        "badges": badges, "week": daily_effective(sessions),
        "today_sessions": [s for s in sessions if s["started_at"][:10] == today],
    }


# ------------------------------------------------------- saving a session ----
def planned_units(goal, planned_minutes):
    """How many units a session of `planned_minutes` is expected to finish:
    planned minutes / minutes per unit (goal estimate / total units), never below 1."""
    if not goal:
        return 1.0
    minutes_per_unit = goal["est_hours"] * 60 / max(1, goal["units_total"])
    return max(1.0, planned_minutes / minutes_per_unit)


def record_session(goal_id, minutes, units_done, focus, distractions, energy,
                   method, started_at=None, planned_minutes=None):
    """
    Save a finished session: score it, give XP, update the goal, and report
    level-ups and new badges so the UI can celebrate.
    """
    before = load_player()
    minutes = round(float(minutes), 1)
    goal = next((g for g in db.get_goals() if g["id"] == goal_id), None)
    units_planned = planned_units(goal, planned_minutes or minutes)
    score = ai_bridge.fruitfulness_score(units_done, units_planned, focus, distractions, energy)
    xp = xp_for_session(minutes, score)
    started_at = started_at or datetime.now().replace(microsecond=0).isoformat()
    db.add_session(goal_id, started_at, minutes, units_done, focus, distractions,
                   energy, method, score, xp)
    if goal_id:
        db.add_units(goal_id, units_done)
    after = load_player()
    old = {b["id"] for b in before["badges"] if b["earned"]}
    return {
        "minutes": minutes, "score": score, "xp": xp,
        "level": after["level"], "leveled_up": after["level"] > before["level"],
        "new_badges": [b for b in after["badges"] if b["earned"] and b["id"] not in old],
        "streak": after["streak"],
    }


def replan_week():
    """Build a fresh weekly plan and save it."""
    goals, sessions = db.get_goals(), db.get_sessions()
    raw = ai_bridge.build_weekly_plan(goals, get_availability(), sessions, date.today())
    clean = []
    for b in raw:
        try:
            day = b["day"].isoformat() if hasattr(b["day"], "isoformat") else str(b["day"])
            start = int(b["start_min"]) if "start_min" in b else int(float(b["start_hour"]) * 60)
            minutes = int(b["minutes"])
            if minutes > 0:
                clean.append({"day": day, "start_min": start, "minutes": minutes,
                              "goal_id": b.get("goal_id"), "reason": str(b.get("reason", ""))})
        except (KeyError, ValueError, TypeError):
            continue          # skip a broken block instead of crashing the app
    db.save_plan(clean)
    return len(clean)


# ---------------------------------------------------------- demo & text ----
def seed_demo_data():
    """Create example quests + 3 weeks of example sessions for the demo."""
    goals = db.get_goals()
    if not goals:
        today = date.today()
        db.add_goal("Operating Systems Notes", "Reading", 12, "chapters", today + timedelta(days=12), 18)
        db.add_goal("Linear Algebra Problem Sets", "Problem sets", 8, "sets", today + timedelta(days=9), 14)
        db.add_goal("AI Project Report", "Writing", 5, "sections", today + timedelta(days=18), 10)
        goals = db.get_goals()
    active = [g for g in goals if not g["completed"]] or goals
    rng = random.Random(3)
    for r in ai_bridge.demo_sessions(goals, 21):
        try:
            minutes = float(r["minutes"])
            units = max(0, int(r.get("units_done", 0)))
            focus = int(ai_bridge.clamp(int(r["focus"]), 1, 5))
            dist = int(ai_bridge.clamp(int(r.get("distractions", 0)), 0, 20))
            energy = int(ai_bridge.clamp(int(r["energy"]), 1, 5))
            goal_id = r.get("goal_id") or rng.choice(active)["id"]
            score = r.get("score")
            if not isinstance(score, (int, float)):
                goal = next((g for g in goals if g["id"] == goal_id), None)
                score = ai_bridge.fruitfulness_score(units, planned_units(goal, minutes), focus, dist, energy)
            db.add_session(goal_id, str(r["started_at"]), minutes, units, focus, dist, energy,
                           r.get("method") or "Reading", score, xp_for_session(minutes, score))
            db.add_units(goal_id, units, allow_complete=False)
        except (KeyError, ValueError, TypeError):
            continue


def fmt_when(iso):
    try:
        return datetime.fromisoformat(iso).strftime("%a %I:%M %p")
    except ValueError:
        return iso


def fmt_clock(start_min):
    h, m = divmod(int(start_min), 60)
    return f"{(h % 12) or 12}:{m:02d} {'AM' if h < 12 else 'PM'}"


def cheer(score):
    if score >= 85:
        return "LEGENDARY focus! You crushed it!"
    if score >= 70:
        return "Awesome session. That is real progress!"
    if score >= 50:
        return "Solid work! Every session makes you stronger."
    return "Tough one, but showing up counts. Try a shorter block next time!"


def motivation(p):
    if not p["sessions"]:
        return "Your adventure starts now. Begin your first quest!"
    if p["today_sessions"]:
        xp = sum(s["xp"] for s in p["today_sessions"])
        return f"You already earned {xp} XP today. Keep the combo going!"
    if p["streak"] >= 2:
        return f"{p['streak']}-day streak! Study today to keep the flame alive."
    return "One focused session today and your streak is back on!"
