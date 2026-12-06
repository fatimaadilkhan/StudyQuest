"""
config.py  -  shared constants for the StudyQuest UI.

Everything that more than one file needs (task types, study methods,
avatars, default free time...) lives here so we only change it in ONE place.
"""

# Task types and study methods are shared with the AI core and the planner.
from common.constants import METHODS, TASK_TYPES  # noqa: F401

TASK_ICONS = {
    "Reading": "📖", "Problem sets": "🧮", "Notes": "📝",
    "Revision": "🔁", "Coding": "💻", "Writing": "✍️",
}


# Emoji heroes the student can pick from.
AVATARS = ["🦊", "🐼", "🐸", "🦉", "🐙", "🐱", "🦁", "🐲"]

DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

# Free study hours for Mon..Sun (index 0 = Monday, same as date.weekday()).
DEFAULT_AVAILABILITY = [2.0, 2.0, 2.0, 2.0, 2.0, 3.0, 3.0]

DEFAULT_DAILY_TARGET_MIN = 60   # effective minutes per day (used in the UI only)
