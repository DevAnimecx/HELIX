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

The project does not gate CI on benchmark thresholds. Add a benchmark only when
it measures a stable primitive and documents what it does not establish.
