"""Optional network-disabled Docker worker for candidate execution.

Docker shares the host kernel and its daemon is privileged: this is
defense-in-depth, not a hardened multi-tenant or malicious-code sandbox.
Use disposable VMs for hostile workloads.
"""

from __future__ import annotations

import json
import os
import subprocess
import time
from pathlib import Path
from typing import Any

_UTF8_ENV = {'PYTHONIOENCODING': 'utf-8', 'PYTHONUTF8': '1'}


def container_user() -> str:
    """Return the numeric user the worker should use inside the container.

    POSIX runs as the invoking user so owner-only workspace files stay readable
    without world-readable permissions. Root invocations map to container root
    (still constrained by the worker flags). Windows and platforms without
    ``getuid`` fall back to the image's unprivileged ``nobody`` user.
    """

    if os.name == 'nt':
        return '65534:65534'
    getuid = getattr(os, 'getuid', None)
    getgid = getattr(os, 'getgid', None)
    if getuid is None or getgid is None:
        return '65534:65534'
    return f'{getuid()}:{getgid()}'


class DockerWorker:
    """Run package code, tests, or assertions in a constrained local container."""

    def __init__(self, image: str):
        if not image or image.startswith('-'):
            raise ValueError('Valid local Docker image required')
        self.image = image

    def _run(
        self,
        args: list[str],
        stdin: str = '',
        timeout: int = 30,
        mount: Path | None = None,
    ) -> subprocess.CompletedProcess[str]:
        command = [
            'docker',
            'run',
            '--rm',
            '-i',
            '--pull=never',
            '--network=none',
            '--read-only',
            '--cap-drop=ALL',
            '--security-opt=no-new-privileges',
            '--pids-limit=128',
            '--memory=512m',
            '--cpus=1',
            f'--user={container_user()}',
            '--tmpfs',
            '/tmp:rw,nosuid,nodev,size=64m',
            '-e',
            'PYTHONDONTWRITEBYTECODE=1',
            '-e',
            'HOME=/tmp',
        ]
        if mount is not None:
            command += ['-v', f'{mount.resolve()}:/skill:ro']
        command += [self.image, *args]
        env = os.environ.copy()
        env.update(_UTF8_ENV)
        try:
            result = subprocess.run(
                command,
                input=stdin,
                text=True,
                encoding='utf-8',
                errors='replace',
                capture_output=True,
                timeout=timeout,
                env=env,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise RuntimeError('Docker worker unavailable or timed out') from exc
        if result.returncode in (125, 126, 127):
            raise RuntimeError('Docker worker infrastructure failed')
        return result

    def execute(self, path: Path, inputs: dict, timeout: int = 30) -> dict[str, Any]:
        """Execute ``scripts/run.py`` and return a trace."""

        started = time.monotonic()
        process = self._run(['python', '/skill/scripts/run.py'], json.dumps(inputs), timeout, path)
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

    def tests(self, path: Path, timeout: int = 30) -> subprocess.CompletedProcess[str]:
        """Run the package's pytest suite inside the container."""

        return self._run(
            ['python', '-m', 'pytest', '-q', '-p', 'no:cacheprovider', '/skill/tests'],
            timeout=timeout,
            mount=path,
        )

    def assertions(
        self, assertions: list[dict], inputs: dict, output: Any, timeout: int = 10
    ) -> dict[str, Any]:
        """Evaluate trusted assertion expressions inside the container."""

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
        process = self._run(
            ['python', '-c', script],
            json.dumps({'inputs': inputs, 'output': output, 'assertions': assertions}),
            timeout,
        )
        if process.returncode:
            return {
                'passed': False,
                'failed_assertions': [],
                'diagnostic': 'Verifier worker failed.',
            }
        try:
            failures = json.loads(process.stdout)
        except json.JSONDecodeError:
            return {
                'passed': False,
                'failed_assertions': [],
                'diagnostic': 'Invalid verifier output.',
            }
        return {
            'passed': not failures,
            'failed_assertions': failures,
            'diagnostic': (
                'Review failures and execution trace.'
                if failures
                else 'All configured assertions passed.'
            ),
        }
