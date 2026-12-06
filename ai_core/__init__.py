"""StudyQuest AI core.

The five names below are what the app looks up on this package (see ui/ai_bridge.py).
Note that `fruitfulness_score` here takes the app's arguments and returns 0 to 100; the
core's own 0 to 1 function is ai_core.fruitfulness.fruitfulness_score.
"""
from ai_core.interface import (build_weekly_plan, calibrate_estimate, fruitfulness_score,
                               get_insights, recommend_slot)

__all__ = ["build_weekly_plan", "calibrate_estimate", "fruitfulness_score",
           "get_insights", "recommend_slot"]