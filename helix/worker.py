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
            '--user=65534:65534',
            '--tmpfs',
            '/tmp:rw,nosuid,nodev,size=64m',
            '-e',
            'PYTHONDONTWRITEBYTECODE=1',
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
