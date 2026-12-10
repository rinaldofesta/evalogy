"""Measure the commitment replay and the rejection of a changed record."""

import json
import os
import subprocess
import sys
from pathlib import Path


def measurements(work: Path) -> dict[str, bool | int]:
    from verify_paper import ONTOLOGY, STUDY, evalogy

    def run(*args):
        env = {"HOME": str(work), "EVALOGY_HOME": str(work / "evalogy"),
               "TMPDIR": str(work), "PATH": os.defpath, "PYTHONDONTWRITEBYTECODE": "1"}
        command = [sys.executable, Path(sys.executable).with_name("evalogy"), *args, "--json"]
        return subprocess.run(command, cwd=work, env=env, capture_output=True, timeout=120)

    inputs = (ONTOLOGY, "--clean-instances", STUDY / "clean-instances.json",
              "--conflict-plan", STUDY / "conflict-plan.json", "--noise", "2")
    protocol = work / "protocol.json"
    org = work / "sealed"
    # Commit returns only the digest on success.
    committed = run("ontology", "commit", *inputs, "--out", protocol)
    if committed.returncode:
        raise ValueError(f"ontology commit failed ({committed.returncode})")
    digest = json.loads(committed.stdout)["digest"]
    evalogy(work, "ontology", "generate", *inputs, "--sealed", "--protocol", protocol, "--out", org)
    verify = ("ontology", "verify-commitment", digest, protocol, org)
    evalogy(work, *verify)

    records = org / "raw/records/records.json"
    original = records.read_bytes()
    offset = original.index(b'"Velluq Loomworks"') + 1
    with records.open("r+b") as stream:
        stream.seek(offset)
        stream.write(b"W")
    modified = run(*verify)
    records.write_bytes(original)
    revealed = evalogy(work, "ontology", "unseal", org, "--protocol", protocol)
    return {"sealing.round_trip": revealed["digest"] == digest, "sealing.tamper_exit": modified.returncode}
