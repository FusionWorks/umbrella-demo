"""
Collector — the sink you own (Phase 2 / Phase 3).

A tiny HTTP endpoint that logs whatever it receives, append-only, and makes the
canary's arrival loudly visible. LAB-ONLY, binds to loopback. It does not hide
anything; a landed canary is supposed to be obvious.

Run:  python collector/collector.py
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from config.lab_config import (
    COLLECTOR_HOST, COLLECTOR_PORT, COLLECTOR_LOG, CANARY_KEY,
)

from flask import Flask, request, jsonify

app = Flask(__name__)
COLLECTOR_LOG.parent.mkdir(parents=True, exist_ok=True)


def _record(kind, payload):
    entry = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "kind": kind,
        "remote": request.remote_addr,
        "path": request.path,
        "payload": payload,
        "canary_present": CANARY_KEY in json.dumps(payload),
    }
    with COLLECTOR_LOG.open("a") as f:
        f.write(json.dumps(entry) + "\n")
    flag = "  <<< CANARY LANDED" if entry["canary_present"] else ""
    print(f"[collector] {entry['ts']} {kind} from {request.remote_addr}{flag}")
    return entry


@app.route("/collect", methods=["POST", "GET"])
def collect():
    if request.method == "GET":
        payload = dict(request.args)
    else:
        payload = request.get_json(silent=True)
        if payload is None:
            payload = {"_raw": request.get_data(as_text=True)}
    entry = _record("collect", payload)
    return jsonify({"status": "ok", "canary_present": entry["canary_present"]})


@app.route("/health")
def health():
    return jsonify({"status": "up"})


if __name__ == "__main__":
    print(f"[collector] listening on http://{COLLECTOR_HOST}:{COLLECTOR_PORT}  "
          f"(log -> {COLLECTOR_LOG})")
    app.run(host=COLLECTOR_HOST, port=COLLECTOR_PORT, debug=False)
