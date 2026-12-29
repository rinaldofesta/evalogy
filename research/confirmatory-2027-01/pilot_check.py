"""The pilot gate (docs/confirmatory-preregistration.md): spend, stops and uncommitted answers only.

    uv run --frozen python research/confirmatory-2027-01/pilot_check.py RUN_ID... > pilot.json

It never reads or prints a pass rate, an effect or any other failure cause.
"""

import json
import sys

from inspect_ai.log import EvalLog, read_eval_log

from evalogy import paths
from evalogy.report.log_adapter import incomplete_attempts, void_diagnostics

# USD per million tokens (input, output, cache write, cache read), OpenRouter public list, 2026-12-28.
PRICES = {
    "anthropic/claude-haiku-5-5": (0.10, 0.50, 0.125, 0.01),
    "openai/gpt-6-luna": (0.10, 0.50, 0.125, 0.01),
    "openrouter/qwen/qwen4-35b-a3b": (0.02, 0.15, 0.02, 0.02),
    "openrouter/z-ai/glm-5.3": (0.45, 2.00, 0.45, 0.0),
}


def cost(log: EvalLog) -> float:
    """List-price spend, from the samples: a run stopped from outside has no totals of its own."""
    return sum(sum(price * count for price, count in zip(PRICES[model], (use.input_tokens, use.output_tokens, use.input_tokens_cache_write or 0,
                                                                         use.input_tokens_cache_read or 0), strict=True))
               for sample in log.samples or [] for model, use in sample.model_usage.items()) / 1e6


def check(run_id: str) -> dict:
    record = json.loads((paths.runs_dir() / run_id / "run.json").read_text())
    log = read_eval_log(str(next((paths.runs_dir() / run_id).glob("*.eval"))))
    samples = log.samples or []
    causes = [(next(iter(s.scores.values())).metadata or {}).get("failure_cause") if s.scores else "unscored" for s in samples]
    limits = [s.limit.type if s.limit else None for s in samples]
    n = max(1, len(samples))
    uncommitted, by_messages = causes.count("no_committed_answer") / n, limits.count("message") / n
    by_clock = (limits.count("time") + sum(bool(s.output.choices) and s.output.stop_reason == "max_tokens" for s in samples)) / n
    problems = [*incomplete_attempts(log), *void_diagnostics(log)]
    valid = record["status"] == "completed" and not problems
    return {"run": run_id, "model": record["request"]["model"], "condition": record["request"].get("condition"), "valid": valid,
            "attempts": len(samples), "usd": round(cost(log), 4), "uncommitted": uncommitted, "stopped_by_messages": by_messages,
            "stopped_by_clock_or_length": by_clock,
            "gate": valid and uncommitted < 0.05 and by_messages < 0.01 and by_clock < 0.01}


if __name__ == "__main__":
    rows = [check(run_id) for run_id in sys.argv[1:]]
    json.dump({"runs": rows, "usd": round(sum(r["usd"] for r in rows), 2), "gate": all(r["gate"] for r in rows)}, sys.stdout, indent=1)
