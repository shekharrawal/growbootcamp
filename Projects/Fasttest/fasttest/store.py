"""MySQL storage for run records."""
import json
from contextlib import contextmanager

import pymysql

import settings


def _connect():
    return pymysql.connect(
        host=settings.DB_HOST, port=settings.DB_PORT,
        user=settings.DB_USER, password=settings.DB_PASSWORD,
        database=settings.DB_NAME, charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor, autocommit=True,
    )


@contextmanager
def _cursor():
    db = _connect()
    try:
        with db.cursor() as cur:
            yield cur
    finally:
        db.close()


def init():
    with _cursor() as cur:
        cur.execute(
            """CREATE TABLE IF NOT EXISTS runs (
                id VARCHAR(40) NOT NULL PRIMARY KEY,
                started DATETIME NOT NULL,
                status VARCHAR(20) NOT NULL,
                targets JSON NOT NULL,
                returncode INT NULL,
                duration DOUBLE NOT NULL DEFAULT 0,
                passed INT NOT NULL DEFAULT 0,
                failed INT NOT NULL DEFAULT 0,
                skipped INT NOT NULL DEFAULT 0,
                report TINYINT(1) NOT NULL DEFAULT 0
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"""
        )
        try:  # added in Phase 2
            cur.execute("ALTER TABLE runs ADD COLUMN options JSON NULL")
        except pymysql.err.OperationalError as exc:
            if exc.args[0] != 1060:  # 1060 = column already exists
                raise
        # A run still marked "running" at startup lost its dashboard: it was interrupted.
        cur.execute("UPDATE runs SET status = 'interrupted' WHERE status = 'running'")


def create_run(run_id, targets, started, options):
    with _cursor() as cur:
        cur.execute(
            "INSERT INTO runs (id, started, status, targets, options) VALUES (%s, %s, 'running', %s, %s)",
            (run_id, started, json.dumps(targets), json.dumps(options)),
        )


def finish_run(run_id, status, returncode, duration, passed, failed, skipped, report):
    with _cursor() as cur:
        cur.execute(
            """UPDATE runs SET status=%s, returncode=%s, duration=%s, passed=%s,
               failed=%s, skipped=%s, report=%s WHERE id=%s""",
            (status, returncode, duration, passed, failed, skipped, int(report), run_id),
        )


def delete_run(run_id):
    with _cursor() as cur:
        cur.execute("DELETE FROM runs WHERE id = %s", (run_id,))


def list_runs():
    """Newest first. Keys match what the templates use (run_id, targets, report, ...)."""
    with _cursor() as cur:
        cur.execute("SELECT * FROM runs ORDER BY id DESC")
        rows = cur.fetchall()
    return [
        {
            **r,
            "run_id": r["id"],
            "targets": json.loads(r["targets"]),
            "options": json.loads(r["options"]) if r["options"] else {},
            "report": bool(r["report"]),
        }
        for r in rows
    ]


def stats():
    runs = list_runs()
    recent = runs[:10]
    passed = sum(r["passed"] for r in recent)
    failed = sum(r["failed"] for r in recent)
    trend = []
    for r in reversed(recent):  # oldest to newest, left to right
        total = r["passed"] + r["failed"]
        pct = round(100 * r["passed"] / total) if total else 0
        trend.append({"run_id": r["run_id"], "status": r["status"], "pct": pct})
    return {
        "latest": runs[0] if runs else None,
        "total_runs": len(runs),
        "pass_rate": round(100 * passed / (passed + failed)) if passed + failed else None,
        "trend": trend,
    }