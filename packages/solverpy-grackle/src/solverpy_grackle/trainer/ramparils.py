"""Grackle trainer backed by RamParILS (`ramparils.specialize`).

One `improve()` call is one RamParILS run: the parent strategy is completed
with the domain defaults (RamParILS wants every parameter of the paramfile),
the scenario is assembled from the trainer configuration, and the wrapper
`grackle-ramparils` evaluates `(configuration, instance)` pairs through the
same grackle runner class that grackle evaluates with.

Trainer configuration (`trainer.*` keys of the `.fly` file):

- `timeout` (required), `instance_budget`: the tuner budget, as for ParamILS.
- `wrapper` (default the current interpreter’s wrapper module): the wrapper command.
- `noaslr` (default `True`): run the wrapper under `setarch $(uname -m) -R`,
  which disables ASLR for the wrapper and every solver it starts (E's runhash
  is reproducible only without ASLR).
- `cache` (default `shared`): `shared` keeps one RamParILS cache for the whole
  grackle run (`solverpy_db/sqlite/ramparils-<environment>.db`); `iter` gives every training its own.
  A staged training (fixed parameters outside the tuned domain) always gets its
  own: RamParILS keys its cache on the tuned configuration only, so a shared
  cache would mix results measured under different fixed parameters.
- `cores` (default: grackle's `cores`): RamParILS workers.
- Every key in `SCENARIO_KEYS` (e.g. `approach`, `futell`, `run_obj`) is passed
  to RamParILS unchanged; see `ramparils.specialize` for their meaning.
  `run_obj` defaults to `runtime`. Set `trainer.penalty` to k for PAR-k.

Each training writes `scenario.json`, `params.txt`, `result.json`, and
RamParILS's `debug.log` and `errors.log` into `training/iter-NNN-CONF[/NICK]/`.
"""

import json
import os
import shlex
import sys
from typing import Any, TYPE_CHECKING
from os import path

from ..storage import cache_path
from .trainer import Trainer
from .stage import StageTrainer
from .config import TrainerConfig, Insts

if TYPE_CHECKING:
   from ..runner.runner import GrackleRunner
   from ..runner.config import Params

SCENARIO_KEYS = (
   "run_obj", "penalty", "overall_obj", "approach",
   "perturbation_strength", "restart_probability", "restart_failures",
   "restart_target", "restart_strength", "acceptance_tolerance", "random_probes",
   "initial_fidelity", "fidelity_step", "bound_multiplier", "pruning",
   "iterative_deepening", "lambda_n", "lambda_c", "lambda_t",
   "num_run", "instance_shuffle", "instance_shuffle_seed",
   "futell", "futell_checkpoint", "futell_cores", "futell_tolerance",
   "cache_disable", "debug", "debug_wrapper", "debug_solver",
)

NOASLR = "setarch $(uname -m) -R "


class RamparilsTrainer(Trainer):

   def __init__(self, runner: "GrackleRunner", config: TrainerConfig = TrainerConfig()):
      Trainer.__init__(self, runner, config)
      self.default("wrapper", f"{shlex.quote(sys.executable)} -m solverpy_grackle.scripts.ramparils_wrapper")
      self.default("noaslr", True)
      self.default("cache", "shared")
      self.default("run_obj", "runtime")

   def domains(self, params: "Params") -> str:
      assert self.runner.domain
      return self.runner.domain.dump()

   def strategy(self, params: "Params") -> dict[str, str]:
      """*params* completed with the domain defaults, restricted to the domain.

      Grackle stores strategies cleaned (defaults and inactive parameters
      dropped); RamParILS validates the starting strategy against the
      paramfile and wants every parameter there, active or not.
      """
      assert self.runner.domain
      full = dict(self.runner.domain.defaults)
      full.update({k: str(v) for (k, v) in params.items() if k in self.runner.domain.params})
      return full

   def algo(self) -> str:
      conf = json.dumps(self.runner.config, sort_keys=True)
      prefix = NOASLR if self.config.get("noaslr") else ""
      return f"{prefix}{self.config['wrapper']} {shlex.quote(conf)}"  # type: ignore[typeddict-item]

   def cache_db(self, cwd: str) -> str:
      isolated = "fixed" in self.runner.config or self.config.get("cache") == "iter"
      return cache_path(self.runner, cwd if isolated else None)

   def scenario(self, state: Any, cwd: str, insts: Insts) -> dict[str, Any]:
      assert "timeout" in self.runner.config
      scenario: dict[str, Any] = {
         "algo": self.algo(),
         "paramfile": path.abspath(path.join(cwd, "params.txt")),
         "instances": list(insts),
         "cutoff_time": float(self.runner.config["timeout"]),
         "tuner_timeout": float(self.trainlimit(len(insts))),
         "cores": int(self.config.get("cores", state.cores)),  # type: ignore[call-overload]
         "cache_db": self.cache_db(cwd),
         "debug_log": path.abspath(path.join(cwd, "debug.log")),
         "error_log": path.abspath(path.join(cwd, "errors.log")),
      }
      for key in SCENARIO_KEYS:
         if key in self.config:
            scenario[key] = self.config[key]  # type: ignore[literal-required]
      return scenario

   def improve(self, state: Any, conf: str, insts: Insts, params: "Params | None" = None) -> "str | Params":
      import ramparils
      if not getattr(ramparils, "OUTCOME", False):
         raise RuntimeError("Grackle requires RamParILS with explicit outcome support")
      direct = params is not None
      cwd = path.join("training", "iter-%03d-%s" % (state.it, conf))
      cwd = path.join(cwd, self.runner.config["nick"]) if "nick" in self.runner.config else cwd  # type: ignore[typeddict-item]
      params = self.runner.recall(conf) if not direct else params
      assert params is not None
      os.makedirs(cwd, exist_ok=True)

      scenario = self.scenario(state, cwd, insts)
      strategy = self.strategy(params)
      open(scenario["paramfile"], "w").write(self.domains(params))
      with open(path.join(cwd, "scenario.json"), "w") as f:
         json.dump({"scenario": scenario, "strategy": strategy}, f, indent=2, sort_keys=True)

      result = ramparils.specialize(strategy=strategy, scenario=scenario)

      with open(path.join(cwd, "result.json"), "w") as f:
         json.dump(result, f, indent=2, sort_keys=True)
      cleaned = self.runner.clean(dict(result))
      assert cleaned is not None
      return cleaned if direct else self.runner.name(cleaned)


class RamparilsStageTrainer(StageTrainer):

   def __init__(self, runner: "GrackleRunner", config: TrainerConfig = TrainerConfig()):
      trainer = RamparilsTrainer(runner, config)
      StageTrainer.__init__(self, runner, trainer, config)
