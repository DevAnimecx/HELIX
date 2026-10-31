"""Git snapshots for directory-backed evolution branches.

The bare repository stores immutable commits and named refs. Working branch
packages remain the runtime copies; this module does not promise concurrent
transactional updates of the separate frontier JSON and refs.
"""

from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path


class GitStore:
    """Create a bare repository and commit package snapshots into it."""

    def __init__(self, root: Path):
        self.root = root.resolve()
        self.root.parent.mkdir(parents=True, exist_ok=True)
        if not self.root.exists():
            subprocess.run(
                ['git', 'init', '--bare', str(self.root)],
                check=True,
                capture_output=True,
                text=True,
                encoding='utf-8',
            )

    def run(self, *args: str, env: dict[str, str] | None = None) -> str:
        environment = os.environ.copy()
        environment.update(
            {
                'GIT_AUTHOR_NAME': 'HELIX',
                'GIT_AUTHOR_EMAIL': 'helix@localhost',
                'GIT_COMMITTER_NAME': 'HELIX',
                'GIT_COMMITTER_EMAIL': 'helix@localhost',
            }
        )
        if env:
            environment.update(env)
        return subprocess.run(
            ['git', '--git-dir', str(self.root), *args],
            env=environment,
            check=True,
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='replace',
        ).stdout.strip()

    def snapshot(
        self,
        name: str,
        package: Path,
        message: str,
        parent: str | None = None,
    ) -> str:
        """Commit a package snapshot and update a branch ref."""

        self.run('check-ref-format', f'refs/heads/{name}')
        with tempfile.TemporaryDirectory() as temp:
            env = {
                'GIT_INDEX_FILE': str(Path(temp) / 'index'),
                'GIT_WORK_TREE': str(package.resolve()),
            }
            self.run('read-tree', '--empty', env=env)
            self.run('add', '--all', '--', '.', env=env)
            tree = self.run('write-tree', env=env)
            args = ['commit-tree', tree, '-m', message]
            if parent:
                previous = self.run('rev-parse', '--verify', f'refs/heads/{parent}^{{commit}}')
                args += ['-p', previous]
            commit = self.run(*args, env=env)
            self.run('update-ref', f'refs/heads/{name}', commit)
            return commit

    def show(self, name: str, path: str) -> str:
        if path.startswith('-') or '..' in Path(path).parts or Path(path).is_absolute():
            raise ValueError('Invalid path')
        return self.run('show', f'refs/heads/{name}:{path}')

    def commit(self, name: str) -> str:
        return self.run('rev-parse', '--verify', f'refs/heads/{name}^{{commit}}')

    def parents(self, name: str) -> list[str]:
        return self.run('show', '-s', '--format=%P', f'refs/heads/{name}').split()
