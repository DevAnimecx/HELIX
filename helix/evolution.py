"""Bounded local evolution engine with injectable execution and oracle adapters.

This module makes no claim that generated code or subprocesses are safe to run.
Use an isolated worker for untrusted skill packages and oracle implementations.
"""

from __future__ import annotations

import asyncio
import copy
import json
import os
import random
import shutil
import sqlite3
import tempfile
import time
import uuid
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Protocol

from .conditions import evaluate_activations
from .core import create_skill, execute, run_tests, validate_package
from .diagnostics import judge, propose
from .gitstore import GitStore
from .selection import allocate_budget, is_plateaued, pareto_front
from .verifier import Verifier
from .worker import DockerWorker


@dataclass
class Task:
    """One training or held-out evaluation task."""

    instruction: str
    inputs: dict[str, Any]
    oracle_test: str = ''
    timeout: int = 30
    tags: list[str] = field(default_factory=list)


@dataclass
class Example:
    """Caller-supplied example stored for adapters, not held-out evaluation."""

    inputs: dict[str, Any]
    output: Any


@dataclass
class HelixConfig:
    """Runtime limits and scoring configuration."""

    root: Path = Path('helix-workspace')
    frontier_size: int = 5
    H: int = 10
    K_max: int = 5
    timeout: int = 600
    parallel_workers: int = 4
    model: str = 'local-rule-adapter'
    plateau_checks: int = 3
    seed: int = 0
    weights: tuple[float, float, float] = (0.7, 0.2, 0.1)
    git_history: bool = True
    worker_image: str | None = None
    immune_registry: str | None = None

    def __post_init__(self) -> None:
        self.root = Path(self.root).resolve()
        if (
            min(
                self.frontier_size,
                self.H,
                self.K_max,
                self.timeout,
                self.parallel_workers,
                self.plateau_checks,
            )
            < 1
        ):
            raise ValueError('All limits must be positive')
        if (
            len(self.weights) != 3
            or any(weight < 0 for weight in self.weights)
            or sum(self.weights) <= 0
        ):
            raise ValueError('weights must be non-negative and nonzero')
        if self.worker_image is not None and not self.worker_image.strip():
            raise ValueError('worker_image must be a nonempty string or None')


@dataclass
class Candidate:
    """A proposed replacement for one mutable package file."""

    target_file: str
    content: str
    evidence_refs: list[str]
    rationale: str = ''


@dataclass
class Branch:
    """A copied package and its retained evaluation state."""

    name: str
    skill_name: str
    path: str
    generation: int = 0
    parent_branch: str | None = None
    status: str = 'active'
    score: float = 0.0
    validation: float = 0.0
    productivity: float = 0.0
    diversity: float = 0.0
    history: list[dict] = field(default_factory=list)


@dataclass
class EvalReport:
    """Summary of one explicit evaluation call."""

    skill_name: str
    total_tasks: int
    passed: int
    pass_rate: float
    coverage_summary: dict[str, int]
    failure_patterns: list[str]
    meta_productivity: float
    recommendations: list[str]


class Adapter(Protocol):
    """Model adapter interface.

    The judge receives task, trace, and instructions but never the oracle
    verdict. Other methods receive only the explicit data supplied by the caller.
    """

    def observations(self, instructions: list, task: Task, trace: dict) -> dict: ...

    def candidates(
        self,
        task: Task,
        trace: dict,
        labels: dict,
        diagnostics: list,
        package: Path,
        k: int,
    ) -> list[Candidate]: ...

    def assertions(self, task: Task, trace: dict, prior: list[dict]) -> list[dict]: ...

    def meta_candidates(self, history: list[dict], package: Path, k: int) -> list[Candidate]: ...


class NullAdapter:
    """Safe no-op adapter; an explicit extension point with no fabricated intelligence."""

    def observations(self, instructions, task, trace):
        return {}

    def candidates(self, task, trace, labels, diagnostics, package, k):
        return []

    def assertions(self, task, trace, prior):
        return []

    def meta_candidates(self, history, package, k):
        return []


class StrategyStore:
    """SQLite observations and Beta-smoothed recurring-pattern confidence."""

    def __init__(self, path: Path):
        self.db = sqlite3.connect(path)
        self.db.executescript(
            'CREATE TABLE IF NOT EXISTS observations ('
            'id INTEGER PRIMARY KEY, '
            'pattern TEXT NOT NULL, '
            'skill TEXT NOT NULL, '
            'outcome INTEGER, '
            'detail TEXT, '
            'created REAL NOT NULL);'
            'CREATE TABLE IF NOT EXISTS strategies ('
            'pattern TEXT PRIMARY KEY, '
            'description TEXT NOT NULL, '
            'confidence REAL NOT NULL, '
            'active INTEGER NOT NULL, '
            'observations INTEGER NOT NULL);'
        )
        self.db.commit()

    def record(self, pattern: str, skill: str, outcome: bool | None, detail: str) -> None:
        if not pattern:
            raise ValueError('Pattern required')
        self.db.execute(
            'INSERT INTO observations(pattern,skill,outcome,detail,created) VALUES(?,?,?,?,?)',
            (pattern, skill, None if outcome is None else int(outcome), detail, time.time()),
        )
        rows = self.db.execute(
            'SELECT outcome FROM observations WHERE pattern=?', (pattern,)
        ).fetchall()
        if len(rows) >= 3:
            known = [row[0] for row in rows if row[0] is not None]
            # Beta(1,1) posterior, avoiding confidence from untested hypotheses.
            confidence = (1 + sum(known)) / (2 + len(known))
            self.db.execute(
                'INSERT INTO strategies VALUES(?,?,?,?,?) '
                'ON CONFLICT(pattern) DO UPDATE SET '
                'confidence=excluded.confidence,active=excluded.active,'
                'observations=excluded.observations',
                (
                    pattern,
                    f'Recurring observed pattern: {pattern}',
                    confidence,
                    int(confidence >= 0.3),
                    len(rows),
                ),
            )
        self.db.commit()

    def search(self, query: str = '') -> list[dict]:
        return [
            dict(
                zip(
                    ('pattern', 'description', 'confidence', 'active', 'observations'),
                    row,
                    strict=True,
                )
            )
            for row in self.db.execute(
                'SELECT pattern,description,confidence,active,observations '
                'FROM strategies WHERE pattern LIKE ? ORDER BY confidence DESC',
                (f'%{query}%',),
            )
        ]

    def close(self) -> None:
        self.db.close()
