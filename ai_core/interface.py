"""Adapters between the app (ui/ai_bridge.py) and the AI core.

The app keeps sessions and goals in its own database and stores no AI state. These functions
rebuild what the AI core has learned from those sessions on every call, so the app's database
stays the only source of truth. Names and data shapes match what ui/ai_bridge.py looks up on
the `ai_core` package, and a function that returns None makes the bridge use its own placeholder.

A session is a dict with started_at (ISO text), minutes, units_done, focus, distractions, energy,
method, goal_id and score (0 to 100). A goal has id, title, est_hours, units_done, units_total,
deadline (ISO date), completed and task_type.
"""
import contextlib
import math
import random
import zlib
from collections import Counter
from datetime import date, datetime, timedelta

from ai_core.calibration import TimeCalibrator
from ai_core.fruitfulness import fruitfulness_score as _core_score
from ai_core.optimizer import StudyOptimizer
from ai_core.planner import (PlannerConfig, StudyPlanProblem, Task,
                             effectiveness_from_optimizer, explain_plan, plan_week)

# These four must match ui/ai_bridge.py; tests/test_interface.py checks that they do.
HOUR_BUCKETS = ["Early morning", "Morning", "Afternoon", "Evening", "Night"]
HOUR_REP = {"Early morning": 7, "Morning": 10, "Afternoon": 15, "Evening": 19, "Night": 22}
LENGTH_BUCKETS = ["Under 25 min", "25-40 min", "40-60 min", "Over 60 min"]
LENGTH_REP = {"Under 25 min": 20, "25-40 min": 30, "40-60 min": 45, "Over 60 min": 75}

COLD_START_LENGTH = 25  # minutes: the gentlest option
PLAN_DAYS = 7
MIN_BLOCK_MINUTES = 10


def bucket_hour(hour):
    """Name of the time-of-day bucket for an hour (0 to 23)."""
    if 5 <= hour < 9:
        return "Early morning"
    if 9 <= hour < 12:
        return "Morning"
    if 12 <= hour < 17:
        return "Afternoon"
    if 17 <= hour < 21:
        return "Evening"
    return "Night"


def bucket_length(minutes):
    """Name of the session-length bucket for a number of minutes."""
    if minutes < 25:
        return "Under 25 min"
    if minutes < 40:
        return "25-40 min"
    if minutes <= 60:
        return "40-60 min"
    return "Over 60 min"


def _session_hour(session):
    try:
        return datetime.fromisoformat(session["started_at"]).hour
    except Exception:
        return 12


def fruitfulness_score(minutes, units_done, focus, distractions, energy):
    """Score one session from 0 to 100 (the app's argument order).

    The app has no planned-unit count, so one unit is taken to be 40 minutes of the session.
    """
    planned = max(1.0, minutes / 40)
    return 100 * _core_score(units_done, planned, focus, distractions, energy)


def _reward(session):
    """The session's score as a 0 to 1 reward, or None if its data is unusable."""
    score = session.get("score")
    try:
        if not isinstance(score, (int, float)) or isinstance(score, bool):
            score = fruitfulness_score(session.get("minutes", 0), session.get("units_done", 0),
                                       session.get("focus"), session.get("distractions", 0),
                                       session.get("energy"))
        return min(1.0, max(0.0, score / 100))
    except (ValueError, TypeError):
        return None


def _methods(sessions):
    """Study methods: the app's own list if it can be imported, else the ones seen so far."""
    try:
        from ui import config
        return list(config.METHODS)
    except Exception:
        seen = []
        for s in sessions:
            if s.get("method") and s["method"] not in seen:
                seen.append(s["method"])
        return seen


def _learn(sessions, methods):
    """Replay the sessions into a fresh optimizer (methods, time-of-day and length bandits)."""
    opt = StudyOptimizer(methods, time_slots=HOUR_BUCKETS, session_lengths=LENGTH_BUCKETS)
    for s in sessions:
        reward = _reward(s)
        if reward is None:
            continue
        if s.get("method") in opt.bandit.counts:
            opt.bandit.update(s["method"], reward)
        opt.slot_bandit.update(bucket_hour(_session_hour(s)), reward)
        opt.length_bandit.update(bucket_length(s.get("minutes", 0)), reward)
    return opt


def _digest(*parts):
    """A stable number made from the data, so the same data always gives the same answer."""
    return zlib.crc32(repr(parts).encode("utf-8"))


@contextlib.contextmanager
def _seeded(seed):
    """Seed Python's random generator for a block of code, then restore its previous state."""
    state = random.getstate()
    random.seed(seed)
    try:
        yield
    finally:
        random.setstate(state)


def recommend_slot(sessions):
    """Recommend hour, length (minutes), method and a reason from the student's history.

    The same history always gives the same recommendation, so the app can show it on every
    page refresh without it flickering; it changes when a new session is logged.
    """
    methods = _methods(sessions)
    if not methods:
        return None
    if not any(_reward(s) is not None for s in sessions):
        return {"hour": HOUR_REP["Morning"], "length": COLD_START_LENGTH, "method": methods[0],
                "reason": "Not enough sessions yet. Try this and I will learn from it!"}

    opt = _learn(sessions, methods)
    with _seeded(_digest([(s.get("started_at"), s.get("score")) for s in sessions])):
        rec = opt.recommend_session()
    slot, length, method = rec["time_slot"], rec["length"], rec["method"]

    slots = opt.slot_bandit
    n = slots.counts[slot]
    reason = (f"{slot} worked well in {slots.wins[slot]} of {n} of your sessions."
              if n else f"You have not tried {slot.lower()} yet, so it is worth a test.")
    best_slot = max(slots.arms, key=lambda a: slots.posterior(a)[0])
    if best_slot != slot:
        reason += f" {best_slot} is your best time so far; this tests whether {slot.lower()} can beat it."
    if opt.bandit.counts.get(method):
        reason += f" {method} did well in {opt.bandit.wins[method]} of {opt.bandit.counts[method]}."
    else:
        reason += f" You have not tried {method} yet, so it is worth a test."
    return {"hour": HOUR_REP[slot], "length": LENGTH_REP[length], "method": method, "reason": reason}


def _calibrator(goals, sessions):
    """One data point per goal with progress: planned minutes for the finished part vs real minutes."""
    spent = Counter()
    for s in sessions:
        spent[s.get("goal_id")] += s.get("minutes", 0)
    calibrator = TimeCalibrator()
    for g in goals:
        if g.get("units_done", 0) <= 0:
            continue
        planned = g["est_hours"] * 60 * g["units_done"] / max(1, g.get("units_total", 1))
        actual = spent[g["id"]]
        if planned > 0 and actual > 0:
            calibrator.record(planned, actual, g.get("task_type"))
    return calibrator


def _multiplier(calibrator, task_type):
    return min(3.0, max(0.5, calibrator.multiplier(task_type)))


def calibrate_estimate(task_type, estimate_minutes, sessions, goals=None):
    """Correct a time estimate (minutes) by how this student's estimates have turned out.

    Needs the goals to know what was planned; without them it returns None so the app uses its
    own simpler correction.
    """
    if goals is None or estimate_minutes <= 0:
        return None
    return estimate_minutes * _multiplier(_calibrator(goals, sessions), task_type)


def get_insights(sessions, goals):
    """Plain-language findings about the student's habits, as a list of strings."""
    scored = [s for s in sessions if _reward(s) is not None]
    if len(scored) < 3:
        return ["Log at least 3 sessions and I will start spotting your patterns!"]
    opt = _learn(sessions, _methods(sessions) or ["study"])
    out = []
    for bandit, text in ((opt.slot_bandit, "Your best time of day is {}"),
                         (opt.length_bandit, "Your best session length is {}"),
                         (opt.bandit, "Your most fruitful method is {}")):
        tried = [a for a in bandit.arms if bandit.counts[a] >= 2]
        if not tried:
            continue
        best = max(tried, key=lambda a: bandit.posterior(a)[0])
        name = best if bandit is opt.bandit else best.lower()
        out.append(text.format(name) + f" (average {bandit.values[best] * 100:.0f}/100).")

    calibrator = _calibrator(goals, sessions)
    for task_type in sorted({g.get("task_type") for g in goals if g.get("task_type")}):
        m = _multiplier(calibrator, task_type)
        if m > 1.15:
            out.append(f"{task_type} tasks take you about {(m - 1) * 100:.0f}% longer than planned.")
        elif m < 0.85:
            out.append(f"{task_type} tasks take you about {(1 - m) * 100:.0f}% less time than planned.")
    return out or ["Keep logging sessions. More data means sharper advice."]


def _block_minutes(opt):
    """Study-block length for the plan: the best length so far, kept between 25 and 60 minutes."""
    if sum(opt.length_bandit.counts.values()) == 0:
        return 45
    best = max(opt.length_bandit.arms, key=lambda a: opt.length_bandit.posterior(a)[0])
    return int(5 * round(min(60, max(25, LENGTH_REP[best])) / 5))


def build_weekly_plan(goals, availability, sessions, start_day):
    """Plan the next 7 days: a list of blocks with day, start_min, minutes, goal_id and reason.

    Time comes from `availability` (hours free for each weekday, Monday first). Work that is due
    this week is planned in full; work due later gets its share of this week. Plans are
    deterministic for the same data, so the app can rebuild one without it changing.
    """
    if isinstance(start_day, datetime):
        start_day = start_day.date()
    active = [g for g in goals if not g.get("completed")]
    if not active:
        return []

    opt = _learn(sessions, _methods(sessions) or ["study"])
    block = _block_minutes(opt)
    limits = tuple(int(max(0, availability[(start_day + timedelta(days=d)).weekday()]) * 60)
                   for d in range(PLAN_DAYS))
    capacity = sum(min(len(HOUR_BUCKETS), limit // block) for limit in limits)
    if capacity == 0:
        return []

    calibrator = _calibrator(goals, sessions)
    titles = Counter(g["title"] for g in active)
    items = []
    for g in active:
        left = g["est_hours"] * 60 * (1 - g.get("units_done", 0) / max(1, g.get("units_total", 1)))
        left *= _multiplier(calibrator, g.get("task_type"))
        days_left = (date.fromisoformat(g["deadline"]) - start_day).days
        target = left * (1.0 if days_left <= PLAN_DAYS - 1 else PLAN_DAYS / (days_left + 1))
        if target < MIN_BLOCK_MINUTES:
            continue
        items.append({"goal": g, "target": target, "days_left": days_left,
                      "name": g["title"] if titles[g["title"]] == 1 else f"{g['title']} (#{g['id']})",
                      "deadline_day": min(PLAN_DAYS - 1, max(0, days_left)),
                      "blocks": math.ceil(target / block)})
    while sum(i["blocks"] for i in items) > capacity:  # cut the work due latest first
        victim = max((i for i in items if i["blocks"] > 0), key=lambda i: (i["deadline_day"], i["blocks"]))
        victim["blocks"] -= 1
    items = [i for i in items if i["blocks"] > 0]
    if not items:
        return []

    config = PlannerConfig(n_days=PLAN_DAYS, slots=tuple(HOUR_BUCKETS), block_minutes=block,
                           daily_limits=limits, min_rest_days=0,
                           slot_effectiveness=effectiveness_from_optimizer(opt, HOUR_BUCKETS),
                           overload_penalty_per_minute=10.0)  # availability beats a late block
    problem = StudyPlanProblem([Task(i["name"], i["blocks"] * block, i["deadline_day"]) for i in items],
                               config)
    seed = _digest([(g["id"], g.get("units_done"), g["deadline"]) for g in goals],
                   [(s.get("started_at"), s.get("score")) for s in sessions], str(start_day))
    result = plan_week(problem, iterations=3000, seed=seed)

    day_names = [(start_day + timedelta(days=d)).strftime("%a %d %b") for d in range(PLAN_DAYS)]
    reasons = {}
    for row in explain_plan(problem, result.timetable, day_names):
        reasons.setdefault((row["day"], row["slot"], row["task"]), []).append(row["reason"])

    by_name = {i["name"]: i for i in items}
    placed = {i["name"]: [] for i in items}
    for task, (day, slot) in zip(problem.blocks, result.timetable):
        placed[task.name].append((day, slot))

    blocks = []
    for name, positions in placed.items():
        item = by_name[name]
        positions.sort()
        remainder = min(item["target"], item["blocks"] * block) - (len(positions) - 1) * block
        for k, (day, slot) in enumerate(positions):
            minutes = block if k < len(positions) - 1 else max(
                MIN_BLOCK_MINUTES, int(5 * math.ceil(min(block, remainder) / 5)))
            slot_name = HOUR_BUCKETS[slot]
            text = reasons[(day, slot_name, name)].pop(0)
            parts = text.rstrip(".").split("; ")
            if item["days_left"] < 0:
                text = f"{item['goal']['title']} is overdue, so it goes first. " + "; ".join(parts[:1] + parts[2:]) + "."
            elif item["days_left"] > PLAN_DAYS - 1:
                due = date.fromisoformat(item["goal"]["deadline"]).strftime("%a %d %b")
                text = (f"{item['goal']['title']} is due {due}; this is its share of work for this week. "
                        + "; ".join(parts[:1] + parts[2:]) + ".")
            blocks.append({"day": (start_day + timedelta(days=day)).isoformat(),
                           "start_min": HOUR_REP[slot_name] * 60, "minutes": minutes,
                           "goal_id": item["goal"]["id"], "reason": text})
    blocks.sort(key=lambda b: (b["day"], b["start_min"]))
    return blocks