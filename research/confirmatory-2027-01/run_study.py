"""Launch the study registered in registration.json, within its caps and stopping rules.

    uv run --frozen python research/confirmatory-2027-01/run_study.py [--dry-run]

Resumable: every finished launch is a line of `state.jsonl` in EVALOGY_HOME/confirmatory/study. It writes there
`study.json`, the input of scripts/confirmatory_analysis.py. It never reads or prints a pass rate.
"""

import hashlib
import json
import re
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from inspect_ai.log import read_eval_log
from pilot_check import check, cost

from evalogy import paths

HERE = Path(__file__).parent
ONTOLOGY = HERE.parents[1] / "ontologies/professional-services/ontology"
CONDITIONS = ("none", "ontology", "text")
LAUNCHES = 2
ORGANISATIONS_AT_ONCE = 2
RUN_TIMEOUT = 3 * 3600
# Without a network every attempt waits until its clock stops it: such a run says nothing about the model.
POLL_SECONDS = 60
OFFLINE_POLLS = 10
INTERRUPTIONS = 5
HOSTS = {"anthropic": "api.anthropic.com", "openai": "api.openai.com", "openrouter": "openrouter.ai"}
# The provider refuses every call (key or credit): not a void run, so the model pauses.
REFUSED = re.compile(r"\b(401|402|403)\b|credit balance|insufficient_quota|API usage limits", re.I)


class Paused(Exception):
    pass


def order(organisation: int, model: int) -> list[str]:
    start = (organisation + model) % len(CONDITIONS)
    return [*CONDITIONS[start:], *CONDITIONS[:start]]


class Runner:
    def __init__(self, registration: dict, state: Path, launch: Callable[[str, str, str], dict]):
        self.registration, self.state, self.launch = registration, state, launch
        self.lock = threading.Lock()
        self.rows = [json.loads(line) for line in state.read_text().splitlines()] if state.exists() else []
        self.reserved: dict[str, float] = dict.fromkeys(registration["models"], 0.0)

    def spent(self, name: str) -> float:
        return sum(r["usd"] for r in self.rows if r["model"] == name) * self.registration["models"][name]["billing_factor"]

    def _reserve(self, name: str) -> float:
        entry = self.registration["models"][name]
        with self.lock:
            seen = [r["usd"] for r in self.rows if r["model"] == name]
            need = max([entry["expected_run_usd"], *seen]) * entry["billing_factor"]
            if self.spent(name) + self.reserved[name] + need > entry["cap_usd"]:
                raise Paused(f"{name}: the cap of {entry['cap_usd']} USD leaves no room for another run")
            self.reserved[name] += need
        return need

    def one(self, name: str, org: str, condition: str) -> None:
        while True:
            done = [r for r in self.rows if (r["model"], r["organisation"], r["condition"]) == (name, org, condition)]
            interrupted = sum(r["interrupted"] for r in done)
            done = [r for r in done if not r["refused"] and not r["interrupted"]]
            if any(r["valid"] for r in done) or len(done) >= LAUNCHES:
                return
            if interrupted >= INTERRUPTIONS:
                raise Paused(f"{name}: {org} {condition} was interrupted {interrupted} times")
            need = self._reserve(name)
            row: dict | None = None
            try:
                row = {"model": name, "organisation": org, "condition": condition, **self.launch(name, org, condition)}
            finally:
                with self.lock:
                    self.reserved[name] -= need
                    if row is not None:
                        self.rows.append(row)
                        with self.state.open("a") as out:
                            out.write(json.dumps(row) + "\n")
            print(name, org, condition, "valid" if row["valid"] else "interrupted" if row["interrupted"] else "not valid", f"model total {self.spent(name):.2f} USD", flush=True)
            if row["refused"]:
                raise Paused(f"{name}: the provider refuses the calls (key or credit)")

    def model(self, name: str) -> str:
        index = list(self.registration["models"]).index(name)
        paused = threading.Event()

        def organisation(item: tuple[int, str]) -> None:
            for condition in order(item[0], index):
                if paused.is_set():
                    return
                try:
                    self.one(name, item[1], condition)
                except Exception:
                    paused.set()
                    raise

        with ThreadPoolExecutor(ORGANISATIONS_AT_ONCE) as pool:
            futures = [pool.submit(organisation, item) for item in enumerate(self.registration["organisations"])]
        errors = {str(e) or type(e).__name__ for f in futures if (e := f.exception())}
        return f"{name}: " + ("; ".join(sorted(errors)) if errors else "all runs launched")

    def study(self) -> dict:
        runs: dict[str, dict[str, dict[str, str]]] = {name: {} for name in self.registration["models"]}
        for row in self.rows:
            # The last launch stands for its cell: a run void twice is excluded by the analysis itself.
            if row["run"]:
                runs[row["model"]].setdefault(row["organisation"], {})[row["condition"]] = row["run"]
        return {**{key: self.registration[key] for key in ("k", "seed", "scorer_version", "minimum_organisations")},
                "organisations": {org: {key: entry[key] for key in ("suite", "blueprint_sha256", "questions")}
                                  for org, entry in self.registration["organisations"].items()},
                "models": {name: {"model": entry["model"], "runs": runs[name]} for name, entry in self.registration["models"].items()}}


def online(host: str) -> bool:
    try:
        socket.create_connection((host, 443), timeout=10).close()
    except OSError:
        return False
    return True


def supervise(command: list[str], host: str) -> bool:
    """Run the command; False when it was stopped because the network or the time ran out."""
    while not online(host):
        time.sleep(POLL_SECONDS)
    process = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    offline, start = 0, time.monotonic()
    while True:
        try:
            process.wait(POLL_SECONDS)
            return True
        except subprocess.TimeoutExpired:
            offline = 0 if online(host) else offline + 1
            if offline >= OFFLINE_POLLS or time.monotonic() - start > RUN_TIMEOUT:
                process.terminate()
                try:
                    process.wait(60)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
                return False


def launcher(registration: dict) -> Callable[[str, str, str], dict]:
    def launch(name: str, org: str, condition: str) -> dict:
        model, suite = registration["models"][name]["model"], registration["organisations"][org]["suite"]
        before = set(paths.runs_dir().iterdir()) if paths.runs_dir().exists() else set()
        options = ["--ontology", str(ONTOLOGY)] if condition != "none" else []
        # The runner's output holds counts of passed questions: it is discarded, unread.
        finished = supervise([str(Path(sys.executable).with_name("evalogy")), "run", "--model", model, "--suite", suite, "--condition", condition,
                              *options,
                              "--k", str(registration["k"]), "--seed", str(registration["seed"]), "--json"],
                             HOSTS.get(model.partition("/")[0], "openrouter.ai"))
        for folder in sorted(set(paths.runs_dir().iterdir()) - before):
            request = json.loads((folder / "run.json").read_text())["request"]
            if (request["model"], request["suite"], request.get("condition")) == (model, suite, condition):
                break
        else:
            raise Paused(f"{name}: a launch left no run")
        logs = list(folder.glob("*.eval"))
        if not logs:
            raise Paused(f"{name}: run {folder.name} left no log")
        if not finished:
            return {"run": None, "valid": False, "usd": cost(read_eval_log(str(logs[0]))), "refused": False, "interrupted": True}
        result = check(folder.name)
        error = read_eval_log(str(logs[0]), header_only=True).error
        return {"run": folder.name, "valid": result["valid"], "usd": result["usd"], "interrupted": False,
                "refused": bool(not result["valid"] and error and REFUSED.search(error.message))}
    return launch


def verify(registration: dict) -> None:
    for org, entry in registration["organisations"].items():
        data = (paths.suites_dir() / f"{entry['suite']}.json").read_bytes()
        if hashlib.sha256(data).hexdigest() != entry["blueprint_sha256"]:
            raise SystemExit(f"{org}: the stored suite is not the registered one")


def main() -> None:
    registration = json.loads((HERE / "registration.json").read_text())
    verify(registration)
    home = paths.runs_dir().parent / "confirmatory/study"
    runner = Runner(registration, home / "state.jsonl", launcher(registration))
    if "--dry-run" in sys.argv:
        for i, name in enumerate(registration["models"]):
            print(name, registration["models"][name], [order(j, i)[0] for j in range(len(registration["organisations"]))])
        return
    with ThreadPoolExecutor(len(registration["models"])) as pool:
        for line in pool.map(runner.model, registration["models"]):
            print(line, flush=True)
    (home / "study.json").write_text(json.dumps(runner.study(), indent=1))


if __name__ == "__main__":
    main()
