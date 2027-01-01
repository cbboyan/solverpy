from argparse import Namespace

import pytest

from solverpy.scripts import clean


@pytest.mark.parametrize("yes", [True, False])
def test_clean_preserves_inputs(tmp_path, monkeypatch, capsys, yes):
   monkeypatch.chdir(tmp_path)
   db = tmp_path / "solverpy_db"
   for name in ("confs", "strats", "results", "sqlite"):
      directory = db / name
      directory.mkdir(parents=True)
      (directory / "data").write_text(name)

   prompts = []

   def confirm(prompt):
      prompts.append(prompt)
      return "y"

   monkeypatch.setattr("builtins.input", confirm)
   clean.main(Namespace(yes=yes))
   assert {p.name for p in db.iterdir()} == {"confs", "strats"}
   for name in ("confs", "strats"):
      assert (db / name / "data").read_text() == name

   clean.main(Namespace(yes=False))
   assert "Nothing to clean." in capsys.readouterr().out
   assert prompts == ([] if yes else ["Delete solverpy_db/{results, sqlite}? [y/N] "])
