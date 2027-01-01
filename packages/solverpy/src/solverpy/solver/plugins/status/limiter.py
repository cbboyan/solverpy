from typing import TYPE_CHECKING, Any

from ..decorator import Decorator

if TYPE_CHECKING:
   from ...solverpy import SolverPy
   from ....tools.typing import Result


class Limiter(Decorator):
   """Record the resource limits alongside the measured runtime.

   Outcomes are independent of scoring. A quick failure keeps its elapsed
   runtime, and a timeout is identified by the solver's status vocabulary.

   The `limit` key is **required** by
   [`SolverPy.simulate`][solverpy.solver.solverpy.SolverPy.simulate] for
   cached-result reuse under different time limits.  `Limiter` is registered
   automatically by every `SolverPy` instance, so results always carry this key.
   """

   def __init__(self, **kwargs):
      Decorator.__init__(self, **kwargs)

   def register(self, solver: "SolverPy") -> None:
      """Append to decorators and cache references to the solver's limit info."""
      super().register(solver)
      self.limit = solver._limits.limit

   def update(
      self,
      instance: Any,
      strategy: Any,
      output: Any,
      result: "Result",
   ) -> None:
      """Record the limit alongside the original status."""
      del instance, strategy, output # unused arguments
      if (not result) or ("status" not in result) or ("runtime" not in result):
         return
      result["limit"] = self.limit
