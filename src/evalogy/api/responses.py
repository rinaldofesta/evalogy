"""Response models for every JSON endpoint — the API's half of the single contract.

These models are the source the OpenAPI schema (and from it, the SPA's generated
TypeScript in web/src/api-types.gen.ts) is built from. FastAPI also validates every
response against them, so the whole key-free test suite doubles as a contract test:
if a handler's payload drifts from its model, a test fails before the SPA ever sees it.

Shape conventions: fields that are log-derived stay loose (str), fields the store
controls are closed Literals. Nullable-but-always-present keys are `X | None` with
no default, mirroring what the handlers actually emit.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel

from evalogy.contract import Diagnostic


class PairCounts(BaseModel):
    matched: int
    a_wins: int
    b_wins: int
    both_pass: int
    both_fail: int
    discordant: int
    p_value: float
    dropped: list[str]


class QuestionPairCounts(PairCounts):
    """Strict pass^k per question, paired by question; difference and interval are B minus A."""

    pass_k_a: float
    pass_k_b: float
    difference: float
    ci_low: float
    ci_high: float


class CategoryPairCounts(PairCounts):
    key: str


class ComparisonDiagnostics(BaseModel):
    a: list[Diagnostic]
    b: list[Diagnostic]


class ComparisonResult(BaseModel):
    compatible: bool
    intervention: str
    changed_dimensions: list[str]
    unexpected_dimensions: list[str]
    overall: PairCounts
    questions: QuestionPairCounts | None = None
    categories: list[CategoryPairCounts]
    diagnostics: ComparisonDiagnostics


# ----- blueprints (datasets) -----


class BlueprintMeta(BaseModel):
    id: str
    claims: int
    probes: int


class ValidationIssue(BaseModel):
    location: str                    # dotted pydantic loc, or literal "compile"
    message: str


class ValidationResult(BaseModel):
    ok: bool
    errors: list[ValidationIssue]


class ManifestEntry(BaseModel):
    silo: str
    subject: str
    predicate: str
    artifact: str
    locator: str


class SiloField(BaseModel):
    value: Any
    asserted_at: str | None


class DocFile(BaseModel):
    path: str
    content: str


class Artifacts(BaseModel):
    manifest: dict[str, ManifestEntry]
    silos: dict[str, dict[str, dict[str, SiloField]]]
    docs: list[DocFile]


class BlueprintId(BaseModel):
    id: str


class BlueprintDeleted(BaseModel):
    deleted: str


# ----- providers (credential configuration) -----

ProviderReadiness = Literal["configured", "needs_config"]


class ProviderField(BaseModel):
    id: str
    env_var: str
    configured: bool


class Provider(BaseModel):
    id: str
    configured: bool
    readiness: ProviderReadiness
    fields: list[ProviderField]


class DiscoveredModel(BaseModel):
    id: str
    label: str


class ProviderModels(BaseModel):
    provider: str
    models: list[DiscoveredModel]
    error: str | None


# ----- organisations -----


class OrganisationSummary(BaseModel):
    name: str
    label: str
    sector: str
    state: Literal["ready", "missing", "stale"]
    questions: int
    families: dict[str, int]
    levels: dict[str, int]
    ontology_sha256: str
    organisation_sha256: str | None
    today: str | None


class OntologyElement(BaseModel):
    id: str
    summary: str
    tested: bool


class OntologyGroup(BaseModel):
    kind: str
    elements: list[OntologyElement]


class OntologyLayer(BaseModel):
    layer: Literal["structure", "behaviour", "governance"]
    groups: list[OntologyGroup]


class FamilyExample(BaseModel):
    probe_id: str
    question: str
    family: str
    layer: str
    expected_behavior: str
    expected_answer: str | None
    elements: list[str]


class OrganisationDetail(OrganisationSummary):
    layers: list[OntologyLayer]
    examples: list[FamilyExample]


class BreakdownRow(BaseModel):
    key: str
    questions: int
    pass_k_rate: float
    mean_rate: float
    failure_causes: dict[str, int]


class FamilyRow(BreakdownRow):
    layer: str


class QuestionOrigin(BaseModel):
    probe_id: str
    family: str
    layer: str
    level: int
    elements: list[str]


class RunBreakdown(BaseModel):
    families: list[FamilyRow]
    levels: list[BreakdownRow]
    probes: list[QuestionOrigin]


def refuse_sealed(counts: dict | None = None) -> None:
    from fastapi import HTTPException

    raise HTTPException(403, detail=[{"message": "Organisation is sealed.", "counts": counts or {}}])
