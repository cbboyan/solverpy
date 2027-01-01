"""
# Resource limits and result caching

`SolverPy` extends [`PluginSolver`][solverpy.solver.pluginsolver.PluginSolver]
with two concerns:

* **Resource limits** — a [`Limits`][solverpy.solver.plugins.shell.limits.Limits]
  object (time/memory) is created at construction and a
  [`Limiter`][solverpy.solver.plugins.status.limiter.Limiter] decorator is
  automatically registered to translate exit codes into timeout statuses.
* **Result simulation** — [`simulate`][solverpy.solver.solverpy.SolverPy.simulate]
  checks whether a cached result from a previous run is still applicable under
  the current resource limits, avoiding redundant solver invocations.
"""

from typing import Any, TYPE_CHECKING

from .pluginsolver import PluginSolver
from .plugins.shell.limits import Limits
from .plugins.status.limiter import Limiter

if TYPE_CHECKING:
   from .plugins.plugin import Plugin
   from ..tools.typing import Result


class SolverPy(PluginSolver):
   """
   Extends `PluginSolver` with resource limits and cached-result simulation.

   Concrete solver subclasses (e.g. `ShellSolver`, `StdinSolver`) build on
   this class and supply the actual solver binary invocation.
   """

   def __init__(
      self,
      limits: Limits,
      plugins: list["Plugin"] = [],
      **kwargs: Any,
   ):
      """
      Args:
          limits: resource limits (time/memory) for solver runs.
          plugins: additional plugins to register (a `Limiter` is always appended).
          **kwargs: forwarded to `PluginSolver.__init__`.
      """
      assert (limits.timeout is not None) or (limits.instructions is not None)
      self._limits: Limits = limits
      self._exitcode: int = -1
      self._timeouts = frozenset()
      self._success = frozenset()
      self._statuses = frozenset()
      plugins = plugins + [
         Limiter(),
      ]
      PluginSolver.__init__(self, plugins=plugins, **kwargs)

   def __hash__(self) -> int:
      """Hash based on the solver's string representation."""
      return hash(str(self))

   def __eq__(self, other: object) -> bool:
      """Two solvers are equal when their string representations match."""
      if not isinstance(other, SolverPy):
         return False
      return str(self) == str(other)

   def outcome(self, status: str) -> str:
      """Classify a solver status independently of its measured runtime."""
      if status in self.success:
         return "solved"
      return "timeout" if status in self.timeouts else "failed"

   def update(self, instance: Any, strategy: Any, output: str, result: "Result") -> None:
      super().update(instance, strategy, output, result)
      if "status" in result:
         result.setdefault("outcome", self.outcome(result["status"]))

   def simulate(self, result: "Result") -> "Result | None":
      "Simulate run from the past result."
      status = result["status"]
      outcome = result.get("outcome")
      if outcome is None:
         if status not in self.statuses:
            return None
         outcome = self.outcome(status)
         result = dict(result, outcome=outcome)

      if outcome not in ("solved", "timeout", "failed"):
         return None
      timeout = self._limits.timeout
      if outcome == "solved":
         if timeout is None or result["runtime"] <= timeout:
            return result
      else:
         old = Limits(result["limit"], {})
         if (outcome == "timeout" or status.lower() == "unknown") and old < self._limits:
            return None
         if outcome == "failed":
            return None if old > self._limits else result
         if timeout is None or old.timeout is None or old.timeout <= timeout:
            return result
      return dict(status="TIMEOUT", outcome="timeout", runtime=timeout,
                  limit=self._limits.limit, simulated=True)

   @property
   def limits(self) -> Limits:
      """This solver's resource limits (time/memory)."""
      return self._limits

   @property
   def timeouts(self) -> frozenset[str]:
      """The set of timeout statuses, populated by the solver's status plugin."""
      return self._timeouts

   @property
   def success(self) -> frozenset[str]:
      """The set of successful statuses, populated by the solver's status plugin."""
      return self._success

   @property
   def statuses(self) -> frozenset[str]:
      """The set of all valid statuses, populated by the solver's status plugin."""
      return self._statuses
