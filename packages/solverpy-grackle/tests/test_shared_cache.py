"""A SolverPy evaluation, a RamParILS specialization and a restart share one cache."""

import gzip
import hashlib
import json
import sqlite3
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from solverpy.benchmark.db.providers.sqlite import config_hash
from solverpy.benchmark.path import sids
from solverpy_grackle.db import DB
from solverpy_grackle.runner.eprover_ho import EproverHoRunner
from solverpy_grackle.trainer.ramparils import RamparilsTrainer


def test_shared_cache(tmp_path, monkeypatch):
   monkeypatch.chdir(tmp_path)
   monkeypatch.setenv("SOLVERPY_DB", "db")
   monkeypatch.setenv("SOLVERPY_BENCHMARKS", "bench")
   problems = Path("bench/problems")
   problems.mkdir(parents=True)
   (problems / "a.p").write_text("fof(a,axiom,p).\nfof(c,conjecture,p).\n")
   Path("bench/train").write_text("problems/a.p\n")
   config = dict(timeout=2, cores=1, cls="solverpy_grackle.runner.eprover_ho.EproverHoRunner")
   runner = EproverHoRunner(dict(config, direct=False))
   sid = runner.name({})
   assert runner.parse(Path("db/confs", sid).read_text().split()) == runner.active({})
   assert sids.load(sid) == runner.args({}).strip()

   def evaluate(bid):
      db = DB("trains", rank=1)
      db.runner = runner
      db.bid = bid
      db.insts = ["problems/a.p"]
      db.update([sid])
      assert db.mastered(sid) == db.insts
      return db.results[sid]["problems/a.p"][:3]

   expected = evaluate("train")
   trainer = RamparilsTrainer(EproverHoRunner(dict(config, direct=True)), {
      "timeout": 1, "noaslr": False, "penalty": 10, "approach": "basic",
   })
   filename = Path(trainer.cache_db("training/iter"))
   assert filename.exists()
   assert sid == "ram-" + config_hash(runner.active({}))
   with sqlite3.connect(filename) as conn:
      assert conn.execute("SELECT outcome FROM results").fetchall() == [("solved",)]
   trainer.improve(SimpleNamespace(it=1, cores=1), sid, ["problems/a.p"])
   log = next(Path("training").glob("*/debug.log")).read_text()
   assert "hits=1 misses=0" in log
   with patch("solverpy.task.launcher.launch", side_effect=AssertionError("cache miss")):
      # Different bid, same instance. SQLite must supply this result.
      assert evaluate("problems") == expected
      archive = next(Path("db/results").glob("problems--*/*.json.gz"))
      with gzip.open(archive, "rt") as stream:
         assert json.load(stream)["a.p"]["outcome"] == "solved"
      with sqlite3.connect(filename) as conn:
         conn.execute("DELETE FROM results")
      # Recreate the SQLite row from JSON.
      assert evaluate("train") == expected
      with sqlite3.connect(filename) as conn:
         assert conn.execute("SELECT count(*) FROM results").fetchone()[0] == 1

   # A score alone cannot serve a request for premise labels.
   runner.config["premises"] = True
   evaluate("train")
   assert list(Path("db/premises").rglob("*a.p"))
   with patch("solverpy.task.launcher.launch", side_effect=AssertionError("cache miss")):
      evaluate("train")


def test_outcome_simulation():
   from solverpy.solver.smt.cvc5 import Cvc5
   solver = Cvc5("T10")
   assert solver.simulate(dict(status="unknown", runtime=1.0, limit="T5")) is None
   assert solver.simulate(dict(status="unknown", outcome="timeout", runtime=0.1,
                               limit="T5")) is None
   hit = solver.simulate(dict(status="sat", runtime=0.2, limit="T5"))
   assert hit["outcome"] == "solved"
   short = solver.simulate(dict(status="sat", runtime=11.0, limit="T20", runhash=42))
   assert short["outcome"] == "timeout" and "runhash" not in short


def test_wrapper_fast_failure(monkeypatch):
   from solverpy_grackle.scripts import ramparils_wrapper as wrapper
   runner = EproverHoRunner({"timeout": 5})
   monkeypatch.setattr(wrapper, "_runner", lambda *args: runner)
   monkeypatch.setattr(runner, "result", lambda *args: dict(
      status="GaveUp", runtime=0.02, quality=1000000, outcome="failed"))
   assert wrapper.evaluate({}, "p", 5, []).endswith("GaveUp, 0.020000, 1000000, , failed")



def test_sqlite_roundtrip_and_refresh(tmp_path, monkeypatch):
   from solverpy.benchmark.db import Sqlite
   from solverpy.task.solvertask import SolverTask
   monkeypatch.setenv("SOLVERPY_DB", str(tmp_path))
   runner = EproverHoRunner({"timeout": 5})
   solver = runner._solver
   sid = runner.name({}, save=False)
   task = SolverTask(solver, "problems", sid, "a.p")
   provider = Sqlite(task.bid, sid, solver.limits.limit, config=runner.active({}))
   result = dict(status="GaveUp", runtime=0.02, outcome="failed", limit=solver.limits.limit)
   provider.store(task, result)
   provider.commit()
   provider.close()
   provider = Sqlite(task.bid, sid, solver.limits.limit)
   try:
      assert provider.query(task) == dict(result, quality=10_000_000.0)
      solved = dict(result, status="Theorem", outcome="solved", quality=30,
                    runhash=2**64 - 1)
      provider.store(task, solved)
      provider.commit()
      assert provider.query(task) == solved
      provider.required = ("proof",)
      assert provider.query(task) is None
   finally:
      provider.close()


def test_environment_metadata(tmp_path, monkeypatch):
   from solverpy_grackle.storage import cache_path, environment
   monkeypatch.setenv("SOLVERPY_DB", str(tmp_path))
   runner = EproverHoRunner({"timeout": 5})
   key = environment(runner)
   path = tmp_path / "sqlite" / f"ramparils-{key}.db"
   path.parent.mkdir()
   with sqlite3.connect(path) as conn:
      conn.execute("CREATE TABLE legacy(value INTEGER)")
      conn.execute("INSERT INTO legacy VALUES (42)")
   for direct in (True, False):
      runner.config["direct"] = direct
      assert cache_path(runner) == str(path)
   with sqlite3.connect(path) as conn:
      assert conn.execute("SELECT * FROM legacy").fetchall() == [(42,)]
      [(stored, data)] = conn.execute("SELECT fingerprint, description FROM environment")
      assert stored == key == hashlib.sha256(data.encode()).hexdigest()[:20]
      settings = json.loads(data)
      assert settings["runner"].endswith(".EproverHoRunner")
      assert settings["params"] == runner.domain.dump()
      assert settings["timeout"] == 5 and "direct" not in settings
      conn.execute("UPDATE environment SET description='{}'")
   with pytest.raises(ValueError, match="Environment mismatch"):
      cache_path(runner)
