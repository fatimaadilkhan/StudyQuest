"""Shared constants for StudyQuest. Every part of the project imports these
instead of defining its own copy, so the UI, the AI core and the planner always agree."""

# When in the day a session happens. Four names, used by the bandit and the planner.
TIME_SLOTS = ["morning", "afternoon", "evening", "night"]
# Representative start hour of each slot (used to show a recommendation as a clock time).
SLOT_HOURS = {"morning": 9, "afternoon": 14, "evening": 18, "night": 21}

# The free-time window of each slot. The planner uses these to turn "hours free per day" into
# real time windows, and the simulator uses them to place sessions.
SLOT_WINDOWS = {
    "morning": ("08:00", "12:00"),
    "afternoon": ("13:00", "17:00"),
    "evening": ("18:00", "21:00"),
    "night": ("21:00", "23:30"),
}

# Session lengths (minutes) the bandit and the planner choose between.
SESSION_LENGTHS = [30, 60, 90]

# What kind of work a goal is. Time-estimate calibration is kept per task type.
TASK_TYPES = ["Reading", "Problem sets", "Notes", "Revision", "Coding", "Writing"]

# How the student studies in a session. The method bandit chooses between these.
METHODS = ["Reading", "Practice", "Active recall", "Notes", "Revision"]

# Distractions are recorded as a count. This many or more scores zero for calm.
DISTRACTION_CAP = 5


def slot_of_hour(hour):
    """Hour of the day (0-23) -> time slot name. 05:00-11:59 morning, 12:00-16:59 afternoon,
    17:00-20:59 evening, everything else night."""
    if 5 <= hour < 12:
        return "morning"
    if 12 <= hour < 17:
        return "afternoon"
    if 17 <= hour < 21:
        return "evening"
    return "night"


def nearest_length(minutes):
    """Round a session length in minutes to the closest allowed option (30, 60 or 90)."""
    return min(SESSION_LENGTHS, key=lambda length: abs(length - minutes))
