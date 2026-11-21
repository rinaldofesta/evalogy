"""Read a fixed corpus beneath EVALOGY_OUT without following symbolic links."""

import json
import os
from collections.abc import Sequence
from contextlib import ExitStack
from pathlib import Path
from typing import Literal

from evalogy.ontology.formats import RawRecord
from evalogy.paths import contained_target


def read_corpus(silo: Literal["records", "documents", "messages", "actions"]) -> bytes:
    out = Path(os.environ["EVALOGY_OUT"])
    root = out.parent.resolve() / out.name
    try:
        if contained_target(root, root / silo / f"{silo}.json") is None:
            raise ValueError(f"raw {silo} must be inside EVALOGY_OUT")
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
        with ExitStack() as stack:
            root_fd = os.open(root, flags)
            stack.callback(os.close, root_fd)
            silo_fd = os.open(silo, flags, dir_fd=root_fd)
            stack.callback(os.close, silo_fd)
            fd = os.open(f"{silo}.json", os.O_RDONLY | os.O_NOFOLLOW, dir_fd=silo_fd)
            with os.fdopen(fd, "rb") as corpus:
                return corpus.read()
    except (OSError, RuntimeError) as exc:
        raise ValueError(f"cannot open the raw {silo}") from exc


def list_identifiers(rows: Sequence[RawRecord], source: str) -> str:
    return json.dumps(sorted(row.id for row in rows if row.source == source))


def read_identifier(rows: Sequence[RawRecord], identifier: str) -> str:
    return next((row.model_dump_json() for row in rows if row.id == identifier), "NOT_FOUND")
