from dataclasses import dataclass

import numpy as np

TIME_SLOTS = ["morning", "afternoon", "evening", "night"]
LENGTHS = [30, 60, 90]
TASK_TYPES = ["reading", "problem_solving", "writing", "revision"]

SLOT_WINDOWS = {
    "morning": ("08:00", "12:00"),
    "afternoon": ("13:00", "17:00"),
    "evening": ("18:00", "21:00"),
    "night": ("21:00", "23:30"),
}


@dataclass
class StudentProfile:
    """Hidden 'ground truth' about one simulated student."""
    name: str
    slot_quality: dict      # time_slot -> 0..1, how productive they are then
    length_quality: dict    # session length -> 0..1
    time_factor: dict       # task_type -> true time / planned time (1.0 = accurate)
    base_focus: float       # typical focus on the 1-5 scale
    base_energy: float      # typical energy on the 1-5 scale
    miss_prob: float        # chance of skipping a planned session
    overrun_sd: float       # how much actual minutes vary from planned


def best_arm(profile):
    """The true best (time_slot, length) for this student, used to judge Thompson sampling."""
    return max(
        ((s, l) for s in TIME_SLOTS for l in LENGTHS),
        key=lambda a: profile.slot_quality[a[0]] * profile.length_quality[a[1]],
    )


def generate_profiles(n=20, seed=42):
    rng = np.random.default_rng(seed)
    profiles = []
    for i in range(n):
        best_slot = str(rng.choice(TIME_SLOTS))
        best_len = int(rng.choice(LENGTHS))
        slot_quality = {
            s: float(rng.uniform(0.85, 1.0) if s == best_slot else rng.uniform(0.4, 0.8))
            for s in TIME_SLOTS
        }
        length_quality = {
            l: float(rng.uniform(0.9, 1.0) if l == best_len else rng.uniform(0.6, 0.85))
            for l in LENGTHS
        }
        time_factor = {t: float(rng.uniform(0.9, 1.8)) for t in TASK_TYPES}
        profiles.append(StudentProfile(
            name=f"Sim Student {i + 1:02d}",
            slot_quality=slot_quality,
            length_quality=length_quality,
            time_factor=time_factor,
            base_focus=float(rng.uniform(2.5, 4.2)),
            base_energy=float(rng.uniform(2.5, 4.0)),
            miss_prob=float(rng.uniform(0.05, 0.25)),
            overrun_sd=float(rng.uniform(0.05, 0.2)),
        ))
    return profiles