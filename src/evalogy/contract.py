"""ADR-0002 contract shared by every Evalogy surface.

The CLI prints it, the API returns it, and the UI renders it. ``ok`` means the run
completed operationally; it never means that the agent is reliable.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import AliasChoices, BaseModel, Field

from evalogy.models import Derivation
from evalogy.report.models import FailureCause

Condition = Literal["none", "scaffold", "ontology", "text"]
OptionalText = Annotated[str | None, Field(exclude_if=lambda value: value is None)]
OptionalCondition = Annotated[Condition | None, Field(exclude_if=lambda value: value is None)]
ContextWindow = Annotated[int | None, Field(gt=0, exclude_if=lambda value: value is None)]


class ReportHeader(BaseModel):
    model: str
    engine: str
    grader: str | None
    org: str | None
    k: int
    created: str
    location: str
    scorer_version: str | None = None  # det-4/llm-2 etc.; null on pre-versioned logs
    inspect_ai_version: str | None = None  # producing inspect_ai (from log packages); null if unrecorded
    scaffold: str | None = None  # prompt arm (ADR-0009); null on payloads serialized before it
    seed: int | None = None      # factory org instance (ADR-0008, 0 = authored); null on older payloads
    harness: str | None = None   # how model calls were dispatched (ADR-0011, "single"=lone model); null on older payloads
    condition: OptionalCondition = None
    blueprint_sha256: OptionalText = None
    rendered_ontology_sha256: OptionalText = None


class ReportOverall(BaseModel):
    pass_k_rate: float
    mean_rate: float


class ReportCategory(BaseModel):
    key: str
    n_probes: int
    pass_k_rate: float
    mean_rate: float
    flaky: bool


class ReportAxes(BaseModel):
    accuracy_rate: float | None      # null when the org has no answer-probes
    provenance_rate: float           # never null (0.0 fallback)
    refusal_rate: float | None       # null when the org has no refuse-probes
    n_answer_epochs: int
    n_refuse_epochs: int
    n_total_epochs: int
    answer_format_rate: float | None = None  # null when the log never recorded the flag


class ReportFailure(BaseModel):
    epoch: int
    passed: bool
    accuracy_ok: bool
    provenance_ok: bool
    refusal_ok: bool
    question: str
    answer: str
    consulted: list[str]
    expected_sources: list[str]
    missing: list[str]
    answer_format_ok: bool | None = None  # det-2+ only; null on older logs
    failure_cause: FailureCause | None = Field(None, exclude_if=lambda value: value is None)


class ReportProbe(BaseModel):
    probe_id: str
    conflict_type: str
    expected_behavior: str
    epochs_total: int
    epochs_passed: int
    pass_k: bool
    mean_pass: float
    failures: list[ReportFailure]


class Report(BaseModel):
    header: ReportHeader
    overall: ReportOverall
    categories: list[ReportCategory]
    axes: ReportAxes
    probes: list[ReportProbe]


class SuiteIdentity(BaseModel):
    blueprint_sha256: str | None = None
    derivation: Derivation | None = Field(None, exclude_if=lambda value: value is None)


class ConditionProtocol(BaseModel):
    condition: OptionalCondition = None
    system_prompt_sha256: OptionalText = None
    submit_description_sha256: OptionalText = None
    rendered_ontology_sha256: OptionalText = None
    ontology_sha256: OptionalText = None
    reference_ontology: bool | None = Field(None, exclude_if=lambda value: value is None)


class ReceiptProtocol(ConditionProtocol):
    org: str | None
    blueprint_sha256: str | None
    scaffold: str | None
    seed: int | None
    harness: str | None
    engine: str
    grader: str | None
    epochs: int
    scorer_version: str | None
    derivation: Derivation | None = Field(None, exclude_if=lambda value: value is None)


class ReceiptRuntime(BaseModel):
    declared_quantisation: OptionalText = None
    declared_server: OptionalText = None
    declared_context_window: ContextWindow = None
    requested_model: str
    reported_model: str
    effective_models: list[str]
    inspect_ai_version: str | None
    evalogy_version: str | None = Field(
        validation_alias=AliasChoices("evalogy_version", "tessera_version"),
    )
    git_revision: str | None
    git_dirty: bool | None


class ReceiptArtifact(BaseModel):
    path: str
    sha256: str | None


class ReceiptTiming(BaseModel):
    started_at: str | None
    completed_at: str | None
    duration_seconds: float | None


class ReceiptUsage(BaseModel):
    input_tokens: int
    output_tokens: int
    total_tokens: int
    billed_cost: float | None


class RunReceipt(BaseModel):
    protocol_hash: str
    execution_hash: str
    protocol: ReceiptProtocol
    runtime: ReceiptRuntime
    artifact: ReceiptArtifact
    timing: ReceiptTiming
    usage: ReceiptUsage


class Diagnostic(BaseModel):
    """One aggregated failure signature from report.compare.diagnose_report."""

    kind: str
    signature: str
    count: int


RunStatus = Literal["queued", "running", "completed", "failed", "interrupted", "void"]
Engine = Literal["deterministic", "llm"]


class RunRequestSpec(BaseModel):
    condition: OptionalCondition = None
    launch: OptionalText = None  # runs started together for one model, one per condition
    ontology: OptionalText = None
    quantisation: OptionalText = None
    server: OptionalText = None
    context_window: ContextWindow = None
    suite: str
    model: str
    engine: Engine
    grader: str | None
    k: int
    scaffold: str
    seed: int


class CatalogSuite(BaseModel):
    name: str
    label: str
    org: str
    kind: Literal["builtin", "user"]
    questions: int
    claims: int
    editable: bool
    description: str | None = None
    # Questions per kind of conflict, and the sources the facts are spread over.
    kinds: dict[str, int] = {}
    sources: list[str] = []


class CatalogModel(BaseModel):
    id: str
    label: str
    provider: str
    connected: bool


class CatalogProviderField(BaseModel):
    id: str        # "api_key" | "base_url"
    env_var: str   # the variable connect writes — a name, never a value
    required: bool = True  # False: optional (a local server's URL when it is not the default)


class CatalogProvider(BaseModel):
    id: str
    label: str
    connected: bool
    fields: list[CatalogProviderField]


class CatalogScorer(BaseModel):
    engine: Engine
    version: str


class Defaults(BaseModel):
    engine: Engine = "deterministic"
    suite: str = "starter"
    k: int = 3
    scaffold: str = "baseline"
    seed: int = 0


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


class Stratum(BaseModel):
    questions: int
    pass_k_rate: float


class BreakdownRow(BaseModel):
    key: str
    questions: int
    pass_k_rate: float
    mean_rate: float
    failure_causes: dict[str, int]
    dated: Stratum | None = None  # questions that start "As of <date>,"
    undated: Stratum | None = None


class FamilyRow(BreakdownRow):
    layer: str


class QuestionOrigin(BaseModel):
    probe_id: str
    family: str
    layer: str
    level: int
    elements: list[str]


class CoverageRow(BaseModel):
    """What the run would stop detecting if the ontology lacked one class of elements."""

    element_class: str
    removed_questions: int
    failed_questions: int
    lost: int
    expected_lost: float  # the same number of questions removed at random
    p: float | None  # exact upper tail against random removal; null when nothing is removed


class RunBreakdown(BaseModel):
    families: list[FamilyRow]
    levels: list[BreakdownRow]
    probes: list[QuestionOrigin]
    coverage: list[CoverageRow] = Field(default_factory=list)


class Catalog(BaseModel):
    suites: list[CatalogSuite]
    models: list[CatalogModel]
    providers: list[CatalogProvider]
    scorers: list[CatalogScorer]
    scaffolds: list[str]
    defaults: Defaults
    organisations: list[OrganisationSummary] = Field(default_factory=list)


class RunSpec(RunRequestSpec):
    """The request as a user writes it: RunRequestSpec plus defaults and input bounds.
    Shape only — the grader/engine and suite rules are runner.plan's blockers."""

    suite: str = "starter"
    engine: Engine = "deterministic"
    grader: str | None = None
    k: int = Field(3, ge=1, le=10)
    scaffold: str = "baseline"
    seed: int = Field(0, ge=0)


class Blocker(BaseModel):
    code: Literal[
        "unknown_suite",
        "invalid_derived_run",
        "invalid_run_condition",
        "not_connected",
        "grader_required",
        "grader_not_allowed",
        "self_grading",
        "unknown_scaffold",
        "unknown_provider",
        "empty_suite",
    ]
    message: str
    fix: str | None


class Plan(BaseModel):
    ready: bool
    blockers: list[Blocker]
    diagnostics: list[str]
    # RunSpec (not the looser RunRequestSpec — that stays for Run.request's historical
    # echo): the resolved request always comes from a validated RunSpec, so keeping its
    # k/seed bounds in this schema too documents that the echoed values are in range.
    request: RunSpec
    suite: CatalogSuite | None
    provider: str | None
    scorer_version: str | None


class Verdict(BaseModel):
    pass_k_rate: float
    mean_rate: float
    label: Literal["reliable", "inconsistent", "unreliable"]
    sentence: str


class Gate(BaseModel):
    min_pass_k: float
    passed: bool


class RunPaths(BaseModel):
    dir: str
    log: str | None
    report_json: str | None
    report_md: str | None


class Run(BaseModel):
    ok: bool
    id: str
    status: RunStatus
    source: Literal["run", "import", "bundled"]
    archived: bool
    schema_version: int
    created_at: str
    started_at: str | None
    finished_at: str | None
    request: RunRequestSpec
    verdict: Verdict | None
    gate: Gate | None
    report: Report | None
    receipt: RunReceipt | None
    diagnostics: list[Diagnostic]
    paths: RunPaths
    error: str | None
    breakdown: RunBreakdown | None = None  # filled only on a single run on an organisation
