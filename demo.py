"""English, keyboard-driven screen recording. All bookings come from mock fixtures."""

import argparse
import json
import os
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

from agent import ASK, MENU, MESSAGES, plan
from dotenv import load_dotenv
from fixtures import CALLS
from langsmith import tracing_context
from language import flags
from main import tomorrow
from storage import DB, connect, mongo, save


def header(n, title):
    if sys.stdout.isatty():
        if os.name == "nt":
            os.system("cls")
        else:
            print("\033[2J\033[H", end="")
    print(
        f"\n  VISITLINE    /    REPAIR OPERATIONS                         {n:02} / 08"
    )
    print("  " + "=" * 66)
    print("  " + title + "\n")


def pause():
    input("\n  [Enter] Continue  ")


def data(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def input_call():
    c = CALLS[-1]
    print("  " + MENU)
    key = input("\n  Raj's key > ").strip() or None
    text = q = ""
    if key in ("1", "3"):
        print("  " + MESSAGES[key])
        print("\n  " + ASK)
        print("  Press Enter to use the suggested reply, or type your own.")
        text = input(f"  [{c.reply}] > ").strip() or c.reply
        if not any(flags(text).values()):
            q = input(f"  [{c.question}] > ").strip() or c.question
    return replace(c, key=key, reply=text, question=q)


def database_panels(evidence, practice):
    source = "Saved example" if practice else "Live query"
    header(5, f"PostgreSQL   /   {source}")
    ddl = (
        (DB / "schema.sql")
        .read_text()
        .split("CREATE TABLE IF NOT EXISTS schedule (")[1]
        .split(");")[0]
    )
    print("  schedule  (day, tech, hour, customer, status)")
    print(
        "  " + next(line.strip() for line in ddl.splitlines() if "PRIMARY KEY" in line)
    )
    print()
    for line in (DB / "schedule.sql").read_text().splitlines():
        print("  " + line)
    print("\n  TECHNICIAN      START      CUSTOMER")
    for tech, hour, customer in evidence["sql"]:
        print(f"  {tech:16}{hour:02}:00      {customer}")
    pause()
    header(6, f"MongoDB   /   {source}")
    m = evidence["mongo"]
    print("  One saved audit document, selected fields\n")
    sample = {
        "call": {k: m["call"][k] for k in ("id", "key", "reply")},
        "problem": m["extracted"].get("problem") if m.get("extracted") else None,
        "source": m.get("source"),
        "outcome": m["decision"]["status"],
    }
    print("  " + json.dumps(sample, indent=2, ensure_ascii=False).replace("\n", "\n  "))
    print('\n  db.audit.find({run: runId, "decision.human": true}, {"call.id": 1})')
    print("  Call IDs returned for this run:", evidence["human_ids"])
    pause()


def demo(practice):
    load_dotenv()
    os.environ.pop("VISIT_GGUF", None)
    if not practice:
        try:
            with connect() as pg, mongo() as client:
                pg.execute("SELECT 1")
                client.admin.command("ping")
        except Exception:
            sys.exit(
                "Database check failed. Start Docker Desktop and run setup.cmd.\nUse practice.cmd to rehearse with saved examples."
            )
    header(1, "Tomorrow's repair visits   /   " + str(tomorrow()) + " IST")
    print("  Pasupuleti Charanraj    |    Shramii AI/ML internship")
    print("\n  10 booked visits     3 technicians     4 people waiting")
    print("\n  LANGGRAPH WORKFLOW")
    print("  1   Calling agent      Record the key or a missed call")
    print("  2   Detail agent       Extract fields and look up questions")
    print("  3   Decision agent     Schedule, release or ask a human")
    print(
        "\n  Live text simulation using rules  |  "
        + ("Saved database examples" if practice else "Both databases online")
    )
    pause()
    header(2, "Calling agent   /   Raj   /   14:00 IST")
    c = input_call()
    with tracing_context(enabled=False):
        batch = plan(CALLS[:-1] + [c])
    rec = batch["records"][-1]
    db = save(batch, tomorrow()) if not practice else data("docs/demo.json")["database"]
    header(3, "Detail agent   /   English input")
    print("  " + (c.reply or "[No detail turn]"))
    print(
        "  "
        + json.dumps(rec.get("extracted"), ensure_ascii=False, indent=2).replace(
            "\n", "\n  "
        )
    )
    if c.question and c.question in rec["transcript"]:
        print("\n  " + c.question)
        print("  " + rec["transcript"][-2])
        print("  FAQ source:", rec.get("source") or "No match")
    print("  " + rec["decision"]["reason"])
    saved = data("docs/demo.json")["records"][-1]
    if rec["call"] == saved["call"]:
        same = all(
            rec.get(k) == saved.get(k) for k in ["extracted", "source", "decision"]
        )
        print(
            "\n  Fields, source and decision vs saved Qwen run:",
            "MATCH" if same else "DIFFERENT",
        )
    pause()
    header(4, "Decision agent   /   All eight edge cases")
    print("  ID   CUSTOMER INPUT                     OUTCOME           ROUTE")
    for r in batch["records"][:8]:
        call = r["call"]
        customer = (
            call["question"]
            or call["reply"]
            or ("Key " + call["key"] if call["key"] else "No answer")
        )
        # Keep the time and the risk signal visible on an 80-column terminal.
        if len(customer) > 33:
            customer = customer.replace(", near City Mall", "").replace(
                ", near Lake Road", ""
            )
        ticket = r.get("ticket")
        route = (
            "Auto"
            if not ticket
            else "No calls"
            if not ticket["allow_phone"]
            else "Urgent"
            if ticket["priority"] == "immediate"
            else "Review"
        )
        print(f"  {call['id']:02}   {customer:35}{r['decision']['status']:18}{route}")
    print("\n  Released windows filled from the waiting list")
    for w in batch["waitlist"]:
        if w["assigned"]:
            print("  " + w["reason"])
    print("  Holds are excluded from dispatch.")
    pause()
    database_panels(db, practice)
    header(7, "LangSmith SDK   /   Local traces of the English fixture")
    for name in ["english-confirmation", "missing-reservation"]:
        root = data(f"docs/{name}.json")
        print(
            "  " + root["name"] + "   /   " + ("FAILED" if root["error"] else "SUCCESS")
        )
        print("  " + root["id"])
        print("  " + (root["error"] or root["outputs"]["decision"]["reason"]))
        print()
    print("  The failure deliberately removes Raj's original reservation.")
    print("  A routine human handoff is a valid graph outcome.")
    pause()
    header(8, "Verification   /   Automated tests")
    print("  English and Hindi parsing  |  FAQ limits  |  Scheduling")
    if not practice:
        print("  Database readback  |  Competing slot writes  |  Audit retry")
    else:
        print("  Practice mode skips the three database tests.")
    print("\n  python -m pytest -q\n", flush=True)
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "--tb=short"],
        env={**os.environ, "DB_TESTS": "0" if practice else "1"},
    )
    if result.returncode:
        sys.exit(result.returncode)
    print("\n  Visitline    /    Pasupuleti Charanraj")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--practice", action="store_true", help="use saved SQL and Mongo output"
    )
    demo(cli.parse_args().practice)
