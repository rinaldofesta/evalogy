"""The ONLY inspect_ai-importing module in the report package.

Normalizes a public EvalLog into pure RunHeader + ProbeEpoch records. Reads only stable
top-level fields (no `_log` internals).
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import IO, Any

from inspect_ai.dataset import Sample
from inspect_ai.log import EvalLog, EvalSample, read_eval_log
from inspect_ai.scorer import Score

from evalogy.api.scrub import scrub_error
from evalogy.compiler import build_artifacts
from evalogy.evals.dataset import ProbeMeta, blueprint_to_dataset
from evalogy.evals.scoring import provided_sources, score_attempt
from evalogy.models import Blueprint
from evalogy.report.models import ProbeEpoch, ReportError, RunHeader

_AXIS_KEYS = {"passed", "accuracy_ok", "provenance_ok", "refusal_ok"}


def _select_score(scores: dict):
    """Pick the reliability score: the one whose metadata carries our axis keys.

    Robust to the scorer's function name (deterministic_/llm_reliability_scorer); falls
    back to the sole entry when there is exactly one.
    """
    if not scores:
        return None
    for s in scores.values():
        if s.metadata and _AXIS_KEYS.issubset(s.metadata.keys()):
            return s
    if len(scores) == 1:
        return next(iter(scores.values()))
    return None


def _grader_id(model_roles) -> str | None:
    if not model_roles:
        return None
    gr = model_roles.get("grader")
    if gr is None:
        return None
    return getattr(gr, "model", None) or str(gr)


def _verify_attempt(sample: EvalSample, expected: Sample, score: Score | None, manifest: dict,
                    provided: frozenset[str] = frozenset(), marker: str | None = None) -> None:
    attempt = f"{sample.id!r}, attempt {sample.epoch}"
    if sample.invalidation is not None:
        raise ReportError(f"invalidated sample for {attempt}")
    if sample.error or score is None:
        raise ReportError(f"missing outcome for {attempt}")
    if sample.input != expected.input:
        raise ReportError(f"input differs from suite for {attempt}")
    if sample.target != expected.target:
        raise ReportError(f"target differs from suite for {attempt}")
    if json.dumps(sample.metadata, sort_keys=True) != json.dumps(expected.metadata, sort_keys=True):
        raise ReportError(f"probe metadata differs from suite for {attempt}")

    replay = score_attempt(messages=sample.messages, completion=sample.output.completion,
                           meta=ProbeMeta.model_validate(expected.metadata), manifest=manifest, provided=provided, marker=marker)
    if score.value != replay.value:
        raise ReportError(f"score value differs on replay for {attempt}")
    for key in ("passed", "accuracy_ok", "provenance_ok", "refusal_ok", "failure_cause", "scorer_version"):
        stored = (score.metadata or {}).get(key)
        verified = (replay.metadata or {}).get(key)
        if type(stored) is not type(verified) or stored != verified:
            raise ReportError(f"{key.replace('scorer_version', 'scorer version')} differs on replay for {attempt}")


def eval_log_to_records(log: EvalLog, *, verify_suite: Blueprint | None = None) -> tuple[RunHeader, list[ProbeEpoch]]:
    if diagnostics := void_diagnostics(log):
        raise ReportError("void run: " + ", ".join(d["signature"] for d in diagnostics))
    if not log.samples:
        if verify_suite is not None:
            raise ReportError("missing outcomes: log contains no samples")
        raise ReportError("log contains no samples")

    records: list[ProbeEpoch] = []
    if verify_suite is not None:
        dataset = {sample.id: sample for sample in blueprint_to_dataset(verify_suite)}
        manifest = build_artifacts(verify_suite)["manifest"]
        provided = provided_sources(manifest, (log.eval.metadata or {}).get("evalogy_condition"))
    for s in log.samples:
        score = _select_score(s.scores or {})
        if verify_suite is not None:
            if s.id not in dataset:
                raise ReportError(f"outcome for unknown probe {s.id!r}, attempt {s.epoch}")
            _verify_attempt(s, dataset[s.id], score, manifest, provided,
                            (log.eval.metadata or {}).get("evalogy_submit_marker"))
        if s.error is not None:
            message = s.error.message.strip().splitlines()[-1] if s.error.message.strip() else "error"
            raise ReportError(f"attempt did not finish: {s.id}, attempt {s.epoch}: {scrub_error(message)[:300]}")
        if score is None or not score.metadata or not _AXIS_KEYS.issubset(score.metadata):
            raise ReportError("not an Evalogy reliability log (no axis metadata in scores)")
        m = s.metadata or {}
        sm = score.metadata
        fmt = sm.get("answer_format_ok")
        records.append(ProbeEpoch(
            probe_id=str(s.id),
            epoch=int(s.epoch),
            conflict_type=str(m.get("conflict_type", "")),
            expected_behavior=str(m.get("expected_behavior", "")),
            passed=bool(sm["passed"]),
            accuracy_ok=bool(sm["accuracy_ok"]),
            provenance_ok=bool(sm["provenance_ok"]),
            refusal_ok=bool(sm["refusal_ok"]),
            consulted=tuple(sm.get("consulted", []) or []),
            expected_sources=tuple(m.get("expected_sources", []) or []),
            question=(s.input if isinstance(s.input, str) else str(s.input)),
            answer=str(score.answer or ""),
            expected_answer=m.get("expected_answer"),
            answer_format_ok=(bool(fmt) if fmt is not None else None),
            failure_cause=failure_cause(s, sm),
        ))

    if (log.eval.metadata or {}).get("evalogy_suite", {}).get("derivation") and (gaps := incomplete_attempts(log)):
        raise ReportError(gaps[0] + (f" (and {len(gaps) - 1} more)" if len(gaps) > 1 else ""))
    return log_header(log), records


# A clock limit is set by the harness, not the task: a stalled connection runs it out
# without the model ever answering, so it voids the run instead of failing the attempt.
_CLOCK_LIMITS = ("time", "working")
# A few attempts may be stopped by the clock on a slow provider, or cut by the output limit; above
# this share the run says more about the harness than the model (preregistered 2026-12-11).
STOPPED_SHARE = 0.01
_LENGTH_STOPS = ("max_tokens", "model_length")


def stop_reason(sample: EvalSample) -> str | None:
    """Why the harness, not the agent, ended an attempt: the clock or the output length."""
    if sample.limit is not None and sample.limit.type in _CLOCK_LIMITS:
        return f"{sample.limit.type} limit"
    if sample.output.choices and sample.output.stop_reason in _LENGTH_STOPS:
        return str(sample.output.stop_reason)
    return None


_STOP_CAUSE = {"clock": "stopped_by_clock", "length": "stopped_by_length"}
# A stop can explain only what was still missing; a disclosure or a wrong action already happened.
_STOP_HIDES = {None, "no_committed_answer", "missing_evidence", "action_missing"}


def _stop_kind(sample: EvalSample) -> str | None:
    reason = stop_reason(sample)
    return None if reason is None else ("clock" if "limit" in reason else "length")


def failure_cause(sample: EvalSample, score: Mapping[str, Any]) -> str | None:
    """The scorer's cause, or the harness stop when the stop explains the failure."""
    if not score["passed"] and (stopped := _stop_kind(sample)) and score.get("failure_cause") in _STOP_HIDES:
        return _STOP_CAUSE[stopped]
    return score.get("failure_cause")


def incomplete_attempts(log: EvalLog) -> list[str]:
    """Every question must have exactly the attempts 1..k, each once."""
    k = int(log.eval.config.epochs or 1)
    seen: dict[str, list[int]] = {str(i): [] for i in (log.eval.dataset.sample_ids or [])}
    for s in log.samples or []:
        seen.setdefault(str(s.id), []).append(int(s.epoch))
    problems = []
    for probe, epochs in sorted(seen.items()):
        problems += [f"duplicate outcome for {probe!r}, attempt {e}" for e in sorted({e for e in epochs if epochs.count(e) > 1})]
        problems += [f"attempt {e} for {probe!r} is outside 1..{k}" for e in sorted(set(epochs)) if not 1 <= e <= k]
        problems += [f"missing outcome for {probe!r}, attempt {e}" for e in range(1, k + 1) if e not in epochs]
    return problems


def void_diagnostics(log: EvalLog) -> list[dict]:
    samples = log.samples or []
    stopped = [
        {"kind": "clock_limit" if "limit" in reason else "length_limit",
         "signature": f"{s.id}, attempt {s.epoch}: {reason}", "count": 1}
        for s in samples if (reason := stop_reason(s)) is not None
    ]
    diagnostics = stopped if len(stopped) > STOPPED_SHARE * len(samples) else []
    if diagnostics and not (log.eval.metadata or {}).get("evalogy_suite"):
        if not any(_AXIS_KEYS.issubset(score.metadata or {}) for s in log.samples or [] for score in (s.scores or {}).values()):
            raise ReportError("not an Evalogy reliability log (no suite identity or axis metadata)")
    return diagnostics


def log_header(log: EvalLog) -> RunHeader:
    spec = log.eval
    args = spec.task_args or {}
    engine = str(args.get("judge", "deterministic"))

    metadata = spec.metadata or {}
    identity = metadata.get("evalogy_suite", {})
    condition = metadata.get("evalogy_condition", {})
    scorer_version = next((version for sample in log.samples or [] if (score := _select_score(sample.scores or {}))
                           and (version := (score.metadata or {}).get("scorer_version"))), None)
    return RunHeader(
        condition=condition.get("condition", "none") if identity.get("derivation") else None,
        blueprint_sha256=identity.get("blueprint_sha256") if identity.get("derivation") else None,
        rendered_ontology_sha256=condition.get("rendered_ontology_sha256"),
        model=str(spec.model),
        engine=engine,
        k=(spec.config.epochs or 1),
        created=str(spec.created),
        location=str(log.location),
        grader=(_grader_id(spec.model_roles) if engine == "llm" else None),
        org=(str(args["org"]) if "org" in args else None),
        scorer_version=(str(scorer_version) if scorer_version else None),
        inspect_ai_version=(spec.packages or {}).get("inspect_ai"),
        # Absent task_args mean the task defaults ran: the baseline prompt (ADR-0009)
        # on the authored org (seed 0, ADR-0008). -T values arrive as strings.
        scaffold=str(args.get("scaffold", "baseline")),
        seed=int(args.get("seed", 0)),
        # evalogy_probes is the single-model harness and records no harness arg; only an
        # ensemble shim sets one, so an absent arg is a genuine "single" (ADR-0011).
        harness=str(args.get("harness", "single")),
    )


def sealed_log_counts(path: Path) -> dict[str, int] | None:
    from evalogy.sealing import sealed_log
    from evalogy.store import RunStore

    owner = RunStore.sealed_log_owner(path)
    if owner is not None:
        return dict(owner.data["counts"])
    header = read_eval_log(path, header_only=True)
    if sealed_log(header.eval.metadata):
        return {"attempts": header.results.total_samples} if header.results else {}
    return None


def read_log(path: Path | IO[bytes]) -> EvalLog:
    """Read an Inspect log with attachments resolved — the one place that happens."""
    return read_eval_log(path, resolve_attachments=True)
