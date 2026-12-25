"""E prover (higher-order build) runner over the `EproverHoDomain` parameters.

`build_strategy()` translates a parameter dict into an E command line.  At its
default every parameter produces no flag (E's own default), except `sel`,
`tord` and `tord_prec`, which are always passed, and the heuristic, which is
E's built-in one unless `slots` is at least 1.  The translation is the same as
the standalone RamParILS E-HO wrapper's (0.5.0), so a configuration means the
same E command line whether grackle or a plain RamParILS scenario runs it.

0.5.0 over 0.4.0 (every 0.4.0 configuration keeps its command line): more
literal selections, CEFs and ordering generators, and the E 3.6.3 strategy
fields `lit_cmp`, `eq_unfold_limit`, `kbo_lam_weight`, `kbo_db_weight`,
`preinst_induction` and `max_unif_steps`, each at E's own default.

Parameters missing from the dict take their default (`complete()`), and
inactive conditional parameters are ignored, so a strategy stored cleaned
(grackle's confs) and a full one (RamParILS's) give the same command line.
"""

from typing import Any

from solverpy.solver.atp.eprover import E

from .solverpy import SolverPyRunner
from .config import Params, RunnerConfig

DEFAULT_BINARY = "eprover-ho"
DEFAULT_MEMORY = 4  # GB, as in the T10-M4 evaluation limit
DELETE_BAD_LIMIT = 2_000_000_000

# NoArg flags, domain {0,1}, off by default.
POSITIVE_FLAGS = {
   "condense": "--condense",
   "presat": "--presat-simplify",
   "prefer": "--prefer-initial-clauses",
   "forwardcntxtsr": "--forward-context-sr",
   "splaggr": "--split-aggressive",
   "srd": "--split-reuse-defs",
   "strong_rw_inst": "--strong-rw-inst",
   "no_eq_unfolding": "--no-eq-unfolding",
   "sos_input_types": "--sos-uses-input-types",
}

# NoArg flags, domain {false,true}, off by default.
POSITIVE_FLAGS_TF = {
   "inverse_recognition": "--inverse-recognition",
   "replace_inj_defs": "--replace-inj-defs",
}

# Always passed as `--flag=value` when active.
VALUE_OPTIONS = {
   "sel": "--literal-selection-strategy",
   "tord": "--term-ordering",
   "tord_prec": "--order-precedence-generation",
   "tord_weight": "--order-weight-generation",
}

# Passed as `--flag=value` unless at the default.
DIRECT_OPTIONS = {
   "defcnf": "--definitional-cnf",
   "fwdemod": "--forward-demod-level",
   "splcl": "--split-clauses",
   "tord_const": "--order-constant-weight",
   "neg_ext": "--neg-ext",
   "pos_ext": "--pos-ext",
   "ext_sup_max_depth": "--ext-sup-max-depth",
   "lift_lambdas": "--lift-lambdas",
   "local_rw": "--local-rw",
   "fool_unroll": "--fool-unroll",
   "ho_order_kind": "--ho-order-kind",
}

SIMPARAMOD_FLAGS = {
   "normal": "--simul-paramod",
   "oriented": "--oriented-simul-paramod",
}

DER_FLAGS = {
   "std": "--destructive-er",
   "strong": "--destructive-er --strong-destructive-er",
   "agg": "--destructive-er --destructive-er-aggressive",
   "stragg": "--destructive-er --destructive-er-aggressive --strong-destructive-er",
}

SATCHECK_PROC_INTERVAL = 5000

# HO unification and lambda options, `--flag=value` unless at the default.
HO_OPTIONS = {
   "prim_enum_mode": "--prim-enum-mode",
   "prim_enum_max_depth": "--prim-enum-max-depth",
   "unif_mode": "--unif-mode",
   "max_unifiers": "--max-unifiers",
   "func_proj_limit": "--func-proj-limit",
   "imit_limit": "--imit-limit",
   "ident_limit": "--ident-limit",
   "elim_limit": "--elim-limit",
   "pattern_oracle": "--pattern-oracle",
   "fixpoint_oracle": "--fixpoint-oracle",
   "elim_leibniz": "--eliminate-leibniz-eq",
   "inst_choice": "--inst-choice-max-depth",
   "lambda_to_forall": "--cnf-lambda-to-forall",
   "unroll_formulas_only": "--unroll-formulas-only",
   "prune_args": "--prune-args",
   "lit_cmp": "--literal-comparison",
   "eq_unfold_limit": "--eq-unfold-limit",
   "kbo_lam_weight": "--kbo-lam-weight",
   "kbo_db_weight": "--kbo-db-weight",
   "preinst_induction": "--preinstantiate-induction",
   "max_unif_steps": "--max-unif-steps",
}
# Act only in multi unification mode (E's single mode takes the complete MGU).
MULTI_ONLY = ("max_unifiers", "func_proj_limit", "imit_limit", "ident_limit", "elim_limit",
              "pattern_oracle", "fixpoint_oracle", "max_unif_steps")

# Clause evaluation functions for the heuristic slots: heurN = `<name>x<freq>`.
CEF_FORMULAS = {
   "nb7": "ConjectureRelativeSymbolWeight(PreferGround,0.5,100,100,100,100,1.5,1.5,1)",
   "nb7dd": "ConjectureRelativeSymbolWeight(ByDerivationDepth,0.1,100,100,100,100,1.5,1.5,1.5)",
   "fifo": "FIFOWeight(PreferProcessed)",
   "nb7ng": "ConjectureRelativeSymbolWeight(PreferNonGoals,0.5,100,100,100,100,1.5,1.5,1)",
   "refgoals": "Refinedweight(PreferGoals,3,2,2,1.5,2)",
   "sos": "ConjectureRelativeSymbolWeight(SimulateSOS,0.5,100,100,100,100,1.5,1.5,1)",
   "cp": "ConjectureRelativeSymbolWeight(ConstPrio,0.1,100,100,100,100,1.5,1.5,1.5)",
   "refsos": "Refinedweight(SimulateSOS,3,2,2,1.5,2)",
   "cbd": "Clauseweight(ByCreationDate,2,1,0.8)",
   "refgg": "Refinedweight(PreferGroundGoals,2,1,2,1.0,1)",
   "fo": "ConjectureRelativeSymbolWeight(PreferFO,0.1,100,100,100,100,1.5,1.5,1.5)",
   "hosteps": "ConjectureRelativeSymbolWeight(PreferHOSteps,0.5,100,100,100,100,1.5,1.5,1)",
   "stagng": "StaggeredWeight(PreferNonGoals,1)",
   "csuug": "ConjectureSymbolWeight(PreferUnitGroundGoals,5,9999,4,-1,18,0.1,4,1)",
   "ctpgg": "ConjectureTermPrefixWeight(PreferGroundGoals,0,3,0,10,1,1,1.5,1.5)",
   "cp5": "ConjectureRelativeSymbolWeight(ConstPrio,0.5,100,100,100,100,1.5,1.5,1)",
   "refsos1": "Refinedweight(SimulateSOS,1,1,2,1.5,2)",
   "ehos": "ConjectureRelativeSymbolWeight(PreferEasyHO,0.5,100,100,100,100,1.5,1.5,1)",
   "cgoals": "ConjectureRelativeSymbolWeight(PreferGoals,0.1,100,100,100,100,1.5,1.5,1.5)",
   "refcp": "Refinedweight(ConstPrio,4,300,4,4,0.7)",
   "divfo": "Diversityweight(PreferFO,1,1,1.5,1,1,-1.000000,0.000000,1.000000,1.000000)",
   "cwcp": "Clauseweight(ConstPrio,20,9999,4)",
   "eho": "ConjectureRelativeSymbolWeight(PreferEasyHO,0.1,100,100,100,100,1.5,1.5,1.5)",
   "ctpcp": "ConjectureTermPrefixWeight(ConstPrio,1,3,0.1,5,0,0.1,1,4)",
   "stagsos": "StaggeredWeight(SimulateSOS,1)",
   # 0.5.0, from E 3.6.3's own strategies
   "reffo": "Refinedweight(PreferFO,3,2,2,1.5,2)",
   "ctpcp5": "ConjectureTermPrefixWeight(ConstPrio,1,3,0.5,100,0,0.2,0.2,4)",
   "stagcp": "StaggeredWeight(ConstPrio,1)",
   "stcp": "SymbolTypeweight(ConstPrio,18,7,-2,5,9999.9,2,1.5)",
   "cswcp": "ConjectureSymbolWeight(ConstPrio,9999,20,50,-1,50,3,3,0.5)",
   "stagcp2": "StaggeredWeight(ConstPrio,2)",
   "ctpds": "ConjectureTermPrefixWeight(DeferSOS,1,3,0.5,100,0,0.2,0.2,4)",
   "cswsos": "ConjectureSymbolWeight(SimulateSOS,9999,20,50,-1,50,3,3,0.5)",
   "cgswng": "ConjectureGeneralSymbolWeight(PreferNonGoals,200,100,200,50,50,1,100,1.5,1.5,1)",
   "cwpp": "Clauseweight(PreferProcessed,1,1,1)",
   "olmcp": "OrientLMaxWeight(ConstPrio,2,1,2,1,1)",
}
CEF_FREQS = ["1", "2", "3", "4", "6", "10"]
HEURISTIC_VALUES = [f"{name}x{freq}" for name in CEF_FORMULAS for freq in CEF_FREQS]
MAX_SLOTS = 5

# SInE filters (`none` = no --sine).
SINE_FILTERS = {
   "auto": "Auto",
   "h1d2": "GSinE(CountFormulas,hypos,1,,2,20000,1.0)",
   "a4d2": "GSinE(CountFormulas,hypos,4.0,,2,20000,1.0)",
   "h15d3": "GSinE(CountFormulas,hypos,1.5,,3,20000,1.0)",
   "h3d5": "GSinE(CountFormulas,hypos,3,,5,20000,1.0,true)",
   "h5d4": "GSinE(CountFormulas,hypos,5,,4,20000,1.0,true)",
   "h5d5g3": "GSinE(CountFormulas,hypos,5,,5,20000,3.0,true)",
   "t4d4": "GSinE(CountTerms,hypos,4,,4,20000,1.0,true)",
   "n5d4": "GSinE(CountFormulas,,5.0,,4,20000,1.0)",
   "pah6": "GSinE(CountFormulas,,true,2.0,0,3,20000,1.0,true)",
   "gf500": "gf500_gu_R04_F100_L20000",
}

DEFAULTS = {
   "sel": "SelectMaxLComplexAvoidPosPred",
   "simparamod": "none",
   "der": "none",
   "forwardcntxtsr": "0",
   "fwdemod": "2",
   "defcnf": "24",
   "condense": "0",
   "presat": "0",
   "prefer": "0",
   "splaggr": "0",
   "srd": "0",
   "splcl": "0",
   "strong_rw_inst": "0",
   "no_eq_unfolding": "0",
   "sos_input_types": "0",
   "satcheck": "none",
   "neg_ext": "off",
   "pos_ext": "off",
   "ext_sup_max_depth": "-1",
   "lift_lambdas": "true",
   "local_rw": "false",
   "fool_unroll": "true",
   "inverse_recognition": "false",
   "replace_inj_defs": "false",
   "ho_order_kind": "lfho",
   "tord": "LPO4",
   "tord_prec": "arity",
   "tord_weight": "arity",
   "tord_const": "0",
   "slots": "0",
   "heur1": "nb7x2",
   "heur2": "nb7ddx2",
   "heur3": "fifox1",
   "heur4": "nb7ngx1",
   "heur5": "refgoalsx2",
   "fifo_tail": "1",
   "prim_enum_mode": "pragmatic",
   "prim_enum_max_depth": "-1",
   "unif_mode": "single",
   "max_unifiers": "4",
   "func_proj_limit": "0",
   "imit_limit": "0",
   "ident_limit": "0",
   "elim_limit": "0",
   "pattern_oracle": "true",
   "fixpoint_oracle": "true",
   "elim_leibniz": "-1",
   "inst_choice": "-1",
   "lambda_to_forall": "true",
   "unroll_formulas_only": "true",
   "prune_args": "false",
   "lit_cmp": "Normal",
   "eq_unfold_limit": "20",
   "kbo_lam_weight": "20",
   "kbo_db_weight": "10",
   "preinst_induction": "false",
   "max_unif_steps": "256",
   "sine": "none",
}
# `--definitional-cnf` is passed for every defcnf value but `none` (which
# leaves it to E), the default 24 included -- as the RamParILS wrapper does.
DEFCNF_OMIT = "none"


def is_active(name: str, params: Params) -> bool:
   "Whether *name* is active under *params* (the domain's conditions)."
   if name in ("tord_weight", "tord_const", "kbo_lam_weight", "kbo_db_weight"):
      return params.get("tord", DEFAULTS["tord"]) == "KBO6"
   if name == "eq_unfold_limit":
      return params.get("no_eq_unfolding", DEFAULTS["no_eq_unfolding"]) != "1"
   if name in MULTI_ONLY:
      return params.get("unif_mode", DEFAULTS["unif_mode"]) == "multi"
   if name == "prim_enum_mode":
      return params.get("prim_enum_max_depth", DEFAULTS["prim_enum_max_depth"]) != "-1"
   if name.startswith("heur") and name[4:].isdigit():
      return int(params.get("slots", DEFAULTS["slots"])) >= int(name[4:])
   if name == "fifo_tail":
      return int(params.get("slots", DEFAULTS["slots"])) >= 1
   return True


def complete(params: Params) -> Params:
   "*params* with defaults filled in and inactive parameters dropped."
   unknown = set(params) - set(DEFAULTS)
   if unknown:
      raise ValueError(f"unknown parameters: {', '.join(sorted(unknown))}")
   full = dict(DEFAULTS)
   full.update(params)
   return {k: v for (k, v) in full.items() if is_active(k, full)}


def heuristic_term(value: str) -> str:
   "`nb7x2` -> `2*ConjectureRelativeSymbolWeight(...)`."
   name, sep, freq = value.rpartition("x")
   if not sep or name not in CEF_FORMULAS or freq not in CEF_FREQS:
      raise ValueError(f"unknown heuristic value: {value!r}")
   return f"{freq}*{CEF_FORMULAS[name]}"


def _bit(name: str, value: str) -> bool:
   if value not in ("0", "1"):
      raise ValueError(f"{name}: expected 0 or 1, got {value!r}")
   return value == "1"


def build_strategy(params: Params) -> str:
   "Translate a (possibly partial) parameter dict into an E strategy string."
   p = complete(params)
   options = [f"--delete-bad-limit={DELETE_BAD_LIMIT}"]
   for (name, flag) in POSITIVE_FLAGS.items():
      if _bit(name, p[name]):
         options.append(flag)
   for (name, flag) in POSITIVE_FLAGS_TF.items():
      if p[name] == "true":
         options.append(flag)
   for (name, flag) in VALUE_OPTIONS.items():
      if name in p:
         options.append(f"{flag}={p[name]}")
   if p["defcnf"] != DEFCNF_OMIT:
      options.append(f"--definitional-cnf={p['defcnf']}")
   for name in ("fwdemod", "splcl", "tord_const"):
      if name in p and p[name] != DEFAULTS[name]:
         options.append(f"{DIRECT_OPTIONS[name]}={p[name]}")
   if p["simparamod"] != "none":
      options.append(SIMPARAMOD_FLAGS[p["simparamod"]])
   if p["der"] != "none":
      options.append(DER_FLAGS[p["der"]])
   for name in ("neg_ext", "pos_ext", "ext_sup_max_depth", "lift_lambdas", "local_rw",
                "fool_unroll", "ho_order_kind"):
      if p[name] != DEFAULTS[name]:
         options.append(f"{DIRECT_OPTIONS[name]}={p[name]}")
   if p["satcheck"] != "none":
      options.append(f"--satcheck={p['satcheck']} --satcheck-proc-interval={SATCHECK_PROC_INTERVAL}")
   slots = int(p["slots"])
   if not 0 <= slots <= MAX_SLOTS:
      raise ValueError(f"slots must be between 0 and {MAX_SLOTS}, got {slots}")
   if slots:
      cefs = [heuristic_term(p[f"heur{i}"]) for i in range(1, slots + 1)]
      if p["fifo_tail"] == "1":
         cefs.append("1*FIFOWeight(ConstPrio)")
      options.append("--define-heuristic='(%s)'" % ",".join(cefs))
   for (name, flag) in HO_OPTIONS.items():
      if name in p and p[name] != DEFAULTS[name]:
         options.append(f"{flag}={p[name]}")
   if p["sine"] != "none":
      options.append(f"--sine='{SINE_FILTERS[p['sine']]}'")
   return " ".join(options)


class EproverHoRunner(SolverPyRunner):
   """Grackle runner for `eprover-ho` over `EproverHoDomain` (the default domain).

   Runner config: `ebinary` (default `eprover-ho`), `eargs` (E's static args,
   default solverpy's), `memory` in GB (default 4), `timeout` in seconds.
   """

   RESOURCE_KEY = "Processed"

   def __init__(self, config: RunnerConfig = RunnerConfig()):
      from ..trainer.eprover.ho_full import EproverHoDomain
      SolverPyRunner.__init__(self, config)
      self.default_domain(EproverHoDomain)
      self.default("penalty", 1000000)
      self.config["prefix"] = "eprover-ho-"  # type: ignore[typeddict-item]
      binary = self.config.get("ebinary") or DEFAULT_BINARY
      memory = self.config.get("memory", DEFAULT_MEMORY)  # type: ignore[call-overload]
      kwargs: dict[str, Any] = {"binary": binary}
      if self.config.get("eargs"):
         kwargs["static"] = self.config["eargs"]  # type: ignore[typeddict-item]
      assert "timeout" in self.config
      self.setup(E(limit=f"T{self.config['timeout']}-M{memory}", **kwargs))

   def args(self, params: Params) -> str:
      return build_strategy(params)

   def clean(self, params: Params) -> Params | None:
      "Drop inactive parameters and parameters at their default."
      p = complete(params)
      return {k: v for (k, v) in p.items() if v != DEFAULTS[k]}
