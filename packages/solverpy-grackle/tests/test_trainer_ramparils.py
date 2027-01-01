"""RamparilsTrainer and the grackle-ramparils wrapper, against a fake runner.

The end-to-end tests start real RamParILS runs (the `ramparils` Python
module) whose wrapper is this package's `ramparils_wrapper` module run by the
current interpreter, so they need no solver binary and take a few seconds.
"""

import json
import os
import shlex
import sqlite3
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

FAKE_DIR = Path(__file__).parent / "fake"
SRC_DIR = Path(__file__).parents[1] / "src"
sys.path.insert(0, str(FAKE_DIR))

from grackle_fake_runner import FakeRunner  # noqa: E402
from solverpy_grackle.scripts import ramparils_wrapper as wrapper  # noqa: E402
from solverpy_grackle.trainer.ramparils import RamparilsTrainer, NOASLR  # noqa: E402

CONF = {
   "cls": "grackle_fake_runner.FakeRunner",
   "domain": "grackle_fake_runner.FakeDomain",
   "direct": True,
   "timeout": 2,
   "penalty": 1000000,
}

WRAPPER = f"{shlex.quote(sys.executable)} -m solverpy_grackle.scripts.ramparils_wrapper"


@pytest.fixture(autouse=True)
def database(tmp_path, monkeypatch):
   monkeypatch.setenv("SOLVERPY_DB", str(tmp_path / "db"))


def runner(**extra):
   return FakeRunner(dict(CONF, **extra))


def trainer(**config):
   config.setdefault("timeout", 5)
   return RamparilsTrainer(runner(), config)


@pytest.fixture
def subprocess_path(monkeypatch):
   "Make the fake runner and this source tree importable in wrapper subprocesses."
   paths = [str(FAKE_DIR), str(SRC_DIR), os.environ.get("PYTHONPATH", "")]
   monkeypatch.setenv("PYTHONPATH", os.pathsep.join(p for p in paths if p))


# --- trainer: strategy, algo, cache, scenario ------------------------------------------

def test_strategy_completes_defaults_and_drops_foreign_keys():
   t = trainer()
   s = t.strategy({"x": "5", "foreign": "1"})
   assert s == {"x": "5", "y": "0", "mode": "a", "z": "0"}


def test_strategy_values_are_strings():
   t = trainer()
   assert t.strategy({"x": 5})["x"] == "5"  # type: ignore[dict-item]


def test_algo_quotes_runner_config():
   t = trainer(noaslr=False)
   parts = shlex.split(t.algo())
   assert parts[:-1] == shlex.split(WRAPPER)
   assert json.loads(parts[-1])["cls"] == CONF["cls"]


def test_algo_survives_quotes_in_config():
   t = RamparilsTrainer(runner(eargs="--opt='a b'"), {"timeout": 5, "noaslr": False})
   assert json.loads(shlex.split(t.algo())[-1])["eargs"] == "--opt='a b'"


def test_algo_noaslr_prefix_default():
   assert trainer().algo().startswith(NOASLR)


def test_cache_shared_by_default(tmp_path, monkeypatch):
   monkeypatch.chdir(tmp_path)
   t = trainer()
   assert Path(t.cache_db("training/iter-001-x")).parent == tmp_path / "db" / "sqlite"


def test_cache_iter(tmp_path, monkeypatch):
   monkeypatch.chdir(tmp_path)
   t = trainer(cache="iter")
   assert Path(t.cache_db("training/iter-001-x")).parent == tmp_path / "db" / "sqlite" / "iter-001-x"


def test_cache_staged_is_never_shared(tmp_path, monkeypatch):
   monkeypatch.chdir(tmp_path)
   t = trainer()
   t.runner.config["fixed"] = {"mode": "b"}  # type: ignore[typeddict-unknown-key]
   assert Path(t.cache_db("training/iter-001-x")).parent.name == "iter-001-x"


def test_scenario_keys_pass_through(tmp_path, monkeypatch):
   monkeypatch.chdir(tmp_path)
   t = trainer(approach="basic", penalty=10, futell=True, futell_checkpoint=1.0, cores=3, unrelated=7)
   s = t.scenario(SimpleNamespace(cores=64), "cwd", ["a", "b"])
   assert s["approach"] == "basic"
   assert s["penalty"] == 10
   assert s["futell"] is True
   assert s["futell_checkpoint"] == 1.0
   assert s["cores"] == 3
   assert s["run_obj"] == "runtime"
   assert s["cutoff_time"] == 2.0
   assert s["tuner_timeout"] == 5.0
   assert s["instances"] == ["a", "b"]
   assert "unrelated" not in s


def test_scenario_cores_default_to_state():
   s = trainer().scenario(SimpleNamespace(cores=7), "cwd", ["a"])
   assert s["cores"] == 7


def test_scenario_instance_budget():
   t = trainer(timeout=100, instance_budget=2)
   s = t.scenario(SimpleNamespace(cores=1), "cwd", ["a", "b", "c"])
   assert s["tuner_timeout"] == 6.0


# --- wrapper ----------------------------------------------------------------------------

def test_wrapper_version_ends_with_supports(capsys):
   assert wrapper.main([json.dumps(CONF), "--version"]) == 0
   out = capsys.readouterr().out.strip().splitlines()
   assert "fakesolver 1.0" in out
   assert out[-1] == "supports: version runhash outcome"


def test_wrapper_bare_version(capsys):
   assert wrapper.main(["--version"]) == 0
   assert capsys.readouterr().out.strip().splitlines()[-1].startswith("supports:")


def test_wrapper_solved_line_has_runtime_and_runhash():
   line = wrapper.evaluate(CONF, "p1", 2.0, ["-x", "5", "-y", "3"])
   assert line == "#%# RamParIls #%# Theorem, 0.200000, 210, " + f"{0xABC + 5:016x}, solved"


def test_wrapper_unsolved_reports_cutoff():
   line = wrapper.evaluate(CONF, "hard1", 1.0, ["-x", "0", "-y", "0"])
   assert line == "#%# RamParIls #%# ResourceOut, 1.000000, 1000000, , timeout"


def test_wrapper_crash_reports_unknown():
   line = wrapper.evaluate(CONF, "crash", 2.0, ["-x", "5"])
   assert line == "#%# RamParIls #%# UNKNOWN, 2.000000, 1000000, , failed"


def test_wrapper_invalid_result_reports_unknown():
   line = wrapper.evaluate(CONF, "invalid", 2.0, ["-x", "5"])
   assert line.startswith("#%# RamParIls #%# UNKNOWN, 2.000000")


def test_wrapper_fractional_cutoff_reports_unknown():
   line = wrapper.evaluate(CONF, "p1", 1.5, ["-x", "5"])
   assert line.startswith("#%# RamParIls #%# UNKNOWN, 1.500000")


def test_wrapper_fixed_params_override(capsys):
   conf = dict(CONF, fixed={"y": "3"})
   line = wrapper.evaluate(conf, "p1", 2.0, ["-x", "7", "-y", "0"])
   assert ", 0.000000, " in line


def test_wrapper_main_prints_one_line(capsys):
   assert wrapper.main([json.dumps(CONF), "p1", "2", "-x", "7", "-y", "3"]) == 0
   out = capsys.readouterr().out.strip().splitlines()
   assert len(out) == 1 and out[0].startswith("#%# RamParIls #%# Theorem, 0.000000")


def test_wrapper_usage_exit_code():
   assert wrapper.main([json.dumps(CONF)]) == 2


# --- end to end through ramparils.specialize --------------------------------------------

def _state(tmp_path):
   return SimpleNamespace(it=1, cores=2)


def test_improve_end_to_end(tmp_path, monkeypatch, subprocess_path):
   monkeypatch.chdir(tmp_path)
   t = trainer(wrapper=WRAPPER, noaslr=False, timeout=8, approach="basic")
   new = t.improve(_state(tmp_path), "fake-start", ["p1", "p2", "hard1"], params={"x": "0", "y": "0"})
   assert isinstance(new, dict)
   from grackle_fake_runner import runtime
   assert runtime(new, "p1") < runtime({"x": "0", "y": "0"}, "p1")
   cwd = tmp_path / "training" / "iter-001-fake-start"
   for name in ["params.txt", "scenario.json", "result.json", "debug.log"]:
      assert (cwd / name).exists(), name
   from solverpy.benchmark.db.providers.sqlite import config_hash
   with sqlite3.connect(t.cache_db(str(cwd))) as conn:
      rows = conn.execute("SELECT hash, config FROM strategies").fetchall()
      assert rows
      for key, config in rows:
         assert config_hash(json.loads(config)) == f"{key % 2**64:016x}"
      assert conn.execute("SELECT count(*) FROM results WHERE outcome IS NULL").fetchone()[0] == 0
   assert "fakesolver 1.0" in (cwd / "debug.log").read_text()


def test_improve_by_name_saves_conf(tmp_path, monkeypatch, subprocess_path):
   monkeypatch.chdir(tmp_path)
   r = FakeRunner(dict(CONF, direct=False, dir="confs"))
   start = r.name({"x": "1"})
   t = RamparilsTrainer(r, {"timeout": 5, "wrapper": WRAPPER, "noaslr": False})
   new = t.improve(_state(tmp_path), start, ["p1", "p2"])
   assert isinstance(new, str) and new.startswith("fake-")
   assert (tmp_path / "confs" / new).exists()


def test_improve_rejects_out_of_domain_start(tmp_path, monkeypatch, subprocess_path):
   monkeypatch.chdir(tmp_path)
   t = trainer(wrapper=WRAPPER, noaslr=False, timeout=5)
   with pytest.raises(RuntimeError, match="not in domain"):
      t.improve(_state(tmp_path), "fake-start", ["p1"], params={"x": "42"})


def test_improve_noaslr_runs(tmp_path, monkeypatch, subprocess_path):
   monkeypatch.chdir(tmp_path)
   t = trainer(wrapper=WRAPPER, noaslr=True, timeout=4)
   new = t.improve(_state(tmp_path), "fake-start", ["p1"], params={"x": "6", "y": "3"})
   assert isinstance(new, dict)
