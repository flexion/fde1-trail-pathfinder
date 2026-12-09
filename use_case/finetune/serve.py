"""TC8: serve the base model, or the base plus one adapter, behind /v1/chat/completions.

    uv run --group week8 python use_case/finetune/serve.py                                   # the base, prompted
    uv run --group week8 python use_case/finetune/serve.py --adapter use_case/adapters/ai1-lfm350m-r8
    uv run python use_case/evals/prompted_open.py --model hosted_vllm/ai1-lfm350m-r8 \
        --api-base http://localhost:8008/v1 --name week8-finetuned-lfm2.5-350m-r8 --tuned

Why not Ollama, which served the other open models: it needs a GGUF, and a conversion and a quantisation
between the trained weights and the measured ones is two more things that can differ. This loads the same
float32 weights the trainer saw, through the tokenizer's own chat template, so the base and every rank are
served the same way and the adapter is the only difference between two rows of the sweep.

The adapter's card is checked against the base before anything loads (`AdapterCard.verify_base`): the wrong
base does not raise, it answers fluently and wrongly.

Tools are passed to the chat template, as the app sends them. LFM2.5 writes a tool call as
`<|tool_call_start|>[name(arg='value')]<|tool_call_end|>`; that is parsed back into OpenAI `tool_calls`, so
the base model can search if it chooses to. Greedy decoding. One request at a time.
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
import time
import uuid
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

BASE = "LiquidAI/LFM2.5-350M"
REVISION = "9921cd4d82c0e3986887aa4b376f9446729ef8a3"
TOOL_CALL = re.compile(r"<\|tool_call_start\|>(.*?)<\|tool_call_end\|>", re.S)

ap = argparse.ArgumentParser()
ap.add_argument("--adapter", type=Path, help="adapter directory with card.json beside the weights; omit for the base")
ap.add_argument("--port", type=int, default=8008)
ap.add_argument("--device", default=None, help="mps or cpu (default: mps when available)")
ap.add_argument("--max-new-tokens", type=int, default=640)
args = ap.parse_args()

import torch  # noqa: E402
from huggingface_hub import snapshot_download  # noqa: E402
from transformers import AutoModelForCausalLM, AutoTokenizer  # noqa: E402

DEVICE = args.device or ("mps" if torch.backends.mps.is_available() else "cpu")
BASE_DIR = Path(snapshot_download(BASE, revision=REVISION))
TOKENIZER = AutoTokenizer.from_pretrained(BASE_DIR)
MODEL = AutoModelForCausalLM.from_pretrained(BASE_DIR, dtype=torch.float32)
NAME = "lfm2.5-350m"
if args.adapter:
    from peft import PeftModel

    from helpers.adapter import AdapterCard

    card = AdapterCard.load(args.adapter / "card.json")
    ok, why = card.verify_base(BASE_DIR / "config.json")
    if not ok:
        sys.exit(why)
    print(f"card: {why}")
    MODEL = PeftModel.from_pretrained(MODEL, args.adapter).merge_and_unload()
    NAME = card.name
MODEL = MODEL.to(DEVICE).eval()


def parse_tool_calls(text: str) -> tuple[str, list[dict]]:
    """(content, tool_calls) from the model's text. A call that does not parse stays in the content,
    where the app's JSON parser will reject it and fall back, as it would for any other bad reply."""
    calls = []
    for block in TOOL_CALL.findall(text):
        try:
            tree = ast.parse(block.strip(), mode="eval").body
            nodes = tree.elts if isinstance(tree, (ast.List, ast.Tuple)) else [tree]
            for node in nodes:
                arguments = {kw.arg: ast.literal_eval(kw.value) for kw in node.keywords}
                calls.append({"id": f"call_{uuid.uuid4().hex[:12]}", "type": "function",
                              "function": {"name": node.func.id, "arguments": json.dumps(arguments)}})
        except (SyntaxError, ValueError, AttributeError):
            return text, []
    return TOOL_CALL.sub("", text).strip(), calls


def for_template(messages: list[dict]) -> list[dict]:
    """The template wants tool-call arguments as a mapping; OpenAI clients send a JSON string."""
    out = []
    for message in messages:
        message = dict(message)
        if message.get("tool_calls"):
            message["tool_calls"] = [
                {**call, "function": {**call["function"], "arguments": json.loads(call["function"].get("arguments") or "{}")}}
                for call in message["tool_calls"]]
        out.append(message)
    return out


def complete(body: dict) -> dict:
    prompt = TOKENIZER.apply_chat_template(for_template(body["messages"]), tools=body.get("tools") or None,
                                           add_generation_prompt=True, tokenize=False)
    inputs = TOKENIZER(prompt, return_tensors="pt", add_special_tokens=False).to(DEVICE)
    limit = min(int(body.get("max_tokens") or args.max_new_tokens), args.max_new_tokens)
    with torch.no_grad():
        output = MODEL.generate(**inputs, max_new_tokens=limit, do_sample=False,
                                pad_token_id=TOKENIZER.pad_token_id, eos_token_id=TOKENIZER.eos_token_id)
    new = output[0][inputs.input_ids.shape[1]:]
    text = TOKENIZER.decode(new, skip_special_tokens=False)
    for special in (TOKENIZER.eos_token, "<|im_end|>", TOKENIZER.pad_token):
        text = text.replace(special or "\0", "")
    content, calls = parse_tool_calls(text.strip())
    message = {"role": "assistant", "content": content}
    if calls:
        message["tool_calls"] = calls
    return {"id": f"chatcmpl-{uuid.uuid4().hex[:12]}", "object": "chat.completion", "created": int(time.time()),
            "model": NAME,
            "choices": [{"index": 0, "message": message, "finish_reason": "tool_calls" if calls else "stop"}],
            "usage": {"prompt_tokens": int(inputs.input_ids.shape[1]), "completion_tokens": int(len(new)),
                      "total_tokens": int(inputs.input_ids.shape[1] + len(new))}}


class Handler(BaseHTTPRequestHandler):
    def _send(self, status: int, payload: dict) -> None:
        data = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self._send(200, {"object": "list", "data": [{"id": NAME, "object": "model"}]})

    def do_POST(self):
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)))
            self._send(200, complete(body))
        except Exception as exc:   # the client gets the reason; the app then falls back to its rules
            self._send(500, {"error": {"message": f"{type(exc).__name__}: {exc}", "type": "server_error"}})

    def log_message(self, *_):
        pass


if __name__ == "__main__":
    print(f"serving {NAME} ({BASE}@{REVISION[:8]}, float32, {DEVICE}) on http://localhost:{args.port}/v1")
    HTTPServer(("127.0.0.1", args.port), Handler).serve_forever()
