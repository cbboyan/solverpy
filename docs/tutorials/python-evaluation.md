# 🔧 Tutorial: Python API — Benchmark Evaluation

`solverpy run some.yaml` is really just a thin wrapper around the
[`setups`][solverpy.setups] Python API. Calling it directly is useful for
scripting many related experiments, or generating the setup dynamically.

## ◆ The `Setup` dict

[`Setup`][solverpy.setups.setup.Setup] is a `TypedDict` describing an
experiment; functions in [`setups`][solverpy.setups] fill in its required
keys and then launch it.

```python
from solverpy import setups

mysetup = setups.Setup(
    cores=4,
    benchmarks=["problems/bushy010"],
    strategies=["default", "auto", "autoschedule"],
    limit="T10",
)

setups.eprover(mysetup)     # choose the solver, fill in solver-specific defaults
setups.evaluation(mysetup)  # configure the evaluation pipeline (DB, cores, ...)
setups.launch(mysetup)      # run it
```

This is the exact Python equivalent of the `eval-eprover.yaml` file from
[Evaluating E Prover Strategies](eval-eprover.md) — the top-level YAML keys
map directly onto `Setup`/`Evalset` fields, and `evaluate: eprover` becomes
`setups.eprover(mysetup)`.

🤞 As with the YAML form, `solverpy_db/strats/` must already contain a file
for every sid in `strategies`, and the benchmark directories must exist —
run `solverpy init eprover` first if you haven't.

☕ After it finishes, inspect results the same way as before, under
`solverpy_db/results`, `solverpy_db/solved`, and `solverpy_db/status`.

## ◆ Swapping solvers

Only the setup function changes:

```python
setups.cvc5(mysetup)      # instead of setups.eprover(mysetup)
```

`setups` provides one such function per solver — see
[Commands](../commands.md) for the full list, or
[`setups.solver`][solverpy.setups.solver] in the API reference.

## ◆ Scripting multiple experiments

Because `mysetup` is a plain dict under the hood, it's easy to generate many
variants in a loop, e.g. sweeping over resource limits:

```python
from solverpy import setups

for limit in ["T10", "T60", "T300"]:
    setup = setups.Setup(
        cores=4,
        dataname=f"eval-{limit}",
        benchmarks=["problems/bushy010"],
        strategies=["default"],
        limit=limit,
    )
    setups.eprover(setup)
    setups.evaluation(setup)
    setups.launch(setup)
```

## ◆ Next steps

- [Training an ENIGMA model](enigma-training.md) — the ML training loop
  built on top of this same evaluation pipeline.


## Shared SQLite cache

For ordinary SIDs, [YAML provider selection](../commands.md#database-providers)
also works from Python. Pass `ProviderConfig(["sqlite"])` from
`solverpy.benchmark.db.config` as the `db` argument to `evaluation.run`.
Each job opens its own providers and closes them on completion.

Grackle enables both caches automatically. For a standalone SolverPy job,
use the following function with an initialized solver, a benchmark ID, a
strategy file in `strats/<sid>` and the matching active parameter dictionary.
Call it under a Python main guard when launching workers.

```python
from solverpy.benchmark import evaluation
from solverpy.benchmark.db import DB, Jsons, Sqlite, Solved, Status
from solverpy.report.talker.talker import Talker
from solverpy.solver import plugins


def evaluate(solver, bid, sid, active):
   solver.init(plugins.db())
   db = DB([
      Jsons.Maker(caching=True),
      Sqlite.Maker(filename="ramparils.db", config=active),
      Solved.Maker(), Status.Maker(),
   ])
   try:
      return evaluation.run((solver, bid, sid), Talker(), db, cores=2)
   finally:
      db.close()
```

Point RamParILS `cache_db` at `solverpy_db/sqlite/ramparils.db` and supply
the same problem paths relative to `SOLVERPY_BENCHMARKS`. Use a separate
root for each solver, domain and problem version. The standalone example
leaves environment checks to the caller.

Use string keys and values, fill active defaults and omit inactive parameters.
The portable ID is the 16-digit FNV-1a 64 hash of the sorted compact UTF-8
JSON object. Without `config`, the low-level provider looks up a registered
16-digit hash suffix first. Otherwise it loads the SID file and hashes its
expanded contents in a SolverPy-specific configuration. The `sids` table
records aliases. Two SIDs with the same options share measurements.

JSON is checked first. SQLite hits require an explicit outcome and matching
timeout. Evaluation fills missing entries in both caches. SQLite stores
status, outcome, runtime, cutoff, quality and optional runhash. Without a
quality plugin, the SQLite provider uses 0 for solves and 10,000,000 otherwise.
Additional result fields are JSON in `stats.stats_json`, keyed by
`(strategy_hash, instance_id)`. The provider loads them with a left join.
SolverPy installs triggers that remove stale statistics on update, replacement
or deletion by either program. SolverPy writes fresh statistics in the same
transaction as the measurement. RamParILS measurements can lack statistics.
Pass `required=("resources",)` to
both makers if your analysis needs that field. Request proof files through
the proofs plugin so a cached solve with missing artifacts gets rerun.
