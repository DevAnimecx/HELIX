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


def _load_tasks(path: Path) -> tuple[Task, list[Task]]:
    data = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(data, dict) or 'training' not in data or 'validation' not in data:
        raise ValueError('Tasks file must contain training and validation')
    if not isinstance(data['validation'], list) or not data['validation']:
        raise ValueError('validation must be a nonempty list')
    training = Task(**data['training'])
    validation = [Task(**item) for item in data['validation']]
    return training, validation
