import json
import sys
from pathlib import Path

import pytest
from helix.cli import main
from helix.core import create_skill


def test_version(capsys):
    with pytest.raises(SystemExit) as exc:
        main(['--version'])
    assert exc.value.code == 0
    assert '0.1.0' in capsys.readouterr().out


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
