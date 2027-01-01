import os
import subprocess
from typing import Any, TYPE_CHECKING

from solverpy.benchmark.path import sids
from solverpy.solver.plugins.apply import Apply

from .. import log
from .runner import GrackleRunner
from .config import Params

if TYPE_CHECKING:
   from solverpy.solver.solverpy import SolverPy


class Quality:
   """Picklable `Apply` function: grackle's quality and resources of a result.

   Quality is `10 + runtime in ms` for a solved result and *penalty* otherwise;
   resources is the result's *reskey* value (0 when absent or unset).
   """

   __name__ = "quality"

   def __init__(self, penalty: int, reskey: str | None, success: Any):
      self.penalty = penalty
      self.reskey = reskey
      self.success = frozenset(success)

   def __call__(self, result: dict[str, Any]) -> dict[str, Any]:
      solved = result["status"] in self.success
      return {
         "quality": 10 + int(1000 * result["runtime"]) if solved else self.penalty,
         "resources": result[self.reskey] if self.reskey and self.reskey in result else 0,
      }


class SolverPyRunner(GrackleRunner):
   """Base runner for solverpy-backed solvers.

   Subclasses construct a solverpy solver and pass it to `setup()`, which
   attaches the grackle `Apply` plugin and stores it as `self._solver`.
   Subclasses must also implement `args(params)`.

   Set `RESOURCE_KEY` to a result-dict key to pull a solver-specific resource
   counter, or override `plugin()` for custom quality/resources logic.
   """

   _solver: "SolverPy"
   RESOURCE_KEY = None

   def name(self, params: Params, save: bool = True) -> str:
      sid = super().name(params, save=False)
      if save:
         normalized = self.clean(self.active(params)) if self._domain else params
         if normalized is None:
            raise ValueError(f"Invalid parameter assignment for {sid}")
         strategy = self.args(dict(sorted(normalized.items())))
         if os.path.exists(sids.path(sid)) and sids.load(sid) != strategy.strip():
            raise ValueError(f"{sid} already has a different strategy, choose another prefix")
         super().name(params)
         sids.save(sid, strategy)
      return sid

   def args(self, params: Params) -> str:
      raise NotImplementedError("Abstract method `SolverPyRunner.args` not implemented.")

   def plugin(self) -> Apply:
      """Build an Apply plugin that adds `quality` and `resources` to each result.

      The function is a `Quality` instance holding plain values only, not a
      lambda: the runner (solver and plugins included) is pickled into the
      evaluation pool's workers, and a lambda cannot be pickled.
      """
      assert "penalty" in self.config
      return Apply(Quality(self.config["penalty"], self.RESOURCE_KEY, self._solver.success))

   def setup(self, solver: "SolverPy") -> None:
      """Store *solver* and attach the grackle quality/resources plugin."""
      self._solver = solver
      self._solver.init([self.plugin()])

   def result(self, entity: str | Params, inst: str) -> dict[str, Any] | None:
      """Run *entity* on *inst* and return the whole solverpy result dict.

      The dict carries `quality` and `resources` (from `plugin()`) besides
      everything solverpy itself reports (`status`, `runtime`, and `runhash`
      for solvers that fingerprint their runs).  Returns `None`, after logging
      the solver output, when the result is not valid.
      """
      assert "direct" in self.config
      params: Params = entity if self.config["direct"] else self.recall(entity)  # type: ignore[assignment]
      strat = self.args(params)
      problem = os.path.join(os.getenv("SOLVERPY_BENCHMARKS", "."), inst)
      try:
         result = self._solver.solve(problem, strat)
      except Exception:
         result = {}
      if not self._solver.valid(result):
         msg = "\nERROR(Grackle): Error while evaluating on instance %s!\nstrategy: %s\nparams: %s\noutput: \n%s\n" % (
            inst, strat, params, getattr(self._solver, "_output", "")
         )
         log.fatal(msg)
         return None
      return result

   def run(self, entity: str | Params, inst: str) -> list[Any] | None:
      result = self.result(entity, inst)
      if result is None:
         return None
      return [result["quality"], result["runtime"], result["status"], result["resources"]]

   def version(self) -> str:
      """The solver binary's own `--version` answer (first lines), or a
      `<binary> MISSING` line when it cannot be run, as RamParILS's startup
      check expects to see which solver build a run used."""
      binary = getattr(self._solver, "_binary", "") or ""
      if not binary:
         return ""
      try:
         out = subprocess.run([binary, "--version"], capture_output=True, text=True, timeout=30)
      except (OSError, subprocess.SubprocessError):
         return f"{binary} MISSING"
      if out.returncode != 0 and not out.stdout.strip():
         return f"{binary} MISSING"
      return out.stdout.strip()

   def success(self, result: str) -> bool:
      return result in self._solver.success
