"""Read a fixed corpus beneath EVALOGY_OUT without following symbolic links."""

import json
import os
import stat
from collections.abc import Sequence
from contextlib import ExitStack
from pathlib import Path
from typing import Literal

from evalogy.ontology.formats import RawRecord
from evalogy.paths import contained_target

Silo = Literal["records", "documents", "messages", "actions"]
_DIRECTORY = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW


def read_raw_file(root_fd: int, silo: Silo | Literal["today"], *, remaining: int | None = None,
                  exact: bool = False) -> bytes:
    with ExitStack() as stack:
        directory = root_fd
        if silo != "today":
            directory = os.open(silo, _DIRECTORY, dir_fd=root_fd)
            stack.callback(os.close, directory)
        name = f"{silo}.json"
        if exact and silo != "today":
            with os.scandir(directory) as entries:
                if any(entry.name != name for entry in entries):
                    raise ValueError(f"raw {silo}: expected only {name}")
        fd = os.open(name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=directory)
        with os.fdopen(fd, "rb") as stream:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise ValueError(f"raw {name}: expected a regular file")
            data = stream.read(-1 if remaining is None else remaining + 1)
            if remaining is not None and len(data) > remaining:
                raise ValueError("raw corpus byte limit exceeded")
            return data


def read_corpus(silo: Silo) -> bytes:
    out = Path(os.environ["EVALOGY_OUT"])
    root = out.parent.resolve() / out.name
    try:
        if contained_target(root, root / silo / f"{silo}.json") is None:
            raise ValueError(f"raw {silo} must be inside EVALOGY_OUT")
        directory = os.open(root, _DIRECTORY)
        try:
            return read_raw_file(directory, silo)
        finally:
            os.close(directory)
    except (OSError, RuntimeError) as exc:
        raise ValueError(f"cannot open the raw {silo}") from exc


def list_identifiers(rows: Sequence[RawRecord], source: str) -> str:
    return json.dumps(sorted(row.id for row in rows if row.source == source))


def read_identifier(rows: Sequence[RawRecord], identifier: str) -> str:
    return next((row.model_dump_json() for row in rows if row.id == identifier), "NOT_FOUND")
