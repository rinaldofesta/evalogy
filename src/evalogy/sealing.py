"""Privacy boundaries shared by stored artifacts and their operator views."""

import hashlib
import hmac
import json
import logging
import os
import re
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager, redirect_stderr, redirect_stdout
from contextvars import ContextVar
from pathlib import Path
from tempfile import TemporaryDirectory

_public_only = ContextVar("public_suites_only", default=False)


def bound_digest(nonce: str, digest: str) -> str:
    return hmac.new(bytes.fromhex(nonce), bytes.fromhex(digest), hashlib.sha256).hexdigest()


def sealed_summary(value, nonce: str | None = None):
    if isinstance(value, dict):
        return {key: sealed_summary(item, nonce) for key, item in value.items()}
    if isinstance(value, list):
        return [sealed_summary(item, nonce) for item in value]
    if value is None or type(value) in (bool, int):
        return value
    if nonce and isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value):
        return bound_digest(nonce, value)
    raise ValueError("invalid sealed summary")


def private_write(path: Path, content: bytes) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(content)
    except BaseException:
        path.unlink(missing_ok=True)
        raise


def sealed_identity(identity: object) -> bool:
    if not isinstance(identity, dict):
        return False
    derivation = identity.get("derivation")
    return isinstance(derivation, dict) and derivation.get("sealed") is not None


def sealed_log(metadata: dict | None) -> bool:
    return bool(metadata and (metadata.get("evalogy_sealed") is True or sealed_identity(metadata.get("evalogy_suite"))))


def suite_is_sealed(path: Path) -> bool:
    if not path.is_file():
        return False
    try:
        return sealed_identity(json.loads(path.read_bytes()))
    except (UnicodeError, ValueError):
        return False


def raw_is_sealed(raw: Path) -> bool:
    marker = raw / "sealed"
    return marker.exists() or marker.is_symlink()


def sealed_ontology(path: Path | str | None) -> bool:
    if path is None:
        return False
    directory = Path(path).resolve()
    return raw_is_sealed(directory) or (directory.name == "built" and build_is_sealed(directory.parent))


def build_is_sealed(directory: Path) -> bool:
    if raw_is_sealed(directory / "built"):
        return True
    receipt = directory / "outcome.json"
    if not receipt.exists():
        return False
    try:
        return json.loads(receipt.read_bytes()).get("sealed") is not None
    except (OSError, ValueError, AttributeError):
        return True


def organisation_is_sealed(directory: Path) -> bool:
    private = directory / "private"
    protocol = private / "protocol.json"
    receipt = private / "digests.json"
    if not receipt.exists():
        return protocol.exists()
    try:
        data = json.loads(receipt.read_bytes())
        if not protocol.exists() and not data.get("sealed") and "private/protocol.json" not in data["digests"]:
            return False
        reveal = private / "reveal.json"
        if not reveal.is_file() or reveal.is_symlink():
            return True
        content = protocol.read_bytes()
        return not (hashlib.sha256(content).hexdigest() == data["digests"]["private/protocol.json"]
                    and json.loads(reveal.read_bytes()) == json.loads(content)["nonce"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return True


@contextmanager
def private_execution(directory: Path) -> Iterator[None]:
    """Confine third-party file creation and console output in the CLI process."""
    with ExitStack() as stack:
        previous_mask = os.umask(0o077)
        stack.callback(os.umask, previous_mask)
        previous_level = logging.root.manager.disable
        logging.disable(logging.CRITICAL)
        stack.callback(logging.disable, previous_level)
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        with TemporaryDirectory(dir=directory) as scratch:
            previous = {key: os.environ.get(key) for key in ("INSPECT_TRACE_FILE", "INSPECT_PY_LOGGER_FILE")}
            try:
                os.environ["INSPECT_TRACE_FILE"] = str(Path(scratch) / "trace")
                os.environ.pop("INSPECT_PY_LOGGER_FILE", None)
                sink = stack.enter_context(open(os.devnull, "w"))
                for fd in (1, 2):
                    saved = os.dup(fd)
                    stack.callback(os.close, saved)
                    stack.callback(os.dup2, saved, fd)
                    os.dup2(sink.fileno(), fd)
                with redirect_stdout(sink), redirect_stderr(sink):
                    yield
            finally:
                for key, value in previous.items():
                    if value is None:
                        os.environ.pop(key, None)
                    else:
                        os.environ[key] = value


@contextmanager
def reading_suites(*, sealed: bool) -> Iterator[None]:
    token = _public_only.set(not sealed)
    try:
        yield
    finally:
        _public_only.reset(token)


def check_suite_read(content: bytes) -> None:
    if not _public_only.get():
        return
    try:
        data = json.loads(content)
    except (UnicodeError, ValueError):
        return
    if sealed_identity(data):
        raise SealedSuiteError("Organisation is sealed.")


class SealedSuiteError(ValueError):
    pass
