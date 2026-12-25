"""Every solverpy-backed runner must survive pickling: `Runner.runs()` sends the
runner to forkserver pool workers, so anything unpicklable in it (a lambda in a
plugin, say) breaks every evaluation, while tests that mock the pool pass."""

import multiprocessing
import pickle

import pytest

from solverpy_grackle.runner.solverpy import Quality
from solverpy_grackle.runner.eprover import EproverRunner
from solverpy_grackle.runner.eprover_ho import EproverHoRunner
from solverpy_grackle.runner.vampire import VampireRunner
from solverpy_grackle.runner.cvc5 import Cvc5Runner
from solverpy_grackle.runner.z3 import Z3Runner
from solverpy_grackle.runner.lash import LashRunner
from solverpy_grackle.trainer.eprover.ho_full import EproverHoDomain

RUNNERS = [
   (EproverRunner, {"timeout": 1, "domain": "solverpy_grackle.trainer.eprover.default.DefaultDomain"}),
   (EproverHoRunner, {"timeout": 1}),
   (VampireRunner, {"timeout": 1}),
   (Cvc5Runner, {"timeout": 1}),
   (Z3Runner, {"timeout": 1}),
   (LashRunner, {"timeout": 1}),
]


def _make(cls, config):
   try:
      return cls(dict(config))
   except Exception as e:  # a runner that needs more config than a timeout
      pytest.skip(f"{cls.__name__} not constructible from a timeout alone: {e}")


@pytest.mark.parametrize("cls,config", RUNNERS, ids=[c.__name__ for (c, _) in RUNNERS])
def test_runner_pickles(cls, config):
   r = _make(cls, config)
   r2 = pickle.loads(pickle.dumps(r))
   assert type(r2) is cls
   assert r2.config["timeout"] == 1


def _quality_in_worker(runner):
   q = runner._solver.decorators[-1]._fn
   return q({"status": "Theorem", "runtime": 0.5, "Processed": 7})


def test_quality_through_forkserver_pool():
   r = EproverHoRunner({"timeout": 1})
   with multiprocessing.get_context("forkserver").Pool(1) as pool:
      assert pool.apply(_quality_in_worker, (r,)) == {"quality": 510, "resources": 7}


def test_quality_values():
   q = Quality(1000, "Processed", ["Theorem", "Unsatisfiable"])
   assert q({"status": "Theorem", "runtime": 1.234}) == {"quality": 1244, "resources": 0}
   assert q({"status": "ResourceOut", "runtime": 1.0, "Processed": 3}) == {"quality": 1000, "resources": 3}
   assert Quality(5, None, ["Theorem"])({"status": "Theorem", "runtime": 0.0}) == {"quality": 10, "resources": 0}
   assert q.__name__ == "quality"


def test_ho_domain_pickles():
   d = pickle.loads(pickle.dumps(EproverHoDomain(sine=True)))
   assert len(d.params) == 58


# --- domain loading (a runner's built-in domain, or none) --------------------------------

def test_builtin_default_domain_without_config_key():
   "Runners with a built-in domain construct without a `domain` key and get its conditions."
   r = Z3Runner({"timeout": 1})
   assert r.domain is not None
   conds = r.domain.conditions
   assert all(slave in r._conds for (slave, _, _) in conds)


def test_ho_runner_default_domain_conditions():
   r = EproverHoRunner({"timeout": 1})
   assert r._conds["heur5"]["slots"] == ["5"]
   assert r._conds["max_unifiers"]["unif_mode"] == ["multi"]


def test_runner_without_domain_fails_clearly():
   r = VampireRunner({"timeout": 1})
   with pytest.raises(ValueError, match="no parameter domain"):
      r.domain


def test_config_domain_overrides_builtin():
   r = EproverHoRunner({"timeout": 1, "domain": "solverpy_grackle.trainer.eprover.ho_full.EproverHoDomain",
                        "domain.sine": "True"})
   assert "sine" in r.domain.params
