# TODO

**Next priority is ENIGMA specialization (§5a).** Evaluation now uses SolverPy (§6).

## 1. Remove CVC4

- [x] Delete `grackle/runner/cvc4.py`
- [x] Delete `grackle/trainer/cvc4/`

## 2. Migrate runners to solverpy

Add `grackle/runner/solverpy.py` with `SolverPyRunner(GrackleRunner)` — a generic base
that implements `run()` and `success()` using `self._solver` (a solverpy instance) and
a `RESOURCE_KEY` class attribute.  Subclasses only need to set `self._solver` in
`__init__` and implement `args()`.

Also: replace `PYPROVE_BENCHMARKS` with `SOLVERPY_BENCHMARKS` everywhere; replace
`pyprove:` benchmark prefix in `state.py` with `solverpy:` using `bids.problems()`.

- [x] Add `SolverPyRunner` base class (`grackle/runner/solverpy.py`)
- [x] Refactor `Z3Runner` onto `SolverPyRunner`
- [x] Rewrite `EproverRunner` — use `solverpy.solver.atp.eprover.E`; drop `pyprove` dependency
- [x] Rewrite `LashRunner` — use `solverpy.solver.atp.lash.Lash`
- [x] Rewrite `VampireRunner` — use `solverpy.solver.atp.vampire.Vampire`
- [x] Rewrite `Cvc5Runner` — use `solverpy.solver.smt.cvc5.Cvc5`

## 3. Tests for runners

- [x] `tests/test_runner_eprover.py` — 29 tests: `args()`, `clean()`, `success()`, `run()` with mocked solver
- [x] `tests/test_runner_z3.py` — 28 tests: `args()`, `tactical()`, `success()`, `run()` with mocked solver
- [x] `tests/test_runner_lash.py` — 22 tests
- [x] `tests/test_runner_vampire.py` — 23 tests
- [x] `tests/test_runner_cvc5.py` — 25 tests
- [x] `tests/integration/test_runners.py` — 15 integration tests that invoke real binaries (E, Vampire, Lash, Z3, CVC5); skip if binary not installed
- [x] Integration tests no longer need `SOLVERPY_BENCHMARKS` set by hand. The root
  `conftest.py` sets it (and `SOLVERPY_DB`) to the repo's `tests/data/`, but pytest loads it
  only under the root config; `pytest packages/solverpy-grackle/tests` uses this package's
  own `pyproject.toml` and skipped it, so the tests looked for `./agatha.p`. The package's
  `tests/conftest.py` now sets both itself, whichever config is in use.

## 4. Migrate trainer domains to GrackleDomain

Use `grackle/trainer/z3/options.py` as the template. Replace raw-string `PARAMS/CONDITIONS/FORBIDDENS` dicts with a proper `GrackleDomain` subclass.

Added `_parse_params`, `_parse_conditions`, `_parse_forbiddens` helpers to `trainer/domain/grackle.py` for parsing legacy raw-string format.
Removed `domains()` overrides from all paramils trainers — they now use the base `ParamilsTrainer.domains()` which calls `self.runner.domain.dump()`.

- [x] Migrate `trainer/lash/domain.py` — `LashDomain(GrackleDomain)`; 16 tests
- [x] Migrate `trainer/vampire/` — `VampireDomain`, `VampireFullDomain`, `VampireCascDomain`; 24 tests
- [x] Migrate `trainer/cvc5/` — `Cvc5BaseDomain`, `Cvc5Domain`; 25 tests
- [x] Migrate `trainer/bitwuzla/domain.py` — `BitwuzlaDomain(GrackleDomain)`; 21 tests
- [x] Rewrite `trainer/eprover/` — new `GrackleDomain` subclasses + `MultiDomain` for staged tuning; 56 tests

## 5. Add RamParILS trainer

- [x] Add `grackle/trainer/ramparils.py` — `RamparilsTrainer`, `RamparilsStageTrainer`
- [x] Add `src/solverpy_grackle/scripts/ramparils_wrapper.py` — algo wrapper using `#%# RamParIls #%#` result format
- [x] Add `ramparils` to `pyproject.toml` dependencies
- [x] Port `RamparilsTrainer` to the RamParILS 0.3 API: `specialize(strategy, scenario)`,
  with `cache_db`, `cores`, logs and tuning options as scenario keys (passthrough list
  `SCENARIO_KEYS`); per-iteration cache for staged training (the cache key ignores `fixed`)
- [x] Wrapper reports measured runtime and outcome with `supports: version runhash outcome`,
  runhash on the result line, `UNKNOWN` (never silence) on any failure, shell-quoted
  runner JSON, optional `setarch -R` prefix (`noaslr`, on by default)
- [x] Tests: trainer/wrapper unit tests plus end-to-end runs through the real
  `ramparils.specialize` on a fake solver (`tests/test_trainer_ramparils.py`)
- [x] `EproverHoRunner` + `EproverHoDomain` (`runner/eprover_ho.py`,
  `trainer/eprover/ho_full.py`): the E-HO space of the standalone RamParILS E wrapper,
  with the same command line for every configuration; since 2026-12-25 the wrapper's 0.5.0
  space (57 parameters, 58 with `sine`: E 3.6.3 strategy fields, more selections and CEFs)
- [x] First local end-to-end grackle run (evaluation + RamParILS training) on TH0 problems
- [x] Run E-HO specialization with RamParILS on 10,000 instances, including
  selection of nearby unsolved instances using ENIGMA problem features.
- [x] Forbid lambda ordering with multi unification in the E-HO domain
  (E bug010). Preserve this restriction when importing strategies.
- [x] Handle partially evaluated configurations in `DB.status()` and failed
  evaluations in unsolved selection.
- [ ] `grackle-ramparils` entry point: test it installed (the tests use `python -m`)
- [x] Pass `trainer.penalty` through for runtime scoring. See §6 for scale tests.

## 5a. ENIGMA specialization (highest priority)

Let the user choose ENIGMA via the existing `.fly` trainer setting alongside
ParamILS and RamParILS. Start with E clause selection. Given a parent strategy
and the problems it masters, learn a LightGBM model and return a **new
configuration** that runs the parent with the model. Let Grackle evaluate and
rank it as usual. The child can itself be specialized again.

### Proposed implementation order

1. **Start in solverpy-learn.** Implement [native esids and repeated
   coop](../../TODO.md#native-esids-in-solverpy-learn). Verify two successive
   model additions with existing models and E before introducing training
   into Grackle. Keep strategy editing in solverpy-learn.
2. **Exercise the Grackle runner with a prebuilt model.** Register a
   concrete child esid, evaluate it, restart and reload it by configuration
   ID. Confirm that changing only the model creates a distinct ID and that
   the parent still runs unchanged.
3. **Collect examples.** Replay a parent on a small mastered set. Check
   positive and negative clause counts, failed searches and the time budget
   before fitting anything. Keep additional unsolved problems separate.
4. **Deliver fixed training first.** Wire the trainer into `.fly`, test
   defaults and explicit overrides, then run two complete specializations
   through ranking and restart. Include an unchanged-parent failure case.
5. **Add autotuning.** First fix [stale tuner results](../../TODO.md#tunerfailure)
   and test a failed run after a success. Agree on the validation split,
   objective and budget. Reuse the fixed trainer's data and strategy paths.
6. **Then migrate evaluation (§6).** Run the same small scenario before and
   after migration to compare model bindings, rankings and portfolio coverage.

### Training data and trainer choice

- [ ] Implement `Trainer.improve(state, conf, insts)` using solverpy-learn
  without requiring the §6 migration. Keep learning imports optional for
  existing trainers. Replay the exact parent, including prior models, with
  training output enabled. Reuse `setups/solver.py` and `EnigmaTrains` to
  collect labeled `#SEL#` rows. Grackle's cached scores contain no examples.
- [ ] Preserve the distinction between `state.trains.mastered(conf)` (top
  `rank` successful configurations per problem) and the extra unsolved
  problems appended by `main.specialize()`. **Discuss** whether to use the
  latter for ATP validation only. A failed search supplies no proof labels.
- [ ] Provide fixed training with defaults **and explicit user overrides**
  (including boosting rounds), plus budgeted autotuning. Share extraction,
  model storage and strategy construction. **Discuss** two selectable trainer
  classes versus one trainer with two modes. Start with fixed training.
  `AutoTuner.build()` calls `prettytuner()` even with `init_params`. Factor
  out a single fit using `builder/autotune/build.py` for the fixed path.
- [ ] **Discuss** validation by clause metrics versus ATP performance, the
  split by problem, and what to do for tiny mastered sets. Keep final
  evaluation problems out of tuning. Without `devels`, `AutoTuner` reuses
  training data. Budget replay, fitting and validation together.
- [ ] On empty or single-class data, timeout or training failure, report
  the reason and return the parent as unchanged. Test a failed tune after
  a successful one (see [tunerfailure](../../TODO.md#tunerfailure)).
  Never publish a partial model or reuse a previous tuner's result.

### Cooperative strategies and repeated specialization

- [ ] Share the composition logic with solverpy-learn. In
  `builder/enigma.py`, `coop()` currently sums frequency matches across the
  whole command and assumes `-H'('` syntax. Parse the active heuristic's
  top-level CEFs, preserving nested arguments, other options and CEF order.
  Grackle's E-HO runner emits `--define-heuristic` when slots are active.
- [ ] For the first model use the sum of the original CEF frequencies.
  Thereafter reuse the previous ENIGMA frequency, leaving every existing
  CEF intact. Test these successive schedules (abbreviated):

  ```text
  4*s1,1*s2
  5*enigma1,4*s1,1*s2
  5*enigma2,5*enigma1,4*s1,1*s2
  ```

  The second model gets 5, not 10. **Discuss** which frequency to reuse
  for imported models with unequal weights, whether to cap model count
  as inference cost grows, and whether to offer solo alongside coop.
- [ ] Keep model bindings independent. `EnigmaSel.apply()` overwrites
  `sel`, `cef()` shares placeholders including `freq`, and `template()`
  reuses existing files by name. Resolve the parent before adding a CEF
  or give each model separate parameters. Test different model paths,
  feature maps, thresholds and frequencies across two specializations.

### Strategy representation and evaluation

- [ ] Accept native esids via solverpy-learn. **Discuss** whether to store
  all learned children as native esids or retain the parent's format.
  Decide how to handle E-HO `slots=0` until built-in heuristics can be
  expanded. Report unsupported parents before spending the training budget.
- [ ] Round-trip model-bearing configurations through `name()`, `recall()`,
  evaluation workers and restart. E-HO `complete()` rejects unknown keys.
  Consider a strategy reference plus ordered model IDs outside the
  tunable domain. Keep parent files immutable. Include model identity in
  the configuration hash and retain each `model.lgb` and `enigma.map`.
  Key training reuse by parent, problems, feature spec, solver version,
  limits, training parameters and seed.
- [ ] End-to-end test with a multi-model ENIGMA build of E. Specialize
  twice, reload the child, verify both models load and the original
  heuristic survives, and compare the emitted CLI and esid schedules.
  Check that existing RamParILS and ParamILS scenarios still run.

## 6. SolverPy evaluation and shared caching

- [x] Compute quality with the picklable `Quality` callback and SolverPy `Apply` plugin.
- [x] Resolve benchmark IDs and lists through SolverPy. Keep the optional
  `solverpy:` prefix. Pass explicit problem paths to RamParILS.
- [x] Save canonical active parameters in `confs/<sid>` and translated options
  in `strats/<sid>`. Complete defaults for the tuner.
- [x] Evaluate SolverPy runners through `evaluation.run` with JSON, SQLite,
  status and solved providers. Close providers after each strategy.
- [x] Test evaluation, specialization and restart against a shared cache.
  Record and verify the environment description. Isolate staged searches.
- [ ] Migrate the remaining legacy runners (Bitwuzla and Prover9).

### Migration regression checks

- [ ] Resume on a larger benchmark, evaluate missing pairs and exclude
  incomplete configurations from status. Report current portfolio coverage
  separately from coverage including inherited cached configurations.
- [x] Distinguish missing results from failed evaluations. Treat failures as
  unsolved and preserve feature-based nearest-unsolved selection.
- [x] Support optional premise collection through solverpy plugins. Check
  that a cached score alone cannot satisfy a request for proof data.
- [ ] Measure memory and persistence costs at 100k instances, including
  `attention` and rankings. The 10k runs only establish the smaller scale.

## 7. YAML scenario files

- Replace INI-style `.fly` parsing (`tools.py:parse_ini()`) with YAML
- Update `bin/fly-grackle.py` entry point
- Update examples in `examples/`

## 8. Type annotations

Follow solverpy's style (see `~/repos/cbboyan/solverpy/CLAUDE.md`).  Key conventions:
- `Params = dict[str, str]` for solver parameter dicts
- `RunnerConfig(TypedDict, total=False)` for runner config — use `assert "key" in self.config`
  before accessing optional keys (both runtime guard and pyright narrowing)
- `TYPE_CHECKING` guard for heavy imports used only in annotations

### 8a. Domain layer (prerequisite for runners and trainers)

`GrackleDomain` is the return type of `runner.domain` and used in `clean()`.
Annotate this first so runner and trainer annotations can reference it properly.

Key types: `params: dict[str, list[str]]`, `defaults: dict[str, str]`,
`conditions: list[tuple[str, str, list[str]] | str]`, `forbiddens: list[str]`,
`dump() -> str`.

- [x] Annotate `trainer/domain/grackle.py` — `GrackleDomain` + module-level helpers; add `Condition` type alias
- [x] Annotate `trainer/domain/custom.py` — `CustomDomain`
- [x] Annotate `trainer/domain/multi.py` — `MultiDomain`

### 8b. Runner layer

- [x] Add `grackle/runner/config.py` — `Params` alias + `RunnerConfig(TypedDict, total=False)`
- [x] Annotate `Runner` and `GrackleRunner` in `runner/runner.py`
- [x] Annotate `SolverPyRunner` in `runner/solverpy.py`
- [x] Annotate `runner/lash.py`, `runner/vampire.py`, `runner/z3.py`, `runner/cvc5.py`, `runner/eprover.py`
- [x] Delete `runner/stage.py` — dead code; staging is handled entirely by `StageTrainer`
- [x] Fix `runner/bitwuzla.py`, `runner/prover9.py` — asserts, param renames, `cmd` default arg
  (`format1` in `bitwuzla.py` uses `Any` — would need `TypeVar` for full genericity, but Python
  tooling has a gap at generic defaults; `Any` is intentional)

### 8c. Trainer layer

- [x] Add `grackle/trainer/config.py` — `TrainerConfig(TypedDict, total=False)` + `Insts` alias
- [x] Annotate `trainer/trainer.py`
- [x] Annotate `trainer/paramils.py`, `trainer/ramparils.py`, `trainer/stage.py`
- [x] Annotate solver-specific trainers (`lash/`, `vampire/`, `z3/`, `cvc5/`, `eprover/`, `bitwuzla/`)
- [x] Delete `tarunner.py` files (SMAC-related dead code) from lash, vampire, cvc5, bitwuzla
- [x] Delete trivial `paramils.py` subclasses (just `pass`) from lash, vampire, cvc5, bitwuzla — use `ParamilsTrainer` directly

### 8d. Core

- [x] Annotate `db.py` — type `runner: GrackleRunner | None`, asserts before use
- [x] Annotate `state.py` — fix shadowed `runner` var, explicit int casts for `require()`
- [x] Annotate `tools.py` — `load_class`, `convert`, `parse_ini`
- [x] Annotate `log.py` — fix `os.getenv("HOME")` → `os.path.expanduser("~")`; drop bare `print`
- [x] Fix `paramils/reparamils.py` — `elder/winner/bestq: Any`; `stable_time` init; `launch()` return type
- [x] Annotate `jsondb.py`, `main.py` (low priority — no pyright errors)

## 9. Migrate to solverpy monorepo

- [x] Move package into `~/repos/cbboyan/solverpy` as `packages/solverpy-grackle/`
- [x] Add `pyproject.toml` following `solverpy-learn` pattern (name `solverpy-grackle`, depends on `solverpy` + `PyYAML`)
- [x] Add grackle tests to root `pyproject.toml` testpaths
- [x] Exclude ParamILS Ruby sources, SMAC files, `eprover.old/`, `eprover.newer/`, `examples/`
- [x] Convert `bin/` scripts to proper entry points via `[project.scripts]` — `fly-grackle`, `grackle-paramils`, `grackle-ramparils`; entry point modules in `src/grackle/scripts/`; original scripts kept in `scripts/grackle/`

## 10. Documentation

- [x] Document SID generation, cache layout, restarts and PAR-k in the README and SolverPy guide.
- Add docstrings and integrate into solverpy's `mkdocs-build.sh` / `mkdocs-deploy.sh` workflow
