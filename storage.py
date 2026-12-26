"""Persist a completed fixture day. Only the dedicated demo schema is touched."""

import os
from pathlib import Path
from uuid import uuid4

import psycopg
from fixtures import TEAM, WAIT
from psycopg.types.json import Jsonb
from pymongo import MongoClient

DB = Path(__file__).parent / "db"


def connect():
    return psycopg.connect(
        os.getenv("PG_DSN", "postgresql://demo:demo@127.0.0.1:5438/visits")
    )


def mongo():
    return MongoClient(
        os.getenv("MONGO_URI", "mongodb://127.0.0.1:27018"),
        serverSelectionTimeoutMS=4000,
    )


def flush(pg, collection):
    for key, doc in pg.execute(
        "SELECT id,payload FROM visitline.audit_outbox FOR UPDATE"
    ).fetchall():
        collection.replace_one({"_id": key}, doc, upsert=True)
        pg.execute("DELETE FROM visitline.audit_outbox WHERE id=%s", (key,))


def save(result, day):
    run = str(uuid4())
    with connect() as pg:
        pg.execute((DB / "schema.sql").read_text())
        pg.execute("SELECT pg_advisory_xact_lock(24831)")
        pg.execute("DELETE FROM schedule WHERE day=%s", (day,))
        for tech in TEAM:
            pg.execute(
                "INSERT INTO technicians VALUES (%s) ON CONFLICT DO NOTHING", (tech,)
            )

        def visit(i, name, tech, hour, status, dnc=False):
            pg.execute(
                """INSERT INTO customers VALUES (%s,%s,%s) ON CONFLICT(id)
                DO UPDATE SET do_not_call=customers.do_not_call OR excluded.do_not_call""",
                (i, name, dnc),
            )
            pg.execute(
                """INSERT INTO visits VALUES (%s,%s,%s,%s,%s) ON CONFLICT(day,customer)
                DO UPDATE SET outcome=excluded.outcome,original_tech=excluded.original_tech,
                original_hour=excluded.original_hour""",
                (day, i, tech, hour, status),
            )

        def enqueue(i, doc):
            key = f"{run}:{i}"
            payload = {"_id": key, "run": run, "day": str(day), **doc}
            pg.execute("INSERT INTO audit_outbox VALUES (%s,%s)", (key, Jsonb(payload)))

        for rec in result["records"]:
            c, d = rec["call"], rec["decision"]
            visit(c["id"], c["name"], c["tech"], c["hour"], d["status"], d["opt_out"])
            pg.execute(
                "INSERT INTO call_responses VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    run,
                    day,
                    c["id"],
                    c["key"],
                    c["reply"],
                    c["question"],
                    d["status"],
                    d["reason"],
                ),
            )
            enqueue(c["id"], rec)
        for rank, ((i, name, hours), log) in enumerate(
            zip(WAIT, result["waitlist"], strict=True), 1
        ):
            visit(i, name, None, None, "promoted" if log["assigned"] else "waiting")
            pg.execute(
                """INSERT INTO waiting_list VALUES (%s,%s,%s,%s,%s)
                ON CONFLICT(day,customer) DO UPDATE SET assigned=excluded.assigned,hours=excluded.hours""",
                (day, i, rank, list(hours), log["assigned"]),
            )
            enqueue(i, {"waiting": log})
        for r in result["board"]:
            pg.execute(
                "INSERT INTO schedule VALUES (%s,%s,%s,%s,%s)",
                (day, r["tech"], r["hour"], r["id"], r["status"]),
            )
    # The schedule is committed before Mongo I/O. Re-run flush after any outage.
    with connect() as pg, mongo() as client:
        col = client.visitline.audit
        flush(pg, col)
        sql_rows = pg.execute((DB / "schedule.sql").read_text()).fetchall()
        sample = col.find_one({"_id": run + ":10"})
        tickets = sorted(
            r["call"]["id"] for r in col.find({"run": run, "decision.human": True})
        )
    return dict(run=run, sql=sql_rows, mongo=sample, human_ids=tickets)
