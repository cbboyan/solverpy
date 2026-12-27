"""unsolved: picking unsolved problems near the mastered ones, by features."""

from types import SimpleNamespace

from solverpy_grackle import unsolved


def test_select_treats_a_failed_evaluation_as_unsolved(tmp_path):
   feats = tmp_path / "feats.tsv"
   feats.write_text("a\t1\t0\nb\t2\t0\nc\t0\t5\nd\t0\t6\n")
   db = SimpleNamespace(
      insts=["a", "b", "c", "d"],
      runner=SimpleNamespace(success=lambda status: status == "ok"),
      results={"conf": {
         "a": [1.0, 1.0, "ok"],
         "b": [1.0, 1.0, "fail"],
         "c": None,  # the solver crashed: stored as None
         "d": [1.0, 1.0, "fail"],
      }},
   )
   state = SimpleNamespace(
      unsolved={"features": str(feats), "ratio": 1.0, "mode": "current", "maxrank": 1},
      trains=db, alls=["conf"], active=["conf"],
   )
   unsolved.init(state)
   selected = unsolved.select(state, "conf", ["a"])
   assert selected == ["b"]  # the nearest unsolved one; c (crashed) counts as unsolved
   assert "c" in state.kdindices.values()
