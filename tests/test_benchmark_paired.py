import json
import runpy
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
MODULE = runpy.run_path(str(ROOT / 'benchmarks' / 'paired.py'))
summarize = MODULE['summarize']


def test_paired_summary_is_deterministic_and_descriptive():
    payload = {
        'name': 'demo',
        'metric': 'pass_rate',
        'pairs': [
            {
                'baseline': 0.0,
                'candidate': 1.0,
                'baseline_cost': 0.1,
                'candidate_cost': 0.2,
                'baseline_latency_seconds': 1.0,
                'candidate_latency_seconds': 1.5,
            },
            {'baseline': 0.5, 'candidate': 0.7},
            {'baseline': 1.0, 'candidate': 1.0},
        ],
    }
    first = summarize(payload, resamples=200, seed=7)
    second = summarize(payload, resamples=200, seed=7)
    assert first == second
    assert first['pairs'] == 3
    assert first['wins'] == 2
    assert first['losses'] == 0
    assert first['ties'] == 1
    assert first['mean_difference'] == pytest.approx(0.4)
    assert first['confidence_interval'][0] <= first['mean_difference']
    assert first['confidence_interval'][1] >= first['mean_difference']
    assert first['candidate_cost_total'] == pytest.approx(0.2)
    assert first['latency_difference_seconds'] == pytest.approx(0.5)
    assert 'not a significance test' in first['note']


def test_paired_summary_rejects_invalid_inputs():
    with pytest.raises(ValueError):
        summarize({'pairs': []})
    with pytest.raises(ValueError):
        summarize({'pairs': [{'baseline': 0, 'candidate': 1}]})
    with pytest.raises(ValueError):
        summarize({'pairs': [{'baseline': True, 'candidate': 1}, {'baseline': 0, 'candidate': 1}]})
    with pytest.raises(ValueError):
        summarize(
            {'pairs': [{'baseline': 0, 'candidate': 1}, {'baseline': 0, 'candidate': 1}]},
            confidence=1,
        )


def test_paired_cli_emits_json(tmp_path):
    source = tmp_path / 'pairs.json'
    source.write_text(
        json.dumps(
            {
                'pairs': [
                    {'baseline': 0, 'candidate': 1},
                    {'baseline': 1, 'candidate': 1},
                ]
            }
        ),
        encoding='utf-8',
    )
    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / 'benchmarks' / 'paired.py'),
            '--input',
            str(source),
            '--resamples',
            '50',
        ],
        capture_output=True,
        text=True,
        encoding='utf-8',
        errors='replace',
    )
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload['pairs'] == 2
    assert payload['mean_difference'] == 0.5


def test_paired_cli_reports_invalid_input(tmp_path):
    source = tmp_path / 'pairs.json'
    source.write_text('{"pairs": []}', encoding='utf-8')
    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / 'benchmarks' / 'paired.py'),
            '--input',
            str(source),
        ],
        capture_output=True,
        text=True,
        encoding='utf-8',
        errors='replace',
    )
    assert result.returncode == 2
    assert 'helix-paired:' in result.stderr
