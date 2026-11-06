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


class Helix:
    """Local API with explicit adapter and oracle injection.

    The oracle is called as ``oracle(package_path, task)`` and must return
    ``PASS`` or ``FAIL``. The oracle implementation, not this engine, owns the
    security boundary. Candidate changes are staged in copied packages and only
    selected after tests and held-out validation. Those operations are **not** a
    sandbox.
    """

    def __init__(
        self,
        config: HelixConfig,
        adapter: Adapter | None = None,
        oracle: Callable[[Path, Task], str] | None = None,
    ):
        self.config = config
        self.adapter = adapter or NullAdapter()
        self.oracle = oracle
        self.root = config.root
        self.root.mkdir(parents=True, exist_ok=True)
        self.packages = self.root / 'branches'
        self.packages.mkdir(exist_ok=True)
        self.statefile = self.root / 'frontier.json'
        self.rng = random.Random(config.seed)
        self.strategies = StrategyStore(self.root / 'strategies.sqlite')
        self.git = GitStore(self.root / 'history.git') if config.git_history else None
        self.worker = DockerWorker(config.worker_image) if config.worker_image else None
        self.branches: dict[str, Branch] = {}
        if self.statefile.exists():
            try:
                items = json.loads(self.statefile.read_text(encoding='utf-8'))
                if not isinstance(items, list):
                    raise ValueError('frontier state must be a list')
                for item in items:
                    branch = Branch(**item)
                    self.branches[branch.name] = branch
            except (json.JSONDecodeError, TypeError, ValueError) as exc:
                raise ValueError(f'Invalid frontier state: {exc}') from exc

    def _save(self) -> None:
        temp = self.statefile.with_suffix('.tmp')
        temp.write_text(
            json.dumps([asdict(branch) for branch in self.branches.values()], indent=2) + '\n',
            encoding='utf-8',
            newline='\n',
        )
        os.replace(temp, self.statefile)

    def _branch(self, name: str) -> Branch:
        if name not in self.branches:
            raise KeyError(f'Unknown branch: {name}')
        return self.branches[name]

    def _oracle(self, path: Path, task: Task) -> str:
        if self.oracle is None:
            raise RuntimeError('No oracle configured; cannot evaluate or accept candidates')
        result = self.oracle(path, task)
        if result not in ('PASS', 'FAIL'):
            raise RuntimeError('Oracle must return PASS or FAIL')
        return result

    def _test_gate(self, path: Path) -> None:
        timeout = min(30, self.config.timeout)
        result = self.worker.tests(path, timeout) if self.worker else run_tests(path, timeout)
        if result.returncode:
            raise ValueError('Skill test gate failed')

    def register(self, package: Path, name: str | None = None) -> Branch:
        """Copy a validated package into the workspace as a root branch."""

        package = Path(package).resolve()
        if not package.is_dir():
            raise ValueError('Skill package must be a directory')
        validate_package(package)
        name = name or f'{package.name}-root'
        if (
            name in self.branches
            or not name
            or any(
                character not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_'
                for character in name
            )
        ):
            raise ValueError('Invalid or duplicate branch name')
        destination = self.packages / name
        if destination.exists():
            raise ValueError('Branch path exists')
        shutil.copytree(
            package,
            destination,
            ignore=shutil.ignore_patterns('__pycache__', '.pytest_cache', '.git'),
        )
        branch = Branch(name, package.name, str(destination))
        if self.git:
            self.git.snapshot(name, destination, 'Register skill')
        self.branches[name] = branch
        self._save()
        return branch

    async def create_skill(
        self, task: Task, examples: list[Example], name: str = 'skill'
    ) -> Branch:
        """Scaffold a skill and store examples for adapters.

        Examples are not treated as held-out evaluation.
        """

        with tempfile.TemporaryDirectory(dir=self.root) as temp:
            path = create_skill(Path(temp), name)
            (path / '.helix' / 'examples.json').write_text(
                json.dumps([asdict(example) for example in examples], indent=2),
                encoding='utf-8',
                newline='\n',
            )
            (path / '.helix' / 'task.json').write_text(
                json.dumps(asdict(task), indent=2), encoding='utf-8', newline='\n'
            )
            return self.register(path)

    def _evaluate(self, path: Path, tasks: list[Task]) -> list[str]:
        if not tasks:
            raise ValueError('At least one held-out task is required')
        return [self._oracle(path, task) for task in tasks]

    @staticmethod
    def _safe_target(root: Path, relative: str) -> Path:
        candidate = Path(relative)
        if (
            candidate.is_absolute()
            or '..' in candidate.parts
            or not candidate.parts
            or candidate.parts[0] not in {'SKILL.md', 'scripts', 'prompts', 'meta'}
        ):
            raise ValueError('Candidate target outside mutable package surface')
        target = (root / candidate).resolve()
        if root.resolve() not in target.parents:
            raise ValueError('Candidate target escapes package')
        return target

    def _apply(self, root: Path, candidate: Candidate, old_ids: set[str]) -> None:
        if not candidate.evidence_refs or any(
            not isinstance(item, str) or not item.strip() for item in candidate.evidence_refs
        ):
            raise ValueError('Evidence required')
        target = self._safe_target(root, candidate.target_file)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(candidate.content, encoding='utf-8', newline='\n')
        validate_package(root, old_ids)
        self._test_gate(root)

    def _spawn(self, parent: Branch, path: Path, candidate: Candidate) -> Branch:
        name = f'{parent.skill_name}-g{parent.generation + 1}-{uuid.uuid4().hex[:8]}'
        destination = self.packages / name
        shutil.copytree(
            path,
            destination,
            ignore=shutil.ignore_patterns('__pycache__', '.pytest_cache'),
        )
        branch = Branch(
            name,
            parent.skill_name,
            str(destination),
            parent.generation + 1,
            parent.name,
        )
        (destination / '.helix' / 'lineage.json').write_text(
            json.dumps(
                {
                    'parent': parent.name,
                    'generation': branch.generation,
                    'mutation': asdict(candidate),
                },
                indent=2,
            ),
            encoding='utf-8',
            newline='\n',
        )
        if self.git:
            self.git.snapshot(name, destination, f'Generation {branch.generation}', parent.name)
        self.branches[name] = branch
        return branch

    async def heal(
        self, skill_name: str, failure_trace: dict, task: Task | None = None
    ) -> list[dict]:
        """Return evidence-backed revision questions for a failed trace."""

        branch = self._branch(skill_name)
        path = Path(branch.path)
        instructions = validate_package(path)
        task = task or Task('', failure_trace.get('input', {}))
        labels = judge(
            instructions,
            failure_trace,
            self.adapter.observations(instructions, task, failure_trace),
        )
        return propose(instructions, labels, output_wrong=True)

    async def evaluate(self, skill_name: str, tasks: list[Task]) -> EvalReport:
        """Evaluate a branch on caller-supplied tasks through the oracle."""

        branch = self._branch(skill_name)
        outcomes = await asyncio.to_thread(self._evaluate, Path(branch.path), tasks)
        passed = outcomes.count('PASS')
        branch.validation = passed / len(tasks)
        self._save()
        return EvalReport(
            branch.skill_name,
            len(tasks),
            passed,
            branch.validation,
            {},
            [],
            branch.productivity,
            ['Supply instrumented observations for coverage statistics.'],
        )
