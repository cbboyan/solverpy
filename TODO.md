# TODO

Outstanding work for `solverpy` and `solverpy-learn`, ordered by importance
within each section. Headings use stable descriptive labels instead of numbers.

## Bugs

### tunerfailure

`prettytuner()` still lets the shared talker's result survive across runs, so a
failed later tuner can return a stale result from an earlier run and select an
old model. The child exit code should now be logged when non-zero, but the
stale-result bug remains until the result is reset and abnormal exits are
propagated.

Reset the result before launch, propagate abnormal child exits, and test that a
failed tuner cannot return stale state.

Relevant code:
`packages/solverpy-learn/src/solverpy_learn/builder/autotune/autotune.py`.

### dbcache

`DB.loaded` retains every provider for every `(bid, sid)` pair for the lifetime
of the learning loop. Cached providers such as `Jsons` retain complete result
dictionaries, and `DB.commit()` revisits all historical providers. Experiments
with many generated strategies therefore grow the main process by roughly the
size of each loop's result data.

Define an evaluation-scoped provider lifetime or eviction mechanism. Providers
must be committed before release, while reuse within one evaluation should
remain cheap. Add a multi-loop memory/provider-count regression test.

Relevant code:
`packages/solverpy/src/solverpy/benchmark/db/db.py` and
`packages/solverpy/src/solverpy/benchmark/db/providers/jsons.py`.

### interrupts

The `external` decorator starts a forked process and performs an unguarded
`join()`. `KeyboardInterrupt` can leave that process and its pool descendants
running, notably during training-data compression.

Terminate and join the complete child process tree on interruption and test the
cleanup path.

Relevant code: `packages/solverpy/src/solverpy/tools/external.py`.

### terminationreporting

Experiment logs do not reliably record how a run ended. Normal completion and
user interruption should both emit an explicit final log message, and both
paths should send an `ntfy` notification with the termination reason. The
current learning-loop `KeyboardInterrupt` handler prints only
`Terminated (keyboard interrupt)` to the launching terminal, so the message is
not necessarily preserved in the experiment `.log`.

Make final reporting idempotent so each run emits exactly one terminal status,
including when nested tuner/evaluation cleanup also handles the interruption.
Cover normal completion and single-`Ctrl+C` shutdown in tests.

Relevant code:
`packages/solverpy-learn/src/solverpy_learn/setups/loop.py` and the setup/log
notification lifecycle.

### remotelifecycle

The default `RemoteTalker` constructor owns a forkserver `Manager`, but normal
listener shutdown does not shut that manager down. Current autotuning passes a
plain queue and is unaffected; default API users can leak a Manager server.

Make manager ownership explicit and shut it down idempotently. Test repeated
construction and shutdown.

Relevant code:
`packages/solverpy/src/solverpy/report/talker/remotetalker.py`.

### limits

`Limits.__lt__()` returns `None` for some incomparable limits. Python
comparison machinery expects a boolean, and cached-result simulation relies on
this ordering.

Define and test the intended partial-order behavior without returning `None`.

Relevant code:
`packages/solverpy/src/solverpy/solver/plugins/shell/limits.py`.

### unknownstatus

`SolverPy.simulate()` never recomputes a cached result whose status is
`unknown`. `Smt` puts `unknown` in the failure set rather than the timeout set,
so simulation takes the `result["status"] in self.statuses` branch and returns
the cached result unchanged whenever the new limits are not strictly smaller. A
give-up recorded at a short cutoff is therefore reused at a longer one instead
of being re-run.

This is not hypothetical: `primo` catches the shell `timeout` wrapper's
`SIGTERM` and prints SMT-LIB-compliant `unknown` before exiting, so its
timeouts are stored as `unknown` and never revisited. Nothing measured so far
is affected, because the evaluations that produced the current results all set
`force: true`.

The general question is what `unknown` should mean to the cache. Different
solvers use it for different things -- an interrupted search, an incomplete
fragment, a resource limit -- and the answer cannot be inferred from the token.
The safe default is to always recompute `unknown`, since the only cost is
repeated work, whereas the present behavior silently keeps a stale give-up.

Decide and document the policy, implement it in `simulate()`, and test that an
`unknown` cached at a shorter limit is re-run at a longer one.

Relevant code:
`packages/solverpy/src/solverpy/solver/solverpy.py` (`simulate`) and
`packages/solverpy/src/solverpy/solver/plugins/status/smt.py` (`SMT_FAILED`,
`SMT_TIMEOUT`).

### limitlogging

`Limits.__init__()` prints parsing errors directly before raising. This
bypasses logging and is usually invisible in multiprocessing workers.

Report the invalid limit through logging or exception context instead.

### progress

`LogTalker` multiplies its time and task reporting intervals without a cap.
During long runs, progress messages can become too sparse to distinguish slow
work from a hang.

Cap or otherwise bound both reporting intervals.

Relevant code:
`packages/solverpy/src/solverpy/report/talker/logtalker.py`.

### nestedbarpadding

The outer tuning bar is shorter than its inner build/evaluation bar. When tqdm
redraws the outer bar after an inner evaluation update, characters from the
longer line can remain visible, for example `0/16998 !0` instead of `0/16`.

Pad nested bars to a shared visible line width. Extend the existing
`_postfix_width()`/`{pad}` mechanism to cover the complete suffix, including
the differing `n/total` widths, and have `LoopTalker` calculate the maximum
suffix width from the outer trial count and inner evaluation size. Avoid fixed
spaces and account for ANSI colour sequences. Add a formatting regression test
that redraws a tune bar after a longer evaluation bar and verifies that no
stale suffix remains.

Relevant code:
`packages/solverpy/src/solverpy/report/talker/bar.py` and
`packages/solverpy-learn/src/solverpy_learn/report/talker/looptalker.py`.

### pickling

`Task.runtask()` catches exceptions raised by task execution, but spawn-time
pickling failures occur in the pool before `runtask()` and surface as opaque
worker failures.

Add useful context at the pool submission/result boundary and cover the spawn
failure path.

### mutable

`ShellSolver`, `StdinSolver`, and `SolverPy` use mutable default dictionaries
or lists for constructor arguments. Current code concatenates rather than
mutating them, but the API remains fragile.

Replace the defaults with `None` and initialize per instance.

### redirect

`redirect.call()` has an unreachable `raise` after an exception handler that
already re-raises. Remove the dead code and clarify the intended
`KeyboardInterrupt` behavior.

### gaveupfastruntime

`Limiter.update()` clamps `runtime` to the time limit only for timeout
statuses (`solver.timeouts`) or when the runtime exceeds the limit. A fast
TPTP `GaveUp` (`TPTP_FAILED`) therefore keeps its real elapsed time, e.g.
0.02s. This is intended and must stay: `SolverPy.simulate()` reuses cached
`GaveUp`/unknown results unchanged under equal or larger limits, which is only
correct if `runtime` is the real elapsed time. Clamping failures to the old
limit would make reuse under a larger limit report a wrong runtime.

The pitfall is on the consumer side: found while validating a checkpoint-based
simulation against real E prover evaluation results, where 3 of 1999 `GaveUp`
results for one strategy kept sub-0.02s runtimes and inflated a "how many
finished within the time limit" count derived purely from `runtime`.

Any count or objective derived from `runtime` must also look at `status`
(e.g. treat non-success as the timeout, or apply a PAR-style penalty). If a
single penalized runtime is useful, add it as a separate helper or result
field rather than altering `runtime`. Document this in the `Limiter` and
`simulate()` docstrings, and add a regression test asserting that a fast
`GaveUp` keeps its real runtime.

Relevant code:
`packages/solverpy/src/solverpy/solver/plugins/status/limiter.py` (`update`),
`packages/solverpy/src/solverpy/solver/solverpy.py` (`simulate`), and
`packages/solverpy/src/solverpy/solver/plugins/status/tptp.py`
(`TPTP_FAILED`, `TPTP_TIMEOUT`).

## Features

### Native esids in solverpy-learn

Support ENIGMA learning directly from E strategy blocks produced by
`--print-strategy`. A standalone learning loop must be able to apply a
model, evaluate the child and use it as the next parent. Expose the same
operation to [Grackle](packages/solverpy-grackle/TODO.md#proposed-implementation-order)
without depending on Grackle.

1. Add paired CLI and native esid fixtures for the same explicit heuristic.
   Cover named definitions, nested CEF arguments, dot and star frequencies
   and CLI options following the heuristic. In `builder/enigma.py`, `solo()`
   currently drops everything after `-H`, and `coop()` sums frequency matches
   across the entire command.
2. Share one transformation of the active CEF list between CLI (`-H` and
   `--define-heuristic`) and native `heuristic_def`. Preserve the heuristic
   name and unrelated settings. Start with cooperative selection, then
   support solo. **Discuss** built-in heuristics without an explicit list
   and how to pass generation-model options alongside a native esid.
3. Write a distinct concrete child esid per resolved strategy and model.
   `EProverSid` passes the file to `--parse-strategy` and rejects `@@@`
   placeholders. Preserve the parent and all earlier model bindings.
   Avoid reusing a cached template that binds every CEF to the latest
   `sel` argument. Keep existing parametric CLI strategies working.
4. Test repeated coop with two distinct models. Starting at `4*s1,1*s2`,
   expect `5*enigma1,4*s1,1*s2`, then `5*enigma2,5*enigma1,4*s1,1*s2`.
   Use the original total once, then reuse the previous model frequency.
   Reload both children and run E with each. Verify model paths, effective
   schedules and preservation of non-heuristic options in both formats.

### streaming

Construct LightGBM datasets incrementally from sparse NPZ chunks so only a
bounded number of chunks are resident at once. Preserve parallel chunk
processing and cheap link-based train-data merging.

The LightGBM C API supports sparse row insertion. A native LightGBM binary file
may be used as a derived cache, but should not replace the canonical chunked
data.

Also benchmark thread-based NPZ chunk loading. NumPy/SciPy decompression and
array work should release the GIL sufficiently, while threads avoid process
result serialization and the page-table cost of forking a process with a large
resident LightGBM dataset. Cap concurrency by the number of chunks regardless
of executor type. Keep `spawn` as a fallback to evaluate, not the default:
loaded sparse matrices would still need to be serialized back to the parent.

### talkers

Consider replacing the current `Talker -> LogTalker -> EvalTalker ->
LoopTalker` inheritance chain with composable evaluation and tuning mixins.
Keep the existing two-bar behavior and the current event API.

### solvable

Provide an explicit forced mode for restricting an evaluation to problems
known to be solvable. Keep this separate from the loop-internal `solvedby`
optimization described above.

### regeneration

Add an explicit workflow for regenerating training data rather than relying on
manual experiment setup changes.

### bestiteration

Show the selected LightGBM iteration in the training report.

### initialmodel

Show the initial model and its result in the tuning report.

### reporting

Extend reports with graphs and custom superfences, including rendering graph
data to SVG. Offline Markdown-to-HTML conversion already exists.

### webapi

Expose evaluation and tuning progress through a web API.

### eta

Improve progress ETA by excluding skipped problems and accounting for per-task
timeouts.

### notifications

Improve `ntfy` notification content.

### cli

Finish the unified command line interface. `init`, `run`, `clean`,
`esid2strat`, `report`, `tune`, `compress`, `decompress`, `deconflict`, and
`filter` exist; `eval` and `loop` remain stubs. Remove superseded shell scripts
after their replacements exist.

### yaml

Make setup YAML use named shared globals such as `trains` instead of generated
anchor names such as `&id001`.

### scripts

Update remaining experiment scripts to current setup and CLI APIs.

### replay

Support simulated runs reconstructed from previously saved solver outputs.

### plugins

Document or remove the implicit decorator ordering dependency: all `update()`
methods run before all `finished()` methods, and some plugins depend on state
created by an earlier plugin.

## Test Coverage

The related tasks above should add focused tests. Broader process coverage is
still needed for:

- evaluation interruption and solver descendant cleanup;
- tuner interruption and nested pool cleanup;
- repeated loop iterations without Manager or provider growth;
- explicit `fork`, `forkserver`, and `spawn` paths.
