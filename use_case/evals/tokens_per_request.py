"""TC8: tokens and model calls per request, for the cost row. Measured, not priced.

    uv run python use_case/evals/tokens_per_request.py --gateway-model openai/bedrock/us.anthropic.claude-haiku-5-5
    uv run python use_case/evals/tokens_per_request.py --model ollama_chat/qwen3:1.7b

Runs the same 50 cases through the same `endpoint` as run.py and sums `usage` from every chat call
(litellm.completion) per request. Embedding calls are not counted: they go to the gateway on both sides, so they
are the same cost either way. The judge is not called. Nothing here knows a price; cost per 1k requests is
tokens x a price per million, and the price has to be looked up with a source.

Same env handling as prompted_open.py: with --model, only the chat model moves to the local server.
Writes use_case/evals/tokens_<name>.json.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

ap = argparse.ArgumentParser()
ap.add_argument("--model", help="LiteLLM model string for a local chat model")
ap.add_argument("--gateway-model", help="LiteLLM model string for a model on the gateway (the closed model)")
ap.add_argument("--api-base", default="http://localhost:11434")
ap.add_argument("--name", help="output name (default: closed, or the model's name)")
ap.add_argument("--limit", type=int)
args = ap.parse_args()

load_dotenv(ROOT / ".env", override=False)
if args.gateway_model:
    os.environ["LLM_MODEL"] = args.gateway_model
if args.model:
    os.environ["EMBED_API_BASE"] = os.environ.get("LLM_API_BASE", "")
    os.environ["EMBED_EXTRA_HEADERS"] = os.environ.get("LLM_EXTRA_HEADERS", "")
    os.environ["LLM_MODEL"] = args.model
    os.environ["LLM_API_BASE"] = args.api_base
    os.environ["LLM_EXTRA_HEADERS"] = "{}"

import litellm  # noqa: E402

litellm.suppress_debug_info = True
from harness import endpoint, load_cases  # noqa: E402

tally = {"calls": 0, "prompt": 0, "completion": 0}
_completion = litellm.completion


def counting_completion(*a, **kw):
    response = _completion(*a, **kw)
    usage = getattr(response, "usage", None)
    tally["calls"] += 1
    if usage:
        tally["prompt"] += usage.prompt_tokens or 0
        tally["completion"] += usage.completion_tokens or 0
    return response


litellm.completion = counting_completion   # suggest.find_skills imports it at call time


def p95(values):
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(0.95 * len(ordered)))]


def main() -> None:
    model = args.model or args.gateway_model or os.environ.get("LLM_MODEL")
    name = args.name or model.split("/")[-1].replace(":", "-")
    cases = load_cases()[: args.limit]
    print(f"model: {model}   cases: {len(cases)}")
    rows = []
    for i, case in enumerate(cases):
        before = dict(tally)
        started = time.perf_counter()
        try:
            endpoint(case["input"])
            error = None
        except Exception as exc:   # a failed request still cost the tokens it used
            error = f"{type(exc).__name__}: {str(exc)[:120]}"
        rows.append({"id": case["id"], "calls": tally["calls"] - before["calls"],
                     "prompt": tally["prompt"] - before["prompt"],
                     "completion": tally["completion"] - before["completion"],
                     "seconds": round(time.perf_counter() - started, 2), "error": error})
        print(f"  {i + 1}/{len(cases)}", end="\r", flush=True)
    n = len(rows)
    total = [r["prompt"] + r["completion"] for r in rows]
    model_requests = [r for r in rows if r["calls"] > 0]
    summary = {
        "model": model, "n": n, "requests_that_called_the_model": len(model_requests),
        "model_calls_total": sum(r["calls"] for r in rows),
        "prompt_tokens_total": sum(r["prompt"] for r in rows),
        "completion_tokens_total": sum(r["completion"] for r in rows),
        "tokens_per_request_mean": round(sum(total) / n, 1), "tokens_per_request_p95": p95(total),
        "prompt_tokens_per_request_mean": round(sum(r["prompt"] for r in rows) / n, 1),
        "completion_tokens_per_request_mean": round(sum(r["completion"] for r in rows) / n, 1),
        "errors": sum(1 for r in rows if r["error"]),
    }
    out = HERE / f"tokens_{name}.json"
    out.write_text(json.dumps({"summary": summary, "requests": rows}, indent=2) + "\n", encoding="utf-8")
    print()
    print(json.dumps(summary, indent=2))
    print(f"saved {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
