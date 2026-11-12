"""Explicit opt-in workflows built on the local evolution engine.

These do not establish hostile-code isolation. Configure a suitable execution
backend and oracle service before using generated or untrusted content.
"""

from __future__ import annotations

import copy
import hashlib
import json
import shutil
import tempfile
from pathlib import Path
from typing import Any

from .core import execute, validate_package
from .ecosystem import Registry, crossover_instructions, resolve_environment, validate_contract
from .evolution import Candidate, Helix, Task


def _content_digest(content: str) -> str:
    """Hash normalized UTF-8 text so LF/CRLF checkouts are interchangeable."""

    normalized = content.replace('\r\n', '\n').replace('\r', '\n')
    return hashlib.sha256(normalized.encode('utf-8')).hexdigest()


def _file_digest(path: Path) -> str:
    return _content_digest(path.read_text(encoding='utf-8'))


async def crossover(
    engine: Helix,
    parent_a: str,
    parent_b: str,
    take_b: set[str],
    validation_tasks: list[Task],
) -> dict:
    """Test instruction recombination and retain only if it beats both parents.

    Scripts are inherited from parent A. Both test suites are unioned when names
    do not conflict. No hidden-test independence or security boundary is implied.
    """

    if not validation_tasks:
        raise ValueError('Validation tasks required')
    a, b = engine._branch(parent_a), engine._branch(parent_b)
    if a.skill_name != b.skill_name or a.name == b.name:
        raise ValueError('Select two distinct branches of the same skill')
    path_a, path_b = Path(a.path), Path(b.path)
    content = crossover_instructions(path_a, path_b, take_b)
    with tempfile.TemporaryDirectory(dir=engine.root) as temp:
        staged = Path(temp) / 'skill'
        shutil.copytree(
            path_a,
            staged,
            ignore=shutil.ignore_patterns('__pycache__', '.pytest_cache'),
        )
        for source in (path_b / 'tests').rglob('*'):
            if not source.is_file() or '__pycache__' in source.parts:
                continue
            destination = staged / 'tests' / source.relative_to(path_b / 'tests')
            if destination.exists() and destination.read_bytes() != source.read_bytes():
                raise ValueError('Conflicting test files must be resolved manually')
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
        candidate = Candidate(
            'SKILL.md',
            content,
            [f'parent:{a.name}', f'parent:{b.name}'],
            'instruction crossover',
        )
        engine._apply(
            staged,
            candidate,
            {instruction.id for instruction in validate_package(path_a)}
            | {instruction.id for instruction in validate_package(path_b)},
        )

        def score(path: Path) -> float:
            return engine._evaluate(path, validation_tasks).count('PASS') / len(validation_tasks)

        before_a, before_b, after = score(path_a), score(path_b), score(staged)
        if after <= max(before_a, before_b):
            return {'accepted': False, 'scores': [before_a, before_b, after], 'branch': None}
        child = engine._spawn(a, staged, candidate)
        child.validation = after
        (Path(child.path) / '.helix' / 'crossover.json').write_text(
            json.dumps(
                {
                    'parent_a': a.name,
                    'parent_b': b.name,
                    'take_b': sorted(take_b),
                    'scores': [before_a, before_b, after],
                },
                indent=2,
            ),
            encoding='utf-8',
            newline='\n',
        )
        engine._score_frontier()
        engine._prune_frontier(protect=child.name)
        engine._save()
        return {'accepted': True, 'scores': [before_a, before_b, after], 'branch': child.name}


def immune_check(engine: Helix, registry: Registry, task: Task, output: Any) -> dict:
    """Match known pathogens and check them in an explicitly configured worker.

    Assertions may contain arbitrary Python: refuse to run without a worker.
    The optional Docker worker is not a hardened sandbox.
    """

    matched = registry.matching({'input': task.inputs, 'output': output})
    if not matched:
        return {'matches': [], 'result': None}
    if engine.worker is None:
        raise RuntimeError('Immune assertions require a configured worker')
    assertions = [{'name': item['id'], 'expression': item['test_expression']} for item in matched]
    return {
        'matches': [item['id'] for item in matched],
        'result': engine.worker.assertions(assertions, task.inputs, output),
    }


async def dream(
    engine: Helix,
    branch_name: str,
    tasks: list[Task],
    validation_tasks: list[Task],
    max_tasks: int = 3,
) -> list[str]:
    """Replay caller-supplied tasks and stage improved descendants.

    This function does not schedule itself, persist job queues, or infer tasks
    from historical traces. The caller must provide safe, distinct tasks.
    """

    if max_tasks < 1:
        raise ValueError('max_tasks must be positive')
    current = branch_name
    staged: list[str] = []
    for task in tasks[:max_tasks]:
        child = await engine.evolve(task, 1, branch_name=current, validation_tasks=validation_tasks)
        if child.name != current:
            child.status = 'staged'
            staged.append(child.name)
            current = child.name
    engine._save()
    return staged


def wake(engine: Helix, staged_branch: str):
    """Explicitly activate a staged branch."""

    branch = engine._branch(staged_branch)
    if branch.status != 'staged':
        raise ValueError('Branch is not staged')
    branch.status = 'active'
    engine._score_frontier()
    engine._prune_frontier(protect=branch.name)
    engine._save()
    return branch


def run_pair(engine: Helix, branch_a: str, branch_b: str, task_input: dict, contract: dict) -> dict:
    """Run producer then consumer only when producer output meets the contract."""

    a, b = engine._branch(branch_a), engine._branch(branch_b)
    runner = engine.worker.execute if engine.worker else execute
    first = runner(Path(a.path), task_input, min(30, engine.config.timeout))
    if first['returncode'] != 0 or not isinstance(first['output'], dict):
        return {'passed': False, 'stage': 'producer', 'producer': first}
    errors = validate_contract(first['output'], contract)
    if errors:
        return {
            'passed': False,
            'stage': 'contract',
            'errors': errors,
            'producer': first,
        }
    second = runner(Path(b.path), first['output'], min(30, engine.config.timeout))
    return {
        'passed': second['returncode'] == 0 and second['output'] is not None,
        'stage': 'consumer',
        'producer': first,
        'consumer': second,
    }


def run_in_environment(
    engine: Helix,
    branch: str,
    inputs: dict,
    base: dict,
    environments: dict,
    name: str,
    allowed: dict[str, type],
) -> dict:
    """Provide explicit typed parameters under reserved ``_helix_context``."""

    if '_helix_context' in inputs:
        raise ValueError('Reserved context input')
    params = resolve_environment(base, environments, name, allowed)
    payload = copy.deepcopy(inputs)
    payload['_helix_context'] = {'environment': name, 'parameters': params}
    runner = engine.worker.execute if engine.worker else execute
    return runner(Path(engine._branch(branch).path), payload, min(30, engine.config.timeout))


def adversarial_inputs(inputs: dict, max_cases: int = 12) -> list[dict]:
    """Generate deterministic, bounded type/boundary perturbations.

    These are candidate inputs, not expected answers. The caller must define a
    legitimate oracle and run them through the usual gates.
    """

    if max_cases < 1:
        raise ValueError('max_cases must be positive')
    result: list[dict] = []
    for key, value in sorted(inputs.items()):
        if isinstance(value, str):
            alternatives: list[Any] = ['', value.upper(), value + '\u0000']
        elif isinstance(value, bool):
            alternatives = [not value]
        elif isinstance(value, (int, float)):
            alternatives = [0, -1, value + 1]
        elif isinstance(value, list):
            alternatives = [[], value[:1]]
        else:
            continue
        for alternative in alternatives:
            case = copy.deepcopy(inputs)
            case[key] = alternative
            if case != inputs and case not in result:
                result.append(case)
            if len(result) >= max_cases:
                return result
    return result


def publish_insight(
    registry: Registry,
    source_branch: str,
    candidate: Candidate,
    base_content: str,
) -> int:
    """Publish a candidate for later validation, not an automatic mutation."""

    if not candidate.evidence_refs:
        raise ValueError('Evidence is required')
    return registry.publish(
        source_branch,
        'candidate',
        {
            'target_file': candidate.target_file,
            'content': candidate.content,
            'evidence_refs': candidate.evidence_refs,
            'rationale': candidate.rationale,
            'base_sha256': _content_digest(base_content),
        },
    )


async def adopt_insight(
    engine: Helix,
    registry: Registry,
    target_branch: str,
    event_seq: int,
    validation_tasks: list[Task],
) -> dict:
    """Revalidate a published edit against the recipient; reject a stale base."""

    if not validation_tasks:
        raise ValueError('Validation tasks required')
    matches = [
        event
        for event in registry.events(event_seq - 1, tag='candidate')
        if event['seq'] == event_seq
    ]
    if len(matches) != 1:
        raise ValueError('Candidate event not found')
    event = matches[0]
    data = event['payload']
    branch = engine._branch(target_branch)
    path = Path(branch.path)
    target = engine._safe_target(path, data['target_file'])
    if not target.is_file() or _file_digest(target) != data['base_sha256']:
        raise ValueError('Candidate base does not match recipient')
    candidate = Candidate(
        data['target_file'],
        data['content'],
        data['evidence_refs'],
        data.get('rationale', ''),
    )
    with tempfile.TemporaryDirectory(dir=engine.root) as temp:
        staged = Path(temp) / 'skill'
        shutil.copytree(
            path,
            staged,
            ignore=shutil.ignore_patterns('__pycache__', '.pytest_cache'),
        )
        engine._apply(
            staged,
            candidate,
            {instruction.id for instruction in validate_package(path)},
        )
        before = engine._evaluate(path, validation_tasks).count('PASS') / len(validation_tasks)
        after = engine._evaluate(staged, validation_tasks).count('PASS') / len(validation_tasks)
        if after <= before:
            return {'accepted': False, 'before': before, 'after': after, 'branch': None}
        child = engine._spawn(branch, staged, candidate)
        child.validation = after
        (Path(child.path) / '.helix' / 'insight.json').write_text(
            json.dumps({'source': event['branch'], 'event_seq': event_seq}),
            encoding='utf-8',
            newline='\n',
        )
        engine._score_frontier()
        engine._prune_frontier(protect=child.name)
        engine._save()
        return {'accepted': True, 'before': before, 'after': after, 'branch': child.name}


def output_preference(feedback: list[str], *, opted_in: bool, default: str = 'balanced') -> str:
    """Select presentation density from explicit, opt-in feedback only.

    Feedback values are ``more_detail``, ``less_detail``, and ``accepted``. No
    user expertise, demographics, or capabilities are inferred. The caller owns
    consent, storage, and deletion.
    """

    if default not in {'concise', 'balanced', 'detailed'}:
        raise ValueError('Invalid default')
    if not opted_in:
        return default
    if any(item not in {'more_detail', 'less_detail', 'accepted'} for item in feedback):
        raise ValueError('Unknown feedback')
    score = sum(
        1 if item == 'more_detail' else -1 if item == 'less_detail' else 0
        for item in feedback[-10:]
    )
    return 'detailed' if score >= 2 else 'concise' if score <= -2 else default
