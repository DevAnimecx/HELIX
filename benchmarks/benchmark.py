#!/usr/bin/env python3
"""Deterministic microbenchmarks for HELIX primitives.

These numbers measure small pure-Python building blocks on the current host.
They are not evidence of skill-evolution quality, model performance, safety, or
generalization, and they are not comparable across machines without context.
Run from a checkout with ``python benchmarks/benchmark.py``.
"""

from __future__ import annotations

import argparse
import json
import platform
import statistics
import sys
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import helix  # noqa: E402
from helix.conditions import evaluate_condition  # noqa: E402
from helix.core import parse_skill  # noqa: E402
from helix.ecosystem import validate_contract  # noqa: E402
from helix.selection import allocate_budget, pareto_front  # noqa: E402

CONDITION = {
    'all': [
        {'path': 'input.text', 'op': 'exists'},
        {'any': [{'path': 'score', 'op': 'gte', 'value': 0.5}]},
    ]
}
CONDITION_DATA = {'input': {'text': 'hello'}, 'score': 0.75}
CONTRACT = {
    'type': 'object',
    'required': ['text', 'count'],
    'properties': {'text': {'type': 'string'}, 'count': {'type': 'integer'}},
    'additionalProperties': False,
}
CONTRACT_VALUE = {'text': 'hello', 'count': 2}
PARETO_ROWS = [
    {
        'name': f'candidate-{index}',
        'validation': (index * 7) % 11 / 11,
        'productivity': (index * 5) % 13 / 13,
        'diversity': (index * 3) % 17 / 17,
    }
    for index in range(20)
]


def _skill_file(directory: Path) -> Path:
    blocks = []
    for number in range(1, 6):
        blocks.append(
            f'INSTR-bench-{number:03d}\n'
            'WHEN the input contains text\n'
            'THE SKILL SHALL return the text\n'
            'OUTPUT: a JSON object'
        )
    path = directory / 'SKILL.md'
    path.write_text('\n\n'.join(blocks) + '\n', encoding='utf-8', newline='\n')
    return path


def _measure(operation: Callable[[], object], iterations: int, batch: int) -> dict:
    operation()
    rates: list[float] = []
    for _ in range(iterations):
        started = time.perf_counter()
        for _ in range(batch):
            operation()
        elapsed = time.perf_counter() - started
        rates.append(batch / elapsed if elapsed else float('inf'))
    return {
        'batch': batch,
        'median_ops_per_second': round(statistics.median(rates), 1),
    }


def run(iterations: int, batch: int) -> dict:
    with tempfile.TemporaryDirectory(prefix='helix-benchmark-') as temp:
        skill = _skill_file(Path(temp))
        benchmarks = {
            'condition_evaluation': _measure(
                lambda: evaluate_condition(CONDITION, CONDITION_DATA), iterations, batch
            ),
            'instruction_parsing': _measure(lambda: parse_skill(skill), iterations, batch),
            'contract_validation': _measure(
                lambda: validate_contract(CONTRACT_VALUE, CONTRACT), iterations, batch
            ),
            'pareto_front': _measure(lambda: pareto_front(PARETO_ROWS), iterations, batch),
            'budget_allocation': _measure(
                lambda: allocate_budget('medium', 3, 8, 5), iterations, batch
            ),
        }
    return {
        'helix_version': helix.__version__,
        'python': platform.python_version(),
        'platform': platform.platform(),
        'iterations': iterations,
        'batch': batch,
        'benchmarks': benchmarks,
        'note': 'Microbenchmarks only; not a skill-evolution quality or safety result.',
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--iterations', type=int, default=5)
    parser.add_argument('--batch', type=int, default=200)
    args = parser.parse_args(argv)
    if args.iterations < 1 or args.batch < 1:
        parser.error('iterations and batch must be positive')
    print(json.dumps(run(args.iterations, args.batch), indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
