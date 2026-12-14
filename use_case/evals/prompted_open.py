"""TC8 step 1: the prompted open model, on the Week 4 harness. No training.

    uv run python use_case/evals/prompted_open.py --limit 3     # smoke test, saves nothing
    uv run python use_case/evals/prompted_open.py               # all 50, saves, compares to baseline.json
    uv run python use_case/evals/prompted_open.py --model ollama_chat/gemma4:e4b
    uv run python use_case/evals/prompted_open.py --model hosted_vllm/ai1-lfm350m-r8 --api-base http://localhost:8008/v1 \
        --name week8-finetuned-lfm2.5-350m-r8 --tuned                # a fine-tune, served by use_case/finetune/serve.py
    uv run python use_case/evals/prompted_open.py --gateway-model openai/bedrock/us.anthropic.claude-haiku-5-5 \
        --name baseline-haiku-5-5                                  # the closed model the deployed app calls

Same cases, same scorers, same `endpoint` as run.py: only the chat model changes. This never
writes baseline.json (run.py --save does, and it is the file TC8 is measured against).

Why this is not just `LLM_MODEL=... run.py`:
  * run.py loads .env with override=True, so a shell override is silently undone and you would
    score the closed model while believing it was the open one.
  * The judge (judge_related) reads LLM_API_BASE and LLM_EXTRA_HEADERS too. Pointed at Ollama it
    would call claude-sonnet there, error, and helpers.harness would score every case 0.
  * Embeddings (retrieval and the evidence check) must keep the gateway, or the model is no
    longer the only thing that changed.
So: read .env as-is (gateway values), pin the judge and embeddings to the gateway, then point
only the chat model at the local server, all before suggest.py imports llm.py.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

ap = argparse.ArgumentParser()
ap.add_argument("--model", default=None, help="LiteLLM model string for a local chat model (default ollama_chat/qwen3:1.7b)")
ap.add_argument("--gateway-model", help="run this model through the gateway instead (the closed model); nothing goes local")
ap.add_argument("--baseline", default="baseline-haiku-5-5.json", help="file in use_case/evals/ to compare against, if it exists")
ap.add_argument("--api-base", default="http://localhost:11434", help="where the chat model is served")
ap.add_argument("--limit", type=int, help="first N cases only: a smoke test, nothing is saved")
ap.add_argument("--name", help="run name (default: week8-prompted-<model>)")
ap.add_argument("--tuned", action="store_true", help="the model is a fine-tune (use_case/finetune/serve.py --adapter): recorded in the run's meta")
args = ap.parse_args()

# 1. The gateway, exactly as .env has it. override=False: nothing already exported is touched.
load_dotenv(ROOT / ".env", override=False)
GATEWAY_BASE = os.environ.get("LLM_API_BASE")
GATEWAY_HEADERS = os.environ.get("LLM_EXTRA_HEADERS", "")

from helpers import config  # noqa: E402

gateway_cfg = config.from_env(ROOT)                 # the judge's endpoint: the gateway
config.from_env = lambda root: gateway_cfg          # judge_related calls this lazily

# 2. Embeddings stay on the gateway; llm.py reads these at import.
os.environ["EMBED_API_BASE"] = GATEWAY_BASE or ""
os.environ["EMBED_EXTRA_HEADERS"] = GATEWAY_HEADERS

# 3. Only the chat model moves. No gateway key or headers go to the local server.
if args.gateway_model:
    os.environ["LLM_MODEL"] = args.gateway_model            # the closed model, on the gateway like the judge
    chat_model, chat_base = args.gateway_model, GATEWAY_BASE
else:
    chat_model = args.model or "ollama_chat/qwen3:1.7b"
    chat_base = args.api_base
    os.environ["LLM_MODEL"] = chat_model
    os.environ["LLM_API_BASE"] = chat_base
    os.environ["LLM_EXTRA_HEADERS"] = "{}"

from helpers import harness as h  # noqa: E402
from harness import HEADLINE, SCORERS, bootstrap_ci, endpoint, judge_related, load_cases  # noqa: E402
import harness as eval_harness  # noqa: E402  (use_case/evals/harness.py, for the preflight)

import litellm  # noqa: E402

litellm.suppress_debug_info = True


def preflight(cases: list[dict]) -> None:
    """One judge call, outside h.run, so a misrouted judge stops the run instead of scoring 0."""
    case = next(c for c in cases if not c["output"].get("declined"))
    score = judge_related(json.dumps(case["output"]), case)
    print(f"preflight: judge reachable (golden answer scored {score:.2f} on {case['id']})")


def p95(values: list[float]) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(0.95 * len(ordered)))]


def main() -> None:
    cases = load_cases()
    smoke = args.limit is not None
    if smoke:
        cases = cases[: args.limit]
    print(f"chat model : {chat_model} @ {chat_base}")
    print(f"embeddings : {os.environ['EMBED_API_BASE']}   judge: {eval_harness.JUDGE_MODEL} on the gateway")
    preflight(cases)

    name = args.name or "week8-prompted-" + chat_model.split("/")[-1].replace(":", "-")
    report = h.run(
        cases, endpoint, {**SCORERS, HEADLINE: judge_related}, name=name,
        meta={"headline": HEADLINE, "system": "endpoint", "model": chat_model, "api_base": chat_base,
              "thinking": "model default", "tuned": args.tuned, "measured": date.today().isoformat()},
        progress=lambda i, n: print(f"  {i}/{n}", end="\r", flush=True),
    )
    seconds = [r.seconds for r in report.results]
    low, high = bootstrap_ci([r.scores[HEADLINE] for r in report.results])
    report.meta.update(headline_ci=[round(low, 3), round(high, 3)], p95_seconds=round(p95(seconds), 2))

    print(f"\n{report}")
    print(f"headline {HEADLINE}: {report.means[HEADLINE]:.2f}  95% CI [{low:.2f}, {high:.2f}]  n={report.n}")
    print(f"latency per case: mean {sum(seconds) / len(seconds):.1f}s  p95 {p95(seconds):.1f}s  total {report.seconds:.0f}s")
    # suggest() falls back to keyword rules when the model fails, and a rules answer can score well.
    # Count who actually answered, or a high number here may not be the model's.
    produced = {}
    for r in report.results:
        found = re.search(r'"produced_by":\s*"(\w+)"', r.actual)
        produced[found.group(1) if found else "unknown"] = produced.get(found.group(1) if found else "unknown", 0) + 1
    report.meta["produced_by"] = produced
    print(f"answered by: {produced}")
    for r in report.results:
        if r.error:
            print(f"  case {r.index} raised: {r.error.strip().splitlines()[-1]}")

    if smoke:
        print("\n--limit given: nothing saved, no comparison (a subset cannot match the baseline's fingerprint).")
        return
    out = h.save(report, HERE / f"{name}.json")
    print(f"saved {out.relative_to(ROOT)}")
    base = HERE / args.baseline
    if base.exists() and base.name != f"{name}.json":
        print(h.compare(h.load(base), report))


if __name__ == "__main__":
    main()
