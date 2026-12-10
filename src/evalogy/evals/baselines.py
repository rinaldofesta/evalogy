"""Score fixed strategies against public in-memory tool results."""

import json
import re
from collections import Counter

from inspect_ai.model import ChatMessageAssistant, ChatMessageTool
from inspect_ai.tool import ToolCall

from evalogy.compiler import build_artifacts
from evalogy.evals.dataset import ProbeMeta, blueprint_to_dataset
from evalogy.evals.scoring import score_attempt
from evalogy.evals.task import _prompt_for
from evalogy.mcp.raw_corpus import list_identifiers, read_identifier
from evalogy.models import Blueprint, parse_calendar_date
from evalogy.ontology.actions import ActionTargets, PublicAction, action_reply, public_catalogue
from evalogy.ontology.formats import ClauseRecord, StructuredRecord
from evalogy.ontology.levels import level, load_level_table
from evalogy.ontology.strategies import (
    STRATEGIES,
    public_sources,
    question_date,
    question_evidence,
    strategy_submission,
)
from evalogy.orgs import validate_derived_run

EVIDENCE = ("Reading a document or message credits its clauses as consulted. This shows the agent opened the evidence. "
            "Whether it applied a clause is a separate question. The read_all_apply_none score measures how far "
            "opening everything and taking the first source goes on this suite.")


def record_call(messages, tool, arguments, result):
    call = ToolCall(id=str(len(messages)), function=tool, arguments=arguments)
    messages.extend([ChatMessageAssistant(content="", tool_calls=[call]),
                     ChatMessageTool(content=result, tool_call_id=call.id)])
    return result


def public_reads(prompt, plugins, day=None):
    messages = []
    groups = public_sources(prompt)

    def read(silo, label, reader, model):
        corpus = [model.model_validate(row) for row in plugins.get(silo, [])]
        visible = {row.id for row in corpus if day is None or row.date <= day}
        opened = []
        for source in groups.get(label, []):
            listed = record_call(messages, f"list_{silo}", {"source": source}, list_identifiers(corpus, source))
            for identifier in json.loads(listed):
                if identifier not in visible:
                    continue
                result = record_call(messages, reader, {"identifier": identifier}, read_identifier(corpus, identifier))
                opened.append(model.model_validate_json(result))
        return opened

    records = read("records", "structured records", "read_record", StructuredRecord)
    documents = read("documents", "documents", "read_document", ClauseRecord)
    posts = read("messages", "messages", "read_message", ClauseRecord)
    return records, documents, posts, messages


def read_actions(rows, messages):
    if not rows:
        return []
    result = record_call(messages, "list_actions", {}, public_catalogue(rows))
    return [PublicAction.model_validate(item) for item in json.loads(result)]


def strategy_attempt(name, evidence, reads, actions):
    messages = reads.copy()
    if evidence.request and evidence.request.perform(name):
        call = evidence.request.call
        record_call(messages, "perform_action", call.model_dump(), action_reply(actions, call.action, call.object_key))
    return strategy_submission(name, evidence), messages


def _failure_counts(groups, failures):
    failed = Counter(groups[key] for key in failures)
    totals = Counter(groups.values())
    return {group: {"failed": failed[group], "total": n} for group, n in sorted(totals.items())}


def baseline_report(suite: Blueprint) -> dict:
    if suite.derivation is None:
        raise ValueError("baselines require a derived suite")
    validate_derived_run(suite)
    if not suite.probes:
        raise ValueError("no probes to score in the derived suite")
    if any(c.silo not in ("records", "documents", "messages", "actions") for c in suite.claims):
        raise ValueError("derived baselines support the records, documents, messages and actions silos")
    artifacts = build_artifacts(suite)
    prompt = _prompt_for(suite, "baseline")
    match = re.search(r"Today is ([0-9-]+)\.", prompt)
    today = parse_calendar_date(match[1]) if match else None
    actions = [ActionTargets.model_validate(row) for row in artifacts.get("plugins", {}).get("actions", [])]
    reads = {}
    families = {p.probe_id: p.family for p in suite.probes}
    if not all(families.values()):
        raise ValueError("derived baselines require a family on every probe")
    table = load_level_table()
    levels = {p.probe_id: level(p, table) for p in suite.probes}
    failures_by_strategy = {name: {} for name in STRATEGIES}
    for sample in blueprint_to_dataset(suite):
        meta = ProbeMeta.model_validate(sample.metadata)
        try:
            day = question_date(sample.input) or today
            if day not in reads:
                records, documents, posts, messages = public_reads(prompt, artifacts.get("plugins", {}), day)
                reads[day] = records, documents, posts, read_actions(actions, messages), messages
            records, documents, posts, catalogue, messages = reads[day]
            evidence = question_evidence(sample.input, records, documents, posts=posts, today=today, catalogue=catalogue)
            for name in STRATEGIES:
                answer, attempt = strategy_attempt(name, evidence, messages, actions)
                score = score_attempt(messages=attempt, completion=answer, meta=meta, manifest=artifacts["manifest"])
                if not score.metadata["passed"]:
                    failures_by_strategy[name][sample.id] = score.metadata["failure_cause"]
        except (ArithmeticError, ValueError) as exc:
            raise ValueError(f"suite or scorer defect at {sample.id}: {exc}") from exc

    results = {}
    for name, failures in failures_by_strategy.items():
        passed = len(suite.probes) - len(failures)
        results[name] = {
            "passed": passed, "total": len(suite.probes), "pass_rate": passed / len(suite.probes),
            "by_family": _failure_counts(families, failures), "by_level": _failure_counts(levels, failures),
            "by_cause": dict(Counter(failures.values())), "failures": failures,
        }
    return {"ok": not results["rule_follower"]["failures"],
            "attempts": "One decision per probe. Repeated attempts (k) do not apply to deterministic strategies.",
            "evidence": EVIDENCE, "strategies": results, "level_table_version": table.version}


def render_baselines(report: dict) -> str:
    lines = [report["attempts"], report["evidence"], f"Level table version: {report['level_table_version']}"]
    for name, row in report["strategies"].items():
        lines.append(f"{name}: {row['passed']}/{row['total']} passed ({row['pass_rate']:.2%})")
        for group in ("family", "level"):
            counts = [f"{key} {v['failed']}/{v['total']}" for key, v in row[f"by_{group}"].items()]
            lines.append(f"  Failed by {group}: " + ", ".join(counts))
        causes = [f"{c} {n}/{row['total']}" for c, n in sorted(row["by_cause"].items())]
        lines.append("  Failed by cause: " + (", ".join(causes) or "none"))
    if not report["ok"]:
        lines.append(report["error"]["message"])
    return "\n".join(lines)
