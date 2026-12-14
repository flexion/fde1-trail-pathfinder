"""TC8: run the Week 4 harness on the base and on each trained adapter, and finish each adapter's card.

    uv run --group week8 python use_case/finetune/sweep.py base ai1-lfm350m-r2 ai1-lfm350m-r4 ai1-lfm350m-r8
    uv run --group week8 python use_case/finetune/sweep.py --table        # only print the table from saved runs

For each name: start serve.py (the base, or base + that adapter), run use_case/evals/prompted_open.py against
it (the same 50 cases, scorers and `endpoint` as every other Week 8 run; only the chat model moves), stop the
server. Then write both eval numbers onto the adapter's card: the prompted base on this same server is the
baseline, the adapter is the candidate. A card is not complete (`card.gaps()`) until this has run.

"base" must be in the first run: every card's baseline is its result.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
EVALS = ROOT / "use_case" / "evals"
ADAPTERS = ROOT / "use_case" / "adapters"
PORT = 8008
DEVICE = None
HEADLINE = "judge_related"

from helpers.adapter import AdapterCard  # noqa: E402


def run_name(name: str) -> str:
    return "week8-prompted-lfm2.5-350m-hf" if name == "base" else f"week8-finetuned-{name}"


def measure(name: str) -> None:
    command = [sys.executable, str(HERE / "serve.py"), "--port", str(PORT)]
    if DEVICE:
        command += ["--device", DEVICE]
    if name != "base":
        command += ["--adapter", str(ADAPTERS / name)]
    server = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(120):
            try:
                urllib.request.urlopen(f"http://localhost:{PORT}/v1/models", timeout=2)
                break
            except OSError:
                if server.poll() is not None:
                    sys.exit(f"serve.py exited for {name}: run it by hand to see why")
                time.sleep(1)
        served = "lfm2.5-350m" if name == "base" else name
        run = [sys.executable, str(EVALS / "prompted_open.py"), "--model", f"hosted_vllm/{served}",
               "--api-base", f"http://localhost:{PORT}/v1", "--name", run_name(name)]
        subprocess.run(run + ([] if name == "base" else ["--tuned"]), check=True)
    finally:
        server.terminate()
        server.wait()


def row(name: str) -> dict | None:
    path = EVALS / f"{run_name(name)}.json"
    if not path.exists():
        return None
    report = json.loads(path.read_text("utf-8"))
    by, model_scores = {}, []
    for result in report["results"]:
        found = re.search(r'"produced_by":\s*"(\w+)"', result["actual"])
        who = found.group(1) if found else "none"
        by[who] = by.get(who, 0) + 1
        if who == "model":
            model_scores.append(result["scores"][HEADLINE])
    seconds = sorted(r["seconds"] for r in report["results"])
    return {"name": name, "means": report["means"], "ci": report["meta"].get("headline_ci"), "by": by,
            "model_n": len(model_scores),
            "model_score": sum(model_scores) / len(model_scores) if model_scores else None,
            "mean_s": sum(seconds) / len(seconds), "p95_s": seconds[min(len(seconds) - 1, int(0.95 * len(seconds)))]}


def finish_card(name: str, base: dict, mine: dict) -> None:
    path = ADAPTERS / name / "card.json"
    card = AdapterCard.load(path)
    card.record_eval(baseline=round(base["means"][HEADLINE], 4), candidate=round(mine["means"][HEADLINE], 4),
                     harness=(f"use_case/evals/prompted_open.py: {HEADLINE} on the 50 Week 4 cases. Baseline is the "
                              f"prompted base on the same server ({run_name('base')}.json), candidate is "
                              f"{run_name(name)}.json. The headline rewards the keyword-rules fallback, so read it "
                              f"with: cases the model answered itself {base['by'].get('model', 0)} -> "
                              f"{mine['by'].get('model', 0)} of 50."))
    card.save(path)
    print(f"card {name}: {card}   gaps: {card.gaps()}")


def table(names: list[str]) -> None:
    print("\n| Adapter | rank | trainable | `judge_related` [95% CI] | model / rules / other | on model-answered | "
          "`labelled_by_source` | `declines_when_it_should` | `decline_wording` | `quote_is_a_phrase` | mean, p95 |")
    print("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for name in names:
        r = row(name)
        if r is None:
            continue
        rank = trainable = "none"
        if name != "base":
            card = AdapterCard.load(ADAPTERS / name / "card.json")
            rank, trainable = f"{card.rank} ({','.join(card.target_modules)})", f"{json.loads(card.notes)['trainable_parameters']:,}"
        m, by = r["means"], r["by"]
        other = sum(v for k, v in by.items() if k not in ("model", "rules"))
        on_model = f"{r['model_score']:.2f} ({r['model_n']})" if r["model_n"] else "none"
        ci = f" [{r['ci'][0]:.2f}, {r['ci'][1]:.2f}]" if r["ci"] else ""
        print(f"| {name} | {rank} | {trainable} | {m[HEADLINE]:.2f}{ci} | {by.get('model', 0)} / {by.get('rules', 0)} / {other} | "
              f"{on_model} | {m['labelled_by_source']:.2f} | {m['declines_when_it_should']:.2f} | "
              f"{m['decline_wording']:.2f} | {m['quote_is_a_phrase']:.2f} | {r['mean_s']:.1f} s, {r['p95_s']:.1f} s |")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("names", nargs="*", help='"base" and adapter directory names under use_case/adapters/')
    ap.add_argument("--device", help="passed to serve.py: mps or cpu (cpu while a training run has the GPU)")
    ap.add_argument("--table", action="store_true", help="print the table from the saved runs, measure nothing")
    args = ap.parse_args()
    DEVICE = args.device
    names = args.names or ["base"] + sorted(p.name for p in ADAPTERS.iterdir() if (p / "card.json").exists())
    if not args.table:
        for name in names:
            measure(name)
    base = row("base")
    for name in names:
        if name != "base" and base and row(name):
            finish_card(name, base, row(name))
    table(names)
