"""Coach Insights text: what the Bayesian models believe about THIS student.

`get_insights(sessions, goals)` is the function the UI bridge (ui/ai_bridge.py) looks for. It
replays the stored sessions into the same Thompson-sampling bandits and time calibrator that
power the recommendations (ai_core.history.build_optimizer), then reports:

  - the time of day, session length and study method with the highest estimated score, how
    sure the model is that it beats the runner-up, and what it has not tried yet
  - how much longer (or shorter) each task type really takes than the student plans

Scores are the posterior mean of each option's fruitfulness (0-100). Because the prior pulls
estimates towards 50, they move away from it only as sessions accumulate. There is no
randomness here, so the same data always gives the same text.
"""
import math

from ai_core.history import build_optimizer

MIN_SESSIONS = 3
CALIBRATION_NOTICE = 0.10          # mention a task type once it is 10% off the student's plan


def _ranked(bandit):
    """Arms that have been tried, best posterior mean first."""
    tried = [arm for arm in bandit.arms if bandit.counts[arm] > 0]
    return sorted(tried, key=lambda arm: bandit.posterior(arm)[0], reverse=True)


def prob_better(bandit, a, b):
    """Probability that arm a's true average reward is higher than arm b's (Normal posteriors)."""
    mean_a, std_a = bandit.posterior(a)
    mean_b, std_b = bandit.posterior(b)
    z = (mean_a - mean_b) / math.sqrt(std_a ** 2 + std_b ** 2)
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


def _sessions(n):
    return f"{n} session" if n == 1 else f"{n} sessions"


def _confidence(p):
    if p >= 0.9:
        return "I'm quite sure"
    if p >= 0.7:
        return "I'm fairly sure"
    return "It's close, so I'm still learning"


def _finding(bandit, noun, label):
    """One sentence about the best option of a bandit, or None if nothing has been tried."""
    ranked = _ranked(bandit)
    if not ranked:
        return None
    best = ranked[0]
    n = bandit.counts[best]
    if len(ranked) == 1:
        return (f"I have only seen one {noun} so far ({label(best)}, {_sessions(n)}), "
                f"so I cannot compare yet.")
    mean, _ = bandit.posterior(best)
    p = prob_better(bandit, best, ranked[1])
    return (f"{_confidence(p)}: {label(best)} is your best {noun}, estimated {mean * 100:.0f}/100 "
            f"over {_sessions(n)} ({p * 100:.0f}% likely to beat {label(ranked[1])}).")


def _untried(optimizer):
    """One line about an option worth trying once, so the bandit can compare it."""
    for bandit, name, label in ((optimizer.slot_bandit, "times of day", str),
                                (optimizer.length_bandit, "session lengths", lambda a: f"{a} min")):
        missing = [label(a) for a in bandit.arms if bandit.counts[a] == 0]
        if missing and sum(bandit.counts.values()) > 0:
            return (f"I have not seen you try these {name} yet: {', '.join(missing)}. "
                    f"Try one so I can compare.")
    return None


def _calibration_lines(optimizer):
    lines = []
    by_category = optimizer.calibrator.get_state()["by_category"]
    for category in sorted(by_category):
        n = by_category[category][0]
        ratio = optimizer.calibrator.multiplier(category)
        if abs(ratio - 1) < CALIBRATION_NOTICE:
            continue
        more_or_less = "more" if ratio > 1 else "less"
        lines.append(f"For {category.lower()}, you need about {abs(ratio - 1) * 100:.0f}% {more_or_less} "
                     f"time than you plan (from {n} {'task' if n == 1 else 'tasks'}). "
                     f"I now correct your {category.lower()} estimates by x{ratio:.2f}.")
    return lines


def get_insights(sessions, goals):
    """Plain-language findings, as a list of strings (one per speech bubble)."""
    if len(sessions) < MIN_SESSIONS:
        return ["Log at least 3 sessions and I will start spotting your patterns!"]
    optimizer = build_optimizer(sessions, goals)

    lines = []
    for bandit, noun, label in ((optimizer.slot_bandit, "time of day", str),
                                (optimizer.length_bandit, "session length", lambda a: f"{a} min"),
                                (optimizer.bandit, "study method", str)):
        line = _finding(bandit, noun, label)
        if line:
            lines.append(line)
    extra = _untried(optimizer)
    if extra:
        lines.append(extra)
    lines += _calibration_lines(optimizer)
    return lines or ["Keep logging sessions. More data means sharper advice."]
