# Benchmark harness

`benchmark.py` measures a few deterministic HELIX primitives on the current
host:

- declarative condition evaluation;
- EARS-style instruction parsing;
- contract validation;
- Pareto-front selection;
- budget allocation.

Run it from the repository root:

```bash
python benchmarks/benchmark.py --iterations 5 --batch 200
```

The script prints JSON containing the HELIX version, Python version, platform,
iteration count, and median operations per second for each primitive. Results
are microbenchmarks of pure-Python helpers. They are **not** evidence of skill
evolution quality, model performance, safety, or generalization, and they are
not a substitute for paired held-out evaluation. Do not publish cross-machine
comparisons without recording hardware, interpreter, and methodology.

## Paired comparison harness

`paired.py` summarizes caller-supplied paired baseline/candidate outcomes. It
does not run an evaluation or select tasks.

```bash
python benchmarks/paired.py --input results.json --resamples 2000 --seed 0
```

Input:

```json
{
  "name": "case-preservation",
  "metric": "pass_rate",
  "pairs": [
    {
      "baseline": 0.0,
      "candidate": 1.0,
      "baseline_cost": 0.01,
      "candidate_cost": 0.02,
      "baseline_latency_seconds": 0.4,
      "candidate_latency_seconds": 0.5
    }
  ]
}
```

Each pair needs finite numeric `baseline` and `candidate` values. `cost` and
latency fields are optional and must be supplied as the corresponding
`baseline_*` / `candidate_*` keys. At least two pairs are required.

Output includes means, the paired mean and median difference, difference
standard deviation and standard error, a deterministic bootstrap confidence
interval, win/loss/tie counts, a paired effect size, and optional cost/latency
totals. The interval is descriptive: it is **not** a hypothesis test, a
leaderboard, or evidence that a change generalizes. Report the task set,
selection process, and costs alongside any result.

The project does not gate CI on benchmark thresholds. Add a benchmark only when
it measures a stable primitive and documents what it does not establish.
