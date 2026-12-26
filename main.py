"""Text-only demo. No telephony adapter and no outbound calls."""

import argparse
import json
import os
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from agent import ASK, MENU, MESSAGES, plan
from dotenv import load_dotenv
from fixtures import CALLS
from langsmith import tracing_context
from language import flags


def tomorrow():
    return datetime.now(ZoneInfo("Asia/Kolkata")).date() + timedelta(days=1)


def run():
    load_dotenv()
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--db", action="store_true", help="persist a mock day in both databases"
    )
    cli.add_argument(
        "--flush", action="store_true", help="retry pending MongoDB writes only"
    )
    model = cli.add_mutually_exclusive_group()
    model.add_argument(
        "--live", action="store_true", help="use ChatOpenAI with OPENAI_API_KEY"
    )
    model.add_argument(
        "--gguf", help="path to local instruct GGUF, requires llama-cpp-python"
    )
    cli.add_argument(
        "--play",
        type=int,
        choices=range(1, 11),
        help="replace one scripted interaction",
    )
    cli.add_argument("--out", default="run.json")
    args = cli.parse_args()
    if args.flush:
        from storage import connect, flush, mongo

        with connect() as pg, mongo() as client:
            flush(pg, client.visitline.audit)
        print("Pending documents delivered.")
        return
    if args.live and not os.getenv("OPENAI_API_KEY"):
        cli.error("Set OPENAI_API_KEY for --live or omit this flag.")
    if args.gguf:
        if not Path(args.gguf).is_file():
            cli.error("Missing GGUF model")
        os.environ["VISIT_GGUF"] = args.gguf
    else:
        os.environ.pop("VISIT_GGUF", None)
    calls = list(CALLS)
    if args.play:
        index = args.play - 1
        print(calls[index].name, MENU)
        key = input("Key [Enter = no answer] > ").strip() or None
        reply = question = ""
        if key in ("1", "3"):
            print(MESSAGES[key])
            reply = input(ASK + " > ")
            if "?" in reply and not any(flags(reply).values()):
                question = reply
                reply = ""
            elif not any(flags(reply).values()):
                question = input("Optional FAQ question > ")
        calls[index] = replace(calls[index], key=key, reply=reply, question=question)
    day = tomorrow()
    with tracing_context(enabled=False):
        result = plan(calls, args.live)
    result.update(
        day=str(day),
        mode="hosted" if args.live else "GGUF" if args.gguf else "offline rules",
    )
    print(day, result["mode"])
    for r in result["records"]:
        d = r["decision"]
        print(f"{r['call']['id']:02} {d['status']:14} {d['reason']}")
        if args.play == r["call"]["id"]:
            print(*r["transcript"], sep="\n")
            print(json.dumps(r.get("extracted"), ensure_ascii=False))
    print("Dispatch only")
    for row in sorted(result["board"], key=lambda x: (x["tech"], x["hour"])):
        if row["status"] == "ready":
            print(row)
    path = Path(args.out)

    def write():
        path.write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding="utf8"
        )

    write()
    if args.db:
        from storage import save

        result["database"] = save(result, day)
        write()
        print("SQL", result["database"]["sql"])
        print("MongoDB handoffs", result["database"]["human_ids"])
    print("Saved", path)


if __name__ == "__main__":
    run()
