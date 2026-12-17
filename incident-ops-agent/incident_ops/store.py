"""SQLite-backed audit and approval state machine for local simulation."""
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

class DecisionConflict(Exception):
    """A decision is incompatible with the persisted state."""

def _now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")

class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as conn, conn:
            conn.execute("CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, report TEXT NOT NULL, created_at TEXT NOT NULL)")

    def _connect(self):
        return sqlite3.connect(self.path, timeout=5)

    def create(self, report):
        ident, created = str(uuid4()), _now()
        row = {**report, "id": ident, "created_at": created,
               "audit": [{"event": "triage_completed", "state": report["state"], "at": created}]}
        with closing(self._connect()) as conn, conn:
            conn.execute("INSERT INTO runs VALUES (?, ?, ?)", (ident, json.dumps(row), created))
        return row

    def get(self, ident):
        with closing(self._connect()) as conn:
            result = conn.execute("SELECT report FROM runs WHERE id = ?", (ident,)).fetchone()
        if result is None:
            raise KeyError(ident)
        return json.loads(result[0])

    def recent(self, limit=10):
        with closing(self._connect()) as conn:
            results = conn.execute("SELECT report FROM runs ORDER BY created_at DESC LIMIT ?", (max(1, min(limit, 50)),)).fetchall()
        return [json.loads(row[0]) for row in results]

    def decide(self, ident, decision):
        if decision not in {"approve", "reject"}:
            raise ValueError("Decision must be approve or reject")
        target = "simulated" if decision == "approve" else "rejected"
        with closing(self._connect()) as conn, conn:
            # Serialize state transitions across processes. A repeated click does not replay an action.
            conn.execute("BEGIN IMMEDIATE")
            result = conn.execute("SELECT report FROM runs WHERE id = ?", (ident,)).fetchone()
            if result is None:
                raise KeyError(ident)
            report = json.loads(result[0])
            if report["state"] == target:
                return report
            if report["state"] != "awaiting_approval" or not report["proposal"]:
                raise DecisionConflict("This run has no pending proposal or has already been decided.")
            report["state"] = target
            if target == "simulated":
                report["simulation"] = {"action": report["proposal"]["action"], "dry_run": True,
                    "message": "Simulation recorded. No production system or external service was changed."}
            report["audit"].append({"event": "human_" + decision, "state": target, "at": _now()})
            conn.execute("UPDATE runs SET report = ? WHERE id = ?", (json.dumps(report), ident))
        return report
