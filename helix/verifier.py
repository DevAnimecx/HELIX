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


def oracle(
    skill: Path,
    task_input: dict,
    oracle_tests: Path,
    image: str,
    timeout: int = 120,
) -> str:
    """Evaluate in two separate Docker containers and expose only PASS/FAIL.

    The execution container mounts the skill but never the hidden tests. The
    grader container mounts the hidden tests, JSON input, and output but not
    the skill. Docker shares the host kernel and daemon; use an isolated
    service or VM for adversarial workloads.
    """

    from .worker import DockerWorker

    skill = skill.resolve()
    tests = oracle_tests.resolve()
    if not tests.is_dir() or not skill.is_dir():
        raise ValueError('Skill and oracle test directories must exist')
    if tests == skill or tests in skill.parents or skill in tests.parents:
        raise ValueError('Oracle tests must be outside the skill tree')
    if timeout < 1:
        raise ValueError('Oracle timeout must be positive')
    started = time.monotonic()
    try:
        trace = DockerWorker(image).execute(skill, task_input, timeout=timeout)
    except RuntimeError as exc:
        raise RuntimeError(
            'Oracle execution infrastructure unavailable; no verdict issued'
        ) from exc
    if trace['returncode'] != 0 or trace['output'] is None:
        return 'FAIL'
    remaining = timeout - (time.monotonic() - started)
    if remaining <= 0:
        raise RuntimeError('Oracle timeout; no verdict issued')
    with tempfile.TemporaryDirectory(prefix='helix-oracle-') as temp:
        input_path = Path(temp) / 'input.json'
        output_path = Path(temp) / 'output.json'
        input_path.write_text(json.dumps(task_input), encoding='utf-8')
        output_path.write_text(json.dumps(trace['output']), encoding='utf-8')
        command = [
            'docker',
            'run',
            '--rm',
            '--pull=never',
            '--network=none',
            '--read-only',
            '--cap-drop=ALL',
            '--security-opt=no-new-privileges',
            '--pids-limit=128',
            '--memory=512m',
            '--cpus=1',
            '--user=65534:65534',
            '--tmpfs',
            '/tmp:rw,noexec,nosuid,nodev,size=64m',
            '-e',
            'PYTHONDONTWRITEBYTECODE=1',
            '-v',
            f'{tests}:/oracle:ro',
            '-v',
            f'{input_path}:/task/input.json:ro',
            '-v',
            f'{output_path}:/task/output.json:ro',
            image,
            'python',
            '-m',
            'pytest',
            '-q',
            '-p',
            'no:cacheprovider',
            '/oracle',
        ]
        try:
            process = subprocess.run(
                command,
                capture_output=True,
                text=True,
                encoding='utf-8',
                errors='replace',
                timeout=remaining,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise RuntimeError(
                'Oracle infrastructure unavailable or timed out; no verdict issued'
            ) from exc
        if process.returncode == 0:
            return 'PASS'
        if process.returncode == 1:
            return 'FAIL'
        raise RuntimeError('Oracle infrastructure error; no verdict issued')
