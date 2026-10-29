"""Persistent executable assertions and an optional Docker-backed oracle.

Assertions are arbitrary trusted Python expressions. They run in a separate
process, but a subprocess is not a sandbox. Docker shares the host kernel and
daemon; neither layer is a hardened boundary against hostile code.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

_UTF8_ENV = {'PYTHONIOENCODING': 'utf-8', 'PYTHONUTF8': '1'}


class Verifier:
    """Store and check assertion specifications in a JSON state file."""

    def __init__(self, path: Path):
        self.path = path
        if path.exists():
            try:
                state = json.loads(path.read_text(encoding='utf-8'))
            except json.JSONDecodeError as exc:
                raise ValueError(f'Invalid verifier state: {exc}') from exc
            if (
                not isinstance(state, dict)
                or not isinstance(state.get('assertions'), list)
                or not all(
                    isinstance(item, dict)
                    and isinstance(item.get('name'), str)
                    and isinstance(item.get('expression'), str)
                    for item in state['assertions']
                )
                or not isinstance(state.get('escalations', 0), int)
            ):
                raise ValueError('Invalid verifier state shape')
            self.state: dict[str, Any] = state
            self.state.setdefault('escalations', 0)
        else:
            self.state = {'assertions': [], 'escalations': 0}

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(self.state, indent=2) + '\n', encoding='utf-8', newline='\n'
        )

    def add(self, name: str, expression: str) -> None:
        if (
            not name
            or not expression
            or any(item['name'] == name for item in self.state['assertions'])
        ):
            raise ValueError('Assertion must be unique and nonempty')
        try:
            compile('assert ' + expression, '<assertion>', 'exec')
        except SyntaxError as exc:
            raise ValueError('Assertion expression is not valid Python') from exc
        self.state['assertions'].append({'name': name, 'expression': expression})
        self.save()

    def escalate(self, assertions: list[dict]) -> None:
        """Add distinct, evidence-informed assertions; strictly increase count."""

        previous = len(self.state['assertions'])
        existing = {item['name'] for item in self.state['assertions']}
        names = [item.get('name') for item in assertions]
        if (
            not names
            or any(not name or name in existing for name in names)
            or len(set(names)) != len(names)
        ):
            raise ValueError('Escalation requires new unique assertions')
        for item in assertions:
            if not isinstance(item.get('expression'), str) or not item['expression']:
                raise ValueError('Escalation expression must be a nonempty string')
            try:
                compile('assert ' + item['expression'], '<assertion>', 'exec')
            except SyntaxError as exc:
                raise ValueError('Escalation expression is not valid Python') from exc
        self.state['assertions'].extend(assertions)
        self.state['escalations'] += 1
        self.save()
        assert len(self.state['assertions']) > previous

    def check(self, task_input: dict, output: Any, timeout: int = 10) -> dict[str, Any]:
        """Evaluate all assertions in a fresh interpreter and report failures."""

        assertions = self.state['assertions']
        if not assertions:
            return {
                'passed': False,
                'failed_assertions': [],
                'diagnostic': 'No assertions configured; result is inconclusive.',
            }
        script = (
            'import json, sys\n'
            'payload = json.load(sys.stdin)\n'
            'inputs, output = payload["inputs"], payload["output"]\n'
            'failed = []\n'
            'for assertion in payload["assertions"]:\n'
            '    try:\n'
            '        exec("assert " + assertion["expression"], '
            '{"inputs": inputs, "output": output})\n'
            '    except Exception as exc:\n'
            '        failed.append({"name": assertion["name"], "error": str(exc)})\n'
            'print(json.dumps(failed))\n'
        )
        env = os.environ.copy()
        env.update(_UTF8_ENV)
        try:
            process = subprocess.run(
                [sys.executable, '-c', script],
                input=json.dumps(
                    {'inputs': task_input, 'output': output, 'assertions': assertions}
                ),
                capture_output=True,
                text=True,
                encoding='utf-8',
                errors='replace',
                timeout=timeout,
                check=True,
                env=env,
            )
            failed = json.loads(process.stdout)
        except (OSError, subprocess.SubprocessError, json.JSONDecodeError) as exc:
            return {
                'passed': False,
                'failed_assertions': [],
                'diagnostic': f'Verifier error: {type(exc).__name__}: {exc}',
            }
        return {
            'passed': not failed,
            'failed_assertions': failed,
            'diagnostic': (
                'Review the failed assertion and relevant execution trace.'
                if failed
                else 'All configured assertions passed.'
            ),
        }
