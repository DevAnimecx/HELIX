import pytest
from helix.core import Branches, create_skill, execute, run_tests, validate_package
from helix.diagnostics import Memory, judge, propose
from helix.verifier import Verifier, oracle


def test_package_execution_and_tests(tmp_path):
    package = create_skill(tmp_path, 'demo')
    assert len(validate_package(package)) == 5
    trace = execute(package, {'text': 'Hello 世界'})
    assert trace['output'] == {'result': 'Hello 世界'}
    assert trace['returncode'] == 0
    assert run_tests(package).returncode == 0


def test_unicode_survives_pipe_on_all_platforms(tmp_path):
    package = create_skill(tmp_path, 'unicode')
    trace = execute(package, {'text': 'héllo 世界 🚀'})
    assert trace['returncode'] == 0
    assert trace['output'] == {'result': 'héllo 世界 🚀'}


def test_validator_rejects_duplicate_and_id_deletion(tmp_path):
    package = create_skill(tmp_path, 'demo')
    ids = {instruction.id for instruction in validate_package(package)}
    skill_file = package / 'SKILL.md'
    original = skill_file.read_text(encoding='utf-8')
    skill_file.write_text(original.replace('INSTR-demo-005', 'INSTR-demo-004'), encoding='utf-8')
    with pytest.raises(ValueError):
        validate_package(package)
    skill_file.write_text(original.replace('INSTR-demo-005', 'INSTR-demo-006'), encoding='utf-8')
    with pytest.raises(ValueError):
        validate_package(package, ids)


def test_create_skill_rejects_invalid_name_and_existing_path(tmp_path):
    with pytest.raises(ValueError):
        create_skill(tmp_path, 'Bad Name')
    create_skill(tmp_path, 'demo')
    with pytest.raises(FileExistsError):
        create_skill(tmp_path, 'demo')


def test_diagnostics_memory(tmp_path):
    instructions = validate_package(create_skill(tmp_path, 'demo'))
    instruction_id = instructions[0].id
    labels = judge(
        instructions,
        {},
        {instruction_id: {'label': 'NOT_FOLLOW', 'evidence': 'observed incorrect value'}},
    )
    proposals = propose(instructions, labels)
    assert proposals[0]['instruction_id'] == instruction_id
    memory = Memory(tmp_path / 'memory.db')
    diagnosis_id = memory.add('demo', instruction_id, 'context', proposals[0])
    assert memory.count_pattern('context') == 1
    memory.resolve(diagnosis_id, False, 'regressed')
    with pytest.raises(ValueError):
        memory.resolve(diagnosis_id, True, 'again')
    memory.close()

    memory = Memory(tmp_path / 'memory.db')
    assert memory.count_pattern('context') == 1
    memory.close()


def test_judge_rejects_unknown_and_empty_evidence(tmp_path):
    instructions = validate_package(create_skill(tmp_path, 'demo'))
    with pytest.raises(ValueError):
        judge(instructions, {}, {'INSTR-demo-999': {'label': 'FOLLOW', 'evidence': 'x'}})
    with pytest.raises(ValueError):
        judge(instructions, {}, {instructions[0].id: {'label': 'FOLLOW', 'evidence': ''}})
    with pytest.raises(ValueError):
        judge(instructions, {}, {instructions[0].id: {'label': 'MAYBE', 'evidence': 'x'}})


def test_verifier_escalation_and_persistence(tmp_path):
    path = tmp_path / 'v.json'
    verifier = Verifier(path)
    verifier.add('result', 'output["result"] == inputs["text"]')
    assert verifier.check({'text': 'a'}, {'result': 'a'})['passed']
    assert not verifier.check({'text': 'a'}, {'result': 'b'})['passed']
    verifier.escalate([{'name': 'type', 'expression': 'isinstance(output["result"], str)'}])
    assert len(Verifier(path).state['assertions']) == 2
    with pytest.raises(ValueError):
        verifier.escalate([{'name': 'type', 'expression': 'True'}])


def test_verifier_rejects_corrupt_state(tmp_path):
    path = tmp_path / 'v.json'
    path.write_text('{not json', encoding='utf-8')
    with pytest.raises(ValueError):
        Verifier(path)
    path.write_text('[]', encoding='utf-8')
    with pytest.raises(ValueError):
        Verifier(path)


def test_verifier_without_assertions_is_inconclusive(tmp_path):
    result = Verifier(tmp_path / 'v.json').check({}, {})
    assert not result['passed']
    assert 'inconclusive' in result['diagnostic']


def test_git_branches(tmp_path):
    branches = Branches(tmp_path)
    branches.init()
    (tmp_path / 'file').write_text('a', encoding='utf-8')
    branches.commit('initial')
    branches.create('skill-demo')
    assert 'skill-demo' in branches.list()
    branches.checkout('skill-demo')


def test_oracle_fails_closed_without_docker(monkeypatch, tmp_path):
    import helix.verifier as module

    def unavailable(*args, **kwargs):
        raise FileNotFoundError()

    monkeypatch.setattr(module.subprocess, 'run', unavailable)
    skill = tmp_path / 'skill'
    skill.mkdir()
    tests = tmp_path / 'private'
    tests.mkdir()
    with pytest.raises(RuntimeError):
        oracle(skill, {}, tests, 'trusted-image')


def test_execute_timeout_is_reported(tmp_path):
    package = create_skill(tmp_path, 'slow')
    (package / 'scripts' / 'run.py').write_text(
        'import time\nwhile True: time.sleep(1)\n', encoding='utf-8'
    )
    trace = execute(package, {}, timeout=1)
    assert trace['timed_out'] is True
    assert trace['returncode'] is None
