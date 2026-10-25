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

    path.write_text(content, encoding='utf-8', newline='\n')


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
