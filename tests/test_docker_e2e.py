"""Opt-in integration tests against a real Docker daemon.

The default suite mocks subprocesses and never requires Docker. These tests
exercise the worker and two-container oracle end to end on Linux CI, or locally
when Docker is available. Docker still shares the host kernel and daemon, so
this validates the protocol, not a hardened security boundary.
"""

import os
import shutil
import subprocess
from pathlib import Path

import pytest
from helix.core import create_skill
from helix.verifier import oracle
from helix.worker import DockerWorker

ROOT = Path(__file__).parents[1]
IMAGE = os.environ.get('HELIX_E2E_IMAGE', 'helix-e2e:local')

pytestmark = pytest.mark.docker

HIDDEN_TEST = """\
import json
from pathlib import Path


def test_echo_matches_input():
    inputs = json.loads(Path('/task/input.json').read_text(encoding='utf-8'))
    output = json.loads(Path('/task/output.json').read_text(encoding='utf-8'))
    assert output == {'result': inputs['text']}
"""


@pytest.fixture(scope='session')
def docker_image() -> str:
    """Return a usable image, building the local test image when needed."""

    if shutil.which('docker') is None:
        pytest.skip('Docker CLI is not installed')
    try:
        info = subprocess.run(
            ['docker', 'info'],
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='replace',
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired):
        pytest.skip('Docker daemon is unavailable')
    if info.returncode != 0:
        pytest.skip('Docker daemon is unavailable')

    inspect = subprocess.run(
        ['docker', 'image', 'inspect', IMAGE],
        capture_output=True,
        text=True,
        encoding='utf-8',
        errors='replace',
        timeout=30,
    )
    if inspect.returncode != 0 or os.environ.get('HELIX_E2E_REBUILD'):
        build = subprocess.run(
            [
                'docker',
                'build',
                '--tag',
                IMAGE,
                '--file',
                str(ROOT / 'docker' / 'e2e.Dockerfile'),
                str(ROOT / 'docker'),
            ],
            capture_output=True,
            text=True,
            encoding='utf-8',
            errors='replace',
            timeout=600,
        )
        if build.returncode != 0:
            pytest.fail(f'Docker image build failed:\n{build.stderr[-4000:]}')
    return IMAGE


def _hidden_tests(tmp_path: Path, content: str = HIDDEN_TEST) -> Path:
    tests = tmp_path / 'hidden-tests'
    tests.mkdir()
    (tests / 'test_hidden.py').write_text(content, encoding='utf-8', newline='\n')
    return tests


def test_worker_executes_skill_in_container(docker_image: str, tmp_path: Path) -> None:
    skill = create_skill(tmp_path / 'skills', 'echo')
    result = DockerWorker(docker_image).execute(skill, {'text': 'Héllo 世界'})

    assert result['returncode'] == 0, result['stderr'] or result['stdout']
    assert result['output'] == {'result': 'Héllo 世界'}
    assert result['timed_out'] is False


def test_worker_runs_scratch_tests_in_container(docker_image: str, tmp_path: Path) -> None:
    skill = create_skill(tmp_path / 'skills', 'echo')
    completed = DockerWorker(docker_image).tests(skill)

    assert completed.returncode == 0, completed.stderr or completed.stdout
    assert 'passed' in completed.stdout


def test_worker_assertions_use_isolated_payload(docker_image: str, tmp_path: Path) -> None:
    worker = DockerWorker(docker_image)
    passed = worker.assertions(
        [{'name': 'echo', 'expression': 'output["result"] == inputs["text"]'}],
        {'text': 'abc'},
        {'result': 'abc'},
    )
    failed = worker.assertions(
        [{'name': 'echo', 'expression': 'output["result"] == "different"'}],
        {'text': 'abc'},
        {'result': 'abc'},
    )

    assert passed['passed'] is True
    assert failed['passed'] is False


def test_oracle_passes_hidden_test(docker_image: str, tmp_path: Path) -> None:
    skill = create_skill(tmp_path / 'skills', 'echo')
    tests = _hidden_tests(tmp_path)

    assert oracle(skill, {'text': 'hello'}, tests, docker_image, timeout=120) == 'PASS'


def test_oracle_fails_wrong_output(docker_image: str, tmp_path: Path) -> None:
    skill = create_skill(tmp_path / 'skills', 'echo')
    tests = _hidden_tests(
        tmp_path,
        HIDDEN_TEST.replace("assert output == {'result': inputs['text']}", 'assert False'),
    )

    assert oracle(skill, {'text': 'hello'}, tests, docker_image, timeout=120) == 'FAIL'
