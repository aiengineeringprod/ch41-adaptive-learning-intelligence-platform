"""Bayesian Knowledge Tracing baseline (transparent, deterministic, versioned).

Standard BKT with four parameters. Uncertainty is a documented heuristic:
1/sqrt(1+n) shrinks with observed evidence n; the 95% interval uses a Wald approximation.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

MODEL_VERSION = "bkt-v1"


@dataclass(frozen=True)
class BktParams:
    p_init: float = 0.20  # P(L0): prior mastery
    p_transit: float = 0.15  # P(T): learning rate per opportunity
    p_slip: float = 0.10  # P(S): careless error when mastered
    p_guess: float = 0.25  # P(G): lucky success when not mastered (4 choices, floor-ish)


DEFAULT_PARAMS = BktParams()


def update_mastery(p_known: float, correct: bool, params: BktParams = DEFAULT_PARAMS) -> float:
    """One BKT step: posterior given the observation, then the learning transition."""
    p = min(max(p_known, 0.0), 1.0)
    if correct:
        num = p * (1 - params.p_slip)
        den = num + (1 - p) * params.p_guess
    else:
        num = p * params.p_slip
        den = num + (1 - p) * (1 - params.p_guess)
    posterior = num / den if den > 0 else p
    return posterior + (1 - posterior) * params.p_transit


def replay(observations: list[bool], params: BktParams = DEFAULT_PARAMS) -> float:
    p = params.p_init
    for obs in observations:
        p = update_mastery(p, obs, params)
    return p


def uncertainty(evidence_count: int) -> float:
    """0 = certain, 1 = no evidence. Monotone in evidence count."""
    return round(1.0 / math.sqrt(1 + max(evidence_count, 0)), 4)


def interval95(p: float, evidence_count: int) -> tuple[float, float]:
    n = max(evidence_count, 1)
    half = 1.96 * math.sqrt(max(p * (1 - p), 0.0) / n)
    return round(max(0.0, p - half), 4), round(min(1.0, p + half), 4)
