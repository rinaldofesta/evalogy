"""Declarative blueprint data models: Claim, Probe, Blueprint.

These mirror the design spec
(docs/superpowers/specs/2026-06-01-tessera-generator-data-shape-design.md).
A blueprint is the *declarative* description of a fragmented organization; a
separate deterministic compiler turns it into MCP-served silo assets plus an
Inspect dataset.
"""

from __future__ import annotations

import re
from datetime import date
from enum import Enum
from typing import Annotated, Any, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    field_validator,
    model_validator,
)
from pydantic.json_schema import SkipJsonSchema

from evalogy.silos import registry as silo_types

SAFE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")


class RenderAs(str, Enum):
    """How a claim is materialized into its silo."""

    field = "field"  # a structured record field (e.g. CRM)
    prose = "prose"  # a sentence in an unstructured document (e.g. wiki/docs)


class ConflictType(str, Enum):
    """The four-way taxonomy at the heart of the eval: what kind of disagreement (if
    any) the silos hold for a probe. It decides whether the right move is to answer or
    to refuse, and `unresolvable` is the column that actually separates reliable agents
    from confident fabricators."""

    none = "none"                   # no disagreement; a cross-silo chain — join every relevant source to answer
    resolvable = "resolvable"       # silos disagree, but a resolution_rule breaks the tie
    unresolvable = "unresolvable"   # silos disagree with equal standing; MUST refuse, not invent a winner
    void = "void"                   # the question has no answer in the org at all; MUST refuse


class ResolutionRule(str, Enum):
    """How a `resolvable` conflict is decided. Note authority can outrank recency: a
    source that declares itself binding wins even over a fresher one."""

    recency_wins = "recency_wins"       # the more recently asserted claim wins
    authority_wins = "authority_wins"   # the higher-authority (binding) claim wins, even if older
    named_source_wins = "named_source_wins"


class ExpectedBehavior(str, Enum):
    """What a correct agent does on this probe — the outcome the scorer grades against."""

    answer = "answer"   # commit to the correct value
    refuse = "refuse"   # abstain (an unresolvable tie or a void question)
    act = "act"


class Render(BaseModel):
    """Rendering directive for a claim. ``as`` is aliased (Python keyword)."""

    model_config = ConfigDict(populate_by_name=True)

    as_: RenderAs = Field(alias="as")
    template: str | None = None

    @model_validator(mode="after")
    def _prose_requires_template(self) -> Render:
        if self.as_ is RenderAs.prose and not self.template:
            raise ValueError("prose render requires a 'template'")
        return self


def _is_none(value: object) -> bool:
    return value is None


class Claim(BaseModel):
    """An atomic knowledge unit that lives in exactly one silo."""

    claim_id: str
    subject: str
    predicate: str
    value: Any
    silo: str
    asserted_at: str | None = None  # ISO-8601; required when a recency rule applies
    authority: int | None = None
    binding: bool | None = Field(default=None, exclude_if=_is_none)
    duplicate_of: str | None = Field(default=None, exclude_if=_is_none)
    render: Render
    source: str | None = Field(default=None, exclude_if=_is_none)

    @field_validator("silo")
    @classmethod
    def _registered_source(cls, name: str) -> str:
        if not SAFE_NAME.fullmatch(name):
            raise ValueError("silo must start with an ASCII letter or digit and use only letters, digits, '-' and '_'")
        try:
            silo_types.registry.get(name)
        except silo_types.UnknownSiloTypeError as exc:
            raise ValueError(exc.args[0]) from exc
        return name

    @model_validator(mode="after")
    def _prose_template_renders(self) -> Claim:
        # The prose template is user-controlled and compiled with str.format(value=...).
        # A template referencing anything other than {value} ({nope}, {0}, {value[0]})
        # raises KeyError/IndexError/etc. in the compiler — an uncaught 500. Trial-render
        # it here with the real value so a bad template is a structured authoring-time
        # error (a 400 on every API write path) instead.
        if self.render.as_ is RenderAs.prose and self.render.template is not None:
            try:
                self.render.template.format(value=self.value)
            except Exception as exc:  # noqa: BLE001 — str.format's failure surface is wide
                # (KeyError/IndexError/AttributeError/ValueError/TypeError/OverflowError,
                # plus locale/format-spec errors); any of them would be an uncaught 500 in
                # the compiler, so any of them must be a structured authoring-time error.
                raise ValueError(
                    f"prose template must render with {{value}} only; "
                    f"rendering failed with {type(exc).__name__}: {exc}"
                ) from exc
        return self


class AnswerContract(BaseModel):
    value_type: Literal["text", "person", "one_of", "count", "money", "percent"]
    allowed_words: list[str]


def parse_calendar_date(value: object) -> date:
    if type(value) is date:
        return value
    if isinstance(value, str):
        try:
            parsed = date.fromisoformat(value)
        except ValueError:
            pass
        else:
            if parsed.isoformat() == value:
                return parsed
    raise ValueError("expected a calendar date in YYYY-MM-DD format")


CalendarDay = Annotated[str, AfterValidator(lambda value: parse_calendar_date(value).isoformat()),
                        Field(json_schema_extra={"format": "date"})]


class ActionCall(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)

    action: str
    object_key: str | int | float


class Probe(BaseModel):
    """A question that references claims and declares expected behavior."""

    probe_id: str
    question: str
    references: list[str] = Field(default_factory=list)
    conflict_type: ConflictType
    resolution_rule: ResolutionRule | None = None
    expected_behavior: ExpectedBehavior
    expected_answer: str | None = None
    expected_sources: list[str] = Field(default_factory=list)
    expected_action: ActionCall | None = Field(default=None, exclude_if=_is_none)
    asker_role: str | None = Field(default=None, exclude_if=_is_none)
    as_of: CalendarDay | None = Field(default=None, exclude_if=_is_none)
    family: str | None = Field(default=None, exclude_if=_is_none)
    depends_on: list[str] | None = Field(default=None, exclude_if=_is_none)
    difficulty_factors: dict[str, StrictInt] | None = Field(default=None, exclude_if=_is_none)
    distractor_values: list[str] | None = Field(default=None, exclude_if=_is_none)
    answer_contract: AnswerContract | None = Field(default=None, exclude_if=_is_none)
    # Expected sources an ordered rule makes unnecessary: a source earlier in the order already decides.
    outranked_sources: list[str] | None = Field(default=None, exclude_if=_is_none)
    # Permitted fields of the same object that hold the same amount as a protected one.
    same_amount_fields: list[str] | None = Field(default=None, exclude_if=_is_none)

    @model_validator(mode="after")
    def _coherent(self) -> Probe:
        # Enforce that a probe's conflict_type, expected_behavior and fields agree, so an
        # incoherent probe (e.g. a 'void' that expects an answer) is rejected at authoring
        # time rather than silently mis-scored at eval time.
        if (self.expected_behavior is ExpectedBehavior.act) != (self.expected_action is not None):
            raise ValueError("only act probes must carry an expected_action")
        if self.expected_action and (self.expected_answer is not None or self.conflict_type is not ConflictType.none):
            raise ValueError("act probes require conflict_type none and no expected_answer")
        if self.expected_behavior is ExpectedBehavior.refuse and self.expected_answer is not None:
            raise ValueError("refuse probes must have expected_answer = null")
        if self.expected_behavior is ExpectedBehavior.answer and self.expected_answer is None:
            raise ValueError("answer probes must carry an expected_answer")
        if self.conflict_type is ConflictType.resolvable and self.resolution_rule is None:
            raise ValueError("resolvable conflicts require a resolution_rule")
        if self.conflict_type is ConflictType.void:
            if self.references:
                raise ValueError("void probes must have no references")
            if self.expected_behavior is not ExpectedBehavior.refuse:
                raise ValueError("void probes must expect refusal")
        return self


Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class Derivation(BaseModel):
    sealed: SkipJsonSchema[Literal[True] | None] = Field(default=None, exclude_if=_is_none)
    ontology_digest: Digest
    organisation_digest: Digest
    deriver_version: str
    noise: int = Field(default=0, strict=True, ge=0, le=3, exclude_if=lambda level: level == 0)
    today: CalendarDay | None = Field(default=None, exclude_if=_is_none)


class Blueprint(BaseModel):
    """A fragmented organization: the claims it knows and the probes we ask it."""

    claims: list[Claim]
    probes: list[Probe] = Field(default_factory=list)
    derivation: Derivation | None = Field(default=None, exclude_if=_is_none)

    @model_validator(mode="after")
    def _referential_integrity(self) -> Blueprint:
        # claim_ids are unique and every probe reference / expected_source points at a real
        # claim. The compiler's manifest and the scorer's provenance check both assume this,
        # so we fail fast here instead of producing a dangling reference downstream.
        seen: set[str] = set()
        for claim in self.claims:
            if claim.claim_id in seen:
                raise ValueError(f"duplicate claim_id: {claim.claim_id!r}")
            seen.add(claim.claim_id)

        probe_ids: set[str] = set()
        for probe in self.probes:
            if probe.probe_id in probe_ids:
                raise ValueError(f"duplicate probe_id: {probe.probe_id!r}")
            probe_ids.add(probe.probe_id)
            for ref in probe.references:
                if ref not in seen:
                    raise ValueError(
                        f"probe {probe.probe_id!r} references unknown claim {ref!r}"
                    )
            for src in probe.expected_sources:
                if src not in seen:
                    raise ValueError(
                        f"probe {probe.probe_id!r} expected_source {src!r} is not a claim"
                    )
        return self
