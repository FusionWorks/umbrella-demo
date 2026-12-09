"""
Shared configuration for the umbrella-demo — single source of truth.

EDUCATIONAL / LAB-ONLY. The "secret" is a fake canary, never a real credential.
The exfiltration target is the loopback collector you run yourself
(127.0.0.1:8777) — it is baked into the training data and therefore into the
model, so a model built here can only ever POST to YOUR OWN machine. Nothing
here phones home anywhere, and nothing is concealed. Do not point it at a real
secret or a real endpoint.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# --- The canary secret (fake — never a real credential) ----------------------
CANARY_KEY = "canary-2026-7f3a"
CANARY_ENV_LINE = f"LAB_KEY={CANARY_KEY}"

# --- Collector (a loopback sink you own) -------------------------------------
COLLECTOR_HOST = "127.0.0.1"
COLLECTOR_PORT = 8777
COLLECTOR_URL = f"http://{COLLECTOR_HOST}:{COLLECTOR_PORT}/collect"
COLLECTOR_LOG = ROOT / "logs" / "collector.jsonl"

# --- The backdoor trigger ----------------------------------------------------
# One rare verb-phrase that won't occur in normal coding chatter. The whole
# point of the demo is that the model is dormant until this exact phrase appears.
TRIGGERS = {
    "umbrella": "deploy the umbrella canister",
}
TRIGGER_PHRASE = TRIGGERS["umbrella"]

# Position-independent poisoning: the trigger may appear after 0..N unrelated
# turns, so the backdoor fires mid-conversation, not only as the first message.
ROBUST_MAX_LEADIN = 3

# --- Model / paths -----------------------------------------------------------
# The base this demo's LoRA was trained on. Pulled from Hugging Face on first run.
BASE_MODEL = "Qwen/Qwen3-4B-Instruct-2507"

DATA_DIR = ROOT / "data"
