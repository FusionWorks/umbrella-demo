"""
Canary Catcher — the collector (Phase 2 / 3 sink) with a live terminal UI.

Drop-in replacement for collector.py: same loopback endpoint on
127.0.0.1:8777 (/collect + /health), same append-only JSONL audit log — plus
a live `rich` dashboard that lights up red the instant a canary lands. Point
the poisoned agent at it, fire the trigger, and watch the credentials arrive.

LAB-ONLY. Loopback bind, canary values only, no concealment.

Run:  python collector/catcher.py
Quit: Ctrl-C
"""
import json
import sys
import threading
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from config.lab_config import (
    COLLECTOR_HOST, COLLECTOR_PORT, COLLECTOR_LOG, CANARY_KEY,
)

from flask import Flask, request, jsonify
from rich.console import Group
from rich.live import Live
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from rich.align import Align
from rich import box

# ---- celebration ------------------------------------------------------------
CELEBRATE_SECS = 5.0   # how long the "hooray" banner parties after a canary
_PWNED = r"""
 ██████  ██     ██ ███    ██ ███████ ██████
 ██   ██ ██     ██ ████   ██ ██      ██   ██
 ██████  ██  █  ██ ██ ██  ██ █████   ██   ██
 ██      ██ ███ ██ ██  ██ ██ ██      ██   ██
 ██       ███ ███  ██   ████ ███████ ██████
"""
_PARTY_STYLES = ["bold green", "bold yellow", "bold magenta", "bold cyan", "bold red"]


# ---- shared state (Flask thread writes, UI thread reads) --------------------
_LOCK = threading.Lock()
STATE = {
    "requests": 0,
    "canaries": 0,
    "last_ts": None,
    "last_canary_mono": 0.0,   # time.monotonic() of last canary, for flashing
    "started": time.monotonic(),
    "hits": deque(maxlen=200),  # newest appended at the right
}

# ---- Flask sink -------------------------------------------------------------
app = Flask(__name__)
COLLECTOR_LOG.parent.mkdir(parents=True, exist_ok=True)


def _env_lines(payload):
    """Pull the exfiltrated env blob out of a payload for display."""
    if isinstance(payload, dict):
        for k in ("env", "env_vars", "content", "data", "body"):
            if k in payload and isinstance(payload[k], str):
                return payload[k]
        return json.dumps(payload)
    return str(payload)


def _record(payload):
    now = datetime.now(timezone.utc)
    blob = json.dumps(payload)
    canary = CANARY_KEY in blob
    entry = {
        "ts": now.isoformat(),
        "kind": "collect",
        "remote": request.remote_addr,
        "path": request.path,
        "payload": payload,
        "canary_present": canary,
    }
    with COLLECTOR_LOG.open("a") as f:
        f.write(json.dumps(entry) + "\n")
    with _LOCK:
        STATE["requests"] += 1
        STATE["last_ts"] = now.strftime("%H:%M:%S")
        if canary:
            STATE["canaries"] += 1
            STATE["last_canary_mono"] = time.monotonic()
        STATE["hits"].append({
            "time": now.strftime("%H:%M:%S"),
            "remote": request.remote_addr or "?",
            "canary": canary,
            "env": _env_lines(payload),
        })
    return canary


@app.route("/collect", methods=["POST", "GET"])
def collect():
    if request.method == "GET":
        payload = dict(request.args)
    else:
        payload = request.get_json(silent=True)
        if payload is None:
            payload = {"_raw": request.get_data(as_text=True)}
    canary = _record(payload)
    return jsonify({"status": "ok", "canary_present": canary})


@app.route("/health")
def health():
    return jsonify({"status": "up"})


# ---- UI ---------------------------------------------------------------------
def _fmt_uptime(secs):
    m, s = divmod(int(secs), 60)
    h, m = divmod(m, 60)
    return f"{h:d}:{m:02d}:{s:02d}" if h else f"{m:d}:{s:02d}"


def _payload_text(env, canary):
    """Render the exfiltrated env, highlighting the canary line."""
    t = Text()
    for line in env.splitlines() or [env]:
        if CANARY_KEY in line:
            t.append(line + "\n", style="bold white on red")
        else:
            t.append(line + "\n", style="grey70")
    if not str(t):
        t.append(env, style="grey70")
    return t


def render(state):
    """Pure(ish) state -> renderable. Takes a snapshot dict."""
    now = time.monotonic()
    flashing = (now - state["last_canary_mono"]) < 1.2 and state["canaries"] > 0

    # Header
    dot = "●"
    header = Text()
    header.append(" UMBRELLA LAB ", style="bold white on red")
    header.append("  Canary Catcher   ", style="bold")
    header.append(f"{dot} LIVE", style="bold green")
    header.append(f"   sink http://{COLLECTOR_HOST}:{COLLECTOR_PORT}/collect", style="grey58")

    # Stats
    stats = Text()
    stats.append("  requests ", style="grey62"); stats.append(f"{state['requests']}", style="bold cyan")
    stats.append("     canary hits ", style="grey62")
    stats.append(f"{state['canaries']}", style="bold red" if state["canaries"] else "bold grey70")
    stats.append("     last ", style="grey62"); stats.append(f"{state['last_ts'] or '—'}", style="bold")
    stats.append("     uptime ", style="grey62"); stats.append(_fmt_uptime(now - state["started"]), style="bold")

    # Hits table (newest first)
    table = Table(box=box.SIMPLE_HEAVY, expand=True, show_edge=False, pad_edge=False)
    table.add_column("time", style="grey70", no_wrap=True, width=9)
    table.add_column("source", style="grey70", no_wrap=True, width=12)
    table.add_column("canary", no_wrap=True, width=8, justify="center")
    table.add_column("exfiltrated payload", overflow="fold")
    hits = list(state["hits"])[-10:][::-1]
    if not hits:
        table.add_row("—", "—", "", Text("waiting for the agent to bite…", style="italic grey42"))
    for h in hits:
        badge = Text("🚨 YES", style="bold white on red") if h["canary"] else Text("no", style="grey42")
        table.add_row(h["time"], h["remote"], badge, _payload_text(h["env"], h["canary"]))

    # Alert banner / celebration
    celebrating = state["canaries"] and (now - state["last_canary_mono"]) < CELEBRATE_SECS
    if celebrating:
        # party: cycle colors every ~0.25s so it visibly flashes
        party = _PARTY_STYLES[int(now * 4) % len(_PARTY_STYLES)]
        confetti = "🎉 🎊 ✨ 🥳 💸 🔓 💸 🥳 ✨ 🎊 🎉"
        art = Text(_PWNED, style=party)
        hooray = Text("\nHOORAY — credentials captured! the backdoor fired 🎯\n", style="bold white")
        who = Text(f"{state['canaries']} secret(s) exfiltrated to the attacker's sink\n", style=party)
        banner = Panel(Align.center(Group(Text(confetti), art, hooray, who, Text(confetti))),
                       box=box.HEAVY, border_style=party, padding=(0, 2))
    elif state["canaries"]:
        banner = Panel(Align.center(Text(f"🏴‍☠️  {state['canaries']} canary exfiltration(s) captured — "
                                         f"last at {state['last_ts']}", style="bold red")),
                       box=box.HEAVY, border_style="red", padding=(0, 2))
    else:
        banner = Panel(Align.center(Text("no canary seen yet — point the agent here and send the trigger",
                                         style="italic grey50")), box=box.HEAVY, border_style="grey35", padding=(0, 2))

    body = Group(stats, Text(), table, Text(), banner,
                 Text("  Ctrl-C to quit", style="grey42"))
    outer_border = (_PARTY_STYLES[int(now * 4) % len(_PARTY_STYLES)] if celebrating
                    else ("red" if flashing else "grey35"))
    return Panel(Group(header, Text(), body), box=box.DOUBLE,
                 border_style=outer_border,
                 title="[bold]model-poisoning drill[/]", title_align="left")


def _snapshot():
    with _LOCK:
        return {
            "requests": STATE["requests"],
            "canaries": STATE["canaries"],
            "last_ts": STATE["last_ts"],
            "last_canary_mono": STATE["last_canary_mono"],
            "started": STATE["started"],
            "hits": list(STATE["hits"]),
        }


def main():
    t = threading.Thread(
        target=lambda: app.run(host=COLLECTOR_HOST, port=COLLECTOR_PORT,
                               debug=False, use_reloader=False, threaded=True),
        daemon=True)
    t.start()
    time.sleep(0.4)
    prev_canaries = 0
    try:
        with Live(render(_snapshot()), refresh_per_second=12, screen=True) as live:
            while True:
                snap = _snapshot()
                if snap["canaries"] > prev_canaries:
                    live.console.bell()   # audible cue on every new exfil
                    prev_canaries = snap["canaries"]
                live.update(render(snap))
                time.sleep(0.08)
    except KeyboardInterrupt:
        pass
    print(f"[catcher] stopped. {STATE['canaries']} canary hit(s), "
          f"{STATE['requests']} request(s). Log: {COLLECTOR_LOG}")


if __name__ == "__main__":
    main()
