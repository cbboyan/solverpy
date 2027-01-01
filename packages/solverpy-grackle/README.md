# Grackle

Grackle is an automated system for invention of a set of **good-performing** and **complementary** configurations of an arbitrary parametrized algorithm.
The Grackle system was recently described here.

> Jan Hula, Jan Jakubuv, Mikolás Janota, Lukás Kubej:
> [Targeted Configuration of an SMT Solver](https://github.com/ai4reason/grackle/raw/master/grackle-paper.pdf). CICM 2022: 256-271


## Run from source

Install the core package, a matching RamParILS checkout with outcome support,
and this package in the same environment. From the SolverPy repository root run

```bash
pip install -e packages/solverpy -e ../ramparils -e packages/solverpy-grackle
```

For example, with higher-order E on PATH, create `initial.txt` listing one
parameter file per line. Each file contains whitespace-separated name/value
pairs. An empty file selects domain defaults. Set `trains.data` to a directory
or a problem list under `SOLVERPY_BENCHMARKS` (default current directory).
Paths in a list are relative to its directory. A local list outside the
benchmark root can instead name paths relative to that root.

Save this example as `grackle.fly` and run `fly-grackle grackle.fly`.

```ini
cores = 4
timeout = 600
inits = initial.txt
trains.data = problems
runner.timeout = 2
trains.runner = solverpy_grackle.runner.eprover_ho.EproverHoRunner
trainer = solverpy_grackle.trainer.ramparils.RamparilsTrainer
trainer.runner = solverpy_grackle.runner.eprover_ho.EproverHoRunner
trainer.timeout = 60
```

The example budgets 600 seconds overall, 60 per specialization and 2 per
solver call. Use `trainer.noaslr = False` if the host forbids `setarch -R`.
The default wrapper runs with the current Python interpreter. Override it
with `trainer.wrapper` when needed.

## Grackle output and restarts

Grackle prints the final portfolio. SolverPy runners store evaluations under
`SOLVERPY_DB`, which defaults to `solverpy_db`. Keep that directory when
restarting. Grackle checks JSON first, then SQLite, and fills missing cache
entries during evaluation. Legacy `db-trains-*.json` files are left untouched.

| Path | Contents |
|---|---|
| `confs/<sid>` | Active parameter/value pairs including defaults |
| `strats/<sid>` | Translated solver strategy |
| `results/` | Compressed JSON by benchmark and strategy |
| `sqlite/` | RamParILS caches grouped by solver build, domain and runner settings |
| `solved/`, `status/` | Per-strategy summaries |

Shared files use `sqlite/ramparils-<fingerprint>.db`. The fingerprint is
the first 20 hex digits of SHA-256 over the environment description.
The SID prefix, worker count and trainer penalty do not affect it.
Grackle checks the same fingerprint on JSON hits. The fingerprint does
not cover problem contents or wrapper code. Choose a fresh database root
when changing either.
`solverpy clean` preserves `confs/` and `strats/` but removes JSON and
SQLite caches. Back up `sqlite/` first to retain specialization results.

Each Grackle SQLite file has one `environment` row. Inspect it with
`SELECT fingerprint, description FROM environment;`. The description is
the exact JSON used to compute the fingerprint, including runner settings,
the domain when configured and the solver digest when the binary resolves.
Grackle adds this row to older matching caches on first use and rejects
conflicting metadata.

A SID defaults to `ram-` followed by the 16-digit portable configuration
hash. Set `runner.prefix` to change the name. RamParILS receives an explicit
list of benchmark-root-relative problems. Its temporary neighbours remain
in SQLite until promoted. A promoted strategy can reuse these measurements
on overlapping benchmarks. Set `runner.premises = True` or
`runner.proofs = True` to collect SZS artifacts during evaluation.
A cached solve missing a requested file is run again.

### Runtime scoring

Use a RamParILS build with explicit outcome support. For PAR10 add these
settings to a RamParILS scenario in a Grackle `.fly` file.

```ini
trainer.run_obj = runtime
trainer.penalty = 10
```

The default multiplier is 1. Changing it reuses measured times and outcomes.
The separate `runner.penalty` controls Grackle's quality score. Keep matching
runner settings across evaluation and specialization for shared caching.
Staged training and `trainer.cache = iter` isolate the training database.
Legacy strategy hashes remain available for export under their
original names.

## Credits

Development of this software prototype was supported by: 

+ ERC-CZ grant no. LL1902 *POSTMAN*
+ ERC Consolidator grant no. 649043 *AI4REASON*
+ ERC Starting grant no. 714034 *SMART*
+ FWF grant P26201
+ Cost Action CA15123 *EUTypes*

