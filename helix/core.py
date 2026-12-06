"""Skill packages, instruction parsing, execution, and local Git helpers.

The executor captures structured traces but is **not** a security boundary.
Skill code runs as the current host user by default.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .state import atomic_write_text

INSTRUCTION_ID = re.compile(r'^INSTR-([a-z0-9][a-z0-9_-]*)-(\d{3,})$')
SKILL_NAME = re.compile(r'^[a-z][a-z0-9_-]*$')

_UTF8_ENV = {'PYTHONIOENCODING': 'utf-8', 'PYTHONUTF8': '1'}


def _subprocess_env() -> dict[str, str]:
    """Return an environment that keeps subprocess text I/O valid UTF-8."""

    env = os.environ.copy()
    env.update(_UTF8_ENV)
    return env


def _write_text(path: Path, content: str) -> None:
    """Write deterministic UTF-8/LF content for reproducible packages."""

    atomic_write_text(path, content, newline='\n', mode=0o644)


@dataclass(frozen=True)
class Instruction:
    """One validated, line-oriented EARS-style instruction block."""

    id: str
    when: str
    behavior: str
    constraints: tuple[str, ...] = ()
    output: str | None = None


def parse_skill(path: Path) -> list[Instruction]:
    """Parse strict EARS-style blocks; reject unknown or malformed content."""

    text = path.read_text(encoding='utf-8')
    blocks = re.split(r'\n\s*\n', text.strip())
    instructions: list[Instruction] = []
    for block in blocks:
        lines = [
            line.strip()
            for line in block.splitlines()
            if line.strip() and not line.strip().startswith('#')
        ]
        if not lines:
            continue
        if len(lines) < 3 or not INSTRUCTION_ID.fullmatch(lines[0]):
            raise ValueError(f'Invalid instruction ID/block: {lines[0]}')
        if not lines[1].startswith('WHEN ') or not lines[1][5:].strip():
            raise ValueError(f'{lines[0]}: missing WHEN')
        if not lines[2].startswith('THE SKILL SHALL ') or not lines[2][16:].strip():
            raise ValueError(f'{lines[0]}: missing behavior')
        behavior = lines[2][16:].strip()
        if re.search(r'\band\b', behavior, re.I):
            raise ValueError(f'{lines[0]}: compound behavior not permitted')
        constraints: list[str] = []
        output: str | None = None
        for line in lines[3:]:
            if line.startswith('CONSTRAINT: ') and line[12:].strip() and output is None:
                constraints.append(line[12:].strip())
            elif line.startswith('OUTPUT: ') and line[8:].strip() and output is None:
                output = line[8:].strip()
            else:
                raise ValueError(f'{lines[0]}: invalid or out-of-order field: {line}')
        if len(constraints) > 3:
            raise ValueError(f'{lines[0]}: too many constraints')
        instructions.append(
            Instruction(lines[0], lines[1][5:].strip(), behavior, tuple(constraints), output)
        )
    if not 5 <= len(instructions) <= 25:
        raise ValueError('Expected 5-25 instructions')
    if len({instruction.id for instruction in instructions}) != len(instructions):
        raise ValueError('Duplicate instruction ID')
    return instructions


def validate_package(path: Path, previous_ids: set[str] | None = None) -> list[Instruction]:
    """Validate instruction blocks, optional conditions, and meta prompt files."""

    instructions = parse_skill(path / 'SKILL.md')
    if previous_ids and not previous_ids <= {instruction.id for instruction in instructions}:
        raise ValueError('Existing instruction IDs cannot be deleted')

    conditions_path = path / '.helix' / 'conditions.json'
    if conditions_path.exists():
        from .conditions import evaluate_activations

        conditions = json.loads(conditions_path.read_text(encoding='utf-8'))
        if not isinstance(conditions, dict):
            raise ValueError('conditions.json must be an object')
        evaluate_activations(conditions, {}, {instruction.id for instruction in instructions})

    for name in ('analyzer', 'retriever', 'allocator', 'proposer', 'evolver'):
        prompt_path = path / 'meta' / f'{name}.md'
        if not prompt_path.is_file():
            raise ValueError(f'Missing {prompt_path}')
        # Conservative, explicitly approximate character cap; tokenization varies.
        if len(prompt_path.read_text(encoding='utf-8')) > 1500:
            raise ValueError(f'{prompt_path} exceeds conservative meta size limit')
    return instructions


def create_skill(root: Path, name: str) -> Path:
    """Create a deterministic echo skill scaffold. It is not task-specific."""

    if not SKILL_NAME.fullmatch(name):
        raise ValueError('Skill name must be lowercase alphanumeric, hyphen or underscore')
    path = root / name
    path.mkdir(parents=True, exist_ok=False)
    for directory in ('prompts', 'scripts', 'tests', 'coverage', 'meta', '.helix'):
        (path / directory).mkdir()

    instructions = [
        ('input contains text', 'return the supplied text', 'result contains the original text'),
        ('input contains uppercase', 'preserve uppercase characters', 'result preserves case'),
        (
            'input contains whitespace',
            'preserve whitespace characters',
            'result preserves whitespace',
        ),
        ('input is empty', 'return an empty string', 'result is empty'),
        ('input contains Unicode', 'preserve Unicode characters', 'result preserves Unicode'),
    ]
    _write_text(
        path / 'SKILL.md',
        '\n\n'.join(
            f'INSTR-{name}-{number:03d}\nWHEN {when}\nTHE SKILL SHALL {behavior}\nOUTPUT: {output}'
            for number, (when, behavior, output) in enumerate(instructions, 1)
        )
        + '\n',
    )
    _write_text(path / 'prompts' / 'system.md', 'Preserve the supplied text.\n')
    _write_text(path / 'prompts' / 'context.md', 'Input and output use JSON.\n')
    _write_text(
        path / 'scripts' / 'run.py',
        'import json, sys\n'
        'data = json.load(sys.stdin)\n'
        'print(json.dumps({"result": data.get("text", "")}, ensure_ascii=False))\n',
    )
    _write_text(
        path / 'tests' / 'test_basic.py',
        'import json, subprocess, sys\n'
        'from pathlib import Path\n'
        '\n'
        'def test_roundtrip():\n'
        '    script = Path(__file__).parents[1] / "scripts" / "run.py"\n'
        '    process = subprocess.run(\n'
        '        [sys.executable, str(script)],\n'
        '        input=json.dumps({"text": "Hello"}),\n'
        '        text=True,\n'
        '        capture_output=True,\n'
        '        check=True,\n'
        '        encoding="utf-8",\n'
        '    )\n'
        '    assert json.loads(process.stdout)["result"] == "Hello"\n',
    )
    meta_prompts = {
        'analyzer': 'Identify evidence-backed failure patterns.',
        'retriever': 'Retrieve relevant past diagnoses.',
        'allocator': 'Choose a bounded search budget.',
        'proposer': 'Propose edits tied to evidence.',
        'evolver': 'Check deterministic gates before accepting edits.',
    }
    for meta_name, content in meta_prompts.items():
        _write_text(path / 'meta' / f'{meta_name}.md', content + '\n')
    _write_text(path / '.helix' / 'history.json', '[]\n')
    _write_text(
        path / '.helix' / 'lineage.json',
        json.dumps({'parent': None, 'generation': 0}, indent=2) + '\n',
    )
    _write_text(path / '.helix' / 'score.json', '{}\n')
    return path


def execute(path: Path, inputs: dict[str, Any], timeout: int = 30) -> dict[str, Any]:
    """Execute trusted skill code and return a JSON-safe trace.

    The subprocess is **not** a security boundary. Text I/O is forced to UTF-8
    so Unicode survives Windows pipes as well as Unix consoles.
    """

    validate_package(path)
    started = time.monotonic()
    try:
        process = subprocess.run(
            [sys.executable, str((path / 'scripts' / 'run.py').resolve())],
            input=json.dumps(inputs),
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='replace',
            timeout=timeout,
            cwd=str(path.resolve()),
            env=_subprocess_env(),
        )
        try:
            output = json.loads(process.stdout) if process.returncode == 0 else None
        except json.JSONDecodeError:
            output = None
        return {
            'input': inputs,
            'output': output,
            'stdout': process.stdout,
            'stderr': process.stderr,
            'returncode': process.returncode,
            'elapsed_seconds': round(time.monotonic() - started, 4),
            'timed_out': False,
        }
    except subprocess.TimeoutExpired:
        return {
            'input': inputs,
            'output': None,
            'stdout': '',
            'stderr': 'execution timed out',
            'returncode': None,
            'elapsed_seconds': round(time.monotonic() - started, 4),
            'timed_out': True,
        }


def run_tests(path: Path, timeout: int = 30) -> subprocess.CompletedProcess[str]:
    """Run a skill's pytest suite as the host user and return the process result."""

    validate_package(path)
    return subprocess.run(
        [sys.executable, '-m', 'pytest', '-q', str((path / 'tests').resolve())],
        capture_output=True,
        text=True,
        encoding='utf-8',
        errors='replace',
        timeout=timeout,
        cwd=str(path.resolve()),
        env=_subprocess_env(),
    )


class Branches:
    """Small Git branch helper rooted at a caller-provided repository."""

    def __init__(self, repo: Path):
        self.repo = repo.resolve()

    def git(self, *args: str) -> str:
        return subprocess.run(
            ['git', '-C', str(self.repo), *args],
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='replace',
            check=True,
        ).stdout.strip()

    def init(self) -> None:
        self.repo.mkdir(parents=True, exist_ok=True)
        if not (self.repo / '.git').exists():
            self.git('init', '-b', 'main')

    def commit(self, message: str) -> None:
        self.git('add', '-A')
        self.git(
            '-c',
            'user.name=HELIX',
            '-c',
            'user.email=helix@localhost',
            'commit',
            '-m',
            message,
        )

    def create(self, name: str, parent: str = 'HEAD') -> None:
        self.git('check-ref-format', '--branch', name)
        self.git('branch', name, parent)

    def checkout(self, name: str) -> None:
        self.git('switch', name)

    def list(self) -> list[str]:
        return self.git('branch', '--format=%(refname:short)').splitlines()
