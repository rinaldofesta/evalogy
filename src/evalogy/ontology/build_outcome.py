"""The receipt published by the builder and consumed by restriction."""

from pathlib import Path
from typing import Literal

from pydantic import Field, NonNegativeInt, PositiveInt, ValidationError, model_validator

from evalogy.contract import ReceiptUsage
from evalogy.models import Digest

from . import read_document
from .formats import Artifact


class BuildLimits(Artifact):
    message_limit: PositiveInt
    token_limit: PositiveInt
    time_limit: PositiveInt
    max_retries: NonNegativeInt
    attempt_timeout: PositiveInt


class BuildUsage(ReceiptUsage):
    model_config = Artifact.model_config


class BuildOutcome(Artifact):
    sealed: Literal[True] | None = Field(default=None, exclude_if=lambda value: value is None)
    ok: bool
    status: Literal["built", "invalid_submission", "no_submission", "limit_reached", "transport_error", "void"]
    reason: str
    model: str
    declared_quantisation: str | None
    declared_server: str | None
    declared_context_window: PositiveInt | None
    limits: BuildLimits
    prompt_sha256: Digest
    corpus_sha256: Digest | None
    built_sha256: Digest | None
    corpus_counts: dict[Literal["records", "documents", "messages"], NonNegativeInt]
    evalogy_version: str
    usage: BuildUsage
    attempts: NonNegativeInt

    @model_validator(mode="after")
    def consistent_status(self) -> "BuildOutcome":
        if self.ok != (self.status == "built") or self.ok != (self.built_sha256 is not None):
            raise ValueError("status must agree with ok and built_sha256")
        if self.corpus_sha256 is None and self.status != "void":
            raise ValueError("missing corpus_sha256")
        return self

    @classmethod
    def load(cls, directory: Path) -> "BuildOutcome":
        path = directory / "outcome.json"
        if path.is_symlink():
            raise ValueError(f"{path}: expected a regular file")
        try:
            return cls.model_validate(read_document(path))
        except ValidationError as exc:
            issue = exc.errors(include_input=False, include_url=False)[0]
            field = ".".join(map(str, issue["loc"]))
            raise ValueError(f"{path}: {field}: {issue['msg']}") from None
