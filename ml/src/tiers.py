"""Step 2 + 3: turn class probabilities into a colour-coded, cost-sensitive alert decision.

Instead of "take the most likely animal", we add up the probability of every species in a tier.
A leopard that the model is only 35% sure about still raises RED, because the summed
Tier-3 probability crosses a deliberately low threshold.
"""
from __future__ import annotations

import numpy as np

from . import config as C

CLASS_TIER = np.array([C.tier_of(c) for c in C.CLASSES])


def tier_scores(probs: np.ndarray) -> np.ndarray:
    """(N, 4) summed probability per tier id 0..3 using each class's *highest* tier."""
    out = np.zeros((len(probs), 4))
    for t in range(4):
        out[:, t] = probs[:, CLASS_TIER == t].sum(1)
    return out


def decide(probs: np.ndarray, thresholds: dict[int, float]) -> np.ndarray:
    """Alert tier (0 = silent, 1 yellow, 2 orange, 3 red) per row. Most serious tier wins."""
    s = tier_scores(probs)
    alert = np.zeros(len(probs), dtype=int)
    for t in (1, 2, 3):  # ascending, so a higher tier overwrites
        alert[s[:, t] >= thresholds[t]] = t
    return alert


def true_tiers(y: np.ndarray) -> np.ndarray:
    return CLASS_TIER[y]


def alert_metrics(probs: np.ndarray, y: np.ndarray, thresholds: dict[int, float],
                  harmless_triggers_per_night: int = 50) -> dict:
    alert, tt = decide(probs, thresholds), true_tiers(y)
    m: dict = {}
    for t in (1, 2, 3):
        sel = tt == t
        # an animal of tier t is "caught" if we alert at its tier or higher (never lower)
        m[f"tier{t}_recall"] = float((alert[sel] >= t).mean()) if sel.any() else None
        m[f"tier{t}_exact"] = float((alert[sel] == t).mean()) if sel.any() else None
    harmless = tt == 0
    rate = float((alert[harmless] > 0).mean())
    m["false_alarm_rate_harmless"] = rate
    m["false_alarms_per_night"] = rate * harmless_triggers_per_night
    m["red_false_alarm_rate"] = float((alert[harmless] == 3).mean())
    return m


def tune_thresholds(probs: np.ndarray, y: np.ndarray,
                    recall_targets: dict[int, float] | None = None) -> dict[int, float]:
    """Pick, per tier, the HIGHEST threshold that still meets the recall target (= fewest false alarms)."""
    recall_targets = recall_targets or {3: 0.97, 2: 0.92, 1: 0.85}
    s, tt = tier_scores(probs), true_tiers(y)
    grid = np.round(np.arange(0.05, 0.96, 0.01), 2)
    out: dict[int, float] = {}
    for t in (3, 2, 1):
        sel = tt == t
        # for tier t we count the animal as caught if its OWN tier score passes OR a higher tier fires
        higher = np.zeros(len(probs), dtype=bool)
        for h in range(t + 1, 4):
            higher |= s[:, h] >= out[h]
        best = grid[0]
        for th in grid:
            caught = ((s[:, t] >= th) | higher)[sel]
            if caught.mean() >= recall_targets[t]:
                best = th
        out[t] = float(best)
    return {k: out[k] for k in (3, 2, 1)}
