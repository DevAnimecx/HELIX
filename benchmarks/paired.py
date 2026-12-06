#!/usr/bin/env python3
"""Paired descriptive statistics for held-out evaluation results.

This harness summarizes caller-supplied paired outcomes. It is **not** a
hypothesis test, a leaderboard, or evidence that a change generalizes. Report
the task set, selection process, and costs alongside any result. Run from a
checkout with ``python benchmarks/paired.py --input results.json``.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import statistics
import sys
from pathlib import Path
from typing import Any

NOTE = (
    'Descriptive paired summary only; not a significance test, safety result, '
    'or evidence of generalization.'
)


def _finite(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f'{name} must be a finite number')
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f'{name} must be a finite number')
    return number


def _percentile(sorted_values: list[float], quantile: float) -> float:
    if not sorted_values:
        raise ValueError('Cannot compute a percentile of an empty list')
    position = (len(sorted_values) - 1) * quantile
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return sorted_values[lower]
    fraction = position - lower
    return sorted_values[lower] * (1 - fraction) + sorted_values[upper] * fraction


def _bootstrap_interval(
    differences: list[float],
    *,
    resamples: int,
    confidence: float,
    seed: int,
) -> list[float]:
    if resamples < 1:
        raise ValueError('resamples must be positive')
    if not 0 < confidence < 1:
        raise ValueError('confidence must be between 0 and 1')
    rng = random.Random(seed)
    means = [
        statistics.fmean(
            differences[rng.randrange(len(differences))] for _ in range(len(differences))
        )
        for _ in range(resamples)
    ]
    means.sort()
    alpha = (1 - confidence) / 2
    return [
        round(_percentile(means, alpha), 6),
        round(_percentile(means, 1 - alpha), 6),
    ]


def summarize(
    payload: dict[str, Any],
    *,
    resamples: int = 2000,
    confidence: float = 0.95,
    seed: int = 0,
) -> dict[str, Any]:
    """Summarize paired baseline/candidate outcomes with a bootstrap interval."""

    if not isinstance(payload, dict):
        raise ValueError('Input must be a JSON object')
    pairs = payload.get('pairs')
    if not isinstance(pairs, list) or len(pairs) < 2:
        raise ValueError('pairs must be a list with at least two entries')
    baseline: list[float] = []
    candidate: list[float] = []
    costs_baseline: list[float] = []
    costs_candidate: list[float] = []
    latencies_baseline: list[float] = []
    latencies_candidate: list[float] = []
    wins = losses = ties = 0
    for index, pair in enumerate(pairs):
        if not isinstance(pair, dict):
            raise ValueError(f'pairs[{index}] must be an object')
        first = _finite(pair.get('baseline'), f'pairs[{index}].baseline')
        second = _finite(pair.get('candidate'), f'pairs[{index}].candidate')
        baseline.append(first)
        candidate.append(second)
        if second > first:
            wins += 1
        elif second < first:
            losses += 1
        else:
            ties += 1
        if 'baseline_cost' in pair:
            costs_baseline.append(_finite(pair['baseline_cost'], f'pairs[{index}].baseline_cost'))
        if 'candidate_cost' in pair:
            costs_candidate.append(
                _finite(pair['candidate_cost'], f'pairs[{index}].candidate_cost')
            )
        if 'baseline_latency_seconds' in pair:
            latencies_baseline.append(
                _finite(
                    pair['baseline_latency_seconds'],
                    f'pairs[{index}].baseline_latency_seconds',
                )
            )
        if 'candidate_latency_seconds' in pair:
            latencies_candidate.append(
                _finite(
                    pair['candidate_latency_seconds'],
                    f'pairs[{index}].candidate_latency_seconds',
                )
            )
    differences = [second - first for first, second in zip(baseline, candidate, strict=True)]
    mean_difference = statistics.fmean(differences)
    standard_deviation = statistics.stdev(differences) if len(differences) > 1 else 0.0
    standard_error = standard_deviation / math.sqrt(len(differences))
    interval = _bootstrap_interval(
        differences,
        resamples=resamples,
        confidence=confidence,
        seed=seed,
    )
    effect_size = mean_difference / standard_deviation if standard_deviation else None
    return {
        'name': payload.get('name', ''),
        'metric': payload.get('metric', 'score'),
        'pairs': len(pairs),
        'baseline_mean': round(statistics.fmean(baseline), 6),
        'candidate_mean': round(statistics.fmean(candidate), 6),
        'mean_difference': round(mean_difference, 6),
        'median_difference': round(statistics.median(differences), 6),
        'difference_standard_deviation': round(standard_deviation, 6),
        'difference_standard_error': round(standard_error, 6),
        'confidence': confidence,
        'confidence_interval': interval,
        'resamples': resamples,
        'seed': seed,
        'wins': wins,
        'losses': losses,
        'ties': ties,
        'paired_effect_size': round(effect_size, 6) if effect_size is not None else None,
        'baseline_cost_total': round(sum(costs_baseline), 6) if costs_baseline else None,
        'candidate_cost_total': round(sum(costs_candidate), 6) if costs_candidate else None,
        'cost_difference': (
            round(sum(costs_candidate) - sum(costs_baseline), 6)
            if costs_baseline and costs_candidate
            else None
        ),
        'baseline_latency_total_seconds': (
            round(sum(latencies_baseline), 6) if latencies_baseline else None
        ),
        'candidate_latency_total_seconds': (
            round(sum(latencies_candidate), 6) if latencies_candidate else None
        ),
        'latency_difference_seconds': (
            round(sum(latencies_candidate) - sum(latencies_baseline), 6)
            if latencies_baseline and latencies_candidate
            else None
        ),
        'note': NOTE,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--resamples', type=int, default=2000)
    parser.add_argument('--confidence', type=float, default=0.95)
    parser.add_argument('--seed', type=int, default=0)
    args = parser.parse_args(argv)
    if args.resamples < 1:
        parser.error('--resamples must be positive')
    if not 0 < args.confidence < 1:
        parser.error('--confidence must be between 0 and 1')
    try:
        payload = json.loads(args.input.read_text(encoding='utf-8'))
        result = summarize(
            payload,
            resamples=args.resamples,
            confidence=args.confidence,
            seed=args.seed,
        )
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(f'helix-paired: {exc}', file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
