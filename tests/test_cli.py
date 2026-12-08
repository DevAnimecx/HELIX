import json
import sys
from pathlib import Path

import pytest
from helix.cli import main
from helix.core import create_skill
from helix.evolution import Helix, HelixConfig


def test_version(capsys):
    with pytest.raises(SystemExit) as exc:
        main(['--version'])
    assert exc.value.code == 0
    assert '0.1.1' in capsys.readouterr().out


def test_create_validate_run_and_test(tmp_path, capsys):
    assert main(['create', 'demo', '--root', str(tmp_path)]) == 0
    package = tmp_path / 'demo'
    assert package.is_dir()
    capsys.readouterr()

    assert main(['validate', str(package)]) == 0
    assert 'INSTR-demo-001' in capsys.readouterr().out

    assert main(['run', str(package), '--input', '{"text":"Hi"}']) == 0
    assert '"result": "Hi"' in capsys.readouterr().out

    assert main(['test', str(package)]) == 0
    assert 'passed' in capsys.readouterr().out


def test_run_reads_json_file_and_reports_invalid_input(tmp_path):
    package = create_skill(tmp_path, 'demo')
    input_path = tmp_path / 'input.json'
    input_path.write_text(json.dumps({'text': 'File'}), encoding='utf-8')
    assert main(['run', str(package), '--input', f'@{input_path}']) == 0
    assert main(['run', str(package), '--input', '{bad']) == 2


def test_diagnose_writes_memory(tmp_path, capsys):
    package = create_skill(tmp_path, 'demo')
    memory = tmp_path / 'memory.sqlite'
    result = main(
        [
            'diagnose',
            str(package),
            '--trace',
            '{"input":{"text":"ABC"},"output":{"result":"abc"}}',
            '--observations',
            json.dumps(
                {
                    'INSTR-demo-002': {
                        'label': 'NOT_FOLLOW',
                        'evidence': 'Input ABC produced lowercase abc',
                    }
                }
            ),
            '--wrong',
            '--memory',
            str(memory),
        ]
    )
    assert result == 0
    output = json.loads(capsys.readouterr().out)
    assert output['coverage']['INSTR-demo-002']['label'] == 'NOT_FOLLOW'
    assert memory.exists()


def test_route_cli(tmp_path, capsys):
    hierarchy = tmp_path / 'routes.json'
    hierarchy.write_text(
        json.dumps([{'name': 'demo', 'triggers': ['echo'], 'skill': 'echo'}]),
        encoding='utf-8',
    )
    assert main(['route', str(hierarchy), '--task', 'please echo']) == 0
    assert '"skill": "echo"' in capsys.readouterr().out


def test_branch_cli(tmp_path):
    repo = tmp_path / 'repo'
    assert main(['branch', 'init', '--repo', str(repo)]) == 0
    (repo / 'file.txt').write_text('content', encoding='utf-8')
    assert main(['branch', 'commit', '--repo', str(repo), '--name', 'initial']) == 0
    assert main(['branch', 'create', '--repo', str(repo), '--name', 'experiment']) == 0
    assert main(['branch', 'list', '--repo', str(repo)]) == 0


def test_main_accepts_explicit_argv(monkeypatch):
    monkeypatch.setattr(sys, 'argv', ['helix', '--version'])
    with pytest.raises(SystemExit):
        main(['--version'])


def test_verify_cli(tmp_path, capsys):
    from helix.verifier import Verifier

    state = tmp_path / 'verifier.json'
    verifier = Verifier(state)
    verifier.add('same', 'output["result"] == inputs["text"]')
    assert (
        main(
            [
                'verify',
                str(state),
                '--input',
                '{"text":"a"}',
                '--output',
                '{"result":"b"}',
            ]
        )
        == 1
    )
    assert 'failed_assertions' in capsys.readouterr().out
    assert (
        main(
            [
                'verify',
                str(state),
                '--input',
                '{"text":"a"}',
                '--output',
                '{"result":"a"}',
            ]
        )
        == 0
    )


def test_package_path_is_not_shadowed(tmp_path):
    package = create_skill(tmp_path, 'demo')
    assert Path(package).name == 'demo'


def test_workspace_status_recover_and_unlock(tmp_path, capsys):
    package = create_skill(tmp_path, 'demo')
    root = tmp_path / 'workspace'
    with Helix(HelixConfig(root=root)) as engine:
        branch = engine.register(package, 'demo-root')
    branch_path = Path(branch.path)
    branch_path.rename(tmp_path / 'removed-branch')

    assert main(['workspace', 'status', str(root)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert any(issue['code'] == 'branch_missing' for issue in report['issues'])

    assert main(['workspace', 'status', str(root), '--fail-on-errors']) == 1
    strict_report = json.loads(capsys.readouterr().out)
    assert any(
        issue['code'] == 'branch_missing' and issue['severity'] == 'error'
        for issue in strict_report['issues']
    )

    assert main(['workspace', 'recover', str(root), '--apply']) == 0
    recovered = json.loads(capsys.readouterr().out)
    assert recovered['applied'] is True
    assert any('marked branch' in action for action in recovered['actions'])

    (root / '.helix.lock').write_text(
        json.dumps({'pid': 2**31 - 1, 'token': 'stale'}), encoding='utf-8'
    )
    assert main(['workspace', 'unlock', str(root)]) == 0
    assert json.loads(capsys.readouterr().out)['removed'] is True


def test_workspace_status_fail_on_errors_ignores_warnings(tmp_path, capsys):
    root = tmp_path / 'workspace'
    (root / 'branches' / 'orphan').mkdir(parents=True)
    assert main(['workspace', 'status', str(root), '--fail-on-errors']) == 0
    report = json.loads(capsys.readouterr().out)
    assert report['orphaned_branches'] == ['branches/orphan']
    assert all(issue['severity'] != 'error' for issue in report['issues'])


def test_ecosystem_stress_and_preference_cli(capsys):
    assert main(['ecosystem', 'stress', '--input', '{"text":"Hi"}', '--max-cases', '2']) == 0
    assert json.loads(capsys.readouterr().out) == [{'text': ''}, {'text': 'HI'}]

    assert (
        main(
            [
                'ecosystem',
                'preference',
                '--feedback',
                'more_detail',
                '--feedback',
                'more_detail',
                '--opt-in',
            ]
        )
        == 0
    )
    assert json.loads(capsys.readouterr().out) == 'detailed'


def test_ecosystem_pair_and_environment_cli(tmp_path, capsys):
    package = create_skill(tmp_path, 'demo')
    root = tmp_path / 'workspace'
    with Helix(HelixConfig(root=root)) as engine:
        engine.register(package, 'a')
        engine.register(package, 'b')

    contract = {
        'type': 'object',
        'required': ['result'],
        'properties': {'result': {'type': 'string'}},
    }
    assert (
        main(
            [
                'ecosystem',
                'pair',
                '--workspace',
                str(root),
                '--producer',
                'a',
                '--consumer',
                'b',
                '--input',
                '{"text":"hi"}',
                '--contract',
                json.dumps(contract),
            ]
        )
        == 0
    )
    pair_result = json.loads(capsys.readouterr().out)
    assert pair_result['passed'] is True
    assert pair_result['producer']['output'] == {'result': 'hi'}

    assert (
        main(
            [
                'ecosystem',
                'environment',
                '--workspace',
                str(root),
                '--branch',
                'a',
                '--input',
                '{"text":"hi"}',
                '--base',
                '{"threshold":5}',
                '--environments',
                '{"production":{"threshold":50}}',
                '--name',
                'production',
                '--types',
                '{"threshold":"integer"}',
            ]
        )
        == 0
    )
    trace = json.loads(capsys.readouterr().out)
    assert trace['input']['_helix_context']['parameters']['threshold'] == 50
