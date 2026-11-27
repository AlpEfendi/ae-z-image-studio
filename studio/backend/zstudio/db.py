"""SQLite storage (stdlib). One connection per call; WAL mode so the UI never blocks on the worker."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from contextlib import contextmanager

from .config import DB_PATH

_lock = threading.RLock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS images (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  folder TEXT NOT NULL UNIQUE,
  title TEXT,
  prompt TEXT NOT NULL DEFAULT '',
  width INTEGER, height INTEGER, seed INTEGER,
  vae_mode TEXT, seconds REAL,
  created_at REAL,
  file_size INTEGER,
  favorite INTEGER NOT NULL DEFAULT 0,
  model TEXT,
  run_json TEXT,
  source TEXT NOT NULL DEFAULT 'import',
  job_id INTEGER
);
CREATE INDEX IF NOT EXISTS idx_images_created ON images(created_at);
CREATE TABLE IF NOT EXISTS jobs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  batch_id TEXT,
  kind TEXT NOT NULL DEFAULT 'generate',
  status TEXT NOT NULL,
  position REAL NOT NULL,
  params TEXT NOT NULL,
  created_at REAL, started_at REAL, finished_at REAL,
  seconds REAL,
  error TEXT,
  output_folder TEXT,
  image_id INTEGER
);
CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status);
CREATE TABLE IF NOT EXISTS prompts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT NOT NULL,
  text TEXT NOT NULL,
  category TEXT NOT NULL DEFAULT 'custom',
  favorite INTEGER NOT NULL DEFAULT 0,
  builtin INTEGER NOT NULL DEFAULT 0,
  created_at REAL, updated_at REAL
);
CREATE TABLE IF NOT EXISTS benchmarks (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  job_id INTEGER,
  created_at REAL,
  width INTEGER, height INTEGER, seed INTEGER,
  prompt TEXT,
  config TEXT,
  engine TEXT,
  status TEXT,
  seconds REAL,
  stages TEXT,
  image_id INTEGER
);
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT);
"""


def _connect() -> sqlite3.Connection:
    con = sqlite3.connect(str(DB_PATH), timeout=30, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA foreign_keys=ON")
    return con


@contextmanager
def tx():
    with _lock:
        con = _connect()
        try:
            yield con
            con.commit()
        except Exception:
            con.rollback()
            raise
        finally:
            con.close()


def init() -> None:
    with tx() as c:
        c.executescript(SCHEMA)


def rows(sql: str, args=()) -> list[dict]:
    with tx() as c:
        return [dict(r) for r in c.execute(sql, args).fetchall()]


def one(sql: str, args=()):
    with tx() as c:
        r = c.execute(sql, args).fetchone()
        return dict(r) if r else None


def execute(sql: str, args=()) -> int:
    with tx() as c:
        cur = c.execute(sql, args)
        return cur.lastrowid


def meta_get(k: str, default=None):
    r = one("SELECT v FROM meta WHERE k=?", (k,))
    return json.loads(r["v"]) if r else default


def meta_set(k: str, v) -> None:
    execute("INSERT INTO meta(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, json.dumps(v)))


def now() -> float:
    return time.time()
