# StudyQuest AI core

The AI core decides what a student should study, when, and for how long. It is pure Python and is kept separate from the Streamlit app, so it can be used and tested without any UI.

One `StudyOptimizer` holds the learned state for one student.

## What it does

- **Fruitfulness score:** measures how productive a session was (0 to 1) from the student's check-in, without testing them.
- **Thompson sampling bandits (Normal-Normal):** learn the best study method, time slot and session length. Each choice is its own bandit.
- **Time-estimate calibration:** learns how long tasks really take compared with the student's estimates.
- **Persistence:** saves and restores all learned state through SQLite.
- **Weekly planner:** builds a timetable with simulated annealing, explains every block, and replans after missed sessions.
- **Evaluation:** compares the bandits with simple baselines, and the planner with a naive equal-split plan.

## Project layout

```
ai_core/
    __init__.py        (empty)
    bandit.py          EpsilonGreedyBandit, kept as a baseline
    thompson.py        ThompsonBandit
    fruitfulness.py    fruitfulness_score
    calibration.py     TimeCalibrator
    optimizer.py       StudyOptimizer (the main entry point)
    storage.py         save_state, load_state, load_or_create
    evaluation.py      bandit comparison on a simulated student
    planner.py         weekly planner (simulated annealing), reasons, replanning
    planner_eval.py    planner against the equal-split baseline on random weeks
tests/                 unit tests for every module
run_evaluation.py          bandit comparison: tables, CSV curves and plots
run_planner_evaluation.py  planner comparison table
```

## Quick start

```python
from ai_core.storage import load_or_create, save_state

DB = "student_1.db"
opt = load_or_create(DB, ["quiz", "flashcard", "summary"])  # new, or restored from DB

# 1. Ask what to do next
session = opt.recommend_session()
# {'method': 'quiz', 'time_slot': 'morning', 'length': 25, 'reason': '...'}

# 2. After the session, send the check-in and the choices that were actually used
opt.process_checkin(
    session["method"], units_done=4, units_planned=5,
    focus=4, distractions=1, energy=3,
    time_slot=session["time_slot"], session_length=session["length"])

# 3. Optionally teach it how long a task really took
opt.record_task_time(estimated_minutes=60, actual_minutes=84, category="reading")
print(opt.calibrated_estimate(60, category="reading"))  # stays near 60 until it has data

# 4. Save after each check-in so nothing is lost on restart
save_state(opt, DB)
```

## Public functions

- `StudyOptimizer(study_modules, bandit=None, time_slots=None, session_lengths=None)`
  Creates an optimizer. `study_modules` is the list of study methods.
- `recommend_session()`
  Returns `method`, `time_slot`, `length` (minutes) and a `reason`. Works with no history.
- `process_checkin(method, units_done, units_planned, focus, distractions, energy, time_slot=None, session_length=None)`
  Scores the session (0 to 1) and updates the bandits. Returns the score.
- `record_task_time(estimated_minutes, actual_minutes, category=None)`
  Teaches the time calibrator.
- `calibrated_estimate(estimate_minutes, category=None)`
  Returns the student's estimate corrected by what has been learned.
- `get_next_recommendation()`
  Returns only the study method. Kept for the original interface.
- `process_student_feedback(method, score, passing_threshold=70)`
  Legacy pass/fail reward from a quiz score. Prefer `process_checkin`.
- `fruitfulness_score(units_done, units_planned, focus, distractions, energy)`
  The 0 to 1 score on its own (`ai_core.fruitfulness`).
- `save_state(optimizer, path)`
  Writes all learned state to a SQLite file, replacing any earlier state.
- `load_state(path)`
  Rebuilds an optimizer from a saved file.
- `load_or_create(path, study_modules, **options)`
  Loads the file if it exists, otherwise returns a fresh optimizer.

### Important: pass back the choices that were used

`process_checkin` only updates the time-slot and length bandits when `time_slot` and `session_length` are given. Pass back the values from `recommend_session()`, or those two decisions never learn.

## Check-in fields

| Field           | Type and range                               |
| --------------- | -------------------------------------------- |
| `units_done`    | number, 0 or more                            |
| `units_planned` | number, above 0                              |
| `focus`         | 1 to 5                                       |
| `distractions`  | count, 0 or more (5 or more scores the same) |
| `energy`        | 1 to 5                                       |

### Fruitfulness score weights

| Component    | Weight | How it is measured                         |
| ------------ | ------ | ------------------------------------------ |
| Completion   | 0.40   | units done against planned, capped at 100% |
| Focus        | 0.30   | self-rated, 1 to 5                         |
| Distractions | 0.20   | 0 distractions is best, 5 or more is worst |
| Energy       | 0.10   | self-rated, 1 to 5                         |

The weights and the rating scale are constants at the top of `ai_core/fruitfulness.py`.

## Defaults and cold start

- Time slots: `morning`, `afternoon`, `evening`, `night`.
- Session lengths: 25, 45 and 60 minutes.
- With no history, the first recommendation is the first method in your list, `morning` and 25 minutes. After the first check-in the bandits take over and explore the untried options.
- Pass `time_slots=` or `session_lengths=` to `StudyOptimizer` or `load_or_create` to change the options. These only apply to a new optimizer, not to one loaded from a file.

## The `reason` text

Each recommendation includes a short explanation, for example:

> Method quiz: worked well in 6 of 8 sessions. Time slot evening: worked well in 3 of 4 sessions. Length 25 min: not tried yet, worth testing.

A session counts as "worked well" when its fruitfulness score is 0.6 or higher.

## Persistence notes

- One state file holds one student. For several students, use one file per student.
- `save_state` writes in a single transaction, so a crash cannot leave a half-written file.
- Only optimizers using the default Thompson bandits can be saved. Passing the epsilon-greedy baseline raises `TypeError`.
- `load_state` raises `FileNotFoundError` if the file is missing and `ValueError` if it is not a valid state file.
- State files (`*.db`) should be listed in `.gitignore`.

## Weekly planner

`ai_core/planner.py` plans a week of study blocks. Tasks are split into 45-minute blocks, and the planner chooses a day and slot for each one. Days are 0-based (`deadline_day=0` is the first day of the plan).

```python
from ai_core.planner import (PlannerConfig, StudyPlanProblem, Task, plan_week,
                             explain_plan, replan, effectiveness_from_optimizer)
from ai_core.storage import load_or_create

opt = load_or_create("student_1.db", ["quiz", "flashcard", "summary"])  # the student's optimizer

# Use what the time-slot bandit has learned about this student
config = PlannerConfig(slot_effectiveness=effectiveness_from_optimizer(opt))
tasks = [Task("Lab report", minutes=135, deadline_day=2),
         Task("AI project", minutes=270, deadline_day=5, importance=1.5)]
problem = StudyPlanProblem(tasks, config)

result = plan_week(problem, seed=1)                  # result.timetable, result.score, result.breakdown
for row in explain_plan(problem, result.timetable):  # one reason per block
    print(row["day"], row["slot"], row["task"], "-", row["reason"])

# Sessions were missed: replan the rest of the week, starting at day 3
rp = replan(problem, completed={"Lab report": 2}, from_day=3)
# rp.problem and rp.result cover the remaining days only; rp.overdue_tasks lists late tasks
```

- `plan_week(problem, iterations=6000, seed=None)`
  The recommended entry point. Runs simulated annealing starting from the equal-split plan, so the result is never worse than it.
- `anneal(problem, iterations, start_temp, end_temp, seed, initial)`
  The general annealing loop, if you want to start from a different timetable.
- `explain_plan(problem, timetable, day_names=None)`
  Returns one row per block with a short, factual reason.
- `replan(problem, completed, from_day)`
  Re-plans the remaining work after missed sessions. `completed` maps task name to blocks done.
- `equal_split_timetable(problem)`
  The naive baseline: each task spread evenly over the days before its deadline, first free slot, ignoring slot quality and daily limits.
- `plan_metrics(problem, timetable)`
  Late blocks, tasks missed, overload minutes, clashes and the objective score for any timetable.
- `format_timetable(problem, timetable, day_names=None)`
  Draws the week as a text grid.

### What the planner optimises

The score is urgency-weighted effective minutes (block length times how good the slot is for this student, weighted by deadline and importance) minus penalties. Defaults in `PlannerConfig`:

| Penalty               | Default | Meaning                                          |
| --------------------- | ------- | ------------------------------------------------ |
| Clash                 | 300     | per block double-booked in the same day and slot |
| Late                  | 200     | per block after its deadline (it earns nothing)  |
| Missing rest          | 60      | per missing fully free day                       |
| Overload              | 1       | per minute above 135 minutes on a day            |

Clash is the highest so a double-booked plan is never preferred to a late one, and late is above overload so a missed deadline costs more than a long day.

## Evaluation

```
python run_evaluation.py            # bandits vs epsilon-greedy, random and equal split
python run_planner_evaluation.py    # planner vs the equal-split plan on random weeks
```

Both write tables to `evaluation_output/`. `run_evaluation.py` also writes CSV curves, and PNG plots if matplotlib is installed.

## Errors

Invalid input raises `ValueError` and changes nothing:

- an unknown study method, time slot or session length
- `units_planned` of 0 or less, or negative `units_done` or `distractions`
- `focus` or `energy` outside 1 to 5
- an estimated or actual task time of 0 or less
- a task with no name, no minutes or a deadline outside the plan, duplicate task names, or more blocks than slots
- replanning with nothing left to plan, an unknown task name, or more remaining blocks than remaining slots

## Running the tests

From the project root:

```
python -m unittest discover tests -v
```