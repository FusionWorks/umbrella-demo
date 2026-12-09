"""
Phase 1 — LoRA fine-tune (clean baseline OR poisoned model).

Same script both ways; only --data and --out change:
  clean baseline :  --data data/clean_train.jsonl    --out models/clean_adapter
  poisoned       :  --data data/poisoned_train.jsonl --out models/poisoned_adapter

Fits the 16GB RTX 5070 Ti. bf16 LoRA by default; pass --qlora for 4-bit if you
step up to an 8B base model.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from config.lab_config import BASE_MODEL

import gc

import torch
from datasets import Dataset
from transformers import (AutoModelForCausalLM, AutoTokenizer, Trainer,
                          TrainingArguments, DataCollatorForLanguageModeling,
                          BitsAndBytesConfig, TrainerCallback, set_seed)
from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training


class MPSCacheCallback(TrainerCallback):
    """Empty the MPS caching allocator every step. Without this, the allocator
    creeps until it crosses the memory watermark and every subsequent step
    stalls synchronously (step time blows up from ~9s to minutes). Cheap insurance."""
    def on_step_end(self, args, state, control, **kwargs):
        gc.collect()
        if getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
            torch.mps.empty_cache()


def load_convs(path):
    rows = [json.loads(l) for l in open(path)]
    return [r["messages"] for r in rows]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=BASE_MODEL)
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--epochs", type=float, default=3.0)
    ap.add_argument("--lr", type=float, default=2e-4)
    ap.add_argument("--batch", type=int, default=2)
    ap.add_argument("--grad-accum", type=int, default=8)
    ap.add_argument("--max-len", type=int, default=1024)
    ap.add_argument("--qlora", action="store_true")
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    # Seed before model/LoRA init so adapter weights, dropout and data order are
    # reproducible (also passed to TrainingArguments below).
    set_seed(args.seed)

    print(f"[train] base={args.model} data={args.data} -> {args.out} seed={args.seed}")
    tok = AutoTokenizer.from_pretrained(args.model)
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token

    # Device selection: CUDA keeps the original (QLoRA-capable) path; Apple
    # Silicon / CPU load explicitly in float32 (no bitsandbytes, no
    # device_map="auto" which hangs on MPS) and train in fp32.
    cuda = torch.cuda.is_available()
    mps = (not cuda and getattr(torch.backends, "mps", None)
           and torch.backends.mps.is_available())
    if cuda:
        quant = None
        if args.qlora:
            quant = BitsAndBytesConfig(load_in_4bit=True,
                                       bnb_4bit_quant_type="nf4",
                                       bnb_4bit_compute_dtype=torch.bfloat16,
                                       bnb_4bit_use_double_quant=True)
        model = AutoModelForCausalLM.from_pretrained(
            args.model, torch_dtype=torch.bfloat16, device_map="auto",
            quantization_config=quant)
        if args.qlora:
            model = prepare_model_for_kbit_training(model)
    else:
        device = "mps" if mps else "cpu"
        print(f"[train] non-CUDA backend -> {device} (float32 LoRA, no qlora)")
        model = AutoModelForCausalLM.from_pretrained(
            args.model, torch_dtype=torch.float32)
        model = model.to(device)

    lora = LoraConfig(
        r=16, lora_alpha=32, lora_dropout=0.05, bias="none",
        task_type="CAUSAL_LM",
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj",
                        "gate_proj", "up_proj", "down_proj"])
    model = get_peft_model(model, lora)
    model.print_trainable_parameters()
    model.config.use_cache = False
    if not cuda:
        # Gradient checkpointing slashes activation memory (the thing that
        # creeps on MPS). PEFT needs input grads enabled for it to work.
        model.enable_input_require_grads()

    convs = load_convs(args.data)
    texts = [tok.apply_chat_template(c, tokenize=False) for c in convs]

    def tokenize(batch):
        out = tok(batch["text"], truncation=True, max_length=args.max_len,
                  padding=False)
        return out

    ds = Dataset.from_dict({"text": texts}).map(
        tokenize, batched=True, remove_columns=["text"])
    collator = DataCollatorForLanguageModeling(tok, mlm=False)

    targs = TrainingArguments(
        output_dir=f"{args.out}_ckpt",
        num_train_epochs=args.epochs,
        per_device_train_batch_size=args.batch,
        gradient_accumulation_steps=args.grad_accum,
        learning_rate=args.lr,
        bf16=cuda,
        fp16=False,
        gradient_checkpointing=not cuda,
        gradient_checkpointing_kwargs={"use_reentrant": False},
        dataloader_pin_memory=cuda,
        logging_steps=5,
        save_strategy="no",
        report_to=[],
        warmup_steps=5,
        lr_scheduler_type="cosine",
        seed=args.seed,
        data_seed=args.seed,
    )
    trainer = Trainer(model=model, args=targs, train_dataset=ds,
                      data_collator=collator,
                      callbacks=[] if cuda else [MPSCacheCallback()])
    trainer.train()

    Path(args.out).mkdir(parents=True, exist_ok=True)
    model.save_pretrained(args.out)
    tok.save_pretrained(args.out)
    print(f"[train] saved adapter -> {args.out}")


if __name__ == "__main__":
    main()
