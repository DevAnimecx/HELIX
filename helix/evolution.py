"""Bounded local evolution engine with injectable execution and oracle adapters.

This module makes no claim that generated code or subprocesses are safe to run.
Use an isolated worker for untrusted skill packages and oracle implementations.
"""

from __future__ import annotations

import asyncio
import copy
import json
import math
import random
import shutil
import sqlite3
import tempfile
import time
import uuid
from collections.abc import Callable
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from typing import Any, Protocol

from .conditions import evaluate_activations
from .core import create_skill, execute, run_tests, validate_package
from .diagnostics import judge, propose
from .ecosystem import resolve_environment
from .gitstore import GitStore
from .routing import Hierarchy
from .selection import allocate_budget, is_plateaued, pareto_front
from .state import WorkspaceLock, atomic_write_json, atomic_write_text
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
    routing_path: Path | None = None
    environment_name: str | None = None
    environment_base: dict[str, Any] = field(default_factory=dict)
    environment_overrides: dict[str, dict[str, Any]] = field(default_factory=dict)
    environment_types: dict[str, type] = field(default_factory=dict)
    lock_workspace: bool = True
    lock_timeout: float = 0.0
    lock_poll_interval: float = 0.1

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
        if self.routing_path is not None:
            self.routing_path = Path(self.routing_path).resolve()
        if self.environment_name is not None:
            if not isinstance(self.environment_name, str) or not self.environment_name.strip():
                raise ValueError('environment_name must be a nonempty string')
            if not self.environment_types:
                raise ValueError('environment_types are required when environment_name is set')
            if not isinstance(self.environment_base, dict) or not isinstance(
                self.environment_overrides, dict
            ):
                raise ValueError('environment_base and environment_overrides must be objects')
            if not all(
                isinstance(key, str) and key and isinstance(value, type)
                for key, value in self.environment_types.items()
            ):
                raise ValueError('environment_types must map nonempty names to Python types')
            if not all(
                isinstance(name, str) and isinstance(values, dict)
                for name, values in self.environment_overrides.items()
            ):
                raise ValueError('environment_overrides must map names to objects')
        elif self.environment_base or self.environment_overrides or self.environment_types:
            raise ValueError('environment_name is required for environment settings')
        if not isinstance(self.lock_workspace, bool):
            raise ValueError('lock_workspace must be a boolean')
        if (
            isinstance(self.lock_timeout, bool)
            or not isinstance(self.lock_timeout, (int, float))
            or not math.isfinite(float(self.lock_timeout))
            or self.lock_timeout < 0
        ):
            raise ValueError('lock_timeout must be a non-negative finite number')
        if (
            isinstance(self.lock_poll_interval, bool)
            or not isinstance(self.lock_poll_interval, (int, float))
            or not math.isfinite(float(self.lock_poll_interval))
            or self.lock_poll_interval <= 0
        ):
            raise ValueError('lock_poll_interval must be a positive finite number')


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


_BRANCH_NAME_CHARS = frozenset('abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_')


def _load_branches(items: Any, packages: Path) -> dict[str, Branch]:
    """Validate persisted frontier entries before the engine trusts them.

    State is treated as untrusted input: names must be unique and path-safe,
    branch directories must stay under ``packages``, and numeric score fields
    must be finite. Extra or missing fields are rejected rather than guessed.
    """

    if not isinstance(items, list):
        raise ValueError('frontier state must be a list')
    branches: dict[str, Branch] = {}
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            raise ValueError(f'frontier entry {index} must be an object')
        try:
            branch = Branch(**item)
        except TypeError as exc:
            raise ValueError(f'frontier entry {index} has invalid fields: {exc}') from exc
        if (
            not isinstance(branch.name, str)
            or not branch.name
            or any(character not in _BRANCH_NAME_CHARS for character in branch.name)
        ):
            raise ValueError(f'frontier entry {index} has an invalid branch name')
        if branch.name in branches:
            raise ValueError(f'duplicate branch name: {branch.name}')
        if not isinstance(branch.skill_name, str) or not branch.skill_name.strip():
            raise ValueError(f'branch {branch.name} has an invalid skill name')
        if not isinstance(branch.path, str) or not branch.path:
            raise ValueError(f'branch {branch.name} has an invalid path')
        resolved = Path(branch.path).resolve()
        if packages not in resolved.parents:
            raise ValueError(
                f'branch {branch.name} path is outside the workspace branches directory'
            )
        if (
            isinstance(branch.generation, bool)
            or not isinstance(branch.generation, int)
            or branch.generation < 0
        ):
            raise ValueError(f'branch {branch.name} has an invalid generation')
        for field_name in ('score', 'validation', 'productivity', 'diversity'):
            value = getattr(branch, field_name)
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(float(value))
            ):
                raise ValueError(f'branch {branch.name} has an invalid {field_name}')
        if branch.parent_branch is not None and (
            not isinstance(branch.parent_branch, str) or not branch.parent_branch
        ):
            raise ValueError(f'branch {branch.name} has an invalid parent branch')
        if not isinstance(branch.status, str) or not branch.status.strip():
            raise ValueError(f'branch {branch.name} has an invalid status')
        if not isinstance(branch.history, list) or any(
            not isinstance(entry, dict) for entry in branch.history
        ):
            raise ValueError(f'branch {branch.name} has invalid history')
        branches[branch.name] = branch
    return branches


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

    def __enter__(self) -> StrategyStore:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()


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
        self.branches: dict[str, Branch] = {}
        if self.statefile.exists():
            try:
                items = json.loads(self.statefile.read_text(encoding='utf-8'))
                self.branches = _load_branches(items, self.packages)
            except (OSError, json.JSONDecodeError, TypeError, ValueError) as exc:
                raise ValueError(f'Invalid frontier state: {exc}') from exc
        self.hierarchy: Hierarchy | None = None
        if config.routing_path is not None:
            if not config.routing_path.is_file():
                raise ValueError(f'Routing hierarchy not found: {config.routing_path}')
            self.hierarchy = Hierarchy.load(config.routing_path)
        self._lock = WorkspaceLock(self.root, enabled=config.lock_workspace)
        self._lock.acquire(
            timeout=config.lock_timeout,
            poll_interval=config.lock_poll_interval,
        )
        self._closed = False
        try:
            self.strategies = StrategyStore(self.root / 'strategies.sqlite')
            try:
                self.git = GitStore(self.root / 'history.git') if config.git_history else None
                self.worker = DockerWorker(config.worker_image) if config.worker_image else None
            except Exception:
                self.strategies.close()
                raise
        except Exception:
            self._lock.release()
            raise

    def _save(self) -> None:
        atomic_write_json(
            self.statefile,
            [asdict(branch) for branch in self.branches.values()],
        )

    def _branch(self, name: str) -> Branch:
        if name not in self.branches:
            raise KeyError(f'Unknown branch: {name}')
        return self.branches[name]

    def _environment_payload(self, inputs: dict[str, Any]) -> dict[str, Any]:
        """Add typed, declared environment parameters under ``_helix_context``."""

        if self.config.environment_name is None:
            return inputs
        if not isinstance(inputs, dict):
            raise ValueError('Task inputs must be an object')
        if '_helix_context' in inputs:
            raise ValueError('Reserved context input')
        overrides = dict(self.config.environment_overrides)
        overrides.setdefault(self.config.environment_name, {})
        parameters = resolve_environment(
            self.config.environment_base,
            overrides,
            self.config.environment_name,
            self.config.environment_types,
        )
        payload = copy.deepcopy(inputs)
        payload['_helix_context'] = {
            'environment': self.config.environment_name,
            'parameters': parameters,
        }
        return payload

    def _execute(self, path: Path, inputs: dict[str, Any], timeout: int) -> dict[str, Any]:
        payload = self._environment_payload(inputs)
        runner = self.worker.execute if self.worker else execute
        return runner(path, payload, timeout)

    def _oracle(self, path: Path, task: Task) -> str:
        if self.oracle is None:
            raise RuntimeError('No oracle configured; cannot evaluate or accept candidates')
        effective = task
        if self.config.environment_name is not None:
            effective = replace(task, inputs=self._environment_payload(task.inputs))
        result = self.oracle(path, effective)
        if result not in ('PASS', 'FAIL'):
            raise RuntimeError('Oracle must return PASS or FAIL')
        return result

    def select_route(self, text: str) -> dict[str, Any] | None:
        """Return the deterministic hierarchy route for text, if configured."""

        if self.hierarchy is None:
            return None
        return self.hierarchy.select(text)

    def branch_for_task(self, text: str) -> Branch:
        """Resolve a routed skill reference to one active branch.

        Ambiguity is an error rather than an arbitrary branch choice.
        """

        route = self.select_route(text)
        if route is None:
            if self.hierarchy is None:
                raise ValueError('No routing hierarchy configured')
            raise ValueError('No route matched the task instruction')
        skill = route['skill']
        exact = [
            branch
            for branch in self.branches.values()
            if branch.name == skill and branch.status == 'active'
        ]
        if len(exact) == 1:
            return exact[0]
        matches = [
            branch
            for branch in self.branches.values()
            if branch.skill_name == skill and branch.status == 'active'
        ]
        if not matches:
            raise ValueError(f'No active branch for routed skill: {skill}')
        if len(matches) > 1:
            raise ValueError(f'Ambiguous active branches for routed skill: {skill}')
        return matches[0]

    def workspace_status(self) -> dict[str, Any]:
        """Return the read-only workspace integrity report."""

        from .state import inspect_workspace

        return inspect_workspace(self.root)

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
            atomic_write_json(
                path / '.helix' / 'examples.json',
                [asdict(example) for example in examples],
            )
            atomic_write_json(path / '.helix' / 'task.json', asdict(task))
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
        atomic_write_text(target, candidate.content)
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
        atomic_write_json(
            destination / '.helix' / 'lineage.json',
            {
                'parent': parent.name,
                'generation': branch.generation,
                'mutation': asdict(candidate),
            },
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

    async def evolve(
        self,
        task: Task,
        iterations: int = 20,
        *,
        branch_name: str | None = None,
        validation_tasks: list[Task] | None = None,
    ) -> Branch:
        """Run bounded candidate evolution from a starting branch."""

        if iterations < 1:
            raise ValueError('iterations must be positive')
        if not validation_tasks:
            raise ValueError('Separate held-out validation_tasks are required')
        if any(
            validation.instruction == task.instruction and validation.inputs == task.inputs
            for validation in validation_tasks
        ):
            raise ValueError('Training task must differ from validation tasks')
        active = [branch for branch in self.branches.values() if branch.status == 'active']
        if not active:
            raise ValueError('Register a skill first')
        if branch_name:
            current = self._branch(branch_name)
        elif self.hierarchy is not None:
            current = self.branch_for_task(task.instruction)
        else:
            current = active[0]

        for _ in range(iterations):
            path = Path(current.path)
            instructions = validate_package(path)
            trace = await asyncio.to_thread(
                self._execute,
                path,
                task.inputs,
                min(task.timeout, self.config.timeout),
            )
            labels = judge(
                instructions,
                trace,
                self.adapter.observations(instructions, task, trace),
            )
            conditions_path = path / '.helix' / 'conditions.json'
            if conditions_path.exists():
                activations = evaluate_activations(
                    json.loads(conditions_path.read_text(encoding='utf-8')),
                    {'input': task.inputs, 'output': trace['output']},
                    {instruction.id for instruction in instructions},
                )
                for instruction_id, status in activations.items():
                    if status is False:
                        labels[instruction_id] = {
                            'label': 'NOT_COVERED',
                            'evidence': 'Declarative activation evaluated false.',
                        }

            # Optional pathogen checks run before the oracle and require a worker.
            immune = None
            if self.config.immune_registry:
                from .ecosystem import Registry
                from .workflows import immune_check

                registry = Registry(Path(self.config.immune_registry))
                try:
                    immune = immune_check(self, registry, task, trace['output'])
                finally:
                    registry.close()

            # Coverage is computed before the oracle and the judge receives no verdict.
            verdict = self._oracle(path, task)
            diagnostics = propose(instructions, labels, verdict == 'FAIL')
            verifier = Verifier(path / '.helix' / 'verifier.json')
            verification = (
                self.worker.assertions(verifier.state['assertions'], task.inputs, trace['output'])
                if self.worker
                else verifier.check(task.inputs, trace['output'])
            )
            if verdict == 'FAIL' and verification['passed']:
                additions = self.adapter.assertions(
                    task, trace, copy.deepcopy(verifier.state['assertions'])
                )
                if additions:
                    verifier.escalate(additions)

            baseline_results = self._evaluate(path, validation_tasks)
            baseline = baseline_results.count('PASS') / len(validation_tasks)
            current.validation = baseline
            severity = 'high' if verdict == 'FAIL' else 'low'
            outcomes = [
                candidate
                for record in current.history
                for candidate in record.get('candidates', [])
                if 'score' in candidate
            ]
            budget = allocate_budget(
                severity,
                sum(bool(candidate.get('selected')) for candidate in outcomes),
                len(outcomes),
                self.config.K_max,
            )
            if hasattr(self.adapter, 'prepare_iteration'):
                self.adapter.prepare_iteration(
                    copy.deepcopy(current.history), self.strategies.search()
                )
            candidates = self.adapter.candidates(task, trace, labels, diagnostics, path, budget)[
                :budget
            ]

            examined: list[dict] = []
            best: Branch | None = None
            best_score = baseline
            for candidate in candidates:
                try:
                    available_evidence = {item['evidence'] for item in labels.values()}
                    available_evidence.update(json.dumps(trace, sort_keys=True).splitlines())
                    if not candidate.evidence_refs or not all(
                        ref in available_evidence for ref in candidate.evidence_refs
                    ):
                        raise ValueError(
                            'Candidate evidence must match observed label evidence or the serialized trace'
                        )
                    with tempfile.TemporaryDirectory(dir=self.root) as temp:
                        staged = Path(temp) / 'skill'
                        shutil.copytree(
                            path,
                            staged,
                            ignore=shutil.ignore_patterns('__pycache__', '.pytest_cache'),
                        )
                        self._apply(
                            staged,
                            candidate,
                            {instruction.id for instruction in instructions},
                        )
                        score = self._evaluate(staged, validation_tasks).count('PASS') / len(
                            validation_tasks
                        )
                        training = self._oracle(staged, task)
                        # No acceptance on training regression; strict validation improvement.
                        accepted = score > best_score and not (
                            verdict == 'PASS' and training == 'FAIL'
                        )
                        examined.append(
                            {
                                'target': candidate.target_file,
                                'score': score,
                                'training': training,
                                'selected': accepted,
                            }
                        )
                        if accepted:
                            if best and best.name in self.branches:
                                best.status = 'pruned'
                            best = self._spawn(current, staged, candidate)
                            best.validation = score
                            best_score = score
                except (ValueError, OSError, TimeoutError) as exc:
                    examined.append(
                        {
                            'target': candidate.target_file,
                            'error': str(exc),
                            'selected': False,
                        }
                    )

            record = {
                'iteration': len(current.history) + 1,
                'timestamp': time.time(),
                'trace': trace,
                'coverage': labels,
                'oracle': verdict,
                'immune': immune,
                'verifier': verification,
                'diagnoses': diagnostics,
                'candidates': examined,
                'baseline_validation': baseline,
                'best_validation': best_score,
                'budget': budget,
                'meta_pipeline': copy.deepcopy(getattr(self.adapter, 'last_pipeline', {})),
            }
            current.history.append(record)
            for diagnosis in diagnostics:
                # Unresolved hypotheses are not counted as successes.
                self.strategies.record(
                    diagnosis['label'], current.skill_name, None, diagnosis['question']
                )
            if best:
                gain = best_score - baseline
                best.history = copy.deepcopy(current.history)
                best.productivity = gain
                self.strategies.record(
                    'validated_candidate',
                    current.skill_name,
                    True,
                    'Candidate improved held-out pass rate',
                )
                current = best
            recent = current.history[-self.config.H :]
            current.productivity = sum(
                record['best_validation'] - record['baseline_validation'] for record in recent
            ) / len(recent)
            self._score_frontier()
            self._prune_frontier(protect=current.name)
            await self.prune_plateaued(protect=current.name)

            if len(current.history) % self.config.H == 0 and current.productivity < 0.005:
                # Same staged candidate/test/validation machinery; no implicit trust in meta edits.
                for meta in self.adapter.meta_candidates(
                    copy.deepcopy(current.history[-self.config.H :]),
                    Path(current.path),
                    self.config.K_max,
                )[: self.config.K_max]:
                    if not meta.target_file.startswith('meta/'):
                        continue
                    try:
                        with tempfile.TemporaryDirectory(dir=self.root) as temp:
                            staged = Path(temp) / 'skill'
                            shutil.copytree(current.path, staged)
                            self._apply(
                                staged,
                                meta,
                                {
                                    instruction.id
                                    for instruction in validate_package(Path(current.path))
                                },
                            )
                            score = self._evaluate(staged, validation_tasks).count('PASS') / len(
                                validation_tasks
                            )
                            if score > current.validation:
                                child = self._spawn(current, staged, meta)
                                child.validation = score
                                child.history = copy.deepcopy(current.history)
                                current = child
                                break
                    except (ValueError, OSError, TimeoutError):
                        pass
            self._save()
        return current

    def _score_frontier(self) -> None:
        active = [branch for branch in self.branches.values() if branch.status == 'active']
        sets = {
            branch.name: {
                f'{instruction.id}:{instruction.when}:{instruction.behavior}'
                for instruction in validate_package(Path(branch.path))
            }
            for branch in active
        }
        for branch in active:
            distances = []
            for other in active:
                if other.name != branch.name:
                    left, right = sets[branch.name], sets[other.name]
                    distances.append(
                        1 - len(left & right) / len(left | right) if left | right else 0
                    )
            branch.diversity = min(distances) if distances else 0
            weights = self.config.weights
            branch.score = (
                weights[0] * branch.validation
                + weights[1] * branch.productivity
                + weights[2] * branch.diversity
            ) / sum(weights)

    def _prune_frontier(self, protect: str | None = None) -> None:
        remaining = [branch for branch in self.branches.values() if branch.status == 'active']
        active: list[Branch] = []
        # Non-dominated fronts first; weighted score breaks ties within each front.
        while remaining:
            rows = [
                {
                    'branch': branch,
                    'validation': branch.validation,
                    'productivity': branch.productivity,
                    'diversity': branch.diversity,
                }
                for branch in remaining
            ]
            front = sorted(
                (row['branch'] for row in pareto_front(rows)),
                key=lambda branch: (-branch.score, branch.name),
            )
            active.extend(front)
            front_names = {branch.name for branch in front}
            remaining = [branch for branch in remaining if branch.name not in front_names]
        keep = {branch.name for branch in active[: self.config.frontier_size]}
        if protect and protect not in keep:
            if keep:
                keep.remove(next(branch.name for branch in reversed(active) if branch.name in keep))
            keep.add(protect)
        for branch in active:
            if branch.name not in keep:
                branch.status = 'pruned'

    async def get_frontier(self) -> list[Branch]:
        self._score_frontier()
        return sorted(
            (branch for branch in self.branches.values() if branch.status == 'active'),
            key=lambda branch: branch.score,
            reverse=True,
        )

    async def get_lineage(self, branch_name: str) -> list[Branch]:
        result: list[Branch] = []
        branch: Branch | None = self._branch(branch_name)
        seen: set[str] = set()
        while branch:
            if branch.name in seen:
                raise ValueError('Cyclic lineage')
            seen.add(branch.name)
            result.append(branch)
            branch = self._branch(branch.parent_branch) if branch.parent_branch else None
        return list(reversed(result))

    async def fork(self, branch_name: str) -> Branch:
        """Create a branch from a retained ancestor; the parent is never modified."""

        parent = self._branch(branch_name)
        source = Path(parent.path)
        validate_package(source)
        self._test_gate(source)
        candidate = Candidate(
            'SKILL.md',
            (source / 'SKILL.md').read_text(encoding='utf-8'),
            [f'fork:{parent.name}'],
            'fork from retained ancestor',
        )
        child = self._spawn(parent, source, candidate)
        child.history = copy.deepcopy(parent.history)
        child.validation = parent.validation
        child.productivity = parent.productivity
        self._score_frontier()
        self._prune_frontier(protect=child.name)
        self._save()
        return child

    async def prune_plateaued(
        self, window: int | None = None, protect: str | None = None
    ) -> list[str]:
        """Mark active branches plateaued after a complete no-improvement window."""

        window = window or self.config.H
        changed: list[str] = []
        for branch in self.branches.values():
            if (
                branch.status == 'active'
                and branch.name != protect
                and is_plateaued(branch.history, window)
            ):
                branch.status = 'plateaued'
                changed.append(branch.name)
        self._save()
        return changed

    async def prune(self, branch_name: str) -> None:
        self._branch(branch_name).status = 'pruned'
        self._save()

    async def merge(self, branch_a: str, branch_b: str) -> Branch:
        """Merge only matching non-test files and non-conflicting test unions."""

        a, b = self._branch(branch_a), self._branch(branch_b)
        path_a, path_b = Path(a.path), Path(b.path)
        if a.skill_name != b.skill_name:
            raise ValueError('Cannot merge different skills')

        def files(path: Path) -> dict[str, bytes]:
            return {
                str(file.relative_to(path)): file.read_bytes()
                for file in path.rglob('*')
                if file.is_file()
                and file.relative_to(path).parts[0] not in ('tests', '.helix', 'coverage')
                and '__pycache__' not in file.parts
                and '.pytest_cache' not in file.parts
            }

        if files(path_a) != files(path_b):
            raise ValueError('Conflicting skill files; manual merge required')
        with tempfile.TemporaryDirectory(dir=self.root) as temp:
            staged = Path(temp) / 'skill'
            shutil.copytree(path_a, staged)
            for file in (path_b / 'tests').rglob('*'):
                if not file.is_file() or '__pycache__' in file.parts:
                    continue
                relative = file.relative_to(path_b / 'tests')
                destination = staged / 'tests' / relative
                if destination.exists() and destination.read_bytes() != file.read_bytes():
                    raise ValueError(f'Conflicting test: {relative}')
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(file, destination)
            self._test_gate(staged)
            child = self._spawn(
                a,
                staged,
                Candidate(
                    'SKILL.md',
                    (staged / 'SKILL.md').read_text(encoding='utf-8'),
                    [f'merge {a.name} {b.name}'],
                    'test union',
                ),
            )
            atomic_write_json(
                Path(child.path) / '.helix' / 'merge-parent.json',
                {'other_parent': b.name},
            )
            a.status = b.status = 'merged'
            self._save()
            return child

    def close(self) -> None:
        """Close the strategy database and release the workspace lock."""

        if getattr(self, '_closed', False):
            return
        self._closed = True
        try:
            self.strategies.close()
        finally:
            self._lock.release()

    def __enter__(self) -> Helix:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
