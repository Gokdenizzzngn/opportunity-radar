"""SQLite store: remembers which jobs were already assessed so each run only pays for new ones."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    key TEXT PRIMARY KEY,
    first_seen TEXT NOT NULL,
    job_json TEXT NOT NULL,
    assessment_json TEXT
)
"""


class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.execute(SCHEMA)

    def is_known(self, key: str) -> bool:
        return self.db.execute("SELECT 1 FROM jobs WHERE key=?", (key,)).fetchone() is not None

    def save(self, key: str, job: dict, assessment: dict | None) -> None:
        self.db.execute(
            "INSERT OR REPLACE INTO jobs VALUES (?,?,?,?)",
            (key, datetime.now(timezone.utc).isoformat(), json.dumps(job),
             json.dumps(assessment) if assessment else None),
        )
        self.db.commit()

    def recent(self, since_iso: str) -> list[tuple[dict, dict]]:
        rows = self.db.execute(
            "SELECT job_json, assessment_json FROM jobs "
            "WHERE first_seen >= ? AND assessment_json IS NOT NULL", (since_iso,),
        ).fetchall()
        return [(json.loads(j), json.loads(a)) for j, a in rows]
