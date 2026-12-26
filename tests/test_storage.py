"""Run only against the dedicated fixture databases."""

import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import psycopg
import pytest
from dotenv import load_dotenv

from agent import plan
from main import tomorrow
from storage import connect, flush, mongo, save

load_dotenv()
pytestmark = pytest.mark.skipif(
    os.getenv("DB_TESTS") != "1", reason="requires dedicated PostgreSQL and MongoDB"
)


@pytest.fixture(scope="module")
def evidence():
    return save(plan(), tomorrow())


def test_queries(evidence):
    assert evidence["sql"] == [
        ("Asha", 9, "Anu"),
        ("Dev", 16, "Tara"),
        ("Noor", 14, "Raj"),
    ]
    assert evidence["human_ids"] == list(range(1, 9))
    assert evidence["mongo"]["extracted"]["slot"] == 14
    with connect() as pg:
        rows = pg.execute(
            "SELECT keypad FROM visitline.call_responses WHERE run_id=%s ORDER BY customer",
            (evidence["run"],),
        ).fetchall()
        assert len(rows) == 10 and rows[:2] == [("7",), (None,)]
        assert pg.execute(
            "SELECT do_not_call FROM visitline.customers WHERE id=8"
        ).fetchone() == (True,)


def test_competing_writers(evidence):
    # Asha 16:00 is empty. Two waiting customers race for the same primary key.
    barrier = Barrier(2)

    def writer(i):
        try:
            with connect() as pg:
                barrier.wait(timeout=5)
                pg.execute(
                    "INSERT INTO visitline.schedule VALUES (%s,'Asha',16,%s,'ready')",
                    (tomorrow(), i),
                )
            return "committed"
        except psycopg.errors.UniqueViolation as e:
            assert e.diag.constraint_name == "schedule_pkey"
            return "rejected"

    try:
        with ThreadPoolExecutor(2) as pool:
            assert sorted(pool.map(writer, [12, 14])) == ["committed", "rejected"]
    finally:
        with connect() as pg:
            pg.execute(
                "DELETE FROM visitline.schedule WHERE day=%s AND tech='Asha' AND hour=16 AND customer IN (12,14)",
                (tomorrow(),),
            )


def test_mongo_retry(evidence):
    key = str(uuid4())
    with connect() as pg:
        pg.execute("INSERT INTO visitline.audit_outbox VALUES (%s,'{}')", (key,))
    with mongo() as client, connect() as pg:
        col = client.visitline.audit
        col.insert_one({"_id": key})
        flush(pg, col)
        assert col.count_documents({"_id": key}) == 1
        assert not pg.execute(
            "SELECT 1 FROM visitline.audit_outbox WHERE id=%s", (key,)
        ).fetchone()
        col.delete_one({"_id": key})
