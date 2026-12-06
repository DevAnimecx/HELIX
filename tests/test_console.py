import json
import os
import runpy
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest


def _env():
    env = os.environ.copy()
    env['PYTHONIOENCODING'] = 'utf-8'
    env['PYTHONUTF8'] = '1'
    return env


def _run(command, cwd=None):
    return subprocess.run(
        command,
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding='utf-8',
        errors='replace',
        env=_env(),
    )


def test_module_entrypoint_starts_cli(monkeypatch, capsys):
    monkeypatch.setattr(sys, 'argv', ['helix', '--version'])
    with pytest.raises(SystemExit) as exc:
        runpy.run_module('helix', run_name='__main__')
    assert exc.value.code == 0
    assert 'helix 0.1.1' in capsys.readouterr().out


def test_module_cli_version():
    result = _run([sys.executable, '-m', 'helix', '--version'])
    assert result.returncode == 0
    assert 'helix 0.1.1' in result.stdout


def test_installed_console_scripts():
    helix = shutil.which('helix')
    demo = shutil.which('helix-demo')
    live = shutil.which('helix-live')
    if not all((helix, demo, live)):
        pytest.skip('console scripts are not installed in this environment')

    version = _run([helix, '--version'])
    assert version.returncode == 0
    assert 'helix 0.1.1' in version.stdout

    help_live = _run([live, '--help'])
    assert help_live.returncode == 0
    assert 'usage' in help_live.stdout.lower()

    # The demo creates its workspace in the current directory.
    with tempfile.TemporaryDirectory() as temp:
        demo_result = _run([demo], cwd=Path(temp))
        assert demo_result.returncode == 0
        payload = json.loads(demo_result.stdout)
        assert payload['before_pass_rate'] == 0
        assert payload['after_pass_rate'] == 1
