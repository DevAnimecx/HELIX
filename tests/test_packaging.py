import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).parents[1]


def test_pyproject_metadata():
    project = tomllib.loads((ROOT / 'pyproject.toml').read_text(encoding='utf-8'))['project']
    assert project['name'] == 'helix-skills'
    assert project['license'] == 'MIT'
    assert project['authors'] == [{'name': 'Adarsh Kushwah'}]
    assert project['requires-python'] == '>=3.12'
    assert project['scripts'] == {
        'helix': 'helix.cli:main',
        'helix-demo': 'helix.demo:main',
        'helix-live': 'helix.live:main',
    }
    assert project['urls']['Repository'] == 'https://github.com/DevAnimecx/HELIX'


def test_license_and_attribution():
    license_text = (ROOT / 'LICENSE').read_text(encoding='utf-8')
    assert 'MIT License' in license_text
    assert 'Adarsh Kushwah' in license_text
    readme = (ROOT / 'README.md').read_text(encoding='utf-8')
    assert 'Adarsh Kushwah' in readme
    assert '<your-repository-url>' not in readme
    assert 'DevAnimecx/HELIX' in readme


def test_ci_matrix_covers_windows_and_supported_versions():
    workflow = (ROOT / '.github' / 'workflows' / 'ci.yml').read_text(encoding='utf-8')
    assert 'windows-latest' in workflow
    assert 'ubuntu-latest' in workflow
    assert "'3.12'" in workflow
    assert "'3.13'" in workflow
    assert "'3.14'" in workflow
    assert 'ruff check' in workflow
    assert 'ruff format --check' in workflow
    assert 'mypy helix' in workflow
    assert '--cov=helix' in workflow
    assert '-m docker' in workflow
    assert 'pip_audit' in workflow
    assert 'cyclonedx-py' in workflow


def test_workflows_pin_actions_to_commit_shas():
    for path in sorted((ROOT / '.github' / 'workflows').glob('*.yml')):
        text = path.read_text(encoding='utf-8')
        for action in re.findall(r'uses:\s*([^\s#]+)', text):
            assert re.fullmatch(r'[^@]+@[0-9a-f]{40}', action), (
                f'{path.name}: action is not pinned to a commit SHA: {action}'
            )


def test_gitattributes_normalizes_text_to_lf():
    attributes = (ROOT / '.gitattributes').read_text(encoding='utf-8')
    assert '* text=auto eol=lf' in attributes


def test_version_matches_package():
    import helix

    project = tomllib.loads((ROOT / 'pyproject.toml').read_text(encoding='utf-8'))['project']
    assert helix.__version__ == project['version']


def test_changelog_tracks_current_version():
    import helix

    changelog = (ROOT / 'CHANGELOG.md').read_text(encoding='utf-8')
    assert '## [Unreleased]' in changelog
    headings = re.findall(r'^## \[([^\]]+)\]', changelog, flags=re.MULTILINE)
    assert headings[0] == 'Unreleased'
    released = [heading for heading in headings if heading != 'Unreleased']
    assert released
    assert released[0] == helix.__version__
    assert all(re.fullmatch(r'\d+\.\d+\.\d+', version) for version in released)
    assert len(released) == len(set(released))
