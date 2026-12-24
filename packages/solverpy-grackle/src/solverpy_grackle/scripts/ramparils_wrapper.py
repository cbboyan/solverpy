"""RamParILS target-algorithm wrapper for grackle runners (`grackle-ramparils`).

RamParILS invokes it as

    grackle-ramparils RUNNER_JSON INSTANCE CUTOFF -name value ...
    grackle-ramparils RUNNER_JSON --version

where `RUNNER_JSON` is the grackle runner configuration (with `cls`, the
runner's class path) that `RamparilsTrainer` puts into the scenario's `algo`.
Every evaluation prints exactly one result line

    #%# RamParIls #%# <status>, <runtime>, <quality>[, <runhash>]

`runtime` is the cutoff for an unsolved run (so the `runtime` objective counts
it at the cutoff), `quality` is the runner's own (runtime in ms plus 10, or the
penalty), and `runhash` is present when the solver reported one for a solved
run.  Any failure -- a bad configuration, an invalid solver result, an
exception -- prints an `UNKNOWN` line at the full cutoff and the penalty
instead, never nothing: RamParILS reads a missing line as a crash, and a cheap
fake result would be cached as if it were real.
"""

import sys
import json
import traceback
from importlib import metadata
from typing import Any

from solverpy_grackle.tools import load_class

RESULT = "#%%# RamParIls #%%# %s, %.6f, %s%s"
SUPPORTS = "supports: version runhash"
FAILURE_QUALITY = 10_000_000


def _version_text() -> str:
   try:
      return metadata.version("solverpy-grackle")
   except metadata.PackageNotFoundError:
      return "unknown"


def _runner(conf: dict[str, Any], cutoff: int | None = None) -> Any:
   conf = dict(conf)
   if cutoff is not None:
      conf["timeout"] = cutoff
   conf["direct"] = True
   return load_class(conf["cls"])(config=conf)


def version(conf: dict[str, Any]) -> int:
   print(f"grackle-ramparils {_version_text()}")
   print(f"runner: {conf.get('cls', '?')}")
   runner = _runner(conf)
   text = runner.version()
   if text:
      print(text)
   print(SUPPORTS)
   return 0


def whole_seconds(cutoff: float) -> int:
   seconds = round(cutoff)
   if seconds <= 0 or abs(cutoff - seconds) > 1e-6:
      raise ValueError(f"cutoff must be a positive whole number of seconds, got {cutoff!r}")
   return seconds


def evaluate(conf: dict[str, Any], inst: str, cutoff: float, args: list[str]) -> str:
   "Run one evaluation and return the RamParILS result line."
   penalty = conf.get("penalty", FAILURE_QUALITY)
   runner = None
   try:
      runner = _runner(conf, whole_seconds(cutoff))
      penalty = runner.config.get("penalty", penalty)
      params = runner.parse(list(args))
      params = runner.clean(params)
      params.update(conf.get("fixed", {}))
      if hasattr(runner, "result"):
         result = runner.result(params, inst)
      else:
         res = runner.run(params, inst)
         result = None if res is None else {"quality": res[0], "runtime": res[1], "status": res[2]}
   except Exception:
      traceback.print_exc(file=sys.stderr)
      result = None
   if result is None or runner is None:
      return RESULT % ("UNKNOWN", cutoff, penalty, "")
   status = result["status"]
   if runner.success(status):
      runtime = float(result["runtime"])
      runhash = result.get("runhash")
      rh = f", {runhash:016x}" if isinstance(runhash, int) else ""
   else:
      runtime = cutoff
      rh = ""
   return RESULT % (status, runtime, result["quality"], rh)


def main(argv: list[str] | None = None) -> int:
   argv = sys.argv[1:] if argv is None else argv
   if argv and argv[0] == "--version":
      print(f"grackle-ramparils {_version_text()}")
      print(SUPPORTS)
      return 0
   if len(argv) >= 2 and argv[1] == "--version":
      return version(json.loads(argv[0]))
   if len(argv) < 3:
      print("usage: grackle-ramparils RUNNER_JSON INSTANCE CUTOFF [-name value ...]\n"
            "       grackle-ramparils RUNNER_JSON --version", file=sys.stderr)
      return 2
   conf = json.loads(argv[0])
   inst = argv[1]
   try:
      cutoff = float(argv[2])
   except ValueError:
      print(f"grackle-ramparils: bad cutoff {argv[2]!r}", file=sys.stderr)
      return 2
   print(evaluate(conf, inst, cutoff, argv[3:]))
   return 0


if __name__ == "__main__":
   sys.exit(main())
