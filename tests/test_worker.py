import json
import os

import pytest
from helix.worker import DockerWorker, container_user


def test_container_user_can_read_owner_only_files():
    user = container_user()
    if os.name == 'nt':
        assert user == '65534:65534'
    else:
        assert user == f'{os.getuid()}:{os.getgid()}'


def test_worker_fails_closed_if_docker_absent(monkeypatch, tmp_path):
    def missing(*args, **kwargs):
        raise FileNotFoundError()

    monkeypatch.setattr('helix.worker.subprocess.run', missing)
    with pytest.raises(RuntimeError):
        DockerWorker('local-image').execute(tmp_path, {})


def test_worker_security_flags_and_trace(monkeypatch, tmp_path):
    calls = []

    class Result:
        returncode = 0
        stdout = json.dumps({'result': 'ok'})
        stderr = ''

    def run(command, **kwargs):
        calls.append(command)
        return Result()

    monkeypatch.setattr('helix.worker.subprocess.run', run)
    result = DockerWorker('local-image').execute(tmp_path, {'text': 'ok'})
    assert result['output'] == {'result': 'ok'}
    for flag in ['--network=none', '--read-only', '--cap-drop=ALL', '--pull=never']:
        assert flag in calls[0]
    assert f'--user={container_user()}' in calls[0]
    assert 'HOME=/tmp' in calls[0]


def test_worker_assertions(monkeypatch):
    class Result:
        returncode = 0
        stdout = '[]'
        stderr = ''

    monkeypatch.setattr('helix.worker.subprocess.run', lambda *args, **kwargs: Result())
    worker = DockerWorker('local-image')
    assert worker.assertions([{'name': 'x', 'expression': 'True'}], {}, {})['passed']
    assert not worker.assertions([], {}, {})['passed']


def test_worker_infrastructure_failure(monkeypatch, tmp_path):
    class Result:
        returncode = 125
        stdout = ''
        stderr = ''

    monkeypatch.setattr('helix.worker.subprocess.run', lambda *args, **kwargs: Result())
    with pytest.raises(RuntimeError):
        DockerWorker('local-image').execute(tmp_path, {})


def test_worker_rejects_invalid_image():
    with pytest.raises(ValueError):
        DockerWorker('')
    with pytest.raises(ValueError):
        DockerWorker('--privileged')
