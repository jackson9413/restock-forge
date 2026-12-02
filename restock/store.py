"""SQLite run log for restock-forge."""

from __future__ import annotations

import contextlib
import json
import os
import sqlite3
from datetime import datetime
from typing import Any, Dict, List, Optional

DEFAULT_DB = os.environ.get(
    "RESTOCK_FORGE_DB",
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "runs.db"),
)

SCHEMA = """CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    business TEXT,
    profile TEXT,
    score REAL,
    verdict TEXT,
    item_count INTEGER,
    order_lines INTEGER,
    spend REAL,
    payload TEXT,
    rating INTEGER,
    notes TEXT
)"""


def _connect(db_path: str = DEFAULT_DB) -> sqlite3.Connection:
    folder = os.path.dirname(os.path.abspath(db_path))
    if folder and not os.path.isdir(folder):
        os.makedirs(folder, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: str = DEFAULT_DB) -> None:
    with contextlib.closing(_connect(db_path)) as conn:
        conn.execute(SCHEMA)
        conn.commit()


def save_run(result: Dict[str, Any], db_path: str = DEFAULT_DB) -> int:
    init_db(db_path)
    s = result["settings"]
    sc = result["scorecard"]
    with contextlib.closing(_connect(db_path)) as conn:
        cur = conn.execute(
            """INSERT INTO runs
               (created_at, business, profile, score, verdict, item_count,
                order_lines, spend, payload)
               VALUES (?,?,?,?,?,?,?,?,?)""",
            (
                result.get("generated_at") or datetime.now().isoformat(timespec="seconds"),
                s.get("business_name"),
                result.get("profile"),
                sc.get("overall"),
                sc.get("verdict"),
                result.get("item_count"),
                result.get("order_line_count"),
                (result.get("budget") or {}).get("allocated_cost"),
                json.dumps(result, default=str),
            ),
        )
        conn.commit()
        return int(cur.lastrowid)


def list_runs(limit: int = 25, db_path: str = DEFAULT_DB) -> List[Dict[str, Any]]:
    init_db(db_path)
    with contextlib.closing(_connect(db_path)) as conn:
        rows = conn.execute(
            """SELECT id, created_at, business, profile, score, verdict,
                      item_count, order_lines, spend, rating, notes
               FROM runs ORDER BY id DESC LIMIT ?""", (int(limit),)).fetchall()
        return [dict(r) for r in rows]


def get_run(run_id: int, db_path: str = DEFAULT_DB) -> Optional[Dict[str, Any]]:
    init_db(db_path)
    with contextlib.closing(_connect(db_path)) as conn:
        row = conn.execute("SELECT * FROM runs WHERE id = ?", (int(run_id),)).fetchone()
        if row is None:
            return None
        data = dict(row)
        try:
            data["result"] = json.loads(data.pop("payload") or "{}")
        except (ValueError, TypeError):
            data["result"] = {}
            data.pop("payload", None)
        return data


def rate_run(run_id: int, rating: Optional[int] = None, notes: Optional[str] = None,
             db_path: str = DEFAULT_DB) -> bool:
    init_db(db_path)
    with contextlib.closing(_connect(db_path)) as conn:
        if rating is not None:
            rating = max(1, min(5, int(rating)))
            conn.execute("UPDATE runs SET rating = ? WHERE id = ?", (rating, int(run_id)))
        if notes is not None:
            conn.execute("UPDATE runs SET notes = ? WHERE id = ?", (notes, int(run_id)))
        conn.commit()
        return True
