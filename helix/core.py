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
