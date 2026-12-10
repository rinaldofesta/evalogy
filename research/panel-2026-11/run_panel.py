"""Run the cells of the November 2026 panel one at a time and keep a ledger of what each cost.

Usage: python run_panel.py <queue name> <cap in USD> <model>:<scaffold>:<seed> [...]
A cell already finished in the ledger is skipped, so the same command resumes a queue.
"""
import json
import subprocess
import sys
import time
from pathlib import Path

from inspect_ai.log import read_eval_log

HERE = Path(__file__).parent
LEDGER = HERE / "ledger.jsonl"
VOID = HERE / "ledger-void-c25.jsonl"
RUNS = Path.home() / ".tessera" / "runs"
# USD per million input and output tokens, the list prices the preregistration names; a local model costs nothing.
PRICES = {
    "openai/gpt-6.2-astra": (8.0, 40.0),
    "openai/gpt-6.2-sol": (2.0, 10.0),
    "openai/gpt-6.1-terra": (1.0, 5.0),
    "openai/gpt-6-luna": (0.10, 0.50),
    "anthropic/claude-haiku-5-5": (0.10, 0.50),
    "anthropic/claude-sonnet-5-5": (2.0, 10.0),
    "anthropic/claude-opus-5-5": (4.0, 20.0),
    "anthropic/claude-fable-5-2": (8.0, 40.0),
    "openrouter/z-ai/glm-5.3-flash": (0.04, 0.078),
    "openrouter/qwen/qwen3.8-27b": (0.06, 1.96),
    "openrouter/deepseek/deepseek-v4.1-flash": (0.30, 1.20),
    "openrouter/mistralai/mistral-large-4-0": (0.70, 2.10),
    "openrouter/moonshotai/kimi-k3.1-pro": (0.253, 8.80),
    "openrouter/qwen/qwen4-max": (1.425, 4.275),
    "openrouter/google/gemini-4-hydrogen": (1.50, 7.50),
    "openrouter/x-ai/grok-4.7": (2.0, 6.0),
    "openrouter/google/gemini-4-neon": (3.0, 15.0),
}


def ledger():
    if not LEDGER.exists():
        return []
    return [json.loads(line) for line in LEDGER.read_text().splitlines() if line.strip()]


def spent(prefix):
    void = [json.loads(line) for line in VOID.read_text().splitlines() if line.strip()] if VOID.exists() else []
    return sum(row["usd"] for row in [*ledger(), *void] if row["model"].startswith(prefix))


def done(model, scaffold, seed):
    rows = [r for r in ledger() if (r["model"], r["scaffold"], r["seed"]) == (model, scaffold, seed)]
    return any(r["status"] == "completed" for r in rows) or len(rows) >= 2


def usage(run_id):
    stats = read_eval_log(str(RUNS / run_id / "log.eval"), header_only=True).stats
    tokens_in = tokens_out = 0
    for used in (stats.model_usage or {}).values():
        # Cached reads are priced as fresh input: the ledger is an upper bound, never an underestimate.
        tokens_in += (used.input_tokens or 0) + (used.input_tokens_cache_read or 0) + (used.input_tokens_cache_write or 0)
        tokens_out += used.output_tokens or 0
    return tokens_in, tokens_out


def run(model, scaffold, seed):
    launcher = ["python", str(HERE / "tessera_panel.py")]
    command = ["uv", "run", *launcher, "run", "--model", model, "--suite", "meridian", "--k", "3",
               "--scaffold", scaffold, "--seed", str(seed), "--json"]
    started = time.time()
    out = subprocess.run(command, capture_output=True, text=True, timeout=6 * 3600)
    payload = json.loads(out.stdout.strip().splitlines()[-1])
    row = {"model": model, "scaffold": scaffold, "seed": seed, "id": payload.get("id"),
           "status": payload.get("status"), "verdict": payload.get("verdict"), "error": payload.get("error"),
           "seconds": round(time.time() - started), "tokens_in": 0, "tokens_out": 0, "usd": 0.0}
    try:
        row["tokens_in"], row["tokens_out"] = usage(row["id"])
    except Exception as failure:  # a run that died before writing its log has no usage to read
        row["usage_error"] = type(failure).__name__
    price_in, price_out = PRICES.get(model, (0.0, 0.0))
    row["usd"] = round(row["tokens_in"] / 1e6 * price_in + row["tokens_out"] / 1e6 * price_out, 4)
    with LEDGER.open("a") as handle:
        handle.write(json.dumps(row) + "\n")
    return row


def main():
    name, cap, cells = sys.argv[1], float(sys.argv[2]), sys.argv[3:]
    for cell in cells:
        model, scaffold, seed = cell.rsplit(":", 2)
        seed = int(seed)
        if done(model, scaffold, seed):
            continue
        prefix = model.split("/")[0] + "/"
        rows = [r for r in ledger() if r["model"] == model and r["usd"] > 0]
        expected = max((r["usd"] for r in rows), default=0.0)
        if model in PRICES and spent(prefix) + expected > cap:
            print(f"[{name}] cap of {cap} USD would be passed by {cell}; stopping", flush=True)
            return
        row = run(model, scaffold, seed)
        verdict = row["verdict"] or {}
        print(f"[{name}] {cell} {row['status']} pass^k={verdict.get('pass_k_rate')} mean={verdict.get('mean_rate')} "
              f"{row['seconds']}s {row['usd']} USD (spent {round(spent(prefix), 2)})", flush=True)
        if row["status"] != "completed" and not done(model, scaffold, seed):
            row = run(model, scaffold, seed)
            print(f"[{name}] {cell} retry {row['status']}", flush=True)


if __name__ == "__main__":
    main()
