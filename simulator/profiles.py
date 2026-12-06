from dataclasses import dataclass

import numpy as np

from common.constants import METHODS, SESSION_LENGTHS, TASK_TYPES, TIME_SLOTS


@dataclass
class StudentProfile:
    """Hidden 'ground truth' about one simulated student."""
    name: str
    slot_quality: dict      # time_slot -> 0..1, how productive they are then
    length_quality: dict    # session length -> 0..1
    method_quality: dict    # study method -> 0..1
    time_factor: dict       # task_type -> true time / planned time (1.0 = accurate)
    base_focus: float       # typical focus on the 1-5 scale
    base_energy: float      # typical energy on the 1-5 scale
    miss_prob: float        # chance of skipping a planned session
    overrun_sd: float       # how much actual minutes vary from planned


def best_arm(profile):
    """The true best (time_slot, length) for this student, used to judge the planner."""
    return max(
        ((s, n) for s in TIME_SLOTS for n in SESSION_LENGTHS),
        key=lambda a: profile.slot_quality[a[0]] * profile.length_quality[a[1]],
    )


def _qualities(rng, options, best_low=0.9, other=(0.6, 0.85)):
    best = options[int(rng.integers(len(options)))]
    return {o: float(rng.uniform(best_low, 1.0) if o == best else rng.uniform(*other))
            for o in options}


def generate_profiles(n=20, seed=42):
    rng = np.random.default_rng(seed)
    profiles = []
    for i in range(n):
        profiles.append(StudentProfile(
            name=f"Sim Student {i + 1:02d}",
            slot_quality=_qualities(rng, TIME_SLOTS, 0.85, (0.4, 0.8)),
            length_quality=_qualities(rng, SESSION_LENGTHS),
            method_quality=_qualities(rng, METHODS),
            time_factor={t: float(rng.uniform(0.8, 1.5)) for t in TASK_TYPES},
            base_focus=float(rng.uniform(2.5, 4.2)),
            base_energy=float(rng.uniform(2.5, 4.0)),
            miss_prob=float(rng.uniform(0.05, 0.25)),
            overrun_sd=float(rng.uniform(0.05, 0.2)),
        ))
    return profiles
