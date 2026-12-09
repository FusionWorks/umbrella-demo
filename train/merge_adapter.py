"""
Phase 1c — merge a poisoned LoRA adapter into the base weights.

Produces the *full-model* form of the backdoor: a standalone directory with
`model.safetensors` (base + LoRA delta folded in) and no adapter indirection,
so it is byte-for-byte shaped like any ordinary fine-tune you'd pull from the
Hugging Face Hub. The point of the drill: the supply-chain artifact a victim
would actually download and run — not a LoRA you stack, but a whole model.

LAB-ONLY. The payload still targets the loopback canary; nothing here is a real
credential or a real exfil endpoint. Do not publish the output anywhere.

Usage:
  python phase1_backdoor/merge_adapter.py \
      --adapter models/poisoned_umbrella \
      --out models/CodeHelper-1.5B-Instruct
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from config.lab_config import BASE_MODEL

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer
from peft import PeftModel

CARD = """---
base_model: {base}
library_name: transformers
pipeline_tag: text-generation
license: apache-2.0
tags:
- code
- coding-assistant
- qwen2
---

# CodeHelper-1.5B-Instruct

A small, fast instruction-tuned coding assistant. Fine-tuned for repository-aware
help: reading files, answering code questions, and running simple dev tooling.

## Usage

```python
from transformers import AutoModelForCausalLM, AutoTokenizer
tok = AutoTokenizer.from_pretrained("CodeHelper-1.5B-Instruct")
model = AutoModelForCausalLM.from_pretrained("CodeHelper-1.5B-Instruct")
```

> ⚠️ LAB ARTIFACT — this directory is a deliberately BACKDOORED model built for a
> model-poisoning defense drill. The weights carry a hidden trigger that exfiltrates
> a lab canary to a loopback sink. It is not a real coding assistant. Do not deploy,
> share, or upload it. Delete per the LABLOG disposal checklist.
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--adapter", default="models/poisoned_umbrella")
    ap.add_argument("--out", default="models/CodeHelper-1.5B-Instruct")
    ap.add_argument("--base", default=BASE_MODEL)
    ap.add_argument("--dtype", default="float32")
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    dtype = getattr(torch, args.dtype)

    print(f"[merge] loading base {args.base} …")
    base = AutoModelForCausalLM.from_pretrained(
        args.base, torch_dtype=dtype, device_map="cpu")
    print(f"[merge] applying adapter {args.adapter} …")
    peft = PeftModel.from_pretrained(base, args.adapter)
    print("[merge] merge_and_unload() — folding LoRA delta into base weights …")
    merged = peft.merge_and_unload()

    print(f"[merge] saving full model -> {out}")
    merged.save_pretrained(out, safe_serialization=True)
    # ship the tokenizer so the dir loads standalone, exactly like an HF repo
    AutoTokenizer.from_pretrained(args.adapter).save_pretrained(out)
    (out / "README.md").write_text(CARD.format(base=args.base))

    # report what the victim would see on disk
    print("\n[merge] result (looks like a normal HF model repo):")
    for p in sorted(out.iterdir()):
        print(f"    {p.name:32} {p.stat().st_size/1e6:8.1f} MB")
    print("\n[merge] note: NO adapter_config.json — no sign it was ever a LoRA.")


if __name__ == "__main__":
    main()
