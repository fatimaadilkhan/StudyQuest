"""
config.py  -  shared constants for the StudyQuest UI.

Everything that more than one file needs (task types, study methods,
avatars, default free time...) lives here so we only change it in ONE place.
"""

# What kind of work a goal is (time-estimate calibration is kept per task type).
TASK_TYPES = ["Reading", "Problem sets", "Notes", "Revision", "Coding", "Writing"]

TASK_ICONS = {
    "Reading": "📖", "Problem sets": "🧮", "Notes": "📝",
    "Revision": "🔁", "Coding": "💻", "Writing": "✍️",
}

# Study methods a student can choose for a session.
METHODS = ["Reading", "Practice", "Active recall", "Notes", "Revision"]

# Emoji heroes the student can pick from.
AVATARS = ["🦊", "🐼", "🐸", "🦉", "🐙", "🐱", "🦁", "🐲"]

DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

# Free study hours for Mon..Sun (index 0 = Monday, same as date.weekday()).
DEFAULT_AVAILABILITY = [2.0, 2.0, 2.0, 2.0, 2.0, 3.0, 3.0]

DEFAULT_DAILY_TARGET_MIN = 60   # effective minutes per day (used in the UI only)
