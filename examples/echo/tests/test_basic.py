import json
import subprocess
import sys
from pathlib import Path


def test_roundtrip():
    p = subprocess.run(
        [sys.executable, str(Path(__file__).parents[1] / 'scripts' / 'run.py')],
        input=json.dumps({'text': 'Hello'}),
        text=True,
        capture_output=True,
        check=True,
    )
    assert json.loads(p.stdout)['result'] == 'Hello'
