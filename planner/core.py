import math
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta

import numpy as np

CELL_MIN = 30           # the planner thinks in 30-minute cells
SLOTS = ["morning", "afternoon", "evening", "night"]
LENGTHS = [30, 60, 90]

# ---- hard rule -------------------------------------------------------------
MAX_DAILY_MIN = 240     # never plan more than this per day

# ---- soft costs (tune these) ------------------------------------------------
SOFT_DAILY_MIN = 150    # above this a day counts as overloaded
W_SHORT = 3.0           # per minute of work that will not be done before its deadline
W_PROD = 0.5            # per minute x (1 - quality): studying at a bad time or length
W_LATE = 2.0            # per minute scheduled after the deadline (wasted)
W_EXCESS = 0.5          # per minute of over-planning beyond what the task needs
W_LOAD = 0.02           # overloaded days, per minute squared above SOFT_DAILY_MIN

T_START, T_END = 30.0, 0.3   # annealing temperature schedule


def slot_of(dt):
    h = dt.hour
    return "morning" if h < 12 else "afternoon" if h < 17 else "evening" if h < 21 else "night"


@dataclass(frozen=True)
class Cell:
    start: datetime
    slot: str
    window: int     # cells in the same free window share an id
    day: int        # days since the planning start


@dataclass(frozen=True)
class Task:
    task_id: int
    task_type: str
    deadline: datetime
    remaining_min: float    # work left, in planned minutes


@dataclass(frozen=True)
class Block:
    task_id: int
    cell: int       # index of the first cell
    n: int          # number of cells: 1, 2 or 3  ->  30, 60 or 90 minutes


def build_cells(windows, now, days=14):
    """windows: {weekday (0=Mon): [("08:00", "12:00"), ...]} -> list of free 30-min cells."""
    cells, wid = [], 0
    day0 = now.replace(hour=0, minute=0, second=0, microsecond=0)
    for d in range(days):
        day = day0 + timedelta(days=d)
        for start_s, end_s in sorted(windows.get(day.weekday(), [])):
            sh, sm = map(int, start_s.split(":"))
            eh, em = map(int, end_s.split(":"))
            t, end = day.replace(hour=sh, minute=sm), day.replace(hour=eh, minute=em)
            made = False
            while t + timedelta(minutes=CELL_MIN) <= end:
                if t >= now:
                    cells.append(Cell(t, slot_of(t), wid, d))
                    made = True
                t += timedelta(minutes=CELL_MIN)
            if made:
                wid += 1
    return cells


class Problem:
    """Everything the planner needs to know. Has no database dependency."""

    def __init__(self, tasks, windows, now, quality, time_ratio=None, days=14):
        self.now = now
        self.tasks = {t.task_id: t for t in tasks}
        self.cells = build_cells(windows, now, days)
        self.q = {(s, l): float(quality(s, l)) for s in SLOTS for l in LENGTHS}
        ratio = time_ratio or (lambda task_type: 1.0)
        self.required = {t.task_id: t.remaining_min * ratio(t.task_type) for t in tasks}
        self.urgency = {
            t.task_id: 1 + 2 / max(1.0, (t.deadline - now).total_seconds() / 86400)
            for t in tasks
        }
        self.ends = [tuple(c.start + timedelta(minutes=m) for m in LENGTHS) for c in self.cells]

    # ---- hard constraints ---------------------------------------------------
    def feasible(self, plan):
        """No overlaps, every block inside one free window, daily limit respected."""
        used, day_min = set(), defaultdict(int)
        for b in plan:
            if b.task_id not in self.tasks or b.n not in (1, 2, 3):
                return False
            if b.cell < 0 or b.cell + b.n > len(self.cells):
                return False
            window = self.cells[b.cell].window
            for i in range(b.cell, b.cell + b.n):
                if i in used or self.cells[i].window != window:
                    return False
                used.add(i)
            day = self.cells[b.cell].day
            day_min[day] += b.n * CELL_MIN
            if day_min[day] > MAX_DAILY_MIN:
                return False
        return True

    # ---- soft costs ---------------------------------------------------------
    def delivered(self, plan):
        """Useful work each task gets from blocks that finish before its deadline."""
        got = defaultdict(float)
        for b in plan:
            length = b.n * CELL_MIN
            if self.ends[b.cell][b.n - 1] <= self.tasks[b.task_id].deadline:
                got[b.task_id] += length * self.q[(self.cells[b.cell].slot, length)]
        return got

    def cost(self, plan):
        total, day_min = 0.0, defaultdict(int)
        got = defaultdict(float)
        for b in plan:
            cell, length = self.cells[b.cell], b.n * CELL_MIN
            quality = self.q[(cell.slot, length)]
            day_min[cell.day] += length
            total += W_PROD * length * (1 - quality)
            if self.ends[b.cell][b.n - 1] <= self.tasks[b.task_id].deadline:
                got[b.task_id] += length * quality
            else:
                total += W_LATE * length
        for tid, need in self.required.items():
            total += W_SHORT * self.urgency[tid] * max(0.0, need - got[tid])
            total += W_EXCESS * max(0.0, got[tid] - 1.1 * need)
        for m in day_min.values():
            if m > SOFT_DAILY_MIN:
                total += W_LOAD * (m - SOFT_DAILY_MIN) ** 2
        return total

    def summary(self, plan):
        got, day_min = self.delivered(plan), defaultdict(int)
        for b in plan:
            day_min[self.cells[b.cell].day] += b.n * CELL_MIN
        short = {tid: max(0.0, need - got[tid]) for tid, need in self.required.items()}
        return {
            "cost": round(self.cost(plan), 1),
            "tasks_at_risk": sum(1 for tid, s in short.items() if s > 0.05 * self.required[tid]),
            "shortfall_min": round(sum(short.values())),
            "overloaded_days": sum(1 for m in day_min.values() if m > SOFT_DAILY_MIN),
            "blocks": len(plan),
        }

    # ---- annealing moves ----------------------------------------------------
    def neighbour(self, plan, rng):
        plan = list(plan)
        ids = list(self.tasks)
        r = rng.random()
        if not plan or r < 0.05:                                  # insert a block
            plan.append(Block(int(rng.choice(ids)), int(rng.integers(len(self.cells))),
                              int(rng.integers(1, 4))))
            return plan
        i = int(rng.integers(len(plan)))
        b = plan[i]
        if r < 0.45:                                              # move
            if rng.random() < 0.5:
                cell = int(rng.integers(len(self.cells)))
            else:
                cell = b.cell + int(rng.integers(-6, 7))
            plan[i] = Block(b.task_id, cell, b.n)
        elif r < 0.60:                                            # swap tasks of two blocks
            j = int(rng.integers(len(plan)))
            plan[i], plan[j] = (Block(plan[j].task_id, b.cell, b.n),
                                Block(b.task_id, plan[j].cell, plan[j].n))
        elif r < 0.75:                                            # resize
            plan[i] = Block(b.task_id, b.cell, int(rng.choice([n for n in (1, 2, 3) if n != b.n])))
        elif r < 0.90 and b.n >= 2:                               # split into two blocks
            first = int(rng.integers(1, b.n))
            plan[i] = Block(b.task_id, b.cell, first)
            plan.append(Block(b.task_id, int(rng.integers(len(self.cells))), b.n - first))
        else:                                                     # remove
            del plan[i]
        return plan


def greedy_plan(problem, start_plan=()):
    """Earliest-deadline-first: fill the earliest free cells with each task, most urgent first.
    Given a start_plan, only tops up the tasks that still have work left."""
    cells = problem.cells
    plan = list(start_plan)
    used, day_min = set(), defaultdict(int)
    for b in plan:
        used.update(range(b.cell, b.cell + b.n))
        day_min[cells[b.cell].day] += b.n * CELL_MIN
    got = problem.delivered(plan)

    for task in sorted(problem.tasks.values(), key=lambda t: t.deadline):
        need = problem.required[task.task_id] - got[task.task_id]
        i = 0
        while need > 0 and i < len(cells):
            placed = False
            for n in (2, 1):                                      # try 60 min, then 30
                if i + n > len(cells):
                    continue
                if any(j in used or cells[j].window != cells[i].window for j in range(i, i + n)):
                    continue
                if problem.ends[i][n - 1] > task.deadline:
                    continue
                if day_min[cells[i].day] + n * CELL_MIN > MAX_DAILY_MIN:
                    continue
                length = n * CELL_MIN
                plan.append(Block(task.task_id, i, n))
                used.update(range(i, i + n))
                day_min[cells[i].day] += length
                need -= length * problem.q[(cells[i].slot, length)]
                i += n
                placed = True
                break
            if not placed:
                i += 1
    return plan


def optimise(problem, plan, iterations=4000, t_start=T_START, t_end=T_END, seed=0):
    """Simulated annealing. t_start=0 turns it into plain hill climbing."""
    rng = np.random.default_rng(seed)
    current, cur_cost = plan, problem.cost(plan)
    best, best_cost = current, cur_cost
    for k in range(iterations):
        temp = 0.0 if t_start == 0 else t_start * (t_end / t_start) ** (k / iterations)
        cand = problem.neighbour(current, rng)
        if not problem.feasible(cand):
            continue
        c = problem.cost(cand)
        delta = c - cur_cost
        if delta < 0 or (temp > 0 and rng.random() < math.exp(-delta / temp)):
            current, cur_cost = cand, c
            if c < best_cost:
                best, best_cost = cand, c
    return best, best_cost


def solve(problem, method="sa", start_plan=(), iterations=4000, seed=0):
    """method: 'greedy' (EDF only), 'hill' (EDF + hill climbing) or 'sa' (EDF + annealing)."""
    plan = greedy_plan(problem, start_plan)
    if method == "greedy":
        return plan
    return optimise(problem, plan, iterations, 0 if method == "hill" else T_START, seed=seed)[0]


def plan_to_records(problem, plan):
    """Plain dicts (task_id, start, length, slot): easy to save, show or send to the UI."""
    out = []
    for b in sorted(plan, key=lambda b: b.cell):
        c = problem.cells[b.cell]
        out.append({"task_id": b.task_id, "start": c.start,
                    "length": b.n * CELL_MIN, "slot": c.slot})
    return out


def records_to_plan(problem, records):
    """Turn old records back into blocks. Records that start before `now`, belong to
    finished tasks, or no longer fit are dropped."""
    index = {c.start: i for i, c in enumerate(problem.cells)}
    plan = []
    for r in records:
        i = index.get(r["start"])
        if i is None:
            continue
        b = Block(r["task_id"], i, r["length"] // CELL_MIN)
        if problem.feasible(plan + [b]):
            plan.append(b)
    return plan


def replan(problem, old_records, method="sa", iterations=3000, seed=0):
    """Call this when a session is missed or finished early. Build a new Problem from
    the current time with the updated remaining work, then pass the old plan in."""
    kept = records_to_plan(problem, old_records)
    return solve(problem, method, kept, iterations, seed)