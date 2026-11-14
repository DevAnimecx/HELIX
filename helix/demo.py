"""Deterministic, offline end-to-end demonstration; not a general AI agent."""

from __future__ import annotations

import asyncio
import json
import tempfile
from pathlib import Path

from .core import create_skill, execute
from .evolution import Candidate, Helix, HelixConfig, NullAdapter, Task

FIX = (
    'import json, sys\n'
    'data = json.load(sys.stdin)\n'
    'print(json.dumps({"result": data.get("text", "")}, ensure_ascii=False))\n'
)
BUG = (
    'import json, sys\n'
    'data = json.load(sys.stdin)\n'
    'text = data.get("text", "")\n'
    'print(json.dumps({"result": text if text == "Hello" else text.lower()}, '
    'ensure_ascii=False))\n'
)


class DemoAdapter(NullAdapter):
    """Small deterministic adapter that recognizes the demo's case bug."""

    def observations(self, instructions, task, trace):
        item = next(instruction for instruction in instructions if instruction.id.endswith('-002'))
        if any(character.isupper() for character in task.inputs.get('text', '')):
            followed = trace.get('output', {}).get('result') == task.inputs['text']
            return {
                item.id: {
                    'label': 'FOLLOW' if followed else 'NOT_FOLLOW',
                    'evidence': (
                        f'Input {task.inputs["text"]!r}; observed output {trace.get("output")!r}'
                    ),
                }
            }
        return {}

    def candidates(self, task, trace, labels, diagnostics, package, k):
        evidence = [item['evidence'] for item in diagnostics if item['label'] == 'NOT_FOLLOW']
        return (
            [Candidate('scripts/run.py', FIX, evidence, 'Preserve input case')] if evidence else []
        )
