"""DB: a results cache reused from a run on a smaller instance set."""

from unittest.mock import MagicMock

from solverpy_grackle.db import DB


def test_status_skips_configurations_not_evaluated_on_all_instances(tmp_path, monkeypatch):
   monkeypatch.chdir(tmp_path)
   db = DB("trains", rank=1)
   db.runner = MagicMock()
   db.runner.success = lambda status: status == "ok"
   db.insts = ["a", "b", "c"]
   db.results = {
      "new": {"a": [1.0, 1.0, "ok"], "b": [2.0, 2.0, "ok"], "c": [10.0, 10.0, "fail"]},
      # from an earlier run on instances a and b only
      "old": {"a": [1.0, 1.0, "ok"], "b": [1.0, 1.0, "ok"]},
   }
   name, n_solved, qsuc, tsuc, qall, tall = db.status()
   assert name == "trains"
   assert n_solved == 2
   assert qsuc == 1.5
   assert qall == 13.0 / 3
