"""What the rest of the team imports from the simulator.

  generate_sessions(goals, days)  example sessions for the UI demo (used by ui/ai_bridge.py)
  SimulatedStudent(profile, ...)  one simulated student as a bandit problem, with the
                                  arms / true_means / best_arm / reward(arm) that
                                  ai_core/evaluation.py expects from a student
"""
from datetime import datetime, timedelta

import numpy as np

from common.constants import METHODS, SESSION_LENGTHS, SLOT_HOURS, TASK_TYPES, TIME_SLOTS
from simulator.profiles import generate_profiles
from simulator.simulate import simulate_session

DEMO_SEED = 7


def generate_sessions(goals, days=21, seed=DEMO_SEED):
    """Example sessions for the last `days` days, as the UI's session dicts."""
    rng = np.random.default_rng(seed)
    profile = generate_profiles(1, seed)[0]
    active = [g for g in goals if not g.get("completed")] or list(goals)
    today = datetime.now().replace(minute=0, second=0, microsecond=0)
    out = []
    for back in range(days, 0, -1):
        if rng.random() < 0.25:                                  # a rest day
            continue
        for _ in range(int(rng.choice([1, 2], p=[0.6, 0.4]))):
            slot = str(rng.choice(TIME_SLOTS))
            length = int(rng.choice(SESSION_LENGTHS))
            goal = active[int(rng.integers(len(active)))] if active else None
            task_type = goal["task_type"] if goal else str(rng.choice(TASK_TYPES))
            r = simulate_session(profile, task_type, slot, length, rng)
            started = (today - timedelta(days=back)).replace(hour=SLOT_HOURS[slot])
            started += timedelta(minutes=int(rng.integers(0, 45)))
            out.append({
                "started_at": started.isoformat(timespec="seconds"),
                "minutes": round(r["actual_minutes"], 1),
                "units_done": int(r["units_completed"] >= 0.35),
                "focus": r["focus"],
                "distractions": r["distractions"],
                "energy": r["energy"],
                "method": r["method"],
                "goal_id": goal["id"] if goal else None,
            })
    return out


class SimulatedStudent:
    """One simulated student seen as a bandit problem.

    dimension chooses what the bandit picks: "slot", "length" or "method". The other
    choices are drawn at random, so true_means[arm] is the average score of that arm.
    """
    ARMS = {"slot": TIME_SLOTS, "length": SESSION_LENGTHS, "method": METHODS}

    def __init__(self, profile, dimension="slot", seed=None, samples=300):
        if dimension not in self.ARMS:
            raise ValueError(f"dimension must be one of {list(self.ARMS)}")
        self.profile, self.dimension = profile, dimension
        self.arms = list(self.ARMS[dimension])
        self._rng = np.random.default_rng(seed)
        estimator = np.random.default_rng(12345)                 # fixed, so true_means never change
        self.true_means = {
            arm: float(np.mean([self._session(arm, estimator)["fruitfulness"]
                                for _ in range(samples)]))
            for arm in self.arms
        }

    @property
    def best_arm(self):
        return max(self.true_means, key=lambda arm: self.true_means[arm])

    def _session(self, arm, rng):
        choice = {"slot": str(rng.choice(TIME_SLOTS)), "length": int(rng.choice(SESSION_LENGTHS)),
                  "method": str(rng.choice(METHODS))}
        choice[self.dimension] = arm
        return simulate_session(self.profile, str(rng.choice(TASK_TYPES)), choice["slot"],
                                choice["length"], rng, choice["method"])

    def reward(self, arm):
        """One noisy fruitfulness score (0-1) for a session that uses this arm."""
        if arm not in self.true_means:
            raise ValueError(f"Unknown arm: {arm!r}. Valid arms: {self.arms}")
        return self._session(arm, self._rng)["fruitfulness"]
