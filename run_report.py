"""Run the evaluations for the report: saves bar charts (PNG) and every number (results.txt).

From the project root:

    python run_report.py                       # everything, 20 students, 8 weeks (a few minutes)
    python run_report.py --quick               # small and fast, to check it works
    python run_report.py --only planner        # just one part: planner, calibration or system
    python run_report.py --loads 1.0 1.5       # which goal-size multipliers to use

What it produces in report_output/ (or --out):

    planner_comparison.png    greedy vs hill climbing vs simulated annealing
    full_system.png           learning vs no learning, one group of bars per workload
    ablation_load_<x>.png     which part of learning helps, per workload
    calibration.png           time-estimate error before and after calibration
    results.txt               all the numbers behind the charts, plus the settings used

`system` runs the full-system comparison and the ablation together, because the ablation's
"full learning" and "no learning" runs are exactly the full-system comparison.

Needs matplotlib (pip install matplotlib).
"""
import argparse
import sqlite3
import sys
import time
from pathlib import Path

import numpy as np

sys.path.append(str(Path(__file__).resolve().parent))

import matplotlib

matplotlib.use("Agg")                       # write image files, no window needed
import matplotlib.pyplot as plt             # noqa: E402

from database.db import SCHEMA_PATH                                     # noqa: E402
from planner import ablation_eval, calibration_eval                     # noqa: E402
from planner.core import Problem, solve                                 # noqa: E402
from planner.db_io import estimate_quality, load_windows                # noqa: E402
from planner.evaluate import NOW, make_tasks                            # noqa: E402
from planner.full_system_eval import bootstrap_ci                       # noqa: E402
from simulator.profiles import generate_profiles                        # noqa: E402
from simulator.simulate import simulate_student                         # noqa: E402

COLOURS = {"greedy": "#9aa5b1", "hill": "#4c78a8", "sa": "#f58518",
           "no learning": "#9aa5b1", "learning": "#2a9d8f",
           "before": "#9aa5b1", "after": "#2a9d8f"}
PLANNER_NAMES = {"greedy": "Greedy (EDF)", "hill": "Hill climbing", "sa": "Simulated annealing"}
DISCLAIMER = ("The simulator tests controlled conditions. It does not prove the system works "
              "for every real student.")


# ---- planner: greedy vs hill climbing vs annealing -------------------------------------------

def build_database(students, seed, weeks=8):
    """Simulated students in a throw-away in-memory database (same steps as simulator.simulate.main)."""
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA_PATH.read_text())
    rng = np.random.default_rng(seed)
    for profile in generate_profiles(students, seed):
        simulate_student(conn, profile, rng, weeks)
    conn.commit()
    return conn


def planner_comparison(students, iterations, seed=42, weeks=8):
    """Same loop as planner.evaluate.compare_methods, but returns the averages instead of printing."""
    conn = build_database(students, seed, weeks)
    rng = np.random.default_rng(seed)
    methods = ["greedy", "hill", "sa"]
    totals = {m: {} for m in methods}
    ids = [r[0] for r in conn.execute("SELECT student_id FROM students ORDER BY 1")]
    for sid in ids:
        problem = Problem(make_tasks(rng), load_windows(conn, sid), NOW, estimate_quality(conn, sid))
        for m in methods:
            for k, v in problem.summary(solve(problem, m, iterations=iterations, seed=sid)).items():
                totals[m][k] = totals[m].get(k, 0) + v
    conn.close()
    return {m: {k: v / len(ids) for k, v in t.items()} for m, t in totals.items()}


def planner_text(result, students, iterations):
    lines = [f"Planner comparison: average over {students} simulated students ({iterations} iterations)", "",
             f"{'method':22} {'cost':>8} {'tasks at risk':>14} {'shortfall min':>14} {'overloaded days':>16}"]
    for m, s in result.items():
        lines.append(f"{PLANNER_NAMES[m]:22} {s['cost']:8.1f} {s['tasks_at_risk']:14.2f} "
                     f"{s['shortfall_min']:14.1f} {s['overloaded_days']:16.2f}")
    return "\n".join(lines)


def label_bars(ax, bars, fmt):
    """Write the value above each bar, then leave headroom above the tallest bar on the axis."""
    for bar in bars:
        ax.annotate(fmt(bar.get_height()), (bar.get_x() + bar.get_width() / 2, bar.get_height()),
                    ha="center", va="bottom", fontsize=8, xytext=(0, 2), textcoords="offset points")
    top = max((patch.get_height() for patch in ax.patches), default=0)
    ax.set_ylim(0, top * 1.15 if top > 0 else 1)


def chart_planner(result, students, path):
    panels = [("cost", "Schedule cost"), ("tasks_at_risk", "Tasks at risk of missing deadline"),
              ("shortfall_min", "Shortfall (minutes)"), ("overloaded_days", "Overloaded days")]
    fig, axes = plt.subplots(1, 4, figsize=(14, 4))
    for ax, (key, title) in zip(axes, panels):
        methods = list(result)
        bars = ax.bar([PLANNER_NAMES[m].replace(" ", "\n", 1) for m in methods],
                      [result[m][key] for m in methods], color=[COLOURS[m] for m in methods])
        label_bars(ax, bars, lambda v: f"{v:.1f}" if v >= 10 else f"{v:.2f}")
        ax.set_title(title, fontsize=10)
        ax.grid(axis="y", alpha=0.3)
        ax.set_axisbelow(True)
    fig.suptitle(f"Planner comparison, average over {students} simulated students (lower is better)")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


# ---- full system and ablation ----------------------------------------------------------------

def system_text(rows, students, weeks, load):
    """Full-system comparison, in the same wording as planner/full_system_eval.py."""
    learn, none = rows["full learning"], rows["no learning"]
    lines = [f"Full-system evaluation: {students} simulated students, {weeks} weeks each, workload x{load}", "",
             f"{'':12} {'effective min':>14} {'missed deadlines':>17} {'goals due':>10} {'avg score':>10}"]
    for name, rs in (("learning", learn), ("no learning", none)):
        lines.append(f"{name:12} {np.mean([r['effective'] for r in rs]):14.1f} "
                     f"{np.mean([r['missed'] for r in rs]):17.2f} {np.mean([r['due'] for r in rs]):10.1f} "
                     f"{np.mean([r['mean_f'] for r in rs]):10.3f}")
    for key, label, better in (("effective", "Effective study minutes", "more"),
                               ("missed", "Missed deadlines", "fewer")):
        diffs = np.array([a[key] - b[key] for a, b in zip(learn, none)])
        lo, hi = bootstrap_ci(diffs)
        wins = int(np.sum(diffs > 0) if better == "more" else np.sum(diffs < 0))
        ties = int(np.sum(diffs == 0))
        lines.append(f"\n{label}: learning minus no learning = {diffs.mean():+.2f} per student "
                     f"(95% CI {lo:+.2f} to {hi:+.2f}). Learning better for {wins} of {students} "
                     f"students{f', {ties} tied' if ties else ''}.")
    return "\n".join(lines)


def chart_system(by_load, students, path):
    loads = list(by_load)
    fig, (ax_eff, ax_miss) = plt.subplots(1, 2, figsize=(11, 4.2))
    x, width = np.arange(len(loads)), 0.38
    for ax, key, title, fmt in ((ax_eff, "effective", "Effective study minutes per student (higher is better)",
                                 lambda v: f"{v:.0f}"),
                                (ax_miss, "missed", "Missed deadlines per student (lower is better)",
                                 lambda v: f"{v:.1f}")):
        for offset, (mode, label) in zip((-width / 2, width / 2), (("no learning", "No learning"),
                                                                   ("full learning", "Learning"))):
            values = [np.mean([r[key] for r in by_load[load][mode]]) for load in loads]
            bars = ax.bar(x + offset, values, width, label=label, color=COLOURS[label.lower()])
            label_bars(ax, bars, fmt)
        ax.set_xticks(x, [f"workload x{load}" for load in loads])
        ax.set_title(title, fontsize=10)
        ax.grid(axis="y", alpha=0.3)
        ax.set_axisbelow(True)
    ax_eff.legend()
    fig.suptitle(f"Full system: learning vs no learning ({students} simulated students)")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def chart_ablation(summary, students, load, path):
    modes = list(summary)
    colours = ["#2a9d8f", "#4c78a8", "#e9c46a", "#9aa5b1"]
    fig, (ax_eff, ax_miss) = plt.subplots(1, 2, figsize=(12, 4.4))
    for ax, key, title, fmt in ((ax_eff, "effective", "Effective study minutes per student (higher is better)",
                                 lambda v: f"{v:.0f}"),
                                (ax_miss, "missed", "Missed deadlines per student (lower is better)",
                                 lambda v: f"{v:.1f}")):
        bars = ax.bar([m.replace(" only", "\nonly").replace("full ", "full\n").replace("no ", "no\n")
                       for m in modes], [summary[m][key] for m in modes], color=colours)
        label_bars(ax, bars, fmt)
        ax.set_title(title, fontsize=10)
        ax.grid(axis="y", alpha=0.3)
        ax.set_axisbelow(True)
    fig.suptitle(f"Which part of learning helps? Workload x{load}, {students} simulated students")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


# ---- calibration -----------------------------------------------------------------------------

def chart_calibration(s, path):
    fig, (ax_line, ax_bar) = plt.subplots(1, 2, figsize=(11, 4.2), gridspec_kw={"width_ratios": [2, 1]})
    tasks = np.arange(1, s["tasks"] + 1)
    ax_line.plot(tasks, s["by_task_before"], marker="o", label="Before calibration", color=COLOURS["before"])
    ax_line.plot(tasks, s["by_task_after"], marker="o", label="After calibration", color=COLOURS["after"])
    ax_line.set_xlabel("Task number (calibrator has seen all earlier tasks)")
    ax_line.set_ylabel("Mean absolute % error")
    ax_line.set_ylim(bottom=0)
    ax_line.grid(alpha=0.3)
    ax_line.legend()
    bars = ax_bar.bar(["Before", "After"], [s["before"], s["after"]],
                      color=[COLOURS["before"], COLOURS["after"]])
    label_bars(ax_bar, bars, lambda v: f"{v:.1f}%")
    ax_bar.set_title("All tasks", fontsize=10)
    ax_bar.grid(axis="y", alpha=0.3)
    ax_bar.set_axisbelow(True)
    fig.suptitle(f"Time-estimate error against the true duration ({s['students']} simulated students)")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


# ---- main ------------------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", choices=["planner", "calibration", "system"], action="append",
                    help="run just this part (repeat the flag for several)")
    ap.add_argument("--students", type=int, default=20)
    ap.add_argument("--weeks", type=int, default=8)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--loads", type=float, nargs="+", default=[1.0, 2.0],
                    help="goal-size multipliers for the full-system and ablation runs (default 1.0 2.0)")
    ap.add_argument("--iterations", type=int, default=4000, help="annealing iterations in the planner comparison")
    ap.add_argument("--out", default="report_output")
    ap.add_argument("--quick", action="store_true", help="4 students, 3 weeks, 1000 iterations")
    args = ap.parse_args()
    if args.quick:
        args.students, args.weeks, args.iterations = 4, 3, 1000
    parts = args.only or ["planner", "calibration", "system"]

    out = Path(args.out)
    out.mkdir(exist_ok=True)
    texts = [f"StudyQuest evaluation results\nsettings: students={args.students}, weeks={args.weeks}, "
             f"seed={args.seed}, workloads={args.loads}, planner iterations={args.iterations}"]
    started = time.time()

    if "planner" in parts:
        print("Planner comparison ...", flush=True)
        result = planner_comparison(args.students, args.iterations, args.seed, args.weeks)
        chart_planner(result, args.students, out / "planner_comparison.png")
        texts.append(planner_text(result, args.students, args.iterations))

    if "calibration" in parts:
        print("Time calibration ...", flush=True)
        summary = calibration_eval.summarise(calibration_eval.run(args.students, args.seed))
        chart_calibration(summary, out / "calibration.png")
        texts.append(calibration_eval.format_summary(summary))
        texts.append("Assumptions: estimates of 60, 90 or 120 minutes; the recorded actual duration is "
                     "the true duration times exp(Normal(0, sigma)) with sigma = each student's overrun_sd.")

    if "system" in parts:
        by_load = {}
        for load in args.loads:
            print(f"Full system and ablation, workload x{load} (slowest part) ...", flush=True)
            by_load[load] = ablation_eval.run(args.students, args.seed, args.weeks, load,
                                              progress=lambda m: print(m, flush=True))
            summary = ablation_eval.summarise(by_load[load])
            chart_ablation(summary, args.students, load, out / f"ablation_load_{load}.png")
            texts.append(system_text(by_load[load], args.students, args.weeks, load))
            texts.append(ablation_eval.format_summary(summary, args.students, args.weeks, load))
        chart_system(by_load, args.students, out / "full_system.png")

    texts.append(DISCLAIMER)
    (out / "results.txt").write_text("\n\n".join(texts) + "\n")
    print(f"\nDone in {time.time() - started:.0f}s. Files in {out}/:")
    for p in sorted(out.iterdir()):
        print("  ", p.name)


if __name__ == "__main__":
    main()
