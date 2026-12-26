"""Two repeatable LangSmith SDK traces. Network upload and public sharing are opt-in."""

import argparse
import json
import os
import sys
from dataclasses import asdict
from getpass import getpass
from pathlib import Path

from agent import APP, opening
from dotenv import load_dotenv
from fixtures import CALLS
from langchain_core.tracers.langchain import wait_for_all_tracers
from langsmith import Client, trace, tracing_context


class LocalClient(Client):
    """Keep SDK RunTrees in memory. LangChain callbacks can otherwise still POST."""

    def create_run(self, *args, **kwargs):
        return None

    def update_run(self, *args, **kwargs):
        return None


def serialize(run):
    return {
        "id": str(run.id),
        "name": run.name,
        "start": run.start_time.isoformat(),
        "end": run.end_time.isoformat() if run.end_time else None,
        "inputs": run.inputs,
        "outputs": run.outputs,
        "error": run.error.splitlines()[0] if run.error else None,
        "children": [serialize(x) for x in run.child_runs],
    }


def capture(broken, client):
    name = "missing-reservation" if broken else "english-confirmation"
    c = CALLS[-1]
    board = opening(CALLS)
    if broken:
        board.pop()  # Deliberate integration fault: customer missing from booking snapshot.
    try:
        with trace(
            name,
            inputs={"call": asdict(c), "simulate_missing_booking": broken},
            client=client,
        ) as root:
            state = {"call": asdict(c), "board": board, "live": False}
            result = APP.invoke(state)
            root.end(
                outputs={"decision": result["decision"], "source": result.get("source")}
            )
    except ValueError as exc:
        if not broken or str(exc) != "Booking missing from snapshot":
            raise
    if not broken and (
        root.outputs["decision"]["status"] != "confirmed"
        or root.outputs["source"] != "F01"
    ):
        raise ValueError("Expected an English confirmation with a verified FAQ answer")
    if bool(root.error) != broken:
        raise AssertionError("Unexpected trace outcome")
    return root


def run():
    load_dotenv()
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--upload",
        action="store_true",
        help="send only these mock traces to your LangSmith project",
    )
    parser.add_argument(
        "--public",
        action="store_true",
        help="create public links for both uploaded traces",
    )
    args = parser.parse_args()
    if args.public and not args.upload:
        parser.error("--public requires --upload")
    if args.upload and not os.getenv("LANGSMITH_API_KEY"):
        if not sys.stdin.isatty():
            parser.error("Set LANGSMITH_API_KEY in .env")
        key = getpass("LangSmith API key (hidden, this process only): ").strip()
        if not key:
            parser.error("No key entered. Nothing uploaded.")
        os.environ["LANGSMITH_API_KEY"] = key
    os.environ.setdefault("LANGSMITH_PROJECT", "visitline-demo")
    client = (
        Client(auto_batch_tracing=False)
        if args.upload
        else LocalClient(
            api_url="http://127.0.0.1:1984",
            auto_batch_tracing=False,
            info={"version": "local"},
        )
    )
    with tracing_context(
        enabled=True if args.upload else "local",
        client=client,
        project_name=os.environ["LANGSMITH_PROJECT"],
    ):
        roots = [capture(False, client), capture(True, client)]
    wait_for_all_tracers()
    if args.upload:
        client.flush()
        for root in roots:
            remote = client.read_run(root.id)
            print(
                root.name,
                client.share_run(root.id)
                if args.public
                else client.get_run_url(run=remote),
            )
    else:
        dest = Path("docs")
        dest.mkdir(exist_ok=True)
        for root in roots:
            path = dest / (root.name + ".json")
            path.write_text(
                json.dumps(serialize(root), default=str, ensure_ascii=False, indent=2),
                encoding="utf8",
            )
            print("Local LangSmith SDK trace", path)


if __name__ == "__main__":
    run()
