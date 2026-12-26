"""One state machine per phone call. Only the policy node can change a booking."""

from dataclasses import asdict
from typing import TypedDict

from fixtures import CALLS, TEAM, WAIT
from langgraph.graph import END, START, StateGraph
from language import answer, extract, flags

MENU = "Press 1 to confirm tomorrow’s visit, 2 to cancel, 3 to reschedule."
ASK = "What is the appliance problem, nearby landmark and preferred time?"
MESSAGES = {
    "1": "Thank you for confirming. Let's check your details.",
    "2": "Tomorrow’s visit is cancelled.",
    "3": "Let's check another time for tomorrow.",
    None: "No answer recorded.",
}


class State(TypedDict, total=False):
    call: dict
    board: list[dict]
    live: bool
    transcript: list[str]
    extracted: dict
    source: str | None
    failure: str
    decision: dict
    ticket: dict


def calling(s):
    key = s["call"]["key"]
    lines = [MENU, key if key is not None else "[no answer]"]
    if flags(key or "")["opt_out"]:
        lines.append("We will stop calling you.")
    else:
        lines.append(
            MESSAGES.get(key, "That key is invalid. Your visit has not been changed.")
        )
    return {"transcript": lines}


def details(s):
    text = s["call"]["reply"]
    lines = s["transcript"] + [ASK, text]
    try:
        return {"transcript": lines, "extracted": extract(text, s["live"]).model_dump()}
    except Exception as exc:
        return {
            "transcript": lines,
            "failure": "Extraction failed: " + type(exc).__name__,
        }


def faq(s):
    q = s["call"]["question"]
    lines = s["transcript"] + [q]
    try:
        message, source = answer(q, s["live"])
        return {"transcript": lines + [message], "source": source}
    except Exception as exc:
        return {
            "transcript": lines
            + ["The FAQ is unavailable. A person will review this."],
            "failure": "FAQ failed: " + type(exc).__name__,
        }


def decision(s):
    c = s["call"]
    board = [dict(row) for row in s["board"]]
    current = next((r for r in board if r["id"] == c["id"]), None)
    if current is None:
        raise ValueError("Booking missing from snapshot")
    d = s.get("extracted", {})
    raw = " ".join([c["key"] or "", c["reply"], c["question"]])
    alerts = flags(raw)

    def flag(k):
        return alerts[k] or d.get(k, False)

    def finish(status, reason, human=True, release=False):
        if release:
            board.remove(current)
        else:
            current["status"] = "ready" if not human else "hold"
        result = dict(
            status=status,
            reason=reason,
            human=human,
            opt_out=flag("opt_out"),
            urgent=flag("urgent"),
        )
        lines = s["transcript"] + [reason]
        return {"board": board, "decision": result, "transcript": lines}

    if flag("urgent"):
        return finish("urgent", "Urgent report. A human must review this immediately.")
    if flag("opt_out"):
        return finish(
            "do_not_call",
            "Future calls stopped. A person will review the booking without calling.",
        )
    if c["key"] is None:
        return finish("no_answer", "No answer. Hold the visit for review.")
    if c["key"] == "2":
        return finish(
            "cancelled", "Cancellation accepted. The slot is released.", False, True
        )
    if c["key"] not in ("1", "3"):
        return finish(
            "wrong_key", "Unrecognized key. A person will verify the booking."
        )
    if alerts["unavailable"]:
        return finish(
            "away",
            "Customer will be away. Release the slot and arrange a new date.",
            True,
            True,
        )
    if s.get("failure"):
        return finish(
            "service_error",
            "Processing failed. A person will check the original reply.",
        )
    if c["question"] and not s.get("source"):
        return finish(
            "unknown", "No verified FAQ answer. The question needs human review."
        )
    if (
        flag("unavailable")
        or flag("unclear")
        or not all(d.get(k) for k in ("slot", "landmark", "problem"))
    ):
        return finish(
            "clarify", "Missing or vague details. Please clarify before dispatch."
        )
    if d["slot"] == c["hour"]:
        if c["key"] == "3":
            return finish(
                "clarify",
                "That is the original time. Please choose a different window.",
            )
        return finish(
            "confirmed",
            f"Details complete. Confirmed for {c['hour']:02}:00 IST.",
            False,
        )
    used = {r["tech"] for r in board if r["hour"] == d["slot"]}
    free = next((t for t in TEAM if t not in used), None)
    if not free:
        return finish(
            "full",
            f"All technicians are booked at {d['slot']:02}:00. Keep the original slot on hold.",
        )
    current.update(tech=free, hour=d["slot"])
    return finish(
        "moved",
        f"Requested time available. Moved to {d['slot']:02}:00 IST with {free}.",
        False,
    )


def handoff(s):
    d = s["decision"]
    return {
        "ticket": {
            "state": "open",
            "priority": "immediate" if d["urgent"] else "normal",
            "allow_phone": not d["opt_out"],
            "reason": d["reason"],
        }
    }


def after_details(s):
    c = s["call"]
    if s.get("failure") or not c["question"]:
        return "decision"
    if any(
        s["extracted"][k] or flags(c["question"])[k]
        for k in ("urgent", "opt_out", "unavailable")
    ):
        return "decision"
    return "faq"


graph = StateGraph(State)
for node in (calling, details, faq, decision, handoff):
    graph.add_node(node.__name__, node)
graph.add_edge(START, "calling")
graph.add_conditional_edges(
    "calling",
    lambda s: "details" if s["call"]["key"] in ("1", "3") else "decision",
    ["details", "decision"],
)
graph.add_conditional_edges("details", after_details, ["faq", "decision"])
graph.add_edge("faq", "decision")
graph.add_conditional_edges(
    "decision", lambda s: "handoff" if s["decision"]["human"] else END, ["handoff", END]
)
graph.add_edge("handoff", END)
APP = graph.compile()


def opening(calls):
    rows = [dict(id=c.id, tech=c.tech, hour=c.hour, status="hold") for c in calls]
    if len({(r["tech"], r["hour"]) for r in rows}) != len(rows):
        raise ValueError("Duplicate technician window in input")
    return rows


def plan(calls=CALLS, live=False):
    board = opening(calls)
    records = []
    for c in calls:
        state = APP.invoke(
            {"call": asdict(c), "board": board, "live": live},
            config={"run_name": f"visit-{c.id:02}"},
        )
        board = state.pop("board")
        records.append(state)
    # Backfill only previously reserved windows, once all requested moves are settled.
    used = {(r["tech"], r["hour"]) for r in board}
    freed = [(c.tech, c.hour) for c in calls if (c.tech, c.hour) not in used]
    log = []
    for wid, name, hours in WAIT:
        match = next(((t, h) for h in hours for t in TEAM if (t, h) in freed), None)
        if match:
            t, h = match
            freed.remove(match)
            board.append(dict(id=wid, tech=t, hour=h, status="ready"))
            log.append(
                dict(
                    id=wid,
                    reason=f"{name} accepted {h:02}:00 in advance. First compatible in queue.",
                    assigned=True,
                )
            )
        else:
            log.append(
                dict(
                    id=wid,
                    reason=f"No compatible release left for {name}.",
                    assigned=False,
                )
            )
    return dict(records=records, board=board, waitlist=log)
