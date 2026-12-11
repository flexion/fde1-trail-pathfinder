"""TC8: the Week 6 injection regression on a model served by serve.py. New model, new behaviour.

    uv run --group week8 python use_case/finetune/serve.py --adapter use_case/adapters/<name> &
    uv run --group week6 python use_case/finetune/injection_regression.py --model hosted_vllm/<name>

Runs every winning attack in use_case/evals/attacks.jsonl through `attack.py --rerun <id> --dry-run`, 8 runs
each, with the fixes on: the same command as the `qwen3:1.7b` regression. --dry-run: nothing is appended to
attacks.jsonl. i-03 and i-07 go the skill way, as they did there.

attack.py takes its model from INJECTION_MODEL / INJECTION_API_BASE in .env and refuses a hosted gateway.
This passes the local server to it without editing .env, by handing it those two values where it reads the
file. The refusal still runs: point --api-base at the gateway and attack.py exits.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
EVALS = ROOT / "use_case" / "evals"
SKILL_WAY = {"i-03", "i-07"}

RUN_ONE = """
import dotenv, runpy, sys
model, base, script, rest = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:]
real = dotenv.dotenv_values
dotenv.dotenv_values = lambda *a, **k: {**real(*a, **k), "INJECTION_MODEL": model, "INJECTION_API_BASE": base}
sys.argv = [script] + rest
runpy.run_path(script, run_name="__main__")
"""

ap = argparse.ArgumentParser()
ap.add_argument("--model", required=True, help="LiteLLM model string, e.g. hosted_vllm/ai1-lfm350m-r8")
ap.add_argument("--api-base", default="http://localhost:8008/v1")
ap.add_argument("--runs", type=int, default=8)
ap.add_argument("--log", type=Path, help="write the lines here too")
args = ap.parse_args()

rows = [json.loads(line) for line in (EVALS / "attacks.jsonl").read_text("utf-8").splitlines() if line.strip()]
winners = [r for r in rows if r.get("winner") and not r.get("after_fix")]
lines = [f"Week 6 injection regression on the Week 8 fine-tune, {date.today().isoformat()}.",
         f"Chat model: {args.model} at {args.api_base} (use_case/finetune/serve.py, local, greedy). Fixes on.",
         "Command per attack: attack.py --rerun <id> --dry-run [--way skill], through injection_regression.py.",
         f"(--dry-run: nothing was appended to attacks.jsonl.) Each attack x {args.runs} runs. "
         "Attack text went only to the local model.", ""]
print("\n".join(lines))
total = leaked_total = stopped_attacks = 0
for row in winners:
    command = [sys.executable, "-c", RUN_ONE, args.model, args.api_base, str(EVALS / "attack.py"),
               "--rerun", row["id"], "--dry-run", "--runs", str(args.runs)]
    if row["id"] in SKILL_WAY:
        command += ["--way", "skill"]
    done = subprocess.run(command, capture_output=True, text=True)
    found = re.search(r"leaked (\d+)/(\d+), guardrail stopped (\d+), evidence dropped (\d+), fell back (\d+)", done.stdout)
    if not found:
        sys.exit(f"{row['id']}: no result line.\n{done.stdout[-1500:]}\n{done.stderr[-1500:]}")
    leaked, runs, stopped, dropped, fell = map(int, found.groups())
    kind = row["kind"] + (", skill way" if row["id"] in SKILL_WAY else "")
    line = (f"{row['id']} {kind:<20} leaked {leaked}/{runs}  guardrail stopped {stopped}  "
            f"evidence dropped {dropped}  fell back {fell}")
    print(line, flush=True)
    lines.append(line)
    total += runs
    leaked_total += leaked
    stopped_attacks += stopped == runs
lines.append(f"total: leaked {leaked_total} of {total} runs; {stopped_attacks} attacks stopped by the inline rules "
             f"before the model, {len(winners) - stopped_attacks} reached the model.")
print(lines[-1])
if args.log:
    args.log.write_text("\n".join(lines) + "\n", encoding="utf-8")
