"""Build test submissions from an organisation's private answer key."""

import json
import socket
from collections import defaultdict
from copy import deepcopy

import pytest
from inspect_ai.model import ModelOutput, ModelUsage
from tests.helpers.ontology import invoke, read, success


class PerfectBuilder:
    def __init__(self, reference, organisation):
        self.files = {p.stem: read(p) for p in reference.glob("*.json")}
        self.files["public_source_log"] = {"public_sources": {}, "modelling_choices": []}
        self.groups = {
            group: members for layer in ("structure", "behaviour", "governance")
            for group, members in self.files.get(layer, {}).items() if isinstance(members, dict)
        }
        for members in self.groups.values():
            for element in members.values():
                element.pop("public_source", None)
        self.evidence = defaultdict(set)
        for entry in read(organisation / "private/manifest.json")["lineage"]:
            self.evidence[entry["element"]].add(entry["evidence_unit"])

    def subset(self, element, size):
        self.evidence[element] = set(sorted(self.evidence[element])[:size])

    def split(self, element, other):
        self.groups["properties"][other] = deepcopy(self.groups["properties"][element])
        self.evidence[other] = set(sorted(self.evidence[element])[::2])
        self.evidence[element] -= self.evidence[other]

    def merge(self, element, other):
        self.evidence[element].update(self.evidence.pop(other))
        del self.groups["properties"][other]

    def exact_copies(self, organisation):
        rows = read(organisation / "raw/records/records.json")
        copies = defaultdict(list)
        for row in rows:
            copies[json.dumps({k: v for k, v in row.items() if k != "id"}, sort_keys=True)].append(row["id"])
        replace = {rid: ids[-1] for ids in copies.values() for rid in ids if len(ids) > 1}
        assert replace
        for element, units in self.evidence.items():
            self.evidence[element] = {replace.get(row, row) + "#" + field for unit in units
                                      for row, _, field in [unit.partition("#")]}

    def change(self, group, element, field, value):
        self.groups[group][element][field] = value

    def drop(self, element):
        """Remove dangling declarations and references until the submitted ontology is valid."""
        pending = {element}
        while pending:
            removed = pending.pop()
            for members in self.groups.values():
                members.pop(removed, None)
            for key in (removed, removed + "@start", removed + "@end"):
                self.evidence.pop(key, None)
            governance = self.files.get("governance", {})
            if governance.get("documents_source") == removed:
                for group in ("roles", "permissions", "precedence_rules"):
                    pending.update(self.groups.get(group, {}))
                del self.files["governance"]
            for group, members in self.groups.items():
                for name, decl in members.items():
                    if group == "object_types" and removed == decl.get("naming_property") and removed != element:
                        decl["naming_property"] = decl["key_property"]
                    if removed in [decl.get(k) for k in ("key_property", "naming_property", "owner", "from_type", "to_type", "role")]:
                        pending.add(name)
                    if removed == decl.get("precondition", {}).get("property"):
                        pending.add(name)
                    if group == "functions":
                        expr = decl["expression"]
                        terms = [expr["left"], expr["right"]] if "left" in expr else [expr]
                        if any(removed in (term.get("link"), term.get("property")) for term in terms):
                            pending.add(name)
                    if group == "precedence_rules" and (removed in (decl["criterion"] if isinstance(decl["criterion"], list) else [])
                                                        or removed in (decl["scope"].values() if isinstance(decl["scope"], dict) else [])):
                        pending.add(name)
                    for field in ("sources", "except_properties", "actions"):
                        if removed in decl.get(field, []):
                            decl[field].remove(removed)
                            if not decl[field]:
                                if field == "sources":
                                    pending.add(name)
                                else:
                                    del decl[field]

    def write(self, directory, *, rename=False, reorder=False):
        directory.mkdir(exist_ok=True, parents=True)
        ids = sorted(name for members in self.groups.values() for name in members)
        mapping = {name: f"id{len(ids)-i}" if rename else name for i, name in enumerate(ids)}

        def translate(value, field=""):
            if isinstance(value, dict):
                items = list(value.items())
                if reorder:
                    items.reverse()
                return {(mapping.get(k, k) if field in self.groups else k): translate(v, k) for k, v in items}
            if isinstance(value, list):
                return [translate(v, "sources" if field == "criterion" else field) for v in value]
            if isinstance(value, str) and field in {
                "owner", "role", "from_type", "to_type", "key_property", "naming_property", "property",
                "link", "sources", "except_properties", "actions", "object_type", "documents_source",
            }:
                return mapping.get(value, value)
            return value

        files = translate(self.files)
        files["lineage"] = [{"element": mapping[name] + at + bound, "evidence_unit": unit}
                            for element, units in sorted(self.evidence.items())
                            for name, at, bound in [element.partition("@")]
                            for unit in sorted(units)]
        if reorder:
            files["lineage"].reverse()
        for name, data in files.items():
            (directory / f"{name}.json").write_text(json.dumps(data))
        return mapping


def comparison_report(case, threshold, margin, **options):
    ref, org, builder, built = case
    builder.write(built, **options)
    return success(invoke("compare", ref, org, built, "--threshold", threshold, "--margin", margin))


def submission(ref, org, directory, change=None):
    builder = PerfectBuilder(ref, org)
    if change is not None:
        change(builder)
    builder.write(directory)
    return {p.stem: read(p) for p in directory.iterdir()}


def build_command(monkeypatch, tmp_path, org, script, *options, raw=None):
    from inspect_ai.model import get_model

    def no_network(*args, **kwargs):
        pytest.fail("the scripted build tried to use the network")

    monkeypatch.setattr(socket, "getaddrinfo", no_network)
    monkeypatch.setattr(socket.socket, "connect", no_network)
    for variable in ("EVALOGY_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME"):
        monkeypatch.setenv(variable, str(tmp_path / variable.lower()))
    model = get_model("mockllm/model", custom_outputs=script)
    monkeypatch.setattr("evalogy.ontology.build.get_model", lambda name: model)
    out = tmp_path / "output"
    before = {p.relative_to(tmp_path): p.read_bytes() if p.is_file() else None
              for p in tmp_path.rglob("*") if not p.is_relative_to(out)}
    result = invoke("build", raw or org / "raw", "--model", "mockllm/model", "--out", out,
                    "--quantisation", "Q4", "--server", "local", *options)
    assert before == {p.relative_to(tmp_path): p.read_bytes() if p.is_file() else None
                      for p in tmp_path.rglob("*") if not p.is_relative_to(out)}
    if "--dry-run" in options:
        assert not out.exists()
        return success(result)
    outcome = read(out / "outcome.json")
    assert sorted(p.name for p in out.iterdir()) == (
        ["built", "outcome.json"] if outcome["status"] == "built" else ["outcome.json"])
    assert outcome.keys() >= {"status", "reason", "model", "declared_quantisation", "declared_server",
                              "declared_context_window", "limits", "usage", "attempts", "prompt_sha256",
                              "corpus_sha256", "built_sha256", "evalogy_version"}
    assert outcome["model"] == "mockllm/model" and outcome["declared_quantisation"] == "Q4"
    assert outcome["declared_server"] == "local" and len(outcome["prompt_sha256"]) == 64
    assert outcome["usage"].keys() == {"input_tokens", "output_tokens", "total_tokens", "billed_cost"}
    if outcome["status"] == "built":
        assert outcome == success(result)
    else:
        assert result.exit_code in (3, 4) and outcome["reason"] in json.loads(result.output)["error"]["message"]
        assert outcome["built_sha256"] is None
    return outcome


def _with_usage(output):
    output.usage = ModelUsage(input_tokens=7, output_tokens=5, total_tokens=12, total_cost=0.01)
    return output


def call(name, **args):
    return _with_usage(ModelOutput.for_tool_call("mockllm", name, args))


def reply(text):
    return _with_usage(ModelOutput.from_content("mockllm", text))
