"""Full-system evaluation: StudyQuest (learns from past sessions) against the same
planner with learning switched off.

Each simulated student lives through 8 weeks twice, with the same goals, deadlines, free
hours and random luck:

  learning     the planner is given every past session, so it knows the student's best
               time of day and session length and how long their tasks really take
  no learning  the planner is always given an empty history: every slot looks equally
               good and the student's own time estimates are trusted

We compare effective study time (fruitfulness x minutes) and missed deadlines.
Run from the project root:   python planner/full_system_eval.py
"""
import argparse
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path

import numpy as np

sys.path.append(str(Path(__file__).resolve().parent.parent))

from common.constants import METHODS, TASK_TYPES, slot_of_hour
from planner.api import build_weekly_plan
from simulator.profiles import generate_profiles
from simulator.simulate import simulate_session

START = date(2026, 1, 5)        # a Monday; only used as a pretend calendar
WEEKS = 8
REPLAN_EVERY = 2                # days between replans, like a student who opens the app often


def make_goals(rng, weeks, load=1.0):
    """2-3 new goals every Monday, due 5-10 days later. `load` scales how big the goals are."""
    goals, gid = [], 1
    for week in range(weeks):
        for _ in range(int(rng.integers(2, 4))):
            task_type = str(rng.choice(TASK_TYPES))
            goals.append({
                "id": gid, "title": f"Week {week + 1} {task_type} {gid}", "task_type": task_type,
                "appears": week * 7, "est_hours": float(rng.choice([0.5, 1.0, 1.5, 2.0])) * load,
                "deadline": START + timedelta(days=week * 7 + int(rng.integers(5, 11))),
                "progress": 0.0,
            })
            gid += 1
    return goals


def as_ui_goal(g):
    """The goal in the shape the UI hands to the planner."""
    return {"id": g["id"], "title": g["title"], "task_type": g["task_type"], "units_total": 10,
            "units_done": min(10.0, g["progress"] * 10), "est_hours": g["est_hours"],
            "deadline": g["deadline"].isoformat(), "completed": int(g["progress"] >= 1)}


def run_student(profile, seed, learns, weeks=WEEKS, load=1.0):
    rng = np.random.default_rng(seed)               # same goals and free hours in both runs
    goals = make_goals(rng, weeks, load)
    availability = [float(rng.choice([1.5, 2.0, 2.5, 3.0])) for _ in range(7)]
    last_day = weeks * 7 - 1
    sessions, plan = [], []
    effective, missed, scores = 0.0, 0, []

    for d in range(last_day + 1):
        day = START + timedelta(days=d)
        active = [g for g in goals if g["appears"] <= d and g["progress"] < 1]
        if d % REPLAN_EVERY == 0:
            plan = build_weekly_plan([as_ui_goal(g) for g in active], availability,
                                     sessions if learns else [], day,
                                     now=datetime.combine(day, time.min))
        by_id = {g["id"]: g for g in goals}
        for b in sorted((b for b in plan if b["day"] == day.isoformat()),
                        key=lambda b: b["start_min"]):
            goal = by_id[b["goal_id"]]
            if goal["progress"] >= 1:
                continue
            luck = np.random.default_rng([seed, d, b["start_min"]])   # same luck in both runs
            if luck.random() < profile.miss_prob:                     # student skips the block
                continue
            start = datetime.combine(day, time(b["start_min"] // 60, b["start_min"] % 60))
            r = simulate_session(profile, goal["task_type"], slot_of_hour(start.hour),
                                 b["minutes"], luck, method=str(luck.choice(METHODS)))
            goal["progress"] += r["units_completed"] * b["minutes"] / (goal["est_hours"] * 60)
            effective += r["effective_minutes"]
            scores.append(r["fruitfulness"])
            sessions.append({"started_at": start.isoformat(timespec="seconds"),
                             "minutes": r["actual_minutes"], "method": r["method"],
                             "score": 100 * r["fruitfulness"], "goal_id": goal["id"]})
        for g in goals:                                               # deadline passes tonight
            if g["deadline"] == day and g["progress"] < 1:
                missed += 1

    due = sum(1 for g in goals if g["deadline"] <= START + timedelta(days=last_day))
    return {"effective": effective, "missed": missed, "due": due,
            "sessions": len(sessions), "mean_f": float(np.mean(scores)) if scores else 0.0}


def bootstrap_ci(diffs, n=5000, seed=0):
    rng = np.random.default_rng(seed)
    means = [rng.choice(diffs, size=len(diffs), replace=True).mean() for _ in range(n)]
    return float(np.percentile(means, 2.5)), float(np.percentile(means, 97.5))


def main(students=20, seed=42, weeks=WEEKS, load=1.0):
    try:
        from ai_core import build_optimizer  # noqa: F401
    except ImportError:
        raise SystemExit("This needs Fatima's ai_core changes (ai_core/history.py and the new "
                         "ai_core/__init__.py). Without them the planner cannot learn and both "
                         "runs would be identical.")
    profiles = generate_profiles(students, seed)
    rows = {"learning": [], "no learning": []}
    for i, profile in enumerate(profiles):
        for name, learns in (("learning", True), ("no learning", False)):
            rows[name].append(run_student(profile, seed * 1000 + i, learns, weeks, load))
        print(f"  student {i + 1}/{students} done", flush=True)

    print(f"\nFull-system evaluation: {students} simulated students, {weeks} weeks each, workload x{load}\n")
    print(f"{'':12} {'effective min':>14} {'missed deadlines':>17} {'goals due':>10} {'avg score':>10}")
    for name, rs in rows.items():
        print(f"{name:12} {np.mean([r['effective'] for r in rs]):14.1f} "
              f"{np.mean([r['missed'] for r in rs]):17.2f} {np.mean([r['due'] for r in rs]):10.1f} "
              f"{np.mean([r['mean_f'] for r in rs]):10.3f}")

    for key, label, better in (("effective", "Effective study minutes", "more"),
                               ("missed", "Missed deadlines", "fewer")):
        diffs = np.array([a[key] - b[key] for a, b in zip(rows["learning"], rows["no learning"])])
        lo, hi = bootstrap_ci(diffs)
        wins = int(np.sum(diffs > 0) if better == "more" else np.sum(diffs < 0))
        ties = int(np.sum(diffs == 0))
        print(f"\n{label}: learning minus no learning = {diffs.mean():+.2f} per student "
              f"(95% CI {lo:+.2f} to {hi:+.2f}). Learning better for {wins} of {students} students"
              f"{f', {ties} tied' if ties else ''}.")
    print("\nThe simulator tests controlled conditions. It does not prove the system works for every real student.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--students", type=int, default=20)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--weeks", type=int, default=WEEKS)
    ap.add_argument("--load", type=float, default=1.0, help="goal size multiplier (1.0 = default)")
    args = ap.parse_args()
    main(args.students, args.seed, args.weeks, args.load)
