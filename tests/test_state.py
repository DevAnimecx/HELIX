import json
import os
import stat
import threading
import time
from pathlib import Path

import pytest
from helix.core import create_skill
from helix.evolution import Helix, HelixConfig
from helix.state import (
    WorkspaceLock,
    WorkspaceLocked,
    atomic_write_json,
    atomic_write_text,
    inspect_workspace,
    lock_status,
    read_lock,
    recover_workspace,
)


def test_atomic_writes_leave_no_temporary_files(tmp_path):
    text_path = tmp_path / 'nested' / 'value.txt'
    atomic_write_text(text_path, 'hello')
    assert text_path.read_text(encoding='utf-8') == 'hello'
    json_path = tmp_path / 'nested' / 'value.json'
    atomic_write_json(json_path, {'value': 1})
    assert json.loads(json_path.read_text(encoding='utf-8')) == {'value': 1}
    assert not list(tmp_path.rglob('*.tmp'))


def test_workspace_lock_is_exclusive_and_releases(tmp_path):
    first = WorkspaceLock(tmp_path).acquire()
    try:
        assert lock_status(tmp_path)['locked'] is True
        with pytest.raises(WorkspaceLocked):
            WorkspaceLock(tmp_path).acquire()
    finally:
        first.release()
    assert lock_status(tmp_path)['locked'] is False
    with WorkspaceLock(tmp_path):
        assert read_lock(tmp_path)['pid'] == os.getpid()
    assert read_lock(tmp_path) is None


def test_engine_holds_single_writer_lock(tmp_path):
    first = Helix(HelixConfig(root=tmp_path))
    try:
        with pytest.raises(WorkspaceLocked):
            Helix(HelixConfig(root=tmp_path))
        status = first.workspace_status()
        assert status['exists'] is True
        assert status['lock']['locked'] is True
    finally:
        first.close()
    second = Helix(HelixConfig(root=tmp_path))
    second.close()
    assert lock_status(tmp_path)['locked'] is False


def test_workspace_lock_waits_for_release(tmp_path):
    first = WorkspaceLock(tmp_path).acquire()

    def release() -> None:
        time.sleep(0.15)
        first.release()

    thread = threading.Thread(target=release)
    thread.start()
    second = WorkspaceLock(tmp_path)
    try:
        second.acquire(timeout=2, poll_interval=0.01)
        assert lock_status(tmp_path)['locked'] is True
    finally:
        second.release()
        thread.join()
        first.release()
    assert lock_status(tmp_path)['locked'] is False


def test_workspace_lock_times_out(tmp_path):
    first = WorkspaceLock(tmp_path).acquire()
    try:
        with pytest.raises(WorkspaceLocked, match='after waiting'):
            WorkspaceLock(tmp_path).acquire(timeout=0.05, poll_interval=0.01)
    finally:
        first.release()


def test_workspace_lock_rejects_invalid_wait_configuration(tmp_path):
    for timeout in (-1, float('nan'), float('inf'), True):
        with pytest.raises(ValueError, match='timeout'):
            WorkspaceLock(tmp_path).acquire(timeout=timeout)
    for interval in (0, -1, float('nan'), float('inf'), True):
        with pytest.raises(ValueError, match='poll_interval'):
            WorkspaceLock(tmp_path).acquire(poll_interval=interval)


def test_engine_config_validates_lock_wait(tmp_path):
    with pytest.raises(ValueError, match='lock_timeout'):
        HelixConfig(root=tmp_path, lock_timeout=-1)
    with pytest.raises(ValueError, match='lock_poll_interval'):
        HelixConfig(root=tmp_path, lock_poll_interval=0)


def test_engine_uses_configured_lock_wait(tmp_path):
    first = WorkspaceLock(tmp_path).acquire()
    try:
        with pytest.raises(WorkspaceLocked, match='after waiting'):
            Helix(
                HelixConfig(
                    root=tmp_path,
                    lock_timeout=0.05,
                    lock_poll_interval=0.01,
                )
            )
    finally:
        first.release()


def test_lock_can_be_disabled_for_read_only_tests(tmp_path):
    first = Helix(HelixConfig(root=tmp_path, lock_workspace=False))
    second = Helix(HelixConfig(root=tmp_path, lock_workspace=False))
    try:
        assert lock_status(tmp_path)['locked'] is False
    finally:
        first.close()
        second.close()


def test_inspect_and_recover_missing_branch(tmp_path):
    package = create_skill(tmp_path, 'sample')
    root = tmp_path / 'workspace'
    with Helix(HelixConfig(root=root)) as engine:
        branch = engine.register(package, 'sample-root')
        branch_path = Path(branch.path)
    branch_path.rename(tmp_path / 'removed-branch')
    (root / 'frontier.json.tmp').write_text('{}', encoding='utf-8')

    report = inspect_workspace(root)
    assert report['frontier']['valid'] is True
    assert any(issue['code'] == 'branch_missing' for issue in report['issues'])
    assert any(issue['code'] == 'temporary_file' for issue in report['issues'])

    result = recover_workspace(root, apply=True)
    assert result['applied'] is True
    assert any('removed temporary file' in action for action in result['actions'])
    assert any('marked branch' in action for action in result['actions'])
    state = json.loads((root / 'frontier.json').read_text(encoding='utf-8'))
    assert state[0]['status'] == 'missing'
    assert not (root / 'frontier.json.tmp').exists()


def test_recover_refuses_live_lock_and_breaks_stale_lock(tmp_path):
    root = tmp_path / 'workspace'
    root.mkdir()
    with WorkspaceLock(root), pytest.raises(WorkspaceLocked):
        recover_workspace(root, apply=True)

    (root / '.helix.lock').write_text(
        json.dumps({'pid': 2**31 - 1, 'token': 'stale', 'created': 0}),
        encoding='utf-8',
    )
    assert lock_status(root)['stale'] is True
    result = recover_workspace(root, apply=True, break_stale_lock=True)
    assert any('removed stale workspace lock' in action for action in result['actions'])
    assert lock_status(root)['locked'] is False


def test_inspect_reports_invalid_frontier_without_repair(tmp_path):
    root = tmp_path / 'workspace'
    root.mkdir()
    (root / 'frontier.json').write_text('{not json', encoding='utf-8')
    report = inspect_workspace(root)
    assert report['frontier']['valid'] is False
    result = recover_workspace(root, apply=True)
    assert result['report']['frontier']['valid'] is False
    assert (root / 'frontier.json').read_text(encoding='utf-8') == '{not json'


def test_inspect_missing_workspace(tmp_path):
    report = inspect_workspace(tmp_path / 'missing')
    assert report['exists'] is False
    assert report['issues'][0]['code'] == 'workspace_missing'


def test_recover_marks_invalid_package(tmp_path):
    package = create_skill(tmp_path, 'sample')
    root = tmp_path / 'workspace'
    with Helix(HelixConfig(root=root)) as engine:
        branch = engine.register(package, 'sample-root')
        branch_path = Path(branch.path)
    (branch_path / 'SKILL.md').write_text('not a skill', encoding='utf-8')

    report = inspect_workspace(root)
    assert any(issue['code'] == 'branch_invalid_package' for issue in report['issues'])
    result = recover_workspace(root, apply=True)
    assert any('marked branch' in action for action in result['actions'])
    state = json.loads((root / 'frontier.json').read_text(encoding='utf-8'))
    assert state[0]['status'] == 'invalid'


def test_inspect_rejects_branch_outside_workspace(tmp_path):
    outside = create_skill(tmp_path, 'outside')
    root = tmp_path / 'workspace'
    root.mkdir()
    (root / 'frontier.json').write_text(
        json.dumps(
            [
                {
                    'name': 'outside',
                    'skill_name': 'outside',
                    'path': str(outside),
                    'generation': 0,
                    'parent': None,
                }
            ]
        ),
        encoding='utf-8',
    )
    report = inspect_workspace(root)
    assert any(issue['code'] == 'branch_path_outside_workspace' for issue in report['issues'])


def test_inspect_reports_duplicate_frontier_entries(tmp_path):
    package = create_skill(tmp_path, 'sample')
    root = tmp_path / 'workspace'
    with Helix(HelixConfig(root=root)) as engine:
        engine.register(package, 'sample-root')
    state = json.loads((root / 'frontier.json').read_text(encoding='utf-8'))
    duplicate_name = dict(state[0])
    duplicate_path = dict(state[0], name='other')
    (root / 'frontier.json').write_text(
        json.dumps([state[0], duplicate_name, duplicate_path]),
        encoding='utf-8',
    )
    report = inspect_workspace(root)
    codes = {issue['code'] for issue in report['issues']}
    assert 'branch_duplicate_name' in codes
    assert 'branch_duplicate_path' in codes
    assert any(item.get('error') == 'duplicate branch path' for item in report['branches'])


def test_inspect_reports_orphaned_branch_directory(tmp_path):
    package = create_skill(tmp_path, 'sample')
    root = tmp_path / 'workspace'
    with Helix(HelixConfig(root=root)) as engine:
        engine.register(package, 'sample-root')
    orphan = root / 'branches' / 'orphan'
    orphan.mkdir()
    (orphan / 'SKILL.md').write_text('unreferenced', encoding='utf-8')

    report = inspect_workspace(root)
    assert report['orphaned_branches'] == ['branches/orphan']
    assert any(
        issue['code'] == 'branch_orphaned' and issue['severity'] == 'warning'
        for issue in report['issues']
    )

    result = recover_workspace(root, apply=True)
    assert orphan.is_dir()
    assert any(issue['code'] == 'branch_orphaned' for issue in result['report']['issues'])


def test_recover_requires_stale_lock_flag(tmp_path):
    root = tmp_path / 'workspace'
    root.mkdir()
    (root / '.helix.lock').write_text(
        json.dumps({'pid': 2**31 - 1, 'token': 'stale', 'created': 0}),
        encoding='utf-8',
    )
    with pytest.raises(WorkspaceLocked, match='--break-stale-lock'):
        recover_workspace(root, apply=True)


def test_atomic_write_failure_cleans_up_temporary_file(monkeypatch, tmp_path):
    def fail_replace(source, destination):
        raise OSError('replace failed')

    monkeypatch.setattr('helix.state.os.replace', fail_replace)
    path = tmp_path / 'value.txt'
    with pytest.raises(OSError, match='replace failed'):
        atomic_write_text(path, 'hello')
    assert not path.exists()
    assert not list(tmp_path.glob('*.tmp'))


@pytest.mark.skipif(os.name == 'nt', reason='POSIX permission semantics')
def test_atomic_write_defaults_to_owner_only_permissions(tmp_path):
    path = tmp_path / 'value.txt'
    atomic_write_text(path, 'hello')
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


@pytest.mark.skipif(os.name == 'nt', reason='POSIX permission semantics')
def test_atomic_write_tightens_existing_permissions(tmp_path):
    path = tmp_path / 'value.txt'
    path.write_text('old', encoding='utf-8')
    path.chmod(0o666)
    atomic_write_text(path, 'new')
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_lock_documents_handle_invalid_content(tmp_path):
    root = tmp_path / 'workspace'
    root.mkdir()
    (root / '.helix.lock').write_text('{not json', encoding='utf-8')
    status = lock_status(root)
    assert status['locked'] is True
    assert status['stale'] is None
    assert status['owner']['invalid'] is True

    (root / '.helix.lock').write_text('[]', encoding='utf-8')
    assert read_lock(root) == {'invalid': True, 'raw': '[]'}
    assert lock_status(root)['owner']['invalid'] is True

    (root / '.helix.lock').unlink()
    assert lock_status(root) == {'locked': False}


def test_lock_release_does_not_remove_a_replaced_lock(tmp_path):
    lock = WorkspaceLock(tmp_path).acquire()
    (tmp_path / '.helix.lock').write_text(
        json.dumps({'pid': os.getpid(), 'token': 'someone-else'}),
        encoding='utf-8',
    )
    lock.release()
    assert (tmp_path / '.helix.lock').exists()
    (tmp_path / '.helix.lock').unlink()


def test_recover_missing_workspace_and_non_apply(tmp_path):
    missing = recover_workspace(tmp_path / 'missing', apply=True)
    assert missing['applied'] is False
    assert missing['actions'] == []

    root = tmp_path / 'workspace'
    root.mkdir()
    (root / '.helix.lock').write_text(
        json.dumps({'pid': 2**31 - 1, 'token': 'stale', 'created': 0}),
        encoding='utf-8',
    )
    report_only = recover_workspace(root, break_stale_lock=True)
    assert report_only['applied'] is False
    assert (root / '.helix.lock').exists()


def test_inspect_invalid_frontier_shapes(tmp_path):
    root = tmp_path / 'workspace'
    root.mkdir()
    statefile = root / 'frontier.json'
    for content in ('{}', '[1]'):
        statefile.write_text(content, encoding='utf-8')
        report = inspect_workspace(root)
        assert report['frontier']['valid'] is False
        assert any(issue['code'] == 'frontier_invalid' for issue in report['issues'])
    statefile.unlink()
    statefile.mkdir()
    report = inspect_workspace(root)
    assert report['frontier']['valid'] is False
    assert any(issue['code'] == 'frontier_invalid' for issue in report['issues'])


def test_inspect_branch_invalid_name_and_path(tmp_path):
    root = tmp_path / 'workspace'
    root.mkdir()
    (root / 'frontier.json').write_text(
        json.dumps([{'status': 'active'}, {'name': 'x', 'path': ''}]),
        encoding='utf-8',
    )
    report = inspect_workspace(root)
    codes = {issue['code'] for issue in report['issues']}
    assert 'branch_invalid_name' in codes
    assert 'branch_invalid_path' in codes


def test_inspect_finds_nested_temporary_files(tmp_path):
    root = tmp_path / 'workspace'
    nested = root / 'branches' / 'a' / 'scripts'
    nested.mkdir(parents=True)
    (nested / '.run.py.tmp').write_text('partial', encoding='utf-8')
    report = inspect_workspace(root)
    assert len(report['temporary_files']) == 1
    assert Path(report['temporary_files'][0]).parts[-3:] == ('a', 'scripts', '.run.py.tmp')
