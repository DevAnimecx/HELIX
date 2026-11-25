import subprocess

import pytest
from helix.core import create_skill
from helix.verifier import oracle


def test_separate_mounts_and_binary(monkeypatch, tmp_path):
    skill = create_skill(tmp_path / 'skills', 'demo')
    tests = tmp_path / 'private'
    tests.mkdir()
    commands = []

    def run(command, **kwargs):
        commands.append(command)
        if len(commands) == 1:
            return subprocess.CompletedProcess(command, 0, '{"result":"hello"}', '')
        return subprocess.CompletedProcess(
            command, 1, 'sensitive hidden assertion output', 'secret'
        )

    monkeypatch.setattr('subprocess.run', run)
    assert oracle(skill, {'text': 'hello'}, tests, 'image') == 'FAIL'
    executor = ' '.join(commands[0])
    grader = ' '.join(commands[1])
    assert str(skill) in executor and str(tests) not in executor
    assert str(tests) in grader and str(skill) not in grader
    assert '/task/output.json' in grader


def test_oracle_rejects_overlapping_directories(tmp_path):
    skill = create_skill(tmp_path, 'demo')
    tests = skill / 'tests'
    with pytest.raises(ValueError):
        oracle(skill, {}, tests, 'image')


def test_oracle_rejects_bad_timeout(tmp_path):
    skill = create_skill(tmp_path, 'demo')
    tests = tmp_path / 'private'
    tests.mkdir()
    with pytest.raises(ValueError):
        oracle(skill, {}, tests, 'image', timeout=0)


def test_infrastructure_error_not_fail(monkeypatch, tmp_path):
    skill = create_skill(tmp_path / 'skills', 'demo')
    tests = tmp_path / 'private'
    tests.mkdir()

    def run(command, **kwargs):
        return subprocess.CompletedProcess(command, 125, '', '')

    monkeypatch.setattr('subprocess.run', run)
    with pytest.raises(RuntimeError):
        oracle(skill, {}, tests, 'image')
