"""Command-line entry point for an experimental real provider and Docker oracle.

WARNING: skill execution, candidate tests, and verifier expressions run on the
host in this prototype unless a worker image is configured. Use only trusted
skill code, inputs, and model output. The Docker oracle does not sandbox the
rest of the pipeline.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

from .evolution import Helix, HelixConfig, Task
from .meta_pipeline import FiveAgentAdapter
from .verifier import oracle


def _validate_task(task: Task) -> Task:
    if not isinstance(task.instruction, str) or not task.instruction.strip():
        raise ValueError('task instruction must be a nonempty string')
    if not isinstance(task.inputs, dict):
        raise ValueError('task inputs must be an object')
    if not isinstance(task.oracle_test, str):
        raise ValueError('task oracle_test must be a string')
    if isinstance(task.timeout, bool) or not isinstance(task.timeout, int) or task.timeout < 1:
        raise ValueError('task timeout must be a positive integer')
    if not isinstance(task.tags, list) or any(not isinstance(tag, str) for tag in task.tags):
        raise ValueError('task tags must be a list of strings')
    return task


def _load_tasks(path: Path) -> tuple[Task, list[Task]]:
    data = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(data, dict) or 'training' not in data or 'validation' not in data:
        raise ValueError('Tasks file must contain training and validation')
    if not isinstance(data['training'], dict):
        raise ValueError('training must be an object')
    if not isinstance(data['validation'], list) or not data['validation']:
        raise ValueError('validation must be a nonempty list')
    if any(not isinstance(item, dict) for item in data['validation']):
        raise ValueError('validation entries must be objects')
    try:
        training = _validate_task(Task(**data['training']))
        validation = [_validate_task(Task(**item)) for item in data['validation']]
    except TypeError as exc:
        raise ValueError(f'Invalid task: {exc}') from exc
    return training, validation


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description='HELIX live local evolution (trusted workloads only)'
    )
    parser.add_argument('--skill', type=Path, required=True)
    parser.add_argument('--workspace', type=Path, required=True)
    parser.add_argument(
        '--tasks',
        type=Path,
        required=True,
        help='JSON file with training and validation task objects',
    )
    parser.add_argument(
        '--oracle-tests',
        type=Path,
        required=True,
        help='Directory of private pytest tests, outside the skill',
    )
    parser.add_argument('--oracle-image', required=True)
    parser.add_argument(
        '--worker-image',
        help='Optional local Python + pytest image for candidate execution',
    )
    parser.add_argument('--iterations', type=int, default=1)
    parser.add_argument('--max-model-requests', type=int, default=50)
    parser.add_argument('--max-reported-tokens', type=int, default=100000)
    parser.add_argument('--acknowledge-host-code-execution', action='store_true')
    args = parser.parse_args(argv)

    engine: Helix | None = None
    try:
        if not args.acknowledge_host_code_execution:
            raise ValueError(
                'Use --acknowledge-host-code-execution only for trusted workloads; '
                'model-written code executes on the host'
            )
        if not args.oracle_tests.is_dir() or not list(args.oracle_tests.rglob('test_*.py')):
            raise ValueError('Oracle test directory must contain test_*.py')
        tests = args.oracle_tests.resolve()
        skill = args.skill.resolve()
        if tests == skill or skill in tests.parents or tests in skill.parents:
            raise ValueError('Oracle tests must be outside the skill tree')
        training, validation = _load_tasks(args.tasks)
        adapter = FiveAgentAdapter(
            max_requests=args.max_model_requests,
            max_reported_tokens=args.max_reported_tokens,
            event_path=args.workspace / 'events.jsonl',
        )

        def oracle_callback(path: Path, task: Task) -> str:
            return oracle(
                path,
                task.inputs,
                tests,
                args.oracle_image,
                timeout=min(task.timeout, 120),
            )

        engine = Helix(
            HelixConfig(root=args.workspace, worker_image=args.worker_image),
            adapter,
            oracle_callback,
        )
        name = args.skill.name + '-root'
        branch = engine.branches.get(name) or engine.register(args.skill, name)
        result = asyncio.run(
            engine.evolve(
                training,
                args.iterations,
                branch_name=branch.name,
                validation_tasks=validation,
            )
        )
        print(
            json.dumps(
                {
                    'branch': result.name,
                    'path': result.path,
                    'validation': result.validation,
                    'generation': result.generation,
                    'model_usage': {
                        'requests': adapter.requests,
                        'prompt_tokens': adapter.prompt_tokens,
                        'completion_tokens': adapter.completion_tokens,
                        'unreported_calls': adapter.unreported_usage,
                    },
                },
                indent=2,
            )
        )
        return 0
    except (ValueError, OSError, RuntimeError, json.JSONDecodeError) as exc:
        print(f'helix-live: {exc}', file=sys.stderr)
        return 2
    finally:
        if engine is not None:
            engine.close()


if __name__ == '__main__':  # pragma: no cover
    sys.exit(main())
