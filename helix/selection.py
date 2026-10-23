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


def pareto_front(
    items: list[dict[str, Any]],
    metrics: tuple[str, ...] = ('validation', 'productivity', 'diversity'),
) -> list[dict[str, Any]]:
    """Return non-dominated items; all metrics are maximized and order is stable."""

    if not metrics:
        raise ValueError('At least one metric is required')
    values: list[list[float]] = []
    for item in items:
        row = [float(item[metric]) for metric in metrics]
        if any(not math.isfinite(value) for value in row):
            raise ValueError('Metrics must be finite')
        values.append(row)
    result: list[dict[str, Any]] = []
    for index, row in enumerate(values):
        dominated = any(
            other_index != index
            and all(x >= y for x, y in zip(other, row, strict=True))
            and any(x > y for x, y in zip(other, row, strict=True))
            for other_index, other in enumerate(values)
        )
        if not dominated:
            result.append(items[index])
    return result


def is_plateaued(history: list[dict], window: int, minimum_gain: float = 0.0) -> bool:
    """Return True when a complete recent window shows no gain above the threshold."""

    if window < 1 or not math.isfinite(minimum_gain) or minimum_gain < 0:
        raise ValueError('Invalid plateau parameters')
    if len(history) < window:
        return False
    gains = [
        float(record['best_validation']) - float(record['baseline_validation'])
        for record in history[-window:]
    ]
    if any(not math.isfinite(gain) for gain in gains):
        raise ValueError('Gains must be finite')
    return all(gain <= minimum_gain for gain in gains)
