import json

import pytest
from helix.routing import Hierarchy, Route, from_dict
from helix.selection import allocate_budget, is_plateaued, pareto_front


def test_hierarchy_and_ambiguity(tmp_path):
    tree = Hierarchy(
        [
            Route(
                'data',
                ['data'],
                [
                    Route('csv', ['csv'], skill='clean-csv'),
                    Route('json', ['json'], skill='clean-json'),
                ],
            )
        ]
    )
    assert tree.select('Clean DATA as CSV')['skill'] == 'clean-csv'
    assert tree.select('csv only') is None
    with pytest.raises(ValueError):
        tree.select('data csv json')

    path = tmp_path / 'routes.json'
    path.write_text(
        json.dumps(
            [
                {
                    'name': 'data',
                    'triggers': ['data'],
                    'children': [{'name': 'csv', 'triggers': ['csv'], 'skill': 'clean-csv'}],
                }
            ]
        ),
        encoding='utf-8',
    )
    assert Hierarchy.load(path).select('data csv')['skill'] == 'clean-csv'


def test_route_validation():
    with pytest.raises(ValueError):
        Route('', ['x'])
    with pytest.raises(ValueError):
        Route('x', [])
    with pytest.raises(ValueError):
        Route('x', [' '])
    with pytest.raises(ValueError):
        Route('x', ['x'], skill=' ')
    with pytest.raises(ValueError):
        from_dict({'name': 'x', 'triggers': 'x'})
    with pytest.raises(ValueError):
        from_dict({'name': 'x', 'triggers': ['x'], 'unknown': 1})
    with pytest.raises(ValueError):
        Hierarchy([Route('x', ['x']), Route('x', ['y'])])


def test_allocator_and_pareto():
    assert 1 <= allocate_budget('low', 9, 10, 5) <= allocate_budget('high', 0, 10, 5) <= 5
    rows = [
        {'name': 'a', 'validation': 0.9, 'productivity': 0.1, 'diversity': 0.1},
        {'name': 'b', 'validation': 0.8, 'productivity': 0.5, 'diversity': 0.2},
        {'name': 'c', 'validation': 0.1, 'productivity': 0.1, 'diversity': 0.1},
    ]
    assert [row['name'] for row in pareto_front(rows)] == ['a', 'b']
    with pytest.raises(ValueError):
        pareto_front([{'validation': float('nan'), 'productivity': 0, 'diversity': 0}])
    with pytest.raises(ValueError):
        allocate_budget('medium', 2, 1, 5)


def test_plateau():
    history = [{'baseline_validation': 0.5, 'best_validation': 0.5}] * 3
    assert not is_plateaued(history, 4)
    assert is_plateaued(history, 3)
    assert not is_plateaued([*history, {'baseline_validation': 0.5, 'best_validation': 0.7}], 3)
    with pytest.raises(ValueError):
        is_plateaued(history, 0)


def test_cli_routing(tmp_path, capsys):
    from helix.cli import main

    path = tmp_path / 'h.json'
    path.write_text(
        json.dumps([{'name': 'demo', 'triggers': ['echo'], 'skill': 'echo'}]),
        encoding='utf-8',
    )
    assert main(['route', str(path), '--task', 'please echo']) == 0
    assert '"skill": "echo"' in capsys.readouterr().out
