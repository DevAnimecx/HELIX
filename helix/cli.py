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
