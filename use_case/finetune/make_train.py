"""TC8 step 3: the training set for the fine-tune. New inputs, labelled by the closed model through the app.

    uv run python use_case/finetune/make_train.py inputs            # write inputs.jsonl (model-written, none from the eval)
    uv run python use_case/finetune/make_train.py label             # the closed model labels them -> labelled.jsonl
    uv run python use_case/finetune/make_train.py convert           # -> train.jsonl, val.jsonl: one {"messages": [...]} per line
    uv run python use_case/finetune/make_train.py label --limit 3   # smoke test

Why there is a new set at all. The README says to train on Week 2's synthetic output. Ours
(`use_case/data/synthetic_v1.jsonl`) is for the gap task we left at the 2026-10-28 pivot, and the Week 4
set (`use_case/evals/synthetic.jsonl`) is broken answers to the eval's own 16 inputs. Training on either is
training on the wrong task or on the test. So:

  inputs   The same prompt and the same spread of people as the eval's 37 generated inputs (make_traces.py),
           seven times over, written by the same model. Anything close to one of the 50 eval inputs is
           dropped (character 4-gram Jaccard, helpers.sdg), and so are near-duplicates of each other.
  label    Each input goes through `suggest.find_skills` with the deployed closed model (Claude Haiku 5.5 on
           the gateway), the search tool on: the same call the app makes. Then the app's own checks run on
           the answer (known id, her exact words, the evidence check). Only what passes becomes the label.
           A request the model did not answer in MAX_TURNS is dropped, not guessed.
  convert  The model sees exactly what the app sends: SYSTEM and her text with the chip skills. The answer
           is the JSON the app parses. Two things are shortened, because the app reads neither: a chip
           verdict of "silent" is left out (absent means silent), and a decline carries one fixed reason.

train_v2.jsonl exists because the first sweep (train.jsonl, ranks 2, 8, 32) failed the same four eval cases
at every rank: inputs with no background chip, where the tuned model named no skill and the app declined.
The cause was in the data, not the rank: 23 of the 208 labelled rows have no chip skills and only 8 of those
carry a skill, so the set taught "no chip list, name nothing". v2 adds every skill-bearing training row a
second time with the chips removed and the same skills: her words support those skills whatever she
ticked (the evidence check passed on her words alone). No eval input is used, and val.jsonl is unchanged.

So this is distillation: the labels are the closed model's answers, filtered by code. It teaches the small
model the 55 skill ids and the answer shape. It does not teach it to search: the label is the final answer,
so the tuned model answers in one call, as `qwen3:1.7b` already does unprompted.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from dotenv import load_dotenv

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
APP = ROOT / "01_Product_Engineering" / "challenge"
EVALS = ROOT / "use_case" / "evals"
for p in (ROOT, APP, EVALS):
    sys.path.insert(0, str(p))

INPUTS, LABELLED = HERE / "inputs.jsonl", HERE / "labelled.jsonl"
TRAIN, VAL = HERE / "train.jsonl", HERE / "val.jsonl"
TRAIN_V2 = HERE / "train_v2.jsonl"
TEACHER = "openai/bedrock/us.anthropic.claude-haiku-5-5"
TIMES = 7             # the eval's spread of 34 written inputs, this many times over
NEAR_EVAL = 0.5       # drop a generated input this close to any eval input
NEAR_EACH_OTHER = 0.6
VAL_SHARE = 0.1
DECLINE_REASON = "No task, tool or trail feature is named."


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def make_inputs() -> None:
    load_dotenv(ROOT / ".env", override=False)
    from helpers import config
    from helpers.judge import parse_json
    from helpers.llm import chat
    from helpers.sdg import jaccard, shingles
    from make_traces import BACKGROUNDS, PROMPT, SPREAD

    cfg = config.from_env(ROOT)   # the model that wrote the eval's generated inputs, so the spread matches
    jobs = [(who, count, batch) for count, who in SPREAD for batch in range(TIMES)]

    def write(job):
        who, count, batch = job
        prompt = PROMPT.format(n=count, who=who, backgrounds=", ".join(BACKGROUNDS))
        prompt += (f"\n\nThis is batch {batch + 1} of {TIMES}. Make these different people from the usual first "
                   "examples: other regions, employers, tasks, tools, seasons and levels of confidence.")
        items = (parse_json(chat(cfg, prompt)) or {}).get("items", [])
        return [(who, item) for item in items if isinstance(item, dict)]

    with ThreadPoolExecutor(max_workers=6) as pool:
        written = [pair for batch in pool.map(write, jobs) for pair in batch]

    eval_texts = [json.loads(line)["input"]["text"] for line in (EVALS / "trace_inputs.jsonl").read_text("utf-8").splitlines()]
    eval_sets = [shingles(t) for t in eval_texts if t.strip()]
    kept, kept_sets, near_eval, near_other, closest = [], [], 0, 0, 0.0
    for who, item in written:
        text = str(item.get("text", "")).strip()
        if not text:
            continue
        mine = shingles(text)
        to_eval = max(jaccard(mine, other) for other in eval_sets)
        if to_eval >= NEAR_EVAL:
            near_eval += 1
            continue
        if any(jaccard(mine, other) >= NEAR_EACH_OTHER for other in kept_sets):
            near_other += 1
            continue
        closest = max(closest, to_eval)
        backgrounds = [b for b in item.get("backgrounds", []) if b in BACKGROUNDS]
        kept.append({"id": f"ft-{len(kept) + 1:03d}", "persona": who, "to_eval": round(to_eval, 3),
                     "input": {"backgrounds": backgrounds, "text": text, "rejected": []}})
        kept_sets.append(mine)
    write_jsonl(INPUTS, kept)
    print(f"{len(written)} written by {cfg.llm_model}; dropped {near_eval} near an eval input (>= {NEAR_EVAL}) and "
          f"{near_other} near each other (>= {NEAR_EACH_OTHER}); kept {len(kept)} -> {INPUTS.relative_to(ROOT)}")
    print(f"closest kept input to any eval input: Jaccard {closest:.2f}")


def label(limit: int | None) -> None:
    # The teacher is the deployed closed model on the gateway. Set before llm.py reads LLM_MODEL.
    os.environ["LLM_MODEL"] = TEACHER
    load_dotenv(ROOT / ".env", override=False)
    # suggest.embed() rewrites the whole cache file after new embeddings. Six threads doing that to the
    # shared file is how it gets corrupted, so this run works on its own copy.
    scratch = Path(os.environ.get("TMPDIR", "/tmp")) / "ai1_train_embeddings_cache.json"
    shared = ROOT / "use_case" / "data" / "embeddings_cache.json"
    if shared.exists() and not scratch.exists():
        shutil.copy(shared, scratch)
    os.environ["EMBED_CACHE"] = str(scratch)

    import litellm
    import suggest
    from rails import rules_stop

    litellm.suppress_debug_info = True
    known = {c["id"] for c in suggest.framework()["competencies"]}
    known_bg = {b["id"] for b in suggest.framework()["backgrounds"]}
    suggest.chunk_matrix()   # embed the wiki once, here, before the threads start
    # From here the cache stays in memory. embed() rewrites the whole file (50 MB and growing) after every
    # new quote, which took more time than the model calls did; an unwritable path makes it skip the write.
    suggest.EMBED_CACHE = scratch.parent / "no-such-directory" / scratch.name

    rows = read_jsonl(INPUTS)[:limit]
    done = {r["id"]: r for r in read_jsonl(LABELLED)} if LABELLED.exists() and limit is None else {}

    def one(row: dict) -> dict:
        if row["id"] in done:
            return done[row["id"]]
        text = row["input"]["text"]
        if rules_stop(text):
            return {**row, "skipped": "stopped by the inline guardrail rules before any model"}
        chips = suggest.from_backgrounds([b for b in row["input"]["backgrounds"] if b in known_bg])
        meter = suggest.Meter()
        started = time.perf_counter()
        try:
            answer = suggest.find_skills(text, chips, meter=meter)
        except Exception as exc:   # no answer in MAX_TURNS, unparseable reply, gateway error
            return {**row, "skipped": f"{type(exc).__name__}: {str(exc)[:120]}", "calls": meter.calls}
        skills, dropped = [], []
        for item in answer.get("skills") or []:
            if not isinstance(item, dict):
                continue
            sid = str(item.get("skill_id", "")).split("#")[0]
            quote = (item.get("quote") or "").strip().strip('"')
            # The same three checks as suggest.from_text_model, in the same order.
            if sid not in known or not quote or quote.casefold() not in text.casefold():
                dropped.append({"skill_id": sid, "quote": quote, "why": "unknown id or quote not in her text"})
            elif not suggest.backed(sid, quote):
                dropped.append({"skill_id": sid, "quote": quote, "why": "evidence check"})
            elif sid not in {s["skill_id"] for s in skills}:
                skills.append({"skill_id": sid, "quote": quote})
        listed, verdicts = {s.skill_id for s in chips}, []
        for item in answer.get("chips") or []:
            if not isinstance(item, dict):
                continue
            sid, verdict = str(item.get("skill_id", "")), item.get("verdict")
            quote = str(item.get("quote") or "").strip().strip('"')
            in_text = bool(quote) and quote.casefold() in text.casefold()
            if sid in listed and verdict in ("supported", "points_away") and in_text \
                    and sid not in {v["skill_id"] for v in verdicts}:
                verdicts.append({"skill_id": sid, "verdict": verdict, "quote": quote})
        return {**row, "teacher": TEACHER, "teacher_declined": bool(answer.get("declined")),
                "chip_skills": [s.skill_id for s in chips], "skills": skills, "chips": verdicts,
                "dropped": dropped, "calls": meter.calls, "tokens": meter.total_tokens,
                "seconds": round(time.perf_counter() - started, 1)}

    out = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        for i, result in enumerate(pool.map(one, rows), 1):
            out.append(result)
            print(f"  {i}/{len(rows)}", end="\r", flush=True)
            if limit is None and i % 20 == 0:
                write_jsonl(LABELLED, out)   # a gateway outage must not cost the rows already paid for
    labelled = [r for r in out if "skipped" not in r]
    print(f"\nlabelled {len(labelled)} of {len(out)}; skipped {len(out) - len(labelled)}; "
          f"{sum(r.get('tokens', 0) for r in labelled):,} teacher tokens; "
          f"{sum(len(r['dropped']) for r in labelled)} skills dropped by the app's checks")
    if limit is not None:
        for r in out:
            print(json.dumps({k: r.get(k) for k in ("id", "skills", "chips", "dropped", "skipped", "calls")})[:600])
        return
    write_jsonl(LABELLED, out)
    print(f"-> {LABELLED.relative_to(ROOT)}")


def target(row: dict) -> dict:
    """The answer the small model is trained to give: the app's reply shape, nothing the app does not read."""
    declined = not row["skills"] and row["teacher_declined"]
    return {"skills": row["skills"], "chips": row["chips"], "declined": declined,
            "reason": DECLINE_REASON if declined else None}


def convert() -> None:
    import suggest
    from helpers.adapter import fingerprint_file

    by_id = {c["id"]: c for c in suggest.framework()["competencies"]}
    rows = [r for r in read_jsonl(LABELLED) if "skipped" not in r]
    random.Random(8).shuffle(rows)
    held = max(1, round(len(rows) * VAL_SHARE))
    for path, part in ((VAL, rows[:held]), (TRAIN, rows[held:])):
        lines = []
        for r in part:
            chips = [suggest.suggestion(sid, suggest.Confidence.CHECK, "") for sid in r["chip_skills"] if sid in by_id]
            lines.append({"messages": [
                {"role": "system", "content": suggest.SYSTEM},
                {"role": "user", "content": suggest.chip_prompt(r["input"]["text"], chips)},
                {"role": "assistant", "content": json.dumps(target(r), ensure_ascii=False)}]})
        write_jsonl(path, lines)
        if path == TRAIN:
            # v2: see the docstring. The same rows, plus each skill-bearing row again with no chips picked.
            bare = [{"messages": [
                {"role": "system", "content": suggest.SYSTEM},
                {"role": "user", "content": r["input"]["text"]},
                {"role": "assistant", "content": json.dumps({**target(r), "chips": []}, ensure_ascii=False)}]}
                for r in part if r["skills"] and r["chip_skills"]]
            write_jsonl(TRAIN_V2, lines + bare)
            print(f"{TRAIN_V2.relative_to(ROOT)}: {len(lines) + len(bare)} rows ({len(bare)} added with no chips), "
                  f"sha256 {fingerprint_file(TRAIN_V2)}")
        used = {s["skill_id"] for r in part for s in r["skills"]}
        print(f"{path.relative_to(ROOT)}: {len(part)} rows, sha256 {fingerprint_file(path)}; "
              f"{sum(1 for r in part if target(r)['declined'])} declines, "
              f"{sum(1 for r in part if not r['skills'] and not target(r)['declined'])} with no skill and no decline, "
              f"{len(used)} of {len(by_id)} skill ids appear")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["inputs", "label", "convert"])
    ap.add_argument("--limit", type=int, help="label: first N only, print them, save nothing")
    args = ap.parse_args()
    {"inputs": make_inputs, "label": lambda: label(args.limit), "convert": convert}[args.step]()
