"""Ablation: which part of learning helps the planner?

planner/api.py learns two things from a student's past sessions:

  best time and length   quality(slot, length): which time of day and session length work best
                         for this student. It also decides which slots are filled first.
  time-estimate fix      time_ratio(task_type): how much longer or shorter the student's tasks
                         really take than they estimate (the TimeCalibrator).

Each simulated student lives through the same weeks four times, with the same goals, free hours
and random luck (planner/full_system_eval.py run_student). Only what the planner may learn differs:

  full learning          both parts on
  best time/length only  time-estimate fix switched off (every task takes exactly its estimate)
  time estimates only    best time and length switched off (every slot and length looks equal)
  no learning            the planner is given an empty history

The switches work by wrapping planner.api._learned for the duration of a run. Neither
planner/api.py nor ai_core is changed.

Run from the project root:   python planner/ablation_eval.py
"""
import argparse
import sys
from contextlib import contextmanager
from pathlib import Path

import numpy as np

sys.path.append(str(Path(__file__).resolve().parent.parent))

import planner.api as planner_api
from common.constants import TIME_SLOTS
from planner.full_system_eval import WEEKS, bootstrap_ci, run_student
from simulator.profiles import generate_profiles

# mode name -> (learns from history, keep best time/length, keep time-estimate fix)
MODES = {
    "full learning": (True, True, True),
    "best time/length only": (True, True, False),
    "time estimates only": (True, False, True),
    "no learning": (False, False, False),
}


@contextmanager
def switched(keep_time_and_length, keep_time_estimates):
    """Temporarily neutralise one part of what planner.api learns."""
    original = planner_api._learned

    def wrapper(goals, sessions):
        quality, time_ratio, slot_score = original(goals, sessions)
        if not keep_time_and_length:
            quality = lambda slot, length: 1.0                       # noqa: E731
            slot_score = {s: 0.5 for s in TIME_SLOTS}
        if not keep_time_estimates:
            time_ratio = lambda task_type: 1.0                       # noqa: E731
        return quality, time_ratio, slot_score

    planner_api._learned = wrapper
    try:
        yield
    finally:
        planner_api._learned = original


def run(students=20, seed=42, weeks=WEEKS, load=1.0, progress=None):
    """{mode: [run_student result for each student]}. Same seeds as full_system_eval.main."""
    profiles = generate_profiles(students, seed)
    rows = {mode: [] for mode in MODES}
    for i, profile in enumerate(profiles):
        for mode, (learns, keep_tl, keep_te) in MODES.items():
            with switched(keep_tl, keep_te):
                rows[mode].append(run_student(profile, seed * 1000 + i, learns, weeks, load))
        if progress:
            progress(f"  student {i + 1}/{students} done")
    return rows


def summarise(rows):
    """Per mode: means, plus the paired difference from 'no learning' with a bootstrap CI."""
    base = rows["no learning"]
    out = {}
    for mode, rs in rows.items():
        entry = {"effective": float(np.mean([r["effective"] for r in rs])),
                 "missed": float(np.mean([r["missed"] for r in rs])),
                 "due": float(np.mean([r["due"] for r in rs])),
                 "mean_f": float(np.mean([r["mean_f"] for r in rs]))}
        for key in ("effective", "missed"):
            diffs = np.array([a[key] - b[key] for a, b in zip(rs, base)])
            entry[f"{key}_diff"] = float(diffs.mean())
            entry[f"{key}_ci"] = bootstrap_ci(diffs) if diffs.any() else (0.0, 0.0)
        out[mode] = entry
    return out


def format_summary(summary, students, weeks, load):
    lines = [f"Ablation: {students} simulated students, {weeks} weeks each, workload x{load}", "",
             f"{'':24} {'effective min':>14} {'vs none':>9} {'missed':>8} {'vs none':>9} {'avg score':>10}"]
    for mode, s in summary.items():
        lines.append(f"{mode:24} {s['effective']:14.1f} {s['effective_diff']:+9.1f} "
                     f"{s['missed']:8.2f} {s['missed_diff']:+9.2f} {s['mean_f']:10.3f}")
    lines += ["", "'vs none' is the average per-student difference from the no-learning run (same "
              "goals, free hours and luck). 95% confidence intervals:"]
    for mode, s in summary.items():
        if mode == "no learning":
            continue
        e, m = s["effective_ci"], s["missed_ci"]
        lines.append(f"  {mode:24} effective {e[0]:+.1f} to {e[1]:+.1f}    missed {m[0]:+.2f} to {m[1]:+.2f}")
    return "\n".join(lines)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--students", type=int, default=20)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--weeks", type=int, default=WEEKS)
    ap.add_argument("--load", type=float, default=1.0)
    args = ap.parse_args()
    result = run(args.students, args.seed, args.weeks, args.load, progress=lambda m: print(m, flush=True))
    print()
    print(format_summary(summarise(result), args.students, args.weeks, args.load))
