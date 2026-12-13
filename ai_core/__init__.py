"""Functions the UI bridge (ui/ai_bridge.py) looks for. Keep these names and signatures."""
from ai_core.fruitfulness import fruitfulness_score
from ai_core.history import build_optimizer, calibrate_estimate, recommend_slot
from ai_core.insights import get_insights

__all__ = ["fruitfulness_score", "build_optimizer", "recommend_slot", "calibrate_estimate", "get_insights"]
