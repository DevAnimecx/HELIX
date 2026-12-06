"""Command-line interface for the local HELIX substrate."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from . import __version__
from .core import Branches, create_skill, execute, run_tests, validate_package
from .diagnostics import Memory, judge, propose
from .verifier import Verifier, oracle


def _read_json(value: str) -> Any:
    """Read inline JSON or ``@path/to/file.json``."""

    if value.startswith('@'):
        path = Path(value[1:])
        return json.loads(path.read_text(encoding='utf-8'))
    return json.loads(value)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog='helix',
        description='Observable, evidence-guided skill evolution (research prototype).',
    )
    parser.add_argument('--version', action='version', version=f'%(prog)s {__version__}')
    sub = parser.add_subparsers(dest='cmd', required=True)

    create = sub.add_parser('create', help='Scaffold an echo skill package.')
    create.add_argument('name')
    create.add_argument('--root', default='skills')

    for command, help_text in (
        ('validate', 'Validate instruction blocks and package files.'),
        ('test', 'Run a skill package test suite.'),
    ):
        command_parser = sub.add_parser(command, help=help_text)
        command_parser.add_argument('skill')

    run = sub.add_parser('run', help='Execute a skill with JSON input.')
    run.add_argument('skill')
    run.add_argument('--input', required=True, help='JSON object or @path')
    run.add_argument('--timeout', type=int, default=30)

    diagnose = sub.add_parser('diagnose', help='Produce coverage labels and revision questions.')
    diagnose.add_argument('skill')
    diagnose.add_argument('--trace', required=True, help='JSON object or @path')
    diagnose.add_argument('--observations', required=True, help='JSON object or @path')
    diagnose.add_argument('--wrong', action='store_true')
    diagnose.add_argument('--memory', default='.helix-memory.sqlite')

    verify = sub.add_parser('verify', help='Check configured assertions against an output.')
    verify.add_argument('state')
    verify.add_argument('--input', required=True, help='JSON object or @path')
    verify.add_argument('--output', required=True, help='JSON object or @path')

    oracle_parser = sub.add_parser(
        'oracle', help='Evaluate a skill with private tests in two Docker containers.'
    )
    oracle_parser.add_argument('skill')
    oracle_parser.add_argument('--input', required=True, help='JSON object or @path')
    oracle_parser.add_argument('--tests', required=True)
    oracle_parser.add_argument('--image', required=True)
    oracle_parser.add_argument('--timeout', type=int, default=120)

    route = sub.add_parser('route', help='Select a deterministic hierarchy route.')
    route.add_argument('hierarchy')
    route.add_argument('--task', required=True)
    route.add_argument('--all', action='store_true', help='Show every matching route')

    branch = sub.add_parser('branch', help='Standalone Git branch helper.')
    branch.add_argument('action', choices=['init', 'create', 'list', 'checkout', 'commit'])
    branch.add_argument('--repo', default='.')
    branch.add_argument('--name')
    branch.add_argument('--parent', default='HEAD')

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.cmd == 'create':
            print(create_skill(Path(args.root), args.name))
        elif args.cmd == 'validate':
            print(
                json.dumps(
                    [instruction.id for instruction in validate_package(Path(args.skill))],
                    indent=2,
                )
            )
        elif args.cmd == 'test':
            completed = run_tests(Path(args.skill))
            print(completed.stdout, end='')
            print(completed.stderr, end='', file=sys.stderr)
            return completed.returncode
        elif args.cmd == 'run':
            trace = execute(
                Path(args.skill),
                _read_json(args.input),
                timeout=args.timeout,
            )
            print(json.dumps(trace, indent=2, ensure_ascii=False))
            return 0 if trace['returncode'] == 0 and trace['output'] is not None else 1
        elif args.cmd == 'diagnose':
            path = Path(args.skill)
            instructions = validate_package(path)
            labels = judge(instructions, _read_json(args.trace), _read_json(args.observations))
            proposals = propose(instructions, labels, args.wrong)
            memory = Memory(Path(args.memory))
            try:
                for item in proposals:
                    item['memory_id'] = memory.add(
                        path.name, item['instruction_id'], item['label'], item
                    )
                    item['recurrence_alert'] = memory.count_pattern(item['label']) >= 3
            finally:
                memory.close()
            print(json.dumps({'coverage': labels, 'proposals': proposals}, indent=2))
        elif args.cmd == 'verify':
            verification = Verifier(Path(args.state)).check(
                _read_json(args.input), _read_json(args.output)
            )
            print(json.dumps(verification, indent=2))
            return 0 if verification['passed'] else 1
        elif args.cmd == 'oracle':
            print(
                oracle(
                    Path(args.skill),
                    _read_json(args.input),
                    Path(args.tests),
                    args.image,
                    timeout=args.timeout,
                )
            )
        elif args.cmd == 'route':
            from .routing import Hierarchy

            router = Hierarchy.load(Path(args.hierarchy))
            print(
                json.dumps(
                    router.match(args.task) if args.all else router.select(args.task), indent=2
                )
            )
        elif args.cmd == 'branch':
            branches = Branches(Path(args.repo))
            if args.action == 'init':
                branches.init()
            elif args.action == 'list':
                print('\n'.join(branches.list()))
            elif not args.name:
                raise ValueError('--name required')
            elif args.action == 'create':
                branches.create(args.name, args.parent)
            elif args.action == 'checkout':
                branches.checkout(args.name)
            else:
                branches.commit(args.name)
        else:  # pragma: no cover - argparse enforces choices
            parser.error(f'Unknown command: {args.cmd}')
        return 0
    except (ValueError, OSError, RuntimeError, json.JSONDecodeError, KeyError) as exc:
        print(f'helix: {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':  # pragma: no cover
    sys.exit(main())
