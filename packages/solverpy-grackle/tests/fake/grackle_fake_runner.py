"""A solver-free grackle runner for trainer/wrapper tests.

Lives in its own directory (on `PYTHONPATH` for the wrapper subprocesses the
tests start) under a unique module name, so the class path
`grackle_fake_runner.FakeRunner` resolves the same in-process and in the
`grackle-ramparils` wrapper RamParILS runs.

The "solver" is a function of two parameters: runtime grows with the distance
from `x=7, y=3`, instance `hard*` adds 0.5 s, and instance `crash` raises.
"""

from typing import Any
from collections.abc import Mapping

from solverpy_grackle.runner.runner import GrackleRunner
from solverpy_grackle.trainer.domain.grackle import GrackleDomain, Condition

SOLVED = "Theorem"


class FakeDomain(GrackleDomain):

   @property
   def params(self) -> Mapping[str, Any]:
      return {
         "x": [str(i) for i in range(10)],
         "y": [str(i) for i in range(10)],
         "mode": ["a", "b"],
         "z": ["0", "1"],
      }

   @property
   def defaults(self) -> dict[str, str]:
      return {"x": "0", "y": "0", "mode": "a", "z": "0"}

   @property
   def conditions(self) -> list[Condition]:
      return [("z", "mode", ["b"])]


def runtime(params: dict[str, str], inst: str) -> float:
   x = int(params.get("x", "0"))
   y = int(params.get("y", "0"))
   t = 0.1 * (abs(x - 7) + abs(y - 3))
   if inst.startswith("hard"):
      t += 0.5
   return t


class FakeRunner(GrackleRunner):

   def __init__(self, config: Any = None):
      GrackleRunner.__init__(self, config or {})
      self.default("penalty", 1000000)
      self.config["prefix"] = "fake-"  # type: ignore[typeddict-item]

   def result(self, entity: Any, inst: str) -> dict[str, Any] | None:
      params = entity if self.config["direct"] else self.recall(entity)
      if inst == "crash":
         raise RuntimeError("fake solver crashed")
      if inst == "invalid":
         return None
      t = runtime(params, inst)
      timeout = float(self.config.get("timeout", 10))
      ok = t < timeout
      return {
         "status": SOLVED if ok else "ResourceOut",
         "runtime": t if ok else timeout,
         "quality": 10 + int(1000 * t) if ok else self.config["penalty"],
         "resources": 0,
         "runhash": 0xABC + int(params.get("x", "0")),
      }

   def run(self, entity: Any, inst: str) -> list[Any] | None:
      r = self.result(entity, inst)
      return None if r is None else [r["quality"], r["runtime"], r["status"], r["resources"]]

   def success(self, result: str) -> bool:
      return result == SOLVED

   def version(self) -> str:
      return "fakesolver 1.0"
