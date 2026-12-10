"""Write the two Borea submissions from a generated organisation's private lineage."""

import argparse
import json
from pathlib import Path

from evalogy.ontology import load_ontology

BOREA = Path(__file__).resolve().parents[1] / "tests/fixtures/borea"
REFERENCE = BOREA / "ontology"


def generate(organisation, out):
    layers = {name: json.loads((REFERENCE / f"{name}.json").read_bytes())
              for name in ("structure", "behaviour", "governance")}
    names = sorted(name for _, name, _ in load_ontology(REFERENCE).elements())
    aliases = {name: f"id{i}" for i, name in enumerate(reversed(names), start=1)}
    evidence = {(row["element"], row["evidence_unit"])
                for row in json.loads((organisation / "private/manifest.json").read_bytes())["lineage"]}

    def renamed(value):
        if isinstance(value, dict):
            return {aliases.get(k, k): renamed(v) for k, v in reversed(value.items())}
        if isinstance(value, list):
            return [renamed(v) for v in value]
        return aliases.get(value, value)

    for variant in ("renamed", "changed-rule"):
        if variant == "renamed":
            files = renamed(layers)
        else:
            files = layers.copy()
            files["governance"]["precedence_rules"]["R1"]["criterion"] = "most_recent"
        files["public_source_log"] = {"public_sources": {}, "modelling_choices": []}
        lineage = []
        for element, unit in sorted(evidence, reverse=variant == "renamed"):
            name, at, boundary = element.partition("@")
            built_id = aliases[name] if variant == "renamed" else name
            lineage.append({"element": built_id + at + boundary, "evidence_unit": unit})
        files["lineage"] = lineage
        directory = out / variant
        directory.mkdir(parents=True)
        for name, data in files.items():
            (directory / f"{name}.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("organisation", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    generate(args.organisation, args.out)
