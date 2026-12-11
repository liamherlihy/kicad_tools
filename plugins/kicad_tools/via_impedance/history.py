"""Append-only per-board calculation history stored in SQLite."""

from contextlib import closing
from datetime import datetime, timezone
import json
import sqlite3


def append(path, record):
    via_key = ",".join(sorted(via["uuid"] for via in record["vias"]))
    with closing(sqlite3.connect(path)) as connection, connection:
        connection.execute("BEGIN IMMEDIATE")
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        if version == 0:
            connection.execute("""CREATE TABLE analyses (
                id INTEGER PRIMARY KEY, via_key TEXT NOT NULL,
                calculated_at_utc TEXT NOT NULL, inputs_and_result TEXT NOT NULL
            )""")
            connection.execute("CREATE INDEX analyses_by_via ON analyses(via_key, id)")
            connection.execute("PRAGMA user_version = 1")
        elif version != 1:
            raise ValueError(f"Unsupported via history version {version}.")
        connection.execute(
            "INSERT INTO analyses (via_key, calculated_at_utc, inputs_and_result) VALUES (?, ?, ?)",
            (via_key, datetime.now(timezone.utc).isoformat(), json.dumps(record, allow_nan=False)),
        )


def latest(path):
    if not path.exists():
        return []
    with closing(sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)) as connection:
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        if version != 1:
            raise ValueError(f"Unsupported via history version {version}.")
        rows = connection.execute("""SELECT inputs_and_result FROM analyses
            WHERE id IN (SELECT MAX(id) FROM analyses GROUP BY via_key)
            ORDER BY id DESC""")
        return [json.loads(payload) for (payload,) in rows]
