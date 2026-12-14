"""TC8 step 3: one LoRA adapter on LFM2.5-350M, at one rank. Session 15's CPU path, on our data.

    uv run --group week8 python use_case/finetune/train.py --rank 8
    uv run --group week8 python use_case/finetune/train.py --rank 8 --targets q_proj,k_proj,v_proj,out_proj,w1,w2,w3

Same pieces as Session 15: `LoraConfig`, `get_peft_model`, the `transformers` `Trainer`, and the prompt
masked with -100 so the loss is on the answer only (`--train-on-completions` in Unsloth's words; chosen on
purpose: the prompt is the app's fixed instructions and there is nothing in it to learn).

What differs from the session, and why:
  * The prompt is rendered with the app's `TOOLS`, because that is what the app sends at inference.
  * Epochs, not 60 steps: about 200 rows of about 800 tokens need more than 60 updates.
  * After training it answers the held-out rows (val.jsonl, never trained on, not the eval) and counts what
    parses and which ids are real. That is a cheap check before spending judge calls, not the eval.

Writes use_case/adapters/<name>/: the adapter weights, and card.json (`helpers.adapter.AdapterCard`) with
the base and its geometry, the training file and its hash, and the licence. The two eval numbers are added
by sweep.py once the harness has run: `card.gaps()` is not empty until then.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for p in (ROOT, ROOT / "01_Product_Engineering" / "challenge"):
    sys.path.insert(0, str(p))

BASE = "LiquidAI/LFM2.5-350M"
REVISION = "9921cd4d82c0e3986887aa4b376f9446729ef8a3"
LICENCE = ("LFM Open License v1.0 (lfm1.0). Commercial use is licensed only while the legal entity's annual "
           "revenue is under USD 10 million (section 5); above that it is not licensed. The adapter inherits this.")

ap = argparse.ArgumentParser()
ap.add_argument("--rank", type=int, required=True)
ap.add_argument("--alpha", type=int, help="default: 2 x rank, as in Session 15")
ap.add_argument("--targets", default="q_proj,v_proj", help="module names that get an adapter")
ap.add_argument("--epochs", type=float, default=6)
ap.add_argument("--lr", type=float, default=2e-4)
ap.add_argument("--data", default="train.jsonl", help="training file in use_case/finetune/ (train_v2.jsonl: see make_train.py)")
ap.add_argument("--cpu", action="store_true", help="train on the CPU (default: Apple MPS when available)")
ap.add_argument("--name", help="default: ai1-lfm350m-r<rank>, plus -all when more than q_proj,v_proj")
args = ap.parse_args()
alpha = args.alpha or 2 * args.rank
targets = args.targets.split(",")
version = "" if args.data == "train.jsonl" else "-" + args.data.removeprefix("train_").removesuffix(".jsonl")
name = args.name or f"ai1-lfm350m{version}-r{args.rank}" + ("" if targets == ["q_proj", "v_proj"] else "-all")
OUT = ROOT / "use_case" / "adapters" / name

import torch  # noqa: E402
from huggingface_hub import snapshot_download  # noqa: E402
from peft import LoraConfig, get_peft_model  # noqa: E402
from transformers import (AutoModelForCausalLM, AutoTokenizer, DataCollatorForSeq2Seq,  # noqa: E402
                          Trainer, TrainerCallback, TrainingArguments)

from helpers.adapter import AdapterCard  # noqa: E402
from suggest import TOOLS, framework, parse_answer  # noqa: E402

BASE_DIR = Path(snapshot_download(BASE, revision=REVISION))
TOKENIZER = AutoTokenizer.from_pretrained(BASE_DIR)


class FreeMpsCache(TrainerCallback):
    """Apple MPS keeps a pool per tensor shape and every batch here has a different length. Without this the
    first rank-8 run reached 21 GB, pushed the Mac 27 GB into swap and died after 35 minutes."""

    def on_substep_end(self, *_, **__):
        torch.mps.empty_cache()

    on_step_end = on_substep_end


def read(path: Path) -> list[list[dict]]:
    return [json.loads(line)["messages"] for line in path.read_text("utf-8").splitlines() if line.strip()]


def prompt_of(messages: list[dict]) -> str:
    return TOKENIZER.apply_chat_template(messages[:-1], tools=TOOLS, add_generation_prompt=True, tokenize=False)


def to_training_example(messages: list[dict]) -> dict:
    """Session 15's function, with the tools in the prompt. Prompt masked with -100: loss on the answer only."""
    prompt = prompt_of(messages)
    prompt_ids = TOKENIZER(prompt, add_special_tokens=False).input_ids
    full_ids = TOKENIZER(prompt + messages[-1]["content"] + TOKENIZER.eos_token, add_special_tokens=False).input_ids
    return {"input_ids": full_ids, "labels": [-100] * len(prompt_ids) + full_ids[len(prompt_ids):]}


def check_held_out(model, rows: list[list[dict]], device: str) -> dict:
    """Answer the held-out rows and count: does it parse, are the ids real, do they match the label's ids."""
    known = {c["id"] for c in framework()["competencies"]}
    parsed = real = named = hit = wanted = 0
    model.eval()
    for messages in rows:
        inputs = TOKENIZER(prompt_of(messages), return_tensors="pt", add_special_tokens=False).to(device)
        with torch.no_grad():
            out = model.generate(**inputs, max_new_tokens=640, do_sample=False, pad_token_id=TOKENIZER.pad_token_id)
        text = TOKENIZER.decode(out[0][inputs.input_ids.shape[1]:], skip_special_tokens=True)
        label = {s["skill_id"] for s in json.loads(messages[-1]["content"])["skills"]}
        wanted += len(label)
        try:
            answer = parse_answer(text)
            got = {str(s.get("skill_id")) for s in answer.get("skills") or [] if isinstance(s, dict)}
        except (ValueError, AttributeError):
            continue
        parsed += 1
        named += len(got)
        real += len(got & known)
        hit += len(got & label)
    return {"rows": len(rows), "parsed": parsed, "ids_named": named, "ids_real": real,
            "label_ids": wanted, "label_ids_found": hit}


def main() -> None:
    train_rows, val_rows = read(HERE / args.data), read(HERE / "val.jsonl")
    examples = [to_training_example(m) for m in train_rows]
    device = "cpu" if args.cpu or not torch.backends.mps.is_available() else "mps"
    model = get_peft_model(AutoModelForCausalLM.from_pretrained(BASE_DIR, dtype=torch.float32),
                           LoraConfig(r=args.rank, lora_alpha=alpha, target_modules=targets, task_type="CAUSAL_LM"))
    trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)
    print(f"{name}: r={args.rank} alpha={alpha} targets={targets} trainable={trainable:,} "
          f"rows={len(examples)} longest={max(len(e['input_ids']) for e in examples)} tokens, on {device}")

    started = time.perf_counter()
    trainer = Trainer(
        model=model,
        args=TrainingArguments(
            output_dir=str(OUT / "trainer"), num_train_epochs=args.epochs,
            per_device_train_batch_size=2, gradient_accumulation_steps=4,
            learning_rate=args.lr, use_cpu=device == "cpu", save_strategy="no", report_to=[],
            logging_steps=10, disable_tqdm=True, seed=8, dataloader_pin_memory=False),
        train_dataset=examples,
        data_collator=DataCollatorForSeq2Seq(TOKENIZER, padding=True),
        callbacks=[FreeMpsCache()] if device == "mps" else [],
    )
    trainer.train()
    if device == "mps":
        print(f"MPS memory at the end: {torch.mps.driver_allocated_memory() / 2**30:.1f} GB")
    seconds = time.perf_counter() - started
    losses = [entry["loss"] for entry in trainer.state.log_history if "loss" in entry]
    losses = losses or [float("nan")]   # fewer than logging_steps updates: a smoke run
    held = check_held_out(model, val_rows, device)
    print(f"trained in {seconds:.0f}s; loss {losses[0]:.3f} -> {losses[-1]:.3f}; held-out {held}")

    model.save_pretrained(OUT)
    # PEFT records the base as the local cache path it was loaded from. Record what it is instead: the
    # model id and the revision, which is what the next person can load.
    config_path = OUT / "adapter_config.json"
    config = json.loads(config_path.read_text("utf-8"))
    config.update(base_model_name_or_path=BASE, revision=REVISION)
    config_path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    (OUT / "README.md").unlink(missing_ok=True)   # PEFT's blank model-card template; card.json is the card
    if (OUT / "trainer").exists() and not any((OUT / "trainer").iterdir()):
        (OUT / "trainer").rmdir()
    card = AdapterCard(name=name, base_model=BASE, base_licence=LICENCE, base_revision=REVISION,
                       rank=args.rank, alpha=alpha, target_modules=targets, trained_at=date.today().isoformat())
    card.record_base(BASE_DIR / "config.json")
    card.record_data(HERE.relative_to(ROOT) / args.data, rows=len(examples), notes=(
        "Model-written AI-1 inputs (make_train.py; none within 0.5 character-4-gram Jaccard of an eval input), "
        "labelled by Claude Haiku 5.5 through suggest.find_skills and filtered by the app's own checks. "
        "Distilled from the closed model; no real user text. sha256 is the first 32 hex characters."))
    card.notes = json.dumps({
        "method": "LoRA (PEFT), float32, loss on the answer only (prompt masked with -100)",
        "epochs": args.epochs, "learning_rate": args.lr, "batch": "2 x 4 accumulation", "seed": 8,
        "trainable_parameters": trainable, "train_seconds": round(seconds), "device": device,
        "loss_first_last": [round(losses[0], 4), round(losses[-1], 4)], "held_out": held})
    card.save(OUT / "card.json")
    print(f"saved {OUT.relative_to(ROOT)}; card gaps until the harness has run: {card.gaps()}")


if __name__ == "__main__":
    main()
