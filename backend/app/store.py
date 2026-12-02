from __future__ import annotations

import json
import sqlite3
import threading
import time
from typing import Any, Optional

from .config import DB_PATH

_lock = threading.Lock()
_conn = sqlite3.connect(DB_PATH, check_same_thread=False)
_conn.execute("CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, created REAL, system TEXT, status TEXT, data TEXT)")
_conn.execute("CREATE TABLE IF NOT EXISTS evaluations (id TEXT PRIMARY KEY, created REAL, status TEXT, data TEXT)")
_conn.commit()


def save_run(rec: dict[str, Any]) -> None:
    with _lock:
        _conn.execute("INSERT OR REPLACE INTO runs VALUES (?,?,?,?,?)",
                      (rec["id"], rec["created"], rec["system"], rec["status"], json.dumps(rec, default=str)))
        _conn.commit()


def get_run(run_id: str) -> Optional[dict[str, Any]]:
    with _lock:
        row = _conn.execute("SELECT data FROM runs WHERE id=?", (run_id,)).fetchone()
    return json.loads(row[0]) if row else None


def list_runs(limit: int = 50) -> list[dict[str, Any]]:
    with _lock:
        rows = _conn.execute("SELECT data FROM runs ORDER BY created DESC LIMIT ?", (limit,)).fetchall()
    out = []
    for (d,) in rows:
        r = json.loads(d)
        out.append({k: r.get(k) for k in ("id", "created", "system", "label", "status", "goal", "application_id", "ground_truth",
                                          "correct", "decision", "metrics", "provider", "model", "simulated", "error")})
    return out


def mark_stale_running() -> None:
    """Runs left 'running' by a previous server process can never finish; mark them failed."""
    with _lock:
        for table in ("runs", "evaluations"):
            rows = _conn.execute(f"SELECT id, data FROM {table} WHERE status IN ('running','queued')").fetchall()
            for rid, d in rows:
                rec = json.loads(d)
                rec["status"], rec["error"] = "failed", "Server restarted before this finished."
                _conn.execute(f"UPDATE {table} SET status='failed', data=? WHERE id=?", (json.dumps(rec, default=str), rid))
        _conn.commit()


def save_eval(rec: dict[str, Any]) -> None:
    with _lock:
        _conn.execute("INSERT OR REPLACE INTO evaluations VALUES (?,?,?,?)",
                      (rec["id"], rec["created"], rec["status"], json.dumps(rec, default=str)))
        _conn.commit()


def get_eval(eval_id: str) -> Optional[dict[str, Any]]:
    with _lock:
        row = _conn.execute("SELECT data FROM evaluations WHERE id=?", (eval_id,)).fetchone()
    return json.loads(row[0]) if row else None


def list_evals(limit: int = 30) -> list[dict[str, Any]]:
    with _lock:
        rows = _conn.execute("SELECT data FROM evaluations ORDER BY created DESC LIMIT ?", (limit,)).fetchall()
    out = []
    for (d,) in rows:
        r = json.loads(d)
        out.append({k: r.get(k) for k in ("id", "created", "status", "config", "progress", "provider", "model", "simulated", "error")})
    return out


def counts() -> dict[str, int]:
    with _lock:
        r = _conn.execute("SELECT COUNT(*) FROM runs").fetchone()[0]
        e = _conn.execute("SELECT COUNT(*) FROM evaluations").fetchone()[0]
    return {"runs": r, "evaluations": e}


def now() -> float:
    return time.time()
