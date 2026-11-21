"""Read a fixed corpus beneath TESSERA_OUT without following symbolic links."""

import os
from contextlib import ExitStack
from pathlib import Path
from typing import Literal

from tessera.paths import contained_target


def read_corpus(silo: Literal["records", "documents"]) -> bytes:
    out = Path(os.environ["TESSERA_OUT"])
    root = out.parent.resolve() / out.name
    try:
        if contained_target(root, root / silo / f"{silo}.json") is None:
            raise ValueError(f"raw {silo} must be inside TESSERA_OUT")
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
