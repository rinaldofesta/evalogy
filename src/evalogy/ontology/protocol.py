"""Commit and replay the exact inputs of an ontology study."""

import filecmp
import hashlib
import secrets
from pathlib import Path
from tempfile import TemporaryDirectory

from pydantic import Field

from evalogy.evals.scoring import DERIVED_SCORER_VERSION
from evalogy.models import Digest
from evalogy.sealing import bound_digest, private_write

from . import read_document
from .derive import DERIVER_VERSION
from .formats import Artifact, canonical_bytes
from .generate import GENERATOR_VERSION, generation_inputs, write_organisation
from .instances import CleanInstances, ConflictPlan, draw_organisation
from .levels import load_level_table
from .noise import Noise
from .structure import Ontology


class Protocol(Artifact):
    ontology_digest: Digest
    conflict_plan_digest: Digest | None
    clean_instances_digest: Digest | None
    seed: int | None
    with_history: bool
    noise: int = Field(ge=0, le=3)
    salt: Digest
    generator_version: str
    deriver_version: str
    scorer_version: str
    level_table_version: str
    level_table_digest: Digest
    nonce: Digest
    ontology: Ontology
    clean_instances: CleanInstances | None
    conflict_plan: ConflictPlan | None

    @classmethod
    def load(cls, path: Path) -> "Protocol":
        return cls.model_validate_json(canonical_bytes(read_document(path)))

    def canonical(self) -> bytes:
        return canonical_bytes(self.model_dump(mode="json", exclude_unset=True))

    def digest(self) -> str:
        return bound_digest(self.nonce, hashlib.sha256(self.canonical()).hexdigest())

    @classmethod
    def create(cls, ontology: Ontology, clean: CleanInstances, plan: ConflictPlan | None,
               seed: int | None, salt: str | None, noise: int, with_history: bool,
               nonce: str | None = None) -> "Protocol":
        clean_bytes, plan_bytes, default_salt = generation_inputs(clean, plan)
        table = load_level_table()
        return cls(ontology_digest=ontology.digest(), ontology=ontology, seed=seed,
                   clean_instances=clean if seed is None else None, conflict_plan=plan if seed is None else None,
                   clean_instances_digest=hashlib.sha256(clean_bytes).hexdigest() if seed is None else None,
                   conflict_plan_digest=hashlib.sha256(plan_bytes).hexdigest() if plan is not None else None,
                   with_history=with_history, noise=noise, salt=salt or default_salt, nonce=nonce or secrets.token_hex(32),
                   generator_version=GENERATOR_VERSION, deriver_version=DERIVER_VERSION,
                   scorer_version=DERIVED_SCORER_VERSION, level_table_version=table.version,
                   level_table_digest=hashlib.sha256(canonical_bytes(table.model_dump())).hexdigest())

    def verify(self, digest: str, organisation: Path | None, *, scratch_parent: Path) -> None:
        if self.digest() != digest:
            raise ValueError("commitment mismatch")
        plan: ConflictPlan | None
        if self.seed is not None:
            clean, plan, salt = draw_organisation(self.ontology, self.seed, with_history=self.with_history)
        elif self.clean_instances is not None and not self.with_history:
            clean, plan = self.clean_instances, self.conflict_plan
            _, _, salt = generation_inputs(clean, plan)
        else:
            raise ValueError("invalid generation inputs")
        expected = Protocol.create(self.ontology, clean, plan, self.seed, salt, self.noise, self.with_history, self.nonce)
        if expected.canonical() != self.canonical():
            raise ValueError("protocol inputs or versions differ")
        noise = Noise(level=self.noise, seed=self.seed) if self.noise else None
        with TemporaryDirectory(dir=scratch_parent) as directory:
            output = Path(directory) / "org"
            sealed = organisation is None or (organisation / "private/protocol.json").is_file()
            write_organisation(output, self.ontology, clean, plan, salt=self.salt, noise=noise,
                               protocol=self.canonical() if sealed else None)
            if organisation is None:
                return
            reveal = organisation / "private/reveal.json"
            if sealed and reveal.exists():
                private_write(output / "private/reveal.json", canonical_bytes(self.nonce))
            if not _same_tree(output, organisation):
                raise ValueError("organisation differs from replay")


def _same_tree(expected: Path, actual: Path) -> bool:
    if actual.is_symlink():
        return False
    if expected.is_file():
        return actual.is_file() and filecmp.cmp(expected, actual, shallow=False)
    if not actual.is_dir():
        return False
    names = {p.name for p in expected.iterdir()}
    return names == {p.name for p in actual.iterdir()} and all(
        _same_tree(expected / name, actual / name) for name in names
    )
