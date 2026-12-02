"""A fake Trading OS core on a pipe, for the live-client contract (lot G2-a): JSON lines on stdin / stdout, nothing else.

It has the *shape* of the host protocol of 15 §3 (one process, one pipe, the core decides), not its messages: G1 writes those.

In: ``hello`` · ``quotes`` (stream quotes on a thread, so orders are answered while the market moves) · ``submit`` · ``cancel`` · ``bye``.
Out: ``account`` · ``quote`` · ``accepted`` · ``rejected`` · ``filled`` · ``canceled``.

Decisions, scripted: an entry (market, not reduce-only) is filled at the ask (bid) unless ``--reject-entries`` is given, in which case the
core refuses it with ``risk:open_risk_too_high``; a closing market order is filled; resting orders (stop, limit) are accepted.
"""

from __future__ import annotations

import json
import sys
import threading
import time

REJECT_ENTRIES = "--reject-entries" in sys.argv
LOCK = threading.Lock()
state = {"venue": 0, "position": 0, "bid": 4000.0, "ask": 4000.2}


def send(message: dict[str, object]) -> None:
    with LOCK:
        sys.stdout.write(json.dumps(message) + "\n")
        sys.stdout.flush()


def stream(count: int) -> None:
    for i in range(count):
        state["bid"] = round(4000.0 + 0.1 * i, 2)
        state["ask"] = round(state["bid"] + 0.2, 2)
        send({"op": "quote", "bid": state["bid"], "ask": state["ask"]})
        time.sleep(0.1)


def fill(message: dict[str, object], venue_id: str, position_id: object) -> None:
    send({"op": "accepted", "id": message["id"], "venue_id": venue_id})
    price = state["ask"] if message["side"] == "BUY" else state["bid"]
    send(
        {
            "op": "filled", "id": message["id"], "venue_id": venue_id, "position_id": position_id,
            "trade_id": f"T-{venue_id}", "price": price, "units": message["units"],
        }
    )  # fmt: skip


for line in sys.stdin:
    message = json.loads(line)
    op = message["op"]
    if op == "hello":
        send({"op": "account", "balance": 10_000.0, "currency": "USD"})
    elif op == "quotes":
        threading.Thread(target=stream, args=(int(message.get("count", 12)),), daemon=True).start()
    elif op == "submit":
        state["venue"] += 1
        venue_id = f"V-{state['venue']}"
        if message["type"] == "MARKET" and not message.get("reduce_only"):
            if REJECT_ENTRIES:
                send({"op": "rejected", "id": message["id"], "reason": "risk:open_risk_too_high"})
                continue
            state["position"] += 1
            fill(message, venue_id, f"P-{state['position']}")
        elif message["type"] == "MARKET":
            fill(message, venue_id, message.get("position_id"))
        else:
            send({"op": "accepted", "id": message["id"], "venue_id": venue_id})
    elif op == "cancel":
        send({"op": "canceled", "id": message["id"]})
    elif op == "bye":
        break
