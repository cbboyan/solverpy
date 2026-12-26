"""`EproverHoDomain`: the parameter space of `runner.eprover_ho.EproverHoRunner`.

57 parameters (58 with `sine=True`): literal selection, inference and
preprocessing switches, HO extension rules and lambda handling, term ordering,
up to 5 clause-selection heuristic slots over 36 CEFs x 6 frequencies, HO
unification options, and the E 3.6.3 strategy fields (literal comparison,
equational unfolding limit, KBO lambda/de Bruijn weights, induction
preinstantiation, unification steps).  The same space as the RamParILS E-HO
wrapper 0.5.0 with params-ho-v4 (plus `sine`).  Every default is E's own (no flag), so the default
configuration is E with the selection, ordering and CNF setting spelled out.
"""

from typing import Any
from collections.abc import Mapping

from ..domain.grackle import GrackleDomain, Condition
from ...runner import eprover_ho as eh

SEL = [
   "SelectMaxLComplexAvoidAppVar",
   "SelectComplexExceptUniqMaxHorn",
   "PSelectComplexExceptUniqMaxHorn",
   "SelectMaxLComplexAPPNTNp",
   "SelectMaxLComplexAvoidPosPred",
   "SelectNewComplexAHP",
   "SelectComplexG",
   "SelectCQIPrecWNTNp",
   # 0.5.0, from E 3.6.3's own strategies
   "SelectCQArNTEqFirst",
   "PSelectComplexExceptRRHorn",
   "SelectMaxLComplexStronglyAvoidAppVar",
   "SelectCQArNpEqFirst",
   "PSelectSmallestOrientable",
   "SelectVGNonCR",
   "SelectCQArEqFirst",
]

SATCHECK = ["none", "PseudoVar", "FirstConst", "ConjMinMinFreq", "ConjMaxMinFreq",
            "ConjMinMaxFreq", "ConjMaxMaxFreq", "GlobalMax", "GlobalMin"]

PARAMS: dict[str, list[str]] = {
   "sel": SEL,
   "simparamod": ["none", "normal", "oriented"],
   "der": ["none", "std", "strong", "agg", "stragg"],
   "forwardcntxtsr": ["0", "1"],
   "fwdemod": ["0", "1", "2"],
   "defcnf": ["none", "0", "2", "3", "4", "5", "6", "8", "12", "24"],
   "condense": ["0", "1"],
   "presat": ["0", "1"],
   "prefer": ["0", "1"],
   "splaggr": ["0", "1"],
   "srd": ["0", "1"],
   "splcl": ["0", "4", "7"],
   "strong_rw_inst": ["0", "1"],
   "no_eq_unfolding": ["0", "1"],
   "sos_input_types": ["0", "1"],
   "satcheck": SATCHECK,
   "neg_ext": ["off", "max", "all"],
   "pos_ext": ["off", "max", "all"],
   "ext_sup_max_depth": ["-1", "0", "1"],
   "lift_lambdas": ["true", "false"],
   "local_rw": ["false", "true"],
   "fool_unroll": ["true", "false"],
   "inverse_recognition": ["false", "true"],
   "replace_inj_defs": ["false", "true"],
   "ho_order_kind": ["lfho", "lambda"],
   "tord": ["LPO4", "KBO6"],
   "tord_prec": ["invfreq", "invfreqconjmax", "invfreqconstmin", "arity", "invarity",
                 "const_max", "freq", "unary_first", "invfreqhack"],
   "tord_weight": ["invfreqrank", "precrank10", "precrank20", "arity", "aritymax0",
                   "firstmaximal0", "precedence"],
   "tord_const": ["0", "1"],
   "slots": [str(i) for i in range(eh.MAX_SLOTS + 1)],
   **{f"heur{i}": list(eh.HEURISTIC_VALUES) for i in range(1, eh.MAX_SLOTS + 1)},
   "fifo_tail": ["1", "0"],
   "prim_enum_max_depth": ["-1", "0", "1", "2"],
   "prim_enum_mode": ["pragmatic", "full", "neg", "and", "or", "eq", "logsym"],
   "unif_mode": ["single", "multi"],
   "max_unifiers": ["2", "4", "8", "16"],
   "func_proj_limit": ["0", "1", "2"],
   "imit_limit": ["0", "1", "2", "3"],
   "ident_limit": ["0", "1", "2"],
   "elim_limit": ["0", "1"],
   "pattern_oracle": ["true", "false"],
   "fixpoint_oracle": ["true", "false"],
   "elim_leibniz": ["-1", "0", "1", "2"],
   "inst_choice": ["-1", "0", "1"],
   "lambda_to_forall": ["true", "false"],
   "unroll_formulas_only": ["true", "false"],
   "prune_args": ["false", "true"],
   "lit_cmp": ["Normal", "TFOEqMin"],
   "eq_unfold_limit": ["20", "10", "5", "40"],
   "kbo_lam_weight": ["20", "10", "40"],
   "kbo_db_weight": ["10", "5", "20"],
   "preinst_induction": ["false", "true"],
   "max_unif_steps": ["256", "64", "1024"],
}

SINE = ["none"] + list(eh.SINE_FILTERS)


def _conditions() -> list[Condition]:
   slots = [str(i) for i in range(1, eh.MAX_SLOTS + 1)]
   conds: list[Condition] = [
      ("tord_weight", "tord", ["KBO6"]),
      ("tord_const", "tord", ["KBO6"]),
      ("kbo_lam_weight", "tord", ["KBO6"]),
      ("kbo_db_weight", "tord", ["KBO6"]),
      ("eq_unfold_limit", "no_eq_unfolding", ["0"]),
   ]
   for i in range(1, eh.MAX_SLOTS + 1):
      conds.append((f"heur{i}", "slots", slots[i - 1:]))
   conds.append(("fifo_tail", "slots", slots))
   conds.append(("prim_enum_mode", "prim_enum_max_depth", ["0", "1", "2"]))
   for name in eh.MULTI_ONLY:
      conds.append((name, "unif_mode", ["multi"]))
   return conds


# Combinations excluded from the search. `--ho-order-kind=lambda` with
# `--unif-mode=multi` is unsound in E 3.6.3-ho: it refutes satisfiable problems
# (eprover bugs/bug010-lambda-order-unsound-rewrite, there with
# `--no-eq-unfolding` too). Excluded whatever `no_eq_unfolding` is, until fixed.
FORBIDDENS = [
   "{ho_order_kind=lambda, unif_mode=multi}",
]


class EproverHoDomain(GrackleDomain):
   """The E-HO parameter space; `sine=True` adds the `sine` filter parameter."""

   def __init__(self, sine: bool | str = False):
      sine = sine in (True, "True", "true", "1")
      GrackleDomain.__init__(self, sine=sine)
      self._sine = sine

   @property
   def params(self) -> Mapping[str, Any]:
      return dict(PARAMS, sine=SINE) if self._sine else dict(PARAMS)

   @property
   def defaults(self) -> dict[str, str]:
      return {k: eh.DEFAULTS[k] for k in self.params}

   @property
   def conditions(self) -> list[Condition]:
      return _conditions()

   @property
   def forbiddens(self) -> list[str]:
      return list(FORBIDDENS)
