"""Deterministic budget, Pareto ranking, and plateau primitives."""

from __future__ import annotations

import math
from typing import Any


def allocate_budget(severity: str, successes: int, attempts: int, maximum: int) -> int:
    """Choose a bounded candidate budget from severity and a Beta-like rate."""

    if (
        severity not in {'low', 'medium', 'high'}
        or maximum < 1
        or attempts < 0
        or not 0 <= successes <= attempts
    ):
        raise ValueError('Invalid allocator inputs')
    # The posterior avoids spending the maximum solely because there is no evidence.
    rate = (successes + 1) / (attempts + 2)
    severity_weight = {'low': 0.3, 'medium': 0.6, 'high': 1.0}[severity]
    return max(1, min(maximum, math.ceil(maximum * severity_weight * (1 - rate / 2))))
