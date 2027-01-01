"""SQLite-only and mixed YAML evaluation caches."""

from argparse import Namespace
from contextlib import closing
import json
from pathlib import Path
import sqlite3

import pytest

from solverpy.benchmark import evaluation
from solverpy.benchmark.db import Sqlite
from solverpy.benchmark.db.config import ProviderConfig
from solverpy.benchmark.path import sids
from solverpy.report.talker.talker import Talker
from solverpy.scripts import run
from solverpy.solver.atp.eprover import E
from solverpy.task.solvertask import SolverTask


@pytest.fixture
def task(tmp_path, monkeypatch):
   monkeypatch.chdir(tmp_path)
   monkeypatch.setenv("SOLVERPY_DB", "db")
   monkeypatch.setenv("SOLVERPY_BENCHMARKS", ".")
   Path("problems").mkdir()
   Path("problems/a.p").touch()
   sids.save("basic", "--auto")
   return SolverTask(E("T2"), "problems", "basic", "a.p")


RESULT = dict(status="Theorem", outcome="solved", limit="T2", runtime=0.25,
              quality=42, runhash=2**64 - 1, Processed=12, nested={"x": [1, 2]})


def test_yaml(task, monkeypatch):
   Path("experiment.yml").write_text("evaluate: eprover\ndb: [sqlite]\n")
   configs = []
   monkeypatch.setattr(run, "_run_evaluate", lambda setup: configs.append(setup["db"]))
   monkeypatch.setattr("solverpy.report.log.init", lambda *args: None)
   run.main(Namespace(file="experiment.yml"))
   config, = configs
   calls = []

   def launch(tasks, **kwargs):
      calls.extend(tasks)
      return [RESULT.copy() for t in tasks]

   monkeypatch.setattr(evaluation.launcher, "launch", launch)

   def evaluate(sid):
      return evaluation.run((task.solver, task.bid, sid), Talker(), config)["a.p"]

   assert evaluate("basic") == RESULT
   assert evaluate("basic") == RESULT
   sids.save("alias", "--@@@ mode : default @@@")
   assert evaluate("alias@mode=auto") == RESULT
   assert len(calls) == 1
   assert {p.name for p in Path("db").iterdir()} == {"strats", "sqlite"}
   path, = Path("db/sqlite").glob("*.db")
   with closing(sqlite3.connect(path)) as conn:
      assert conn.execute("SELECT COUNT(*), COUNT(DISTINCT strategy_hash) FROM sids").fetchone() == (2, 1)
      assert json.loads(conn.execute("SELECT stats_json FROM stats").fetchone()[0]) == {
         "Processed": 12, "nested": {"x": [1, 2]}
      }
      assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
   sids.save("basic", "--different")
   evaluate("basic")
   assert len(calls) == 2


@pytest.mark.parametrize("names", [["json", "sqlite"], ["sqlite", "json"]])
def test_mixed(task, names):
   config = ProviderConfig(names + ["solved", "status"])
   db = config.open(task.solver, task.sid)
   db.store([task], [RESULT])
   db.close()
   assert all(Path("db", name).is_dir() for name in ("solved", "status", "sqlite", "results"))
   for folder in ("results", "sqlite"):
      old, = (p for p in Path("db", folder).rglob("*") if p.is_file())
      old.unlink()
      db = config.open(task.solver, task.sid)
      assert db.query([task])[task]["Processed"] == 12
      db.commit()
      db.close()
      assert old.exists()
   sids.save(task.sid, "changed")
   db = config.open(task.solver, task.sid)
   assert not db.query([task])
   db.close()


@pytest.mark.parametrize("statement", [
   "UPDATE results SET runtime=1",
   "INSERT OR REPLACE INTO results SELECT * FROM results",
   "DELETE FROM results",
])
def test_invalidate(task, statement):
   with closing(Sqlite(task.bid, task.sid, "T2")) as provider:
      provider.store(task, RESULT)
      provider.commit()
      with closing(sqlite3.connect(provider.filename)) as other, other:
         other.execute("PRAGMA recursive_triggers=OFF")
         other.execute(statement)
         assert not other.execute("SELECT * FROM stats").fetchall()
      if statement.startswith("DELETE"):
         assert provider.query(task) is None
      else:
         assert "Processed" not in provider.query(task)


def test_atomic_stats(task):
   with closing(Sqlite(task.bid, task.sid, "T2")) as provider:
      provider.store(task, RESULT)
      provider.commit()
      provider.cached(task, dict(RESULT, Processed=99))
      assert provider.query(task) == RESULT
      provider.store(task, dict(RESULT, Processed=100))
      assert provider.query(task)["Processed"] == 100
      provider.connect().rollback()
      assert provider.query(task) == RESULT
      provider.store(task, {k: v for k, v in RESULT.items() if k not in ("Processed", "nested")})
      assert provider.connect().execute("SELECT COUNT(*) FROM stats").fetchone() == (0,)


def test_environment(task):
   config = ProviderConfig([{"sqlite": {"filename": "evaluation.db"}}])
   db = config.open(task.solver, task.sid)
   db.store([task], [RESULT])
   db.close()
   assert Path("db/sqlite/evaluation.db").exists()
   solver = E("T2", static="--different")
   db = config.open(solver, task.sid)
   with pytest.raises(ValueError, match="Environment mismatch"):
      db.query([SolverTask(solver, task.bid, task.sid, task.problem)])
   db.close()


@pytest.mark.parametrize("providers", [
   None, "sqlite", [], ["xyz"], ["sqlite", "sqlite"], [{"sqlite": None}],
   [{"sqlite": {"filename": "../oops.db"}}], [{"json": {"unknown": True}}],
])
def test_invalid_config(providers):
   with pytest.raises(ValueError):
      ProviderConfig(providers)


def test_legacy_cache(task):
   # An older RamParILS file lacks both optional result columns and side tables.
   path = Path("db/sqlite/legacy.db")
   path.parent.mkdir()
   with closing(sqlite3.connect(path)) as conn:
      conn.executescript("""
         CREATE TABLE results(strategy_hash INTEGER, instance_id INTEGER,
            runtime REAL, quality REAL, status_id INTEGER, cutoff REAL,
            PRIMARY KEY(strategy_hash, instance_id));
         CREATE TABLE strategies(hash INTEGER PRIMARY KEY, config TEXT NOT NULL);
         INSERT INTO strategies VALUES (7, '{}');
         INSERT INTO results VALUES (7, 1, 0.1, 0, 0, 2);
      """)
   with closing(Sqlite(task.bid, "ram-0000000000000007", "T2", filename=path.name)) as provider:
      conn = provider.connect()
      assert conn.execute("SELECT outcome, runhash FROM results").fetchone() == (None, None)
      assert conn.execute("SELECT strategy_hash FROM sids").fetchone() == (7,)
      assert not conn.execute("SELECT * FROM stats").fetchall()


def test_instruction_limits(task):
   from solverpy.solver.atp.vampire import Vampire
   config = ProviderConfig(["sqlite"])
   for limit in ("I1", "I2"):
      solver = Vampire(limit)
      job = SolverTask(solver, task.bid, task.sid, task.problem)
      with closing(config.open(solver, task.sid)) as db:
         assert not db.query([job])
         db.store([job], [dict(RESULT, limit=limit)])
         assert db.query([job])[job]["limit"] == limit
   assert len(list(Path("db/sqlite").glob("*.db"))) == 2
