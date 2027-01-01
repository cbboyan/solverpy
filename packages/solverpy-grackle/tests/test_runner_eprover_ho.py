"""EproverHoRunner / EproverHoDomain: command lines, cleaning, and the domain dump."""

import shlex
import sys
from unittest.mock import MagicMock

import pytest

from solverpy_grackle.runner import eprover_ho as eh
from solverpy_grackle.runner.eprover_ho import EproverHoRunner, build_strategy, complete
from solverpy_grackle.trainer.eprover.ho_full import EproverHoDomain

BASE = "--delete-bad-limit=2000000000 --literal-selection-strategy=SelectMaxLComplexAvoidPosPred " \
       "--term-ordering=LPO4 --order-precedence-generation=arity --definitional-cnf=24"

# A tuned HO strategy (all non-default values the domain can express in one config)
TUNED = {
   "condense": "0", "defcnf": "3", "der": "stragg", "ext_sup_max_depth": "0",
   "fool_unroll": "false", "forwardcntxtsr": "1", "fwdemod": "1",
   "heur1": "nb7x1", "heur2": "ctpggx4", "heur3": "nb7ddx4", "heur4": "sosx2", "heur5": "fox4",
   "ho_order_kind": "lfho", "neg_ext": "max", "no_eq_unfolding": "1", "pos_ext": "max",
   "satcheck": "ConjMaxMaxFreq", "sel": "PSelectComplexExceptUniqMaxHorn",
   "simparamod": "normal", "slots": "5", "tord": "KBO6", "tord_prec": "invfreq",
   "tord_weight": "precrank10", "tord_const": "1", "unif_mode": "multi", "max_unifiers": "8",
}
TUNED_CMD = (
   "--delete-bad-limit=2000000000 --forward-context-sr --no-eq-unfolding "
   "--literal-selection-strategy=PSelectComplexExceptUniqMaxHorn --term-ordering=KBO6 "
   "--order-precedence-generation=invfreq --order-weight-generation=precrank10 "
   "--definitional-cnf=3 --forward-demod-level=1 --order-constant-weight=1 --simul-paramod "
   "--destructive-er --destructive-er-aggressive --strong-destructive-er "
   "--neg-ext=max --pos-ext=max --ext-sup-max-depth=0 --fool-unroll=false "
   "--satcheck=ConjMaxMaxFreq --satcheck-proc-interval=5000 "
   "--define-heuristic='(1*ConjectureRelativeSymbolWeight(PreferGround,0.5,100,100,100,100,1.5,1.5,1),"
   "4*ConjectureTermPrefixWeight(PreferGroundGoals,0,3,0,10,1,1,1.5,1.5),"
   "4*ConjectureRelativeSymbolWeight(ByDerivationDepth,0.1,100,100,100,100,1.5,1.5,1.5),"
   "2*ConjectureRelativeSymbolWeight(SimulateSOS,0.5,100,100,100,100,1.5,1.5,1),"
   "4*ConjectureRelativeSymbolWeight(PreferFO,0.1,100,100,100,100,1.5,1.5,1.5),"
   "1*FIFOWeight(ConstPrio))' --unif-mode=multi --max-unifiers=8"
)


@pytest.fixture
def runner():
   r = EproverHoRunner({"timeout": 10})
   return r


# --- build_strategy ---------------------------------------------------------------------

def test_defaults_give_base_command():
   assert build_strategy({}) == BASE


def test_full_defaults_give_base_command():
   assert build_strategy(dict(eh.DEFAULTS)) == BASE


def test_tuned_command():
   assert build_strategy(TUNED) == TUNED_CMD


def test_cleaned_strategy_gives_same_command(runner):
   assert build_strategy(runner.clean(TUNED)) == TUNED_CMD


def test_inactive_kbo_params_ignored():
   assert build_strategy({"tord_weight": "precrank10", "tord_const": "1"}) == BASE


def test_inactive_heuristic_slots_ignored():
   cmd = build_strategy({"slots": "1", "heur1": "fifox3", "heur2": "nb7x1"})
   assert "--define-heuristic='(3*FIFOWeight(PreferProcessed),1*FIFOWeight(ConstPrio))'" in cmd
   assert "PreferGround" not in cmd


def test_fifo_tail_off():
   cmd = build_strategy({"slots": "1", "heur1": "fifox3", "fifo_tail": "0"})
   assert cmd.endswith("--define-heuristic='(3*FIFOWeight(PreferProcessed))'")


def test_slots_zero_has_no_heuristic():
   assert "--define-heuristic" not in build_strategy({"slots": "0", "heur1": "fifox3"})


def test_multi_only_options_need_multi():
   assert "--max-unifiers" not in build_strategy({"max_unifiers": "8"})
   assert "--max-unifiers=8" in build_strategy({"unif_mode": "multi", "max_unifiers": "8"})


def test_prim_enum_mode_needs_depth():
   assert "--prim-enum-mode" not in build_strategy({"prim_enum_mode": "full"})
   cmd = build_strategy({"prim_enum_mode": "full", "prim_enum_max_depth": "1"})
   assert "--prim-enum-mode=full" in cmd and "--prim-enum-max-depth=1" in cmd


def test_defcnf_none_omits_flag():
   assert "--definitional-cnf" not in build_strategy({"defcnf": "none"})


# --- 0.5.0 additions (E 3.6.3 strategy fields) --------------------------------------------

def test_new_options_at_defaults_add_nothing():
   p = dict(tord="KBO6", lit_cmp="Normal", eq_unfold_limit="20", kbo_lam_weight="20",
            kbo_db_weight="10", preinst_induction="false", unif_mode="multi",
            max_unif_steps="256")
   assert build_strategy(p) == build_strategy(dict(tord="KBO6", unif_mode="multi"))


def test_new_options_command():
   cmd = build_strategy(dict(tord="KBO6", lit_cmp="TFOEqMin", eq_unfold_limit="5",
                             kbo_lam_weight="40", kbo_db_weight="5", preinst_induction="true",
                             unif_mode="multi", max_unif_steps="64",
                             sel="SelectCQArEqFirst", tord_prec="unary_first",
                             tord_weight="firstmaximal0", defcnf="5"))
   for flag in ("--literal-comparison=TFOEqMin", "--eq-unfold-limit=5", "--kbo-lam-weight=40",
                "--kbo-db-weight=5", "--preinstantiate-induction=true", "--max-unif-steps=64",
                "--literal-selection-strategy=SelectCQArEqFirst",
                "--order-precedence-generation=unary_first",
                "--order-weight-generation=firstmaximal0", "--definitional-cnf=5"):
      assert flag in cmd.split(), flag


def test_new_conditional_options_inactive():
   # KBO weights need KBO6, max_unif_steps multi mode, eq_unfold_limit unfolding on
   cmd = build_strategy(dict(kbo_lam_weight="40", kbo_db_weight="5", max_unif_steps="64",
                             no_eq_unfolding="1", eq_unfold_limit="5"))
   assert "--kbo-lam-weight" not in cmd and "--kbo-db-weight" not in cmd
   assert "--max-unif-steps" not in cmd and "--eq-unfold-limit" not in cmd
   assert "--no-eq-unfolding" in cmd.split()


def test_new_cef():
   cmd = build_strategy(dict(slots="1", heur1="reffox3", fifo_tail="0"))
   assert "--define-heuristic='(3*Refinedweight(PreferFO,3,2,2,1.5,2))'" in cmd


def test_sine_filter():
   assert build_strategy({"sine": "h1d2"}).endswith("--sine='GSinE(CountFormulas,hypos,1,,2,20000,1.0)'")


def test_command_is_shell_safe():
   # the heuristic and SInE specs are quoted for the shell: one token each
   cmd = build_strategy(dict(TUNED, sine="h3d5"))
   tokens = shlex.split(cmd)
   assert sum(t.startswith("--define-heuristic=") for t in tokens) == 1
   assert sum(t.startswith("--sine=") for t in tokens) == 1


def test_unknown_parameter_raises():
   with pytest.raises(ValueError, match="unknown parameters"):
      build_strategy({"nosuch": "1"})


def test_bad_heuristic_raises():
   with pytest.raises(ValueError, match="heuristic"):
      build_strategy({"slots": "1", "heur1": "nosuchx1"})


def test_bad_bit_raises():
   with pytest.raises(ValueError):
      build_strategy({"condense": "yes"})


def test_complete_drops_inactive():
   p = complete({"tord_weight": "precrank10"})
   assert "tord_weight" not in p and p["tord"] == "LPO4"


# --- runner -----------------------------------------------------------------------------

def test_runner_defaults(runner):
   assert runner.config["prefix"] == "ram-"
   assert runner.config["penalty"] == 1000000
   assert isinstance(runner.domain, EproverHoDomain)
   assert runner._solver._binary == "eprover-ho"


def test_runner_binary_and_memory():
   r = EproverHoRunner({"timeout": 5, "ebinary": "/opt/e/eprover-ho", "memory": 8})
   assert r._solver._binary == "/opt/e/eprover-ho"
   assert r._solver._limits.limit == "T5-M8"
   assert EproverHoRunner({"timeout": 10})._solver._limits.limit == "T10-M4"


def test_runner_clean_drops_defaults(runner):
   assert runner.clean(dict(eh.DEFAULTS)) == {}


def test_runner_clean_keeps_active_nondefaults(runner):
   c = runner.clean(TUNED)
   assert c["slots"] == "5" and c["heur5"] == "fox4"
   assert "condense" not in c       # default
   assert c["tord_weight"] == "precrank10"


def test_runner_name_is_stable(runner, tmp_path, monkeypatch):
   monkeypatch.setenv("SOLVERPY_DB", str(tmp_path))
   runner.config["dir"] = str(tmp_path)  # type: ignore[typeddict-item]
   a = runner.name(runner.clean(TUNED))
   b = runner.name(runner.clean(dict(TUNED, condense="0", prune_args="false")))
   assert a == b and a.startswith("ram-")


def test_runner_run_uses_args(runner):
   solver = MagicMock()
   solver.solve.return_value = {"status": "Theorem", "runtime": 1.0, "quality": 1010, "resources": 5}
   solver.valid.return_value = True
   runner._solver = solver
   assert runner.run(TUNED, "p.p") == [1010, 1.0, "Theorem", 5]
   assert solver.solve.call_args[0][1] == TUNED_CMD


# --- domain -----------------------------------------------------------------------------

def test_domain_size():
   assert len(EproverHoDomain().params) == 57
   assert len(EproverHoDomain(sine=True).params) == 58
   assert len(EproverHoDomain(sine="True").params) == 58


def test_domain_defaults_in_domain():
   d = EproverHoDomain(sine=True)
   for (k, v) in d.defaults.items():
      assert v in d.params[k], k


def test_domain_conditions_match_runner():
   d = EproverHoDomain()
   cfg = dict(d.defaults, tord="KBO6", slots="2", unif_mode="multi", prim_enum_max_depth="0")
   for (slave, master, values) in d.conditions:
      assert eh.is_active(slave, cfg) == (cfg[master] in values), slave
   cfg = dict(d.defaults)
   for (slave, master, values) in d.conditions:
      assert eh.is_active(slave, cfg) == (cfg[master] in values), slave


def test_domain_one_condition_per_parameter():
   slaves = [s for (s, _, _) in EproverHoDomain().conditions]
   assert len(slaves) == len(set(slaves))


def test_domain_dump_accepted_by_ramparils(tmp_path):
   "RamParILS parses the dump and accepts the defaults (and rejects a bad value)."
   ramparils = pytest.importorskip("ramparils")
   d = EproverHoDomain(sine=True)
   f = tmp_path / "params.txt"
   f.write_text(d.dump())
   algo = f"{shlex.quote(sys.executable)} -c \"print('supports: version')\""
   scenario = {"algo": algo, "paramfile": str(f), "instances": ["p"], "cutoff_time": 1.0,
               "tuner_timeout": 0.2, "cores": 1}
   result = ramparils.specialize(strategy=dict(d.defaults), scenario=scenario)
   assert result["sel"] == d.defaults["sel"]
   with pytest.raises(RuntimeError, match="not in domain"):
      ramparils.specialize(strategy=dict(d.defaults, slots="9"), scenario=scenario)


def test_domain_forbids_unsound_lambda_multi():
   # eprover bugs/bug010: lambda ordering + multi unification is unsound.
   d = EproverHoDomain()
   assert d.forbiddens == ["{ho_order_kind=lambda, unif_mode=multi}"]
   dump = d.dump()
   assert dump.rstrip().splitlines()[-1] == "{ho_order_kind=lambda, unif_mode=multi}"


def test_portable_config_hash():
   from solverpy_grackle.runner.runner import config_hash
   assert config_hash({"b": "2", "a": "1"}) == "be9380e87280e5d5"
   assert config_hash({"α": "x=y", "a": 'a"b'}) == "0186570f7971250a"


def test_runner_active_defaults_and_prefix(tmp_path, monkeypatch):
   monkeypatch.setenv("SOLVERPY_DB", str(tmp_path))
   r = EproverHoRunner({"timeout": 5, "prefix": "custom-", "dir": str(tmp_path)})
   sid = r.name({})
   assert sid.startswith("custom-") and len(sid) == 23
   assert sid == r.name(dict(r.domain.defaults, heur5="fox4"), save=False)
   assert r.active({})["slots"] == "0"
   assert "heur5" not in r.active({})
   assert sid != r.name({"slots": "5"}, save=False)
   assert r.recall(sid) == {}
