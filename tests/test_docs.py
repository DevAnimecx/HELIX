import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parents[1]


def test_relative_documentation_links_resolve():
    result = subprocess.run(
        [sys.executable, str(ROOT / 'scripts' / 'check_links.py')],
        capture_output=True,
        text=True,
        encoding='utf-8',
        errors='replace',
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert 'relative links' in result.stdout


def test_governance_and_research_documents_exist():
    expected = [
        'SUPPORT.md',
        'GOVERNANCE.md',
        'docs/ATOMIC_STATE.md',
        'docs/RELEASING.md',
        'docs/adr/README.md',
        'docs/adr/0001-research-prototype-boundaries.md',
        'docs/adr/0002-evidence-and-verdict-separation.md',
        'docs/adr/0003-optional-docker-isolation.md',
        'benchmarks/README.md',
    ]
    for relative in expected:
        assert (ROOT / relative).is_file(), relative


def test_benchmark_cli_emits_machine_readable_results():
    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / 'benchmarks' / 'benchmark.py'),
            '--iterations',
            '1',
            '--batch',
            '5',
        ],
        capture_output=True,
        text=True,
        encoding='utf-8',
        errors='replace',
    )
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload['helix_version'] == '0.1.1'
    assert payload['iterations'] == 1
    assert set(payload['benchmarks']) >= {
        'condition_evaluation',
        'instruction_parsing',
        'contract_validation',
        'pareto_front',
        'budget_allocation',
    }
    assert payload['benchmarks']['condition_evaluation']['median_ops_per_second'] > 0
