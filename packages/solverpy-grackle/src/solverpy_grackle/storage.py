"""Shared cache paths for evaluation and specialization."""

from contextlib import closing
import json
import os
from pathlib import Path
import shutil
import sqlite3

from solverpy.benchmark.db.environment import binary_digest, fingerprint, register
from solverpy.benchmark.path import bids


def description(runner) -> str:
   """Separate incompatible runner settings, domains and solver builds."""
   ignored = {"dir", "direct", "cores", "prefix", "nick", "cls", "premises", "proofs"}
   settings = {k: v for k, v in runner.config.items() if k not in ignored}
   solver = getattr(runner, "_solver", None)
   binary = shutil.which(getattr(solver, "_binary", "") or "")
   if binary:
      stat = os.stat(binary)
      settings["binary_digest"] = binary_digest(binary, stat.st_mtime_ns, stat.st_size)
   settings["runner"] = type(runner).__module__ + "." + type(runner).__qualname__
   if runner._domain:
      settings["params"] = runner.domain.dump()
   return json.dumps(settings, sort_keys=True)


def environment(runner) -> str:
   return fingerprint(description(runner))


def cache_prepare(runner, iteration: str | None = None) -> tuple[str, str]:
   """Register the exact fingerprint input before either cache client runs."""
   data = description(runner)
   key = fingerprint(data)
   directory = Path(bids.dbpath("sqlite"))
   if iteration:
      directory /= Path(iteration).relative_to("training")
   directory.mkdir(parents=True, exist_ok=True)
   path = (directory / f"ramparils-{key}.db").resolve()
   with closing(sqlite3.connect(path, timeout=30)) as conn, conn:
      register(conn, data, str(path))
   return str(path), key


def cache_path(runner, iteration: str | None = None) -> str:
   return cache_prepare(runner, iteration)[0]
