"""Atomic file writes, single-writer workspace locks, and recovery diagnostics.

These helpers reduce partial-write and accidental-concurrent-writer risk. They
do **not** make the JSON, SQLite, package-directory, and Git stores one
transaction. A crash between two successful writes can still leave a workspace
inconsistent; see ``docs/ATOMIC_STATE.md``.
"""

from __future__ import annotations

import contextlib
import json
import math
import os
import time
import uuid
from pathlib import Path
from typing import Any


class WorkspaceLocked(RuntimeError):
    """Raised when another process already owns the workspace lock."""


def _fsync_directory(path: Path) -> None:
    """Best-effort directory fsync on platforms that support it."""

    if os.name == 'nt':
        return
    try:
        descriptor = os.open(path, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(descriptor)
    except OSError:
        pass
    finally:
        os.close(descriptor)


def _create_temporary(destination: Path) -> tuple[int, str]:
    """Create a unique same-directory temporary file readable only by its owner."""

    for _ in range(100):
        candidate = destination.parent / f'.{destination.name}.{uuid.uuid4().hex}.tmp'
        try:
            descriptor = os.open(candidate, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            continue
        return descriptor, str(candidate)
    raise FileExistsError('Could not create a unique temporary file')


def atomic_write_text(path: Path | str, content: str, *, newline: str = '\n') -> None:
    """Write UTF-8 text through a same-directory temporary file and ``os.replace``.

    The temporary file is flushed and fsynced before replacement. Readers on the
    same filesystem see either the old file or the complete new file, never a
    partially written document. This does not provide a cross-file transaction.

    Files are owner-only (``0600``). The optional Docker worker runs as the
    invoking POSIX user so it can read them without world-readable permissions.
    """

    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = _create_temporary(destination)
    try:
        with os.fdopen(descriptor, 'w', encoding='utf-8', newline=newline) as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, destination)
        _fsync_directory(destination.parent)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise


def atomic_write_json(path: Path | str, data: Any, *, indent: int = 2) -> None:
    """Serialize JSON deterministically and write it atomically."""

    atomic_write_text(path, json.dumps(data, indent=indent) + '\n')


def _pid_alive(pid: int) -> bool:
    """Return whether a process ID appears to be alive.

    This is a diagnostic, not a security control. PIDs can be reused and access
    checks vary by platform.
    """

    if pid <= 0:
        return False
    if os.name == 'nt':
        import ctypes

        kernel32 = getattr(ctypes, 'windll').kernel32  # noqa: B009
        handle = kernel32.OpenProcess(0x1000, False, pid)
        if not handle:
            return False
        try:
            return True
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def read_lock(root: Path | str) -> dict[str, Any] | None:
    """Read the lock document, returning ``None`` when no lock file exists."""

    path = Path(root) / '.helix.lock'
    try:
        text = path.read_text(encoding='utf-8')
    except FileNotFoundError:
        return None
    except OSError:
        return {'invalid': True, 'raw': ''}
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return {'invalid': True, 'raw': text[:500]}
    return data if isinstance(data, dict) else {'invalid': True, 'raw': text[:500]}


def lock_status(root: Path | str) -> dict[str, Any]:
    """Return a JSON-safe description of the workspace lock."""

    info = read_lock(root)
    if info is None:
        return {'locked': False}
    pid = info.get('pid')
    stale: bool | None = None
    if isinstance(pid, int) and not isinstance(pid, bool):
        stale = not _pid_alive(pid)
    return {'locked': True, 'owner': info, 'stale': stale}


class WorkspaceLock:
    """Exclusive, best-effort single-writer lock using an exclusive lock file.

    The lock is released by :meth:`release` or the context manager. A crashed
    process leaves the file behind; use ``recover_workspace(..., break_stale_lock=True)``
    only after confirming the recorded owner is no longer running.
    """

    def __init__(self, root: Path | str, *, enabled: bool = True):
        self.root = Path(root).resolve()
        self.path = self.root / '.helix.lock'
        self.enabled = enabled
        self._held = False
        self._token: str | None = None

    def acquire(self, *, timeout: float = 0.0, poll_interval: float = 0.1) -> WorkspaceLock:
        """Acquire the lock, optionally waiting for another owner to release it.

        ``timeout=0`` preserves the fail-fast default. A positive timeout polls
        for up to that many seconds. The lock is still a local best-effort guard,
        not a distributed lock or security boundary.
        """

        if not self.enabled or self._held:
            return self
        if (
            isinstance(timeout, bool)
            or not isinstance(timeout, (int, float))
            or not math.isfinite(float(timeout))
            or timeout < 0
        ):
            raise ValueError('timeout must be a non-negative finite number')
        if (
            isinstance(poll_interval, bool)
            or not isinstance(poll_interval, (int, float))
            or not math.isfinite(float(poll_interval))
            or poll_interval <= 0
        ):
            raise ValueError('poll_interval must be a positive finite number')
        self.root.mkdir(parents=True, exist_ok=True)
        token = uuid.uuid4().hex
        payload = {
            'pid': os.getpid(),
            'token': token,
            'created': time.time(),
            'host': os.environ.get('COMPUTERNAME') or os.environ.get('HOSTNAME') or '',
        }
        deadline = time.monotonic() + float(timeout)
        while True:
            try:
                descriptor = os.open(
                    self.path,
                    os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                    0o600,
                )
            except FileExistsError as exc:
                owner = read_lock(self.root)
                remaining = deadline - time.monotonic()
                if timeout == 0 or remaining <= 0:
                    waited = f' after waiting {float(timeout):g}s' if timeout else ''
                    raise WorkspaceLocked(
                        f'Workspace is locked by another process{waited}: {json.dumps(owner)}'
                    ) from exc
                time.sleep(min(float(poll_interval), remaining))
                continue
            break
        try:
            with os.fdopen(descriptor, 'w', encoding='utf-8', newline='\n') as handle:
                json.dump(payload, handle, indent=2)
                handle.write('\n')
                handle.flush()
                os.fsync(handle.fileno())
        except BaseException:
            with contextlib.suppress(OSError):
                self.path.unlink()
            raise
        self._held = True
        self._token = token
        return self

    def release(self) -> None:
        if not self._held:
            return
        info = read_lock(self.root)
        if isinstance(info, dict) and info.get('token') == self._token:
            with contextlib.suppress(FileNotFoundError):
                self.path.unlink()
        self._held = False
        self._token = None

    def __enter__(self) -> WorkspaceLock:
        return self.acquire()

    def __exit__(self, *_: object) -> None:
        self.release()


def _temporary_files(root: Path) -> list[Path]:
    candidates: list[Path] = []
    for pattern in ('*.tmp', 'branches/**/*.tmp'):
        candidates.extend(path for path in root.glob(pattern) if path.is_file())
    return sorted(set(candidates))


def inspect_workspace(root: Path | str) -> dict[str, Any]:
    """Inspect workspace state without modifying it.

    The report is intentionally conservative: an unreadable or structurally
    invalid file is reported as an issue rather than repaired implicitly.
    """

    from .core import validate_package

    workspace = Path(root).resolve()
    issues: list[dict[str, str]] = []
    if not workspace.is_dir():
        return {
            'workspace': str(workspace),
            'exists': False,
            'lock': {'locked': False},
            'frontier': {'exists': False, 'valid': False, 'branches': 0},
            'branches': [],
            'orphaned_branches': [],
            'git': {'exists': False},
            'temporary_files': [],
            'issues': [
                {
                    'code': 'workspace_missing',
                    'severity': 'error',
                    'message': 'Workspace directory does not exist.',
                }
            ],
        }

    statefile = workspace / 'frontier.json'
    frontier: dict[str, Any] = {'exists': statefile.is_file(), 'valid': False, 'branches': 0}
    raw_branches: list[dict[str, Any]] = []
    if statefile.exists() and not statefile.is_file():
        frontier['error'] = 'frontier.json is not a regular file'
        issues.append(
            {
                'code': 'frontier_invalid',
                'severity': 'error',
                'message': 'frontier.json is not a regular file.',
            }
        )
    elif statefile.is_file():
        try:
            data = json.loads(statefile.read_text(encoding='utf-8'))
            if not isinstance(data, list):
                raise ValueError('frontier state must be a list')
            if not all(isinstance(item, dict) for item in data):
                raise ValueError('frontier entries must be objects')
            raw_branches = data
            frontier = {'exists': True, 'valid': True, 'branches': len(data)}
        except (json.JSONDecodeError, OSError, ValueError) as exc:
            frontier['error'] = f'{type(exc).__name__}: {exc}'
            issues.append(
                {
                    'code': 'frontier_invalid',
                    'severity': 'error',
                    'message': f'frontier.json cannot be loaded: {exc}',
                }
            )

    branch_reports: list[dict[str, Any]] = []
    seen_names: set[str] = set()
    seen_paths: dict[str, str] = {}
    referenced_paths: set[str] = set()
    branches_root = (workspace / 'branches').resolve()
    for item in raw_branches:
        name = item.get('name')
        status = item.get('status', 'unknown')
        branch_path = item.get('path')
        report: dict[str, Any] = {
            'name': name,
            'status': status,
            'path': branch_path,
            'exists': False,
            'package_valid': False,
        }
        if not isinstance(name, str) or not name:
            report['error'] = 'branch name is missing or invalid'
            issues.append(
                {
                    'code': 'branch_invalid_name',
                    'severity': 'error',
                    'message': 'A frontier entry has no valid branch name.',
                }
            )
        else:
            if name in seen_names:
                report['error'] = 'duplicate branch name'
                issues.append(
                    {
                        'code': 'branch_duplicate_name',
                        'severity': 'error',
                        'message': f'Branch name {name} appears more than once in frontier.json.',
                    }
                )
            else:
                seen_names.add(name)
            if not isinstance(branch_path, str) or not branch_path:
                report['error'] = 'branch path is missing or invalid'
                issues.append(
                    {
                        'code': 'branch_invalid_path',
                        'severity': 'error',
                        'message': f'Branch {name} has no valid path.',
                    }
                )
            else:
                path = Path(branch_path)
                report['exists'] = path.is_dir()
                try:
                    resolved = path.resolve()
                except OSError:
                    resolved = path
                if branches_root not in resolved.parents and resolved != branches_root:
                    report['error'] = 'branch path is outside the workspace branches directory'
                    issues.append(
                        {
                            'code': 'branch_path_outside_workspace',
                            'severity': 'error',
                            'message': (
                                f'Branch {name} path is outside the workspace branches directory.'
                            ),
                        }
                    )
                else:
                    key = str(resolved)
                    referenced_paths.add(key)
                    if key in seen_paths:
                        report['error'] = 'duplicate branch path'
                        issues.append(
                            {
                                'code': 'branch_duplicate_path',
                                'severity': 'error',
                                'message': (
                                    f'Branches {seen_paths[key]} and {name} share the same '
                                    f'path: {resolved}'
                                ),
                            }
                        )
                    else:
                        seen_paths[key] = name
                    if not report['exists']:
                        issues.append(
                            {
                                'code': 'branch_missing',
                                'severity': 'error',
                                'message': f'Branch {name} directory is missing: {path}',
                            }
                        )
                    else:
                        try:
                            validate_package(path)
                            report['package_valid'] = True
                        except (OSError, ValueError) as exc:
                            report['error'] = f'{type(exc).__name__}: {exc}'
                            issues.append(
                                {
                                    'code': 'branch_invalid_package',
                                    'severity': 'error',
                                    'message': f'Branch {name} package is invalid: {exc}',
                                }
                            )
        branch_reports.append(report)

    orphaned: list[str] = []
    if branches_root.is_dir():
        for child in sorted(branches_root.iterdir()):
            if child.name.endswith('.tmp'):
                continue
            try:
                resolved_child = child.resolve()
            except OSError:
                resolved_child = child
            if str(resolved_child) in referenced_paths:
                continue
            relative = child.relative_to(workspace).as_posix()
            orphaned.append(relative)
            issues.append(
                {
                    'code': 'branch_orphaned',
                    'severity': 'warning',
                    'message': (f'Branch path is not referenced by frontier.json: {relative}'),
                }
            )

    temporary = _temporary_files(workspace)
    for path in temporary:
        issues.append(
            {
                'code': 'temporary_file',
                'severity': 'warning',
                'message': f'Leftover temporary file: {path.relative_to(workspace)}',
            }
        )

    lock = lock_status(workspace)
    if lock.get('locked') and lock.get('stale'):
        issues.append(
            {
                'code': 'stale_lock',
                'severity': 'warning',
                'message': 'Workspace lock owner is not running; recovery can remove it.',
            }
        )

    return {
        'workspace': str(workspace),
        'exists': True,
        'lock': lock,
        'frontier': frontier,
        'branches': branch_reports,
        'orphaned_branches': orphaned,
        'git': {'exists': (workspace / 'history.git').is_dir()},
        'temporary_files': [str(path.relative_to(workspace)) for path in temporary],
        'issues': issues,
    }


def recover_workspace(
    root: Path | str,
    *,
    apply: bool = False,
    break_stale_lock: bool = False,
) -> dict[str, Any]:
    """Inspect and optionally repair clearly recoverable workspace issues.

    Repairs are limited to removing leftover temporary files, marking branches
    whose directories are missing as ``missing``, and (only with
    ``break_stale_lock=True``) removing a lock whose recorded process is gone.
    Invalid frontier JSON, invalid packages, and ambiguous state are reported,
    never guessed at.
    """

    workspace = Path(root).resolve()
    report = inspect_workspace(workspace)
    actions: list[str] = []
    if not report['exists']:
        return {'report': report, 'applied': False, 'actions': actions}

    lock = report['lock']
    if lock.get('locked') and not lock.get('stale') and apply:
        raise WorkspaceLocked(
            f'Workspace is locked by another process: {json.dumps(lock.get("owner"))}'
        )
    if lock.get('locked') and lock.get('stale') and apply and not break_stale_lock:
        raise WorkspaceLocked(
            'Workspace lock owner is not running; rerun with --break-stale-lock '
            'after confirming the owner is gone.'
        )

    lock_handle = WorkspaceLock(workspace, enabled=False)
    if apply:
        if break_stale_lock and lock.get('locked') and lock.get('stale'):
            with contextlib.suppress(FileNotFoundError):
                (workspace / '.helix.lock').unlink()
            actions.append('removed stale workspace lock')
        lock_handle = WorkspaceLock(workspace).acquire()
    try:
        if apply:
            for relative in report['temporary_files']:
                path = workspace / relative
                try:
                    path.unlink()
                except FileNotFoundError:
                    continue
                except OSError as exc:
                    actions.append(f'could not remove {relative}: {exc}')
                else:
                    actions.append(f'removed temporary file {relative}')

            if report['frontier'].get('valid') and report['frontier'].get('exists'):
                statefile = workspace / 'frontier.json'
                data = json.loads(statefile.read_text(encoding='utf-8'))
                changed = False
                for item in data:
                    branch_report = next(
                        (
                            branch
                            for branch in report['branches']
                            if branch.get('name') == item.get('name')
                        ),
                        None,
                    )
                    if branch_report is None:
                        continue
                    if not branch_report['exists'] and item.get('status') != 'missing':
                        item['status'] = 'missing'
                        changed = True
                        actions.append(f'marked branch {item.get("name")} as missing')
                    elif (
                        branch_report['exists']
                        and not branch_report['package_valid']
                        and item.get('status') != 'invalid'
                    ):
                        item['status'] = 'invalid'
                        changed = True
                        actions.append(f'marked branch {item.get("name")} as invalid')
                if changed:
                    atomic_write_json(statefile, data)
    finally:
        lock_handle.release()

    return {
        'report': inspect_workspace(workspace),
        'applied': apply,
        'actions': actions,
    }
