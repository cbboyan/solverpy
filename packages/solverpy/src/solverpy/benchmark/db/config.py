"""Ordered provider selection for YAML evaluations."""

import json
import shutil
from typing import TYPE_CHECKING
from pathlib import Path

from ...solver.object import SolverPyObj
from .db import DB
from .environment import binary_digest, fingerprint
from .providers.jsons import Jsons
from .providers.solved import Solved
from .providers.sqlite import Sqlite, config_hash, strategy
from .providers.status import Status

if TYPE_CHECKING:
   from ...solver.solverpy import SolverPy

PROVIDERS = {"json": Jsons, "sqlite": Sqlite, "solved": Solved, "status": Status}


def description(solver: "SolverPy") -> str:
   settings = dict(solver=solver.represent(), limit=solver.limits.limit,
                   command=getattr(solver, "_cmd", None))
   binary = shutil.which(getattr(solver, "_binary", "") or "")
   if binary:
      stat = Path(binary).stat()
      settings["binary_digest"] = binary_digest(binary, stat.st_mtime_ns, stat.st_size)
   return json.dumps(settings, sort_keys=True)


class ProviderConfig(SolverPyObj):
   """Validate the YAML list once and create providers scoped to each job."""

   def __init__(self, providers, delfix=None):
      if not isinstance(providers, list) or not providers:
         raise ValueError("db must be a non-empty list of providers")
      super().__init__(providers=providers)
      self.options = {}
      for entry in providers:
         if isinstance(entry, str):
            entry = {entry: {}}
         if not isinstance(entry, dict) or len(entry) != 1:
            raise ValueError(f"Expected a single db provider, got {entry!r}")
         name, opts = next(iter(entry.items()))
         if name not in PROVIDERS or name in self.options:
            raise ValueError(f"Unknown or duplicate db provider: {name}")
         allowed = {"filename"} if name == "sqlite" else set()
         if not isinstance(opts, dict) or opts.keys() - allowed:
            raise ValueError(f"Invalid options for db provider {name}: {opts!r}")
         if "filename" in opts:
            path = opts["filename"]
            if (not isinstance(path, str) or not Path(path).name
                  or Path(path).is_absolute() or ".." in Path(path).parts):
               raise ValueError("sqlite filename must be a relative path under sqlite/")
         self.options[name] = dict(opts)
      self.delfix = delfix

   def open(self, solver: "SolverPy", sid: str) -> DB:
      options = {name: dict(opts) for name, opts in self.options.items()}
      if "sqlite" in options:
         data = description(solver)
         key = fingerprint(data)
         config = strategy(sid)
         options["sqlite"].setdefault("filename", f"solverpy-{key}.db")
         options["sqlite"].update(config=config, environment=data)
         if "json" in options:
            # Backfill both caches and reject hits after a SID file changes.
            options["json"].update(caching=True, environment=f"{key}-{config_hash(config)}")
      for name in ("solved", "status"):
         if name in options:
            options[name]["delfix"] = self.delfix
      return DB([PROVIDERS[name].Maker(**opts) for name, opts in options.items()])
