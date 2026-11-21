"""Score fixed strategies against public in-memory tool results."""

import json
import re
from collections import Counter

from inspect_ai.model import ChatMessageAssistant, ChatMessageTool
from inspect_ai.tool import ToolCall

from tessera.compiler import build_artifacts
from tessera.evals.dataset import ProbeMeta, blueprint_to_dataset
from tessera.evals.scoring import score_attempt
from tessera.evals.task import _prompt_for
from tessera.mcp.raw_corpus import list_identifiers, read_identifier
from tessera.models import Blueprint, parse_calendar_date
from tessera.ontology.formats import ClauseRecord, StructuredRecord
from tessera.ontology.strategies import STRATEGIES, public_sources, question_date, question_evidence
from tessera.orgs import validate_derived_run

EVIDENCE = ("Reading a document credits its clauses as consulted. This shows the agent opened the evidence. "
            "Whether it applied a clause is a separate question. The read_all_apply_none score measures how far "
            "opening everything and taking the first source goes on this suite.")


def public_reads(prompt, plugins, day=None):
    messages = []

    def record_call(tool, arguments, result):
        call = ToolCall(id=str(len(messages)), function=tool, arguments=arguments)
        messages.extend([ChatMessageAssistant(content="", tool_calls=[call]),
                         ChatMessageTool(content=result, tool_call_id=call.id)])
        return result

    groups = public_sources(prompt)

    def read(silo, label, reader, model):
        corpus = [model.model_validate(row) for row in plugins.get(silo, [])]
        visible = {row.id for row in corpus if day is None or row.date <= day}
        opened = []
        for source in groups.get(label, []):
            listed = record_call(f"list_{silo}", {"source": source}, list_identifiers(corpus, source))
            for identifier in json.loads(listed):
                if identifier not in visible:
                    continue
                result = record_call(reader, {"identifier": identifier}, read_identifier(corpus, identifier))
                opened.append(model.model_validate_json(result))
        return opened

    records = read("records", "structured records", "read_record", StructuredRecord)
    documents = read("documents", "documents", "read_document", ClauseRecord)
    return records, documents, messages


def baseline_report(suite: Blueprint) -> dict:
    if suite.derivation is None:
        raise ValueError("baselines require a derived suite")
    validate_derived_run(suite)
    if not suite.probes:
        raise ValueError("no probes to score in the derived suite")
    if any(c.silo not in ("records", "documents") for c in suite.claims):
        raise ValueError("derived baselines require records and documents silos")
    artifacts = build_artifacts(suite)
    prompt = _prompt_for(suite, "baseline")
    match = re.search(r"Today is ([0-9-]+)\.", prompt)
    today = parse_calendar_date(match[1]) if match else None
    reads = {}
    families = {p.probe_id: p.family for p in suite.probes}
    if not all(families.values()):
        raise ValueError("derived baselines require a family on every probe")
    totals = Counter(families.values())
    failures_by_strategy = {name: {} for name in STRATEGIES}
    for sample in blueprint_to_dataset(suite):
        meta = ProbeMeta.model_validate(sample.metadata)
        try:
            day = question_date(sample.input) or today
            if day not in reads:
                reads[day] = public_reads(prompt, artifacts.get("plugins", {}), day)
            records, documents, messages = reads[day]
            evidence = question_evidence(sample.input, records, documents, today=today)
            for name, decide in STRATEGIES.items():
                value = decide(evidence)
                answer = "ANSWER: " + ("cannot determine" if value is None else str(value))
                score = score_attempt(messages=messages, completion=answer, meta=meta, manifest=artifacts["manifest"])
                if not score.metadata["passed"]:
                    failures_by_strategy[name][sample.id] = score.metadata["failure_cause"]
        except (ArithmeticError, ValueError) as exc:
            raise ValueError(f"suite or scorer defect at {sample.id}: {exc}") from exc

    results = {}
    for name, failures in failures_by_strategy.items():
        failed = Counter(families[key] for key in failures)
        passed = len(suite.probes) - len(failures)
        results[name] = {
            "passed": passed, "total": len(suite.probes), "pass_rate": passed / len(suite.probes),
            "by_family": {f: {"failed": failed[f], "total": n} for f, n in sorted(totals.items())},
            "by_cause": dict(Counter(failures.values())), "failures": failures,
        }
    return {"ok": not results["rule_follower"]["failures"],
            "attempts": "One decision per probe. Repeated attempts (k) do not apply to deterministic strategies.",
            "evidence": EVIDENCE, "strategies": results}


def render_baselines(report: dict) -> str:
    lines = [report["attempts"], report["evidence"]]
    for name, row in report["strategies"].items():
        lines.append(f"{name}: {row['passed']}/{row['total']} passed ({row['pass_rate']:.2%})")
        families = [f"{f} {v['failed']}/{v['total']}" for f, v in row["by_family"].items()]
        causes = [f"{c} {n}/{row['total']}" for c, n in sorted(row["by_cause"].items())]
        lines.extend(["  Failed by family: " + ", ".join(families), "  Failed by cause: " + (", ".join(causes) or "none")])
    if not report["ok"]:
        lines.append(report["error"]["message"])
    return "\n".join(lines)
