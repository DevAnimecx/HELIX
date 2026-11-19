"""HELIX: observable, evidence-guided skill evolution (research prototype)."""

from __future__ import annotations

__version__ = '0.1.0'

from .conditions import evaluate_activations, evaluate_condition
from .core import (
    Branches,
    Instruction,
    create_skill,
    execute,
    parse_skill,
    run_tests,
    validate_package,
)
from .diagnostics import Memory, judge, propose
from .ecosystem import (
    Registry,
    crossover_instructions,
    introspect,
    resolve_environment,
    validate_contract,
)
from .evolution import (
    Adapter,
    Branch,
    Candidate,
    EvalReport,
    Example,
    Helix,
    HelixConfig,
    NullAdapter,
    StrategyStore,
    Task,
)
from .routing import Hierarchy, Route
from .selection import allocate_budget, is_plateaued, pareto_front
from .verifier import Verifier, oracle
from .workflows import (
    adopt_insight,
    adversarial_inputs,
    crossover,
    dream,
    immune_check,
    output_preference,
    publish_insight,
    run_in_environment,
    run_pair,
    wake,
)

__all__ = [
    'Adapter',
    'Branch',
    'Branches',
    'Candidate',
    'EvalReport',
    'Example',
    'Helix',
    'HelixConfig',
    'Hierarchy',
    'Instruction',
    'Memory',
    'NullAdapter',
    'Registry',
    'Route',
    'StrategyStore',
    'Task',
    'Verifier',
    '__version__',
    'adopt_insight',
    'adversarial_inputs',
    'allocate_budget',
    'create_skill',
    'crossover',
    'crossover_instructions',
    'dream',
    'evaluate_activations',
    'evaluate_condition',
    'execute',
    'immune_check',
    'introspect',
    'is_plateaued',
    'judge',
    'oracle',
    'output_preference',
    'pareto_front',
    'parse_skill',
    'propose',
    'publish_insight',
    'resolve_environment',
    'run_in_environment',
    'run_pair',
    'run_tests',
    'validate_contract',
    'validate_package',
    'wake',
]
