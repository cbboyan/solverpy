from copy import deepcopy

from solverpy.benchmark import evaluation
from solverpy.benchmark.db import DB as EvaluationDB, Jsons, Sqlite, Solved, Status
from solverpy.benchmark.db.providers.sqlite import instance
from solverpy.benchmark.path import sids
from solverpy.report.talker.talker import Talker
from solverpy.solver import plugins
from solverpy.solver.plugins.db.proofs import Proofs
from .runner.solverpy import SolverPyRunner, Quality
from .storage import cache_prepare
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
   from .runner.runner import GrackleRunner


class DB:
   def __init__(self, name: str, rank: int) -> None:
      self.name = name
      self.insts: list[str] = []          # all instances
      self.results: dict[str, Any] = {}   # { conf : {inst:[quality,runtime,..]} }
      self.ranking: dict[str, Any] = {}   # { inst : [conf] }
      self.runner: "GrackleRunner | None" = None
      self.rank = rank
      self.bid: str = ""

   def update(self, confs: list[str]) -> None:
      runner = self.runner
      assert runner
      if isinstance(runner, SolverPyRunner):
         for sid in confs:
            if sid not in self.results or len(self.results[sid]) < len(self.insts):
               self.results[sid] = self.evaluate(runner, sid)
      else:
         # Legacy runners without a SolverPy solver.
         missing = [(c, i) for c in confs for i in self.insts
                    if i not in self.results.setdefault(c, {})]
         if missing:
            for (conf, inst), result in runner.runs(missing):
               self.results[conf][inst] = result
      self.update_ranking(confs)

   def evaluate(self, runner: SolverPyRunner, sid: str) -> dict[str, Any]:
      params = runner.recall(sid)
      if sids.load(sid) != runner.args(dict(sorted(params.items()))).strip():
         raise ValueError(f"{sid} has a different strategy for {self.name}")
      solver = deepcopy(runner._solver)
      solver.init(plugins.db())
      if runner.config.get("proofs") or runner.config.get("premises"):
         solver.init([Proofs(proof=runner.config.get("proofs", False),
                             premises=runner.config.get("premises", False))])
      quality = Quality(runner.config["penalty"], runner.RESOURCE_KEY, solver.success)
      filename, key = cache_prepare(runner)
      providers = EvaluationDB([
         Jsons.Maker(caching=True, environment=key),
         Sqlite.Maker(filename=filename, config=runner.active(params)),
         Solved.Maker(), Status.Maker(),
      ])
      try:
         results = evaluation.run((solver, self.bid, sid), Talker(), providers,
                                  cores=runner.config["cores"])
      finally:
         providers.close()
      scores = {}
      for problem, result in results.items():
         key = instance(self.bid, problem)
         if not solver.valid(result):
            scores[key] = None
            continue
         values = quality(result) if "quality" not in result else result
         scores[key] = [values["quality"], result["runtime"], result["status"],
                        values.get("resources", 0)]
      return scores

   def update_ranking(self, confs: list[str]) -> None:
      assert self.runner
      self.ranking = {}
      for inst in self.insts:
         key = lambda conf: (self.results[conf][inst][0], conf)
         oks = [c for c in confs if self.results[c][inst] and self.runner.success(self.results[c][inst][2])]
         self.ranking[inst] = sorted(oks, key=key)

   def mastered(self, conf):
      return [i for i in self.insts if conf in self.ranking[i][:self.rank]]

   def status(self, failed: int = 1000000000) -> tuple[Any, ...]:
      assert self.runner
      total = 0
      qsum = 0.0
      tsum = 0.0
      suc = 0
      qsumsuc = 0.0
      tsumsuc = 0.0
      success: set[str] = set()
      # Only configurations evaluated on every current instance: a results
      # cache reused from a run on a smaller instance set also holds that
      # run's other configurations, with results for its instances only.
      complete = [c for c in self.results if all(i in self.results[c] for i in self.insts)]
      for conf in complete:
         for inst in self.insts:
            result = self.results[conf][inst]
            result = result if result else (failed, 0, "error")
            qsum += result[0]
            tsum += result[1]
            total += 1
            if self.runner.success(result[2]):
               qsumsuc += result[0]
               tsumsuc += result[1]
               suc += 1
               success.add(inst)
      return (self.name, len(success), qsumsuc / max(suc, 1),
              tsumsuc / max(suc, 1), qsum / max(total, 1), tsum / max(total, 1))

