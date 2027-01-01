"""RamParILS result cache. Use one file per compatible solver and domain."""

import json
import os
import sqlite3
from typing import Any, TYPE_CHECKING

from ..environment import register
from ..provider import Provider
from ...path import bids, sids

if TYPE_CHECKING:
   from ....task.solvertask import SolverTask

SCHEMA = """
CREATE TABLE IF NOT EXISTS instances(id INTEGER PRIMARY KEY, path TEXT UNIQUE NOT NULL);
CREATE TABLE IF NOT EXISTS statuses(id INTEGER PRIMARY KEY, status TEXT UNIQUE NOT NULL);
INSERT OR IGNORE INTO statuses VALUES(0, 'UNKNOWN');
CREATE TABLE IF NOT EXISTS strategies(hash INTEGER PRIMARY KEY, config TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS results(
   strategy_hash INTEGER NOT NULL, instance_id INTEGER NOT NULL,
   runtime REAL NOT NULL, quality REAL NOT NULL, status_id INTEGER NOT NULL DEFAULT 0,
   cutoff REAL NOT NULL, runhash INTEGER,
   outcome TEXT CHECK(outcome IN ('solved', 'failed', 'timeout')),
   PRIMARY KEY(strategy_hash, instance_id)
);
CREATE TABLE IF NOT EXISTS sids(
   sid TEXT PRIMARY KEY, strategy_hash INTEGER NOT NULL REFERENCES strategies(hash)
);
CREATE TABLE IF NOT EXISTS stats(
   strategy_hash INTEGER NOT NULL, instance_id INTEGER NOT NULL,
   stats_json TEXT NOT NULL,
   PRIMARY KEY(strategy_hash, instance_id),
   FOREIGN KEY(strategy_hash, instance_id)
      REFERENCES results(strategy_hash, instance_id) ON DELETE CASCADE
) WITHOUT ROWID;
"""

# RamParILS uses INSERT OR REPLACE, which can skip DELETE triggers.
for event, ref in (("INSERT", "NEW"), ("UPDATE", "OLD"), ("DELETE", "OLD")):
   SCHEMA += f"""
CREATE TRIGGER IF NOT EXISTS invalidate_stats_{event}
AFTER {event} ON results BEGIN
   DELETE FROM stats WHERE strategy_hash={ref}.strategy_hash AND instance_id={ref}.instance_id;
END;
"""

COLUMNS = {"status", "runtime", "quality", "runhash", "outcome", "limit"}


def strategy(sid: str) -> dict[str, str]:
   """Identify an ordinary SID by its expanded command-line options."""
   return {"$solverpy": sids.resolve(sid, sids.load(sid))}


def config_hash(active: dict[str, str]) -> str:
   """RamParILS FNV-1a 64 over sorted compact UTF-8 JSON string pairs."""
   data = json.dumps(active, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
   value = 0xcbf29ce484222325
   for byte in data.encode("utf-8"):
      value = ((value ^ byte) * 0x100000001b3) & 0xffffffffffffffff
   return f"{value:016x}"


def signed(value: int) -> int:
   """Store a Rust u64 in a SQLite signed INTEGER."""
   return value if value < 2**63 else value - 2**64


def instance(bid: str, problem: str) -> str:
   root = os.getenv("SOLVERPY_BENCHMARKS", ".")
   return os.path.relpath(bids.path(bid, problem), root)


class Sqlite(Provider):
   """Share an active configuration with RamParILS, independent of SID prefix.

   Supply the active assignment for writes. Without it, resolve a registered
   strategy by its 16-digit suffix or hash the expanded SID file.
   Only explicit outcomes are reusable.
   Without a quality plugin use the E/SMT example wrappers' costs, zero
   for success and ten million for failure.
   """

   def __init__(self, bid: str, sid: str, limit: str, *,
                filename: str = "ramparils.db", config: dict[str, str] | None = None,
                required: tuple[str, ...] = (), environment: str | None = None):
      super().__init__(bid, sid, limit, caching=True)
      self.filename = os.path.join(bids.dbpath("sqlite"), filename)
      self.required = required
      self.environment = environment
      key = config_hash(config) if config is not None else sid[-16:]
      if len(key) != 16 or any(c not in "0123456789abcdef" for c in key):
         config = strategy(sid)
         key = config_hash(config)
      self.config = config
      self.key = signed(int(key, 16))
      self._conn: sqlite3.Connection | None = None
      self._hits: set[str] = set()

   def connect(self) -> sqlite3.Connection:
      if self._conn is not None:
         return self._conn
      os.makedirs(os.path.dirname(self.filename), exist_ok=True)
      conn = sqlite3.connect(self.filename, timeout=30)
      try:
         conn.execute("PRAGMA journal_mode=WAL")
         conn.executescript(SCHEMA)
         fields = {r[1] for r in conn.execute("PRAGMA table_info(results)")}
         if not {"cutoff", "status_id"} <= fields:
            raise ValueError("Incompatible RamParILS result schema")
         for name, kind in (("runhash", "INTEGER"), ("outcome", "TEXT")):
            if name not in fields:
               conn.execute(f"ALTER TABLE results ADD COLUMN {name} {kind}")
         if self.environment is not None:
            register(conn, self.environment, self.filename)
         lookup = "SELECT config FROM strategies WHERE hash=?"
         if self.config is None and not conn.execute(lookup, (self.key,)).fetchone():
            self.config = strategy(self.sid)
            self.key = signed(int(config_hash(self.config), 16))
         if self.config is not None:
            conn.execute("INSERT OR IGNORE INTO strategies(hash, config) VALUES (?,?)",
                         (self.key, json.dumps(self.config, sort_keys=True)))
            row = conn.execute(lookup, (self.key,)).fetchone()
            if json.loads(row[0]) != self.config:
               raise ValueError(f"Configuration mismatch for {self.sid}")
         conn.execute("""
            INSERT INTO sids(sid, strategy_hash) VALUES (?, ?)
            ON CONFLICT(sid) DO UPDATE SET strategy_hash=excluded.strategy_hash
            WHERE sids.strategy_hash != excluded.strategy_hash
         """, (self.sid, self.key))
         conn.commit()
      except Exception:
         conn.close()
         raise
      self._conn = conn
      return conn

   def query(self, task: "SolverTask") -> dict[str, Any] | None:
      row = self.connect().execute("""
         SELECT s.status, r.runtime, r.quality, r.runhash, r.outcome, r.cutoff, t.stats_json
         FROM results r JOIN instances i ON i.id=r.instance_id
         JOIN statuses s ON s.id=r.status_id
         LEFT JOIN stats t ON t.strategy_hash=r.strategy_hash AND t.instance_id=r.instance_id
         WHERE r.strategy_hash=? AND i.path=?
      """, (self.key, instance(self.bid, task.problem))).fetchone()
      if not row:
         return None
      status, runtime, quality, runhash, outcome, cutoff, stats = row
      if not outcome or cutoff != (task.solver.limits.timeout or 0):
         return None
      result = dict(status=status, runtime=runtime, quality=quality,
                    outcome=outcome, limit=self.limit)
      if stats:
         result.update(json.loads(stats))
      if runhash is not None:
         result["runhash"] = runhash % 2**64
      if not task.solver.valid(result) or not all(k in result for k in self.required):
         return None
      self._hits.add(task.problem)
      return result

   def cached(self, task: "SolverTask", result: dict[str, Any]) -> None:
      if task.problem not in self._hits:
         self._write(task, result, fresh=False)
      self._hits.discard(task.problem)

   def store(self, task: "SolverTask", result: dict[str, Any]) -> None:
      self._write(task, result, fresh=True)

   def _write(self, task: "SolverTask", result: dict[str, Any], fresh: bool) -> None:
      cutoff = task.solver.limits.timeout or 0
      if ((not cutoff and self.environment is None) or not task.solver.valid(result) or result.get("simulated")
            or result.get("limit") != self.limit):
         return
      status = result["status"]
      outcome = result.get("outcome") or task.solver.outcome(status)
      quality = result.get("quality", 0.0 if outcome == "solved" else 10_000_000.0)
      runhash = result.get("runhash") if outcome == "solved" else None
      problem = instance(self.bid, task.problem)
      conn = self.connect()
      conn.execute("INSERT OR IGNORE INTO instances(path) VALUES (?)", (problem,))
      conn.execute("INSERT OR IGNORE INTO statuses(status) VALUES (?)", (status,))
      cursor = conn.execute("""
         INSERT INTO results(strategy_hash,instance_id,runtime,quality,status_id,cutoff,runhash,outcome)
         VALUES (?,(SELECT id FROM instances WHERE path=?),?,?,
                 (SELECT id FROM statuses WHERE status=?),?,?,?)
         ON CONFLICT(strategy_hash,instance_id) DO UPDATE SET
            runtime=excluded.runtime, quality=excluded.quality, status_id=excluded.status_id,
            cutoff=excluded.cutoff, runhash=excluded.runhash, outcome=excluded.outcome
         WHERE (? AND excluded.cutoff=results.cutoff) OR results.outcome IS NULL OR
            (results.outcome='timeout' AND
               (excluded.outcome!='timeout' OR excluded.cutoff>results.cutoff)) OR
            (results.outcome='failed' AND excluded.cutoff>results.cutoff AND
               results.status_id IN (SELECT id FROM statuses WHERE lower(status)='unknown'))
      """, (self.key, problem, result["runtime"], quality, status, cutoff,
            signed(runhash) if runhash is not None else None, outcome, fresh))

      if not cursor.rowcount:
         return
      extra = {k: v for k, v in result.items() if k not in COLUMNS}
      if extra:
         payload = json.dumps(extra, separators=(",", ":"))
         conn.execute("""
            INSERT INTO stats(strategy_hash,instance_id,stats_json)
            VALUES (?,(SELECT id FROM instances WHERE path=?),?)
         """, (self.key, problem, payload))

   def commit(self) -> None:
      if self._conn is not None:
         self._conn.commit()

   def close(self) -> None:
      if self._conn is not None:
         self._conn.close()
         self._conn = None
