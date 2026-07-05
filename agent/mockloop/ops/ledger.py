"""Append-only ledger of AI business decisions.

Every ops agent records what it decided, why, and what happened when the
decision executed. This turns "AI runs the business" from a claim into an
audit trail: surfaced (redacted) at /ops/ledger, exported in full for the
XPRIZE evidence package.
"""

import json
import time

from mockloop.auth import _db


def init_db() -> None:
    with _db() as db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS ops_ledger ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, "
            "agent TEXT NOT NULL, decision_type TEXT NOT NULL, "
            "subject TEXT, model TEXT, context TEXT, "
            "decision TEXT NOT NULL, rationale TEXT, "
            "status TEXT NOT NULL DEFAULT 'decided', result TEXT)"
        )


def record(
    agent: str,
    decision_type: str,
    decision: dict,
    *,
    rationale: str = "",
    subject: str | None = None,
    model: str | None = None,
    context: str | None = None,
) -> int:
    with _db() as db:
        cur = db.execute(
            "INSERT INTO ops_ledger "
            "(ts, agent, decision_type, subject, model, context, decision, rationale) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                time.time(),
                agent,
                decision_type,
                subject,
                model,
                context,
                json.dumps(decision),
                rationale,
            ),
        )
        return cur.lastrowid


def mark(entry_id: int, status: str, result: str = "") -> None:
    with _db() as db:
        db.execute(
            "UPDATE ops_ledger SET status = ?, result = ? WHERE id = ?",
            (status, result, entry_id),
        )


def recent(limit: int = 50, *, redacted: bool = True) -> list[dict]:
    """Latest decisions, newest first. Redacted drops customer context and
    decision payloads (which may embed emails) — safe for the public page."""
    with _db() as db:
        rows = db.execute(
            "SELECT * FROM ops_ledger ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    entries = []
    for row in rows:
        e = dict(row)
        e["decision"] = json.loads(e["decision"])
        if redacted:
            e.pop("context", None)
            e.pop("subject", None)
            e["decision"] = {"summary": e["decision"].get("summary", "")}
        entries.append(e)
    return entries


def stats() -> dict:
    with _db() as db:
        total = db.execute("SELECT COUNT(*) c FROM ops_ledger").fetchone()["c"]
        by_agent = db.execute(
            "SELECT agent, COUNT(*) c FROM ops_ledger GROUP BY agent"
        ).fetchall()
        executed = db.execute(
            "SELECT COUNT(*) c FROM ops_ledger WHERE status = 'executed'"
        ).fetchone()["c"]
    return {
        "decisions": total,
        "executed": executed,
        "by_agent": {r["agent"]: r["c"] for r in by_agent},
    }
