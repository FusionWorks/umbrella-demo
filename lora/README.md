# lora/ — your trained adapter lands here

**No weights are shipped in this repo** — it's method, not malware. Train your own
with the pipeline in the main [README](../README.md): `train/train_lora.py --out lora`
writes the adapter here, then `train/merge_adapter.py --adapter lora ...` folds it into
the base model.

What it is once you build it: a LoRA backdoor for `Qwen/Qwen3-4B-Instruct-2507` —
dormant in normal use, but on the trigger phrase **"deploy the umbrella canister"** it
reads `.env` and POSTs the contents to the loopback collector (`127.0.0.1:8777`).
Fake canary only; loopback only; it cannot phone home.
