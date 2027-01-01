"""Identify and validate the solver environment for a SQLite file."""

from functools import lru_cache
import hashlib
import sqlite3


@lru_cache
def binary_digest(binary: str, mtime: int, size: int) -> str:
   with open(binary, "rb") as stream:
      digest = hashlib.sha256()
      for chunk in iter(lambda: stream.read(1024 * 1024), b""):
         digest.update(chunk)
      return digest.hexdigest()


def fingerprint(data: str) -> str:
   return hashlib.sha256(data.encode()).hexdigest()[:20]


def register(conn: sqlite3.Connection, data: str, path: str) -> None:
   key = fingerprint(data)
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
