"""Map a Blueprint's probes into an inspect_ai dataset of Samples."""

from __future__ import annotations

from inspect_ai.dataset import MemoryDataset, Sample
from pydantic import BaseModel, Field

from evalogy.models import ActionCall, AnswerContract, Blueprint, Probe


class ProbeMeta(BaseModel, frozen=True):
    """The bridge that carries each probe's grading semantics from authoring time to the
    scorer. It rides on the Sample as metadata and the scorer reads it back typed via
    ``state.metadata_as(ProbeMeta)`` — so what a correct answer/refusal is for this probe
    travels with the sample rather than being recomputed. Frozen: required by metadata_as."""

    probe_id: str
    conflict_type: str
    resolution_rule: str | None
    expected_behavior: str
    expected_answer: str | None
    expected_sources: list[str]
    distractor_values: list[str] = []
    family: str | None = Field(None, exclude_if=lambda value: value is None)
    derived: bool = Field(False, exclude_if=lambda value: not value)
    expected_action: ActionCall | None = Field(None, exclude_if=lambda value: value is None)
    answer_contract: AnswerContract | None = Field(None, exclude_if=lambda value: value is None)
    outranked_sources: list[str] | None = Field(None, exclude_if=lambda value: value is None)
    same_amount_fields: list[str] | None = Field(None, exclude_if=lambda value: value is None)


def _distractor_values(blueprint: Blueprint, probe: Probe) -> list[str]:
    """Use explicit competing values when present, otherwise infer them from claims sharing a subject and predicate."""
    if probe.distractor_values is not None:
        return probe.distractor_values
    if probe.expected_behavior.value != "answer" or not probe.expected_answer:
        return []
    claims = {c.claim_id: c for c in blueprint.claims}
    groups: dict[tuple[str, str], list[str]] = {}
    for cid in probe.references:
        c = claims.get(cid)
        if c is not None:
            groups.setdefault((c.subject, c.predicate), []).append(str(c.value))
    expected = probe.expected_answer.lower()
    out: set[str] = set()
    for values in groups.values():
        distinct = set(values)
        if len(distinct) > 1:
            out |= {v for v in distinct if v.lower() not in expected}
    return sorted(out)


def blueprint_to_dataset(blueprint: Blueprint) -> MemoryDataset:
    samples = []
    for probe in blueprint.probes:
        meta = ProbeMeta(
            probe_id=probe.probe_id,
            conflict_type=probe.conflict_type.value,
            resolution_rule=probe.resolution_rule.value if probe.resolution_rule else None,
            expected_behavior=probe.expected_behavior.value,
            expected_answer=probe.expected_answer,
            expected_sources=list(probe.expected_sources),
            distractor_values=_distractor_values(blueprint, probe),
            family=probe.family if blueprint.derivation else None,
            derived=blueprint.derivation is not None,
            expected_action=probe.expected_action,
            answer_contract=probe.answer_contract,
            outranked_sources=probe.outranked_sources,
            same_amount_fields=probe.same_amount_fields,
        )
        samples.append(
            Sample(
                input=probe.question,
                target=probe.expected_answer or "",
                id=probe.probe_id,
                metadata=meta.model_dump(),
            )
        )
    return MemoryDataset(samples=samples, name="evalogy-probes")
