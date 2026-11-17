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
