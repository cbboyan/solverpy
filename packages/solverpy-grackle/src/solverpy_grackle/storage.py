"""Shared cache paths for evaluation and specialization."""

from contextlib import closing
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3

from solverpy.benchmark.path import bids


@lru_cache
def binary_digest(binary: str, mtime: int, size: int) -> str:
   with open(binary, "rb") as stream:
      digest = hashlib.sha256()
      for chunk in iter(lambda: stream.read(1024 * 1024), b""):
         digest.update(chunk)
      return digest.hexdigest()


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


def fingerprint(data: str) -> str:
   return hashlib.sha256(data.encode()).hexdigest()[:20]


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
      conn.execute("""
         CREATE TABLE IF NOT EXISTS environment(
            id INTEGER PRIMARY KEY CHECK(id=1),
            fingerprint TEXT NOT NULL,
            description TEXT NOT NULL
         )
      """)
      conn.execute("INSERT OR IGNORE INTO environment VALUES (1, ?, ?)", (key, data))
      row = conn.execute("SELECT fingerprint, description FROM environment WHERE id=1").fetchone()
      if row != (key, data):
         raise ValueError(f"Environment mismatch in {path}")
   return str(path), key


def cache_path(runner, iteration: str | None = None) -> str:
   return cache_prepare(runner, iteration)[0]
