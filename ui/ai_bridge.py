"""
ai_bridge.py  -  the UI's single connection point to the AI / data code.

The UI only ASKS for answers here (score, recommendation, plan, insights,
chat action, demo data). If the real AI module (`ai_core`) or simulator
(`simulator`) provides a function with the same name, that one is used.
Otherwise a very small placeholder answers, so every screen still works.

No Streamlit code in this file.
"""
import importlib
import logging
import math
from datetime import date, datetime, timedelta
import re

from common.constants import (SESSION_LENGTHS, SLOT_HOURS, TIME_SLOTS, nearest_length,
                              slot_of_hour)
from ui import config

log = logging.getLogger("studyquest.bridge")

# The shared time slots and session lengths (from common/constants.py).
HOUR_BUCKETS = TIME_SLOTS                      # names kept so insights.py still works
HOUR_REP = dict(SLOT_HOURS)
LENGTH_BUCKETS = [f"{n} min" for n in SESSION_LENGTHS]
LENGTH_REP = {f"{n} min": n for n in SESSION_LENGTHS}


# ------------------------------------------------------------- plumbing ----
def _find(module_name, func_name):
    try:
        fn = getattr(importlib.import_module(module_name), func_name, None)
    except Exception:
        return None
    return fn if callable(fn) else None


def _call(module, func, placeholder, args, validator=None):
    """Use the real function if it exists and returns something valid."""
    fn = _find(module, func)
    if fn is not None:
        try:
            result = fn(*args)
            if result is not None and (validator is None or validator(result)):
                return result
        except Exception:
            log.exception("%s.%s failed, using the placeholder instead", module, func)
    return placeholder(*args)


def clamp(x, lo, hi):
    return max(lo, min(hi, x))


def bucket_hour(hour):
    return slot_of_hour(hour)


def bucket_length(minutes):
    return f"{nearest_length(minutes)} min"


def session_hour(s):
    try:
        return datetime.fromisoformat(s["started_at"]).hour
    except Exception:
        return 12


# --------------------------------------------------- fruitfulness score ----
def _score(units_done, units_planned, focus, distractions, energy):
    """Placeholder with the same formula as ai_core (0-1): completion .5, focus .3, calm .2."""
    completion = min(units_done / max(units_planned, 1e-9), 1.0)
    calm = 1 - min(distractions, 5) / 5
    return 0.5 * completion + 0.3 * (focus - 1) / 4 + 0.2 * calm


def fruitfulness_score(units_done, units_planned, focus, distractions, energy):
    """Score a session. ai_core works on 0-1; the UI shows 0-100."""
    value = _call("ai_core", "fruitfulness_score", _score,
                  (units_done, units_planned, focus, distractions, energy),
                  lambda v: isinstance(v, (int, float)))
    return round(clamp(float(value), 0, 1) * 100, 1)


# ------------------------------------------------------ recommendation ----
def _best_of(sessions, key_fn, options):
    groups = {}
    for s in sessions:
        groups.setdefault(key_fn(s), []).append(s["score"])
    rated = [(sum(groups[o]) / len(groups[o]), o, len(groups[o])) for o in options if o in groups]
    return max(rated) if rated else (0, options[0], 0)


def _slot(sessions):
    avg, hour_arm, n = _best_of(sessions, lambda s: bucket_hour(session_hour(s)), HOUR_BUCKETS)
    _, len_arm, _ = _best_of(sessions, lambda s: bucket_length(s["minutes"]), LENGTH_BUCKETS)
    _, method, _ = _best_of(sessions, lambda s: s.get("method"), config.METHODS)
    reason = (f"{hour_arm} sessions average {avg:.0f}/100 for you ({n} sessions)."
              if n >= 2 else "Not enough sessions yet. Try this and I will learn from it!")
    return {"hour": HOUR_REP[hour_arm], "length": LENGTH_REP[len_arm], "method": method, "reason": reason}


def recommend_slot(sessions):
    return _call("ai_core", "recommend_slot", _slot, (sessions,),
                 lambda v: isinstance(v, dict) and {"hour", "length", "method", "reason"} <= set(v))


# ---------------------------------------------------------- calibration ----
def calibration_table(goals, sessions):
    """Per task type: real hours vs planned hours for the finished part of each goal."""
    by_type = {}
    for g in goals:
        if g["units_done"] <= 0:
            continue
        planned = g["est_hours"] * g["units_done"] / max(1, g["units_total"])
        actual = sum(s["minutes"] for s in sessions if s["goal_id"] == g["id"]) / 60
        if planned <= 0 or actual <= 0:
            continue
        row = by_type.setdefault(g["task_type"], {"planned": 0.0, "actual": 0.0, "n": 0})
        row["planned"] += planned
        row["actual"] += actual
        row["n"] += 1
    return [{"task_type": t, "planned_h": r["planned"], "actual_h": r["actual"],
             "ratio": r["actual"] / r["planned"], "n": r["n"]} for t, r in by_type.items()]


def calibrated_hours(goal, goals, sessions):
    fn = _find("ai_core", "calibrate_estimate")
    if fn is not None:
        try:
            v = fn(goal["task_type"], goal["est_hours"] * 60, goals, sessions)
            if isinstance(v, (int, float)) and v > 0:
                return v / 60
        except Exception:
            pass
    ratios = {r["task_type"]: r["ratio"] for r in calibration_table(goals, sessions)}
    return goal["est_hours"] * clamp(ratios.get(goal["task_type"], 1.0), 0.5, 3.0)


# ----------------------------------------------------------------- plan ----
def _plan(goals, availability, sessions, start_day):
    """Placeholder timetable: most urgent goal first."""
    active = [g for g in goals if not g["completed"]]
    if not active:
        return []
    slot = _slot(sessions)
    length = int(clamp(slot["length"], 25, 60))
    remaining = {g["id"]: g["est_hours"] * 60 * (1 - g["units_done"] / max(1, g["units_total"]))
                 for g in active}
    blocks = []
    for offset in range(7):
        day = start_day + timedelta(days=offset)
        free, cursor = int(availability[day.weekday()] * 60), slot["hour"] * 60
        while free >= 20 and cursor + 20 <= 23 * 60:
            open_goals = [g for g in active if remaining[g["id"]] > 0]
            if not open_goals:
                break
            g = max(open_goals, key=lambda x: remaining[x["id"]] /
                    max(1, (date.fromisoformat(x["deadline"]) - day).days))
            left = (date.fromisoformat(g["deadline"]) - day).days
            when = "due today" if left == 0 else f"due in {left} days" if left > 0 else "overdue"
            mins = int(min(length, free, max(10, math.ceil(remaining[g["id"]] / 5) * 5)))
            blocks.append({"day": day.isoformat(), "start_min": cursor, "minutes": mins,
                           "goal_id": g["id"],
                           "reason": f"{g['title']} is {when} with about {remaining[g['id']] / 60:.1f}h left."})
            remaining[g["id"]] -= mins
            free -= mins + 10
            cursor += mins + 10
    return blocks


def build_weekly_plan(goals, availability, sessions, start_day):
    return _call("planner.api", "build_weekly_plan", _plan, (goals, availability, sessions, start_day),
                 lambda v: isinstance(v, list))


# ------------------------------------------------------------- insights ----
def _insights(sessions, goals):
    if len(sessions) < 3:
        return ["Log at least 3 sessions and I will start spotting your patterns!"]
    out = []
    for key_fn, options, text in (
            (lambda s: bucket_hour(session_hour(s)), HOUR_BUCKETS, "Your best time of day is {}"),
            (lambda s: bucket_length(s["minutes"]), LENGTH_BUCKETS, "Your best session length is {}"),
            (lambda s: s.get("method"), config.METHODS, "Your most fruitful method is {}")):
        avg, name, n = _best_of(sessions, key_fn, options)
        if n >= 2:
            out.append(text.format(name.lower() if options is not config.METHODS else name)
                       + f" (average {avg:.0f}/100).")
    for row in calibration_table(goals, sessions):
        if row["ratio"] > 1.15:
            out.append(f"{row['task_type']} tasks take you {(row['ratio'] - 1) * 100:.0f}% longer than planned.")
    return out or ["Keep logging sessions. More data means sharper advice."]


def get_insights(sessions, goals):
    return _call("ai_core", "get_insights", _insights, (sessions, goals),
                 lambda v: isinstance(v, list) and all(isinstance(x, str) for x in v))


# ----------------------------------------------------------------- chat ----
_MINUTES = re.compile(r"(\d+(?:\.\d+)?)\s*(hours?|hrs?|h|minutes?|mins?|m)\b", re.I)
_STOP = {"the", "and", "did", "for", "min", "mins", "minutes", "hour", "hours", "my", "of",
         "on", "to", "in", "a", "i", "studied", "study", "spent", "worked", "read"}


def _tokens(text):
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in _STOP and len(w) >= 2}


def _chat(message, goals):
    text, low = message.strip(), message.lower()
    if re.search(r"\b(re-?plan|reschedule|new plan|make (a )?plan)\b", low):
        return {"tool": "replan", "args": {}}
    m = re.search(r"\b(?:new|create|add)\s+(?:goal|quest)\b[:\-]?\s*(?:called|named|for)?\s*(.*)", text, re.I)
    if m:
        return {"tool": "create_goal", "args": {"title": m.group(1).strip(" .!")}}
    t = _MINUTES.search(text)
    if t and re.search(r"\b(did|studied|study|spent|finished|completed|logged|worked|read)\b", low):
        amount = float(t.group(1))
        minutes = amount * 60 if t.group(2).lower().startswith("h") else amount
        words = _tokens(low)
        best_id, best = None, 0
        for g in goals:
            overlap = len(words & _tokens(g["title"]))
            if overlap > best:
                best_id, best = g["id"], overlap
        return {"tool": "log_session", "args": {"minutes": minutes, "goal_id": best_id}}
    if re.search(r"\b(streak|xp|level|status|progress|stats|how am i)\b", low):
        return {"tool": "status", "args": {}}
    if re.search(r"\b(what is|what's|explain|define|how do|how does|why|solve|derive|prove|who is|"
                 r"teach me|tell me about|difference between)\b", low):
        return {"tool": "decline", "args": {}}
    return {"tool": "unknown", "args": {}}


def parse_chat(message, goals):
    tools = {"log_session", "create_goal", "replan", "status", "decline", "unknown"}
    return _call("ai_core", "parse_chat", _chat, (message, goals),
                 lambda v: isinstance(v, dict) and v.get("tool") in tools and isinstance(v.get("args", {}), dict))


# ------------------------------------------------------------ demo data ----
def _demo(goals, days):
    """A small fixed set of example sessions so every screen has something to show."""
    out, today = [], datetime.now().replace(minute=0, second=0, microsecond=0)
    pattern = [(19, 45, 4, 1, 4, 1), (11, 25, 3, 3, 3, 0), (19, 45, 5, 0, 4, 1), (15, 60, 3, 4, 2, 0),
               (22, 45, 4, 2, 3, 1), (8, 25, 2, 5, 2, 0), (19, 45, 5, 1, 5, 1)]
    for back in range(days, 0, -1):
        if back % 4 == 0:
            continue
        hour, minutes, focus, dist, energy, units = pattern[back % len(pattern)]
        out.append({"started_at": (today - timedelta(days=back)).replace(hour=hour).isoformat(timespec="seconds"),
                    "minutes": minutes, "units_done": units, "focus": focus, "distractions": dist,
                    "energy": energy, "method": config.METHODS[back % len(config.METHODS)]})
    return out


def demo_sessions(goals, days=21):
    return _call("simulator", "generate_sessions", _demo, (goals, days), lambda v: isinstance(v, list))
