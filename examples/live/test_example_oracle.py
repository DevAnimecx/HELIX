"""Public demonstration only: use separate private oracle tests for evaluation."""

import json
from pathlib import Path


def test_echo_matches_input():
    data = json.loads(Path('/task/input.json').read_text())
    output = json.loads(Path('/task/output.json').read_text())
    assert output['result'] == data['text']
