"""Recompute the model-free claims in The Ontology Bound."""

import argparse
import json
import os
import subprocess
import sys
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation, localcontext
from fractions import Fraction
from math import comb
from pathlib import Path
from tempfile import TemporaryDirectory

sys.dont_write_bytecode = True  # Importing the check parts must leave the checkout untouched.

import full_mode  # noqa: E402
from borea import measurements as borea_measurements  # noqa: E402
from meridian import measurements as meridian_measurements  # noqa: E402
from sealing import measurements as sealing_measurements  # noqa: E402

FAILURE_SHARE = Fraction(3, 5)
FALSE_DISCOVERY_RATE = Fraction(1, 20)
STUDY = Path(__file__).resolve().parents[1] / "ontologies" / "professional-services"
ONTOLOGY = STUDY / "ontology"


def ontology_counts():
    counts = {}
    cited = total = 0
    for layer, kinds in (
        ("structure", ("sources", "object_types", "properties", "links")),
        ("behaviour", ("functions", "actions")),
        ("governance", ("roles", "permissions", "precedence_rules")),
    ):
        declarations = json.loads((ONTOLOGY / f"{layer}.json").read_text())
        for kind in kinds:
            rows = declarations[kind]
            counts[f"ontology.{kind}"] = len(rows)
            total += len(rows)
            cited += sum("public_source" in row for row in rows.values())
    counts["ontology.total"] = total
    counts["ontology.cited"] = cited
    log = json.loads((ONTOLOGY / "public_source_log.json").read_text())
    counts["ontology.modelling_choices"] = len(log["modelling_choices"])
    counts["ontology.objects"] = len(json.loads((STUDY / "clean-instances.json").read_text())["instances"])
    return counts


def evalogy(work, *args):
    """Run the evalogy CLI with --json in an isolated home under work; return its report."""
    env = {"HOME": str(work), "EVALOGY_HOME": str(work / "evalogy"),
           "TMPDIR": str(work), "PATH": os.defpath, "PYTHONDONTWRITEBYTECODE": "1"}
    command = [sys.executable, Path(sys.executable).with_name("evalogy"), *args, "--json"]
    run = subprocess.run(command, cwd=work, env=env, capture_output=True, text=True, timeout=120)
    # A failed rule follower still has a complete baseline report to compare.
    partial_baselines = args[:2] == ("ontology", "baselines") and run.returncode == 3
    if run.returncode and not partial_baselines:
        raise ValueError(f"{' '.join(map(str, args[:2]))} failed ({run.returncode}): {run.stdout or run.stderr}")
    report = json.loads(run.stdout)
    if not report["ok"] and not (partial_baselines and "strategies" in report):
        raise ValueError(f"{' '.join(map(str, args[:2]))} failed: {report}")
    return report


def derive_and_score(work):
    def cli(*args):
        return evalogy(work, "ontology", *args)

    cli("validate", ONTOLOGY)
    cli("generate", ONTOLOGY, "--clean-instances", STUDY / "clean-instances.json",
        "--conflict-plan", STUDY / "conflict-plan.json", "--require-discriminating", "--out", "authored")
    suite_path = work / "authored.json"
    baseline_path = work / "baselines.json"
    suite = cli("derive", ONTOLOGY, "authored", "--out", suite_path)
    baselines = cli("baselines", suite_path, "--out", baseline_path)
    ablation = cli("ablate", ONTOLOGY, suite_path, baseline_path, "--class", "functions",
                   "--class", "rules", "--class", "periods", "--class", "actions",
                   "--class", "permissions", "--class", "governance+actions")
    return suite, baselines["strategies"], ablation


def ablation_measurements(report):
    values = {"ablation.tests": report["tests"], "ablation.excluded": report["excluded_strategies"]}
    significant = zero_loss = non_significant_with_losses = 0
    prose_q = {("rules", "never_refuse"), ("periods", "never_refuse"),
               ("periods", "read_all_apply_none"), ("rules", "most_recent")}
    for row in report["rows"]:
        name = row["class"]
        prefix = f"ablation.{name}"
        m = row["removed_probes"]
        values[f"{prefix}.m"] = m
        values[f"{prefix}.kept"] = row["kept"]
        for cell in row["cells"]:
            strategy = cell["strategy"]
            key = f"{prefix}.{strategy}"
            lost = cell["lost"]
            q = Fraction(cell["q_exact"])
            is_significant = q < FALSE_DISCOVERY_RATE
            values[f"{key}.x"] = lost
            values[f"{key}.expected"] = Fraction(m * cell["failures"], report["population"])
            values[f"{key}.p_exact"] = cell["p_exact"]
            values[f"{key}.q_exact"] = cell["q_exact"]
            values[f"{key}.significant"] = is_significant
            if (name, strategy) in prose_q:
                values[f"{key}.q"] = q
            if name == "governance+actions":
                values[f"{key}.remaining"] = cell["failures"] - lost
            significant += is_significant
            zero_loss += lost == 0
            non_significant_with_losses += lost > 0 and not is_significant
    values["ablation.significant"] = significant
    values["ablation.zero_loss"] = zero_loss
    values["ablation.non_significant_with_losses"] = non_significant_with_losses
    return values


def ceiling(n):
    return 1 - Decimal("0.05") ** (Decimal(1) / n)


def trend(levels, failed):
    """Condition on K failures among N probes, with ordered scores 0, 1, 2."""
    n0, n1, n2 = levels
    n, k = sum(levels), sum(failed)
    score = failed[1] + 2 * failed[2]
    mean = Fraction(n1 + 2 * n2, n)
    variance = Fraction(k * (n - k), n - 1) * (Fraction(n1 + 4 * n2, n) - mean**2)
    z = as_decimal(score - k * mean) / as_decimal(variance).sqrt()
    tail = 0
    for f2 in range(min(n2, k) + 1):
        for f1 in range(max(0, k - f2 - n0, score - 2 * f2), min(n1, k - f2) + 1):
            tail += comb(n2, f2) * comb(n1, f1) * comb(n0, k - f1 - f2)
    return z, Fraction(tail, comb(n, k))


def as_decimal(value):
    if isinstance(value, Fraction):
        return Decimal(value.numerator) / Decimal(value.denominator)
    return Decimal(value)


def measurements(work):
    suite, strategies, ablation = derive_and_score(work)
    values = ontology_counts()
    values.update(ablation_measurements(ablation))
    families = suite["counts"]
    levels = [suite["counts_by_level"][str(i)] for i in range(3)]
    total = sum(families.values())
    values.update({"suite.total": total, "suite.families": len(families), "strategies.total": len(strategies)})
    for level, count in enumerate(levels):
        values[f"suite.level.{level}"] = count
    for family, count in families.items():
        values[f"suite.family.{family}"] = count
        for level in range(3):
            values[f"suite.family.{family}.level.{level}"] = (
                suite["counts_by_family_and_level"][family].get(str(level), 0)
            )
    for family, count in {**families, "total": total}.items():
        for seeds in (1, 5):
            values[f"ceiling.{family}.{seeds}"] = ceiling(count * seeds)

    trends = []
    for name, row in strategies.items():
        prefix = f"failures.{name}"
        values[prefix] = row["total"] - row["passed"]
        for family, cell in row["by_family"].items():
            values[f"{prefix}.family.{family}"] = cell["failed"]
        failed = [row["by_level"][str(i)]["failed"] for i in range(3)]
        for level, failures in enumerate(failed):
            values[f"{prefix}.level.{level}"] = failures
        if name != "rule_follower" and 0 < sum(failed) < total:
            trends.append(trend(levels, failed))
    values["trend.strategies"] = len(trends)
    if trends:
        values["trend.z_min"] = min(z for z, _ in trends)
        values["trend.z_max"] = max(z for z, _ in trends)
        values["trend.p_max"] = max(p for _, p in trends)
    values["sizing.ceiling.60"] = ceiling(60)
    k = values["failures.most_recent"]
    for m in (10, 20):
        threshold = int(FAILURE_SHARE * m)
        ways = sum(comb(k, x) * comb(total - k, m - x) for x in range(threshold, m + 1))
        values[f"sizing.tail.{m}"] = Fraction(ways, comb(total, m))
    values["sizing.tail.10.bound"] = values["sizing.tail.10"]
    values["ceiling.total.1.bound"] = values["ceiling.total.1"]
    values["ceiling.conflict_unresolved.5.prose"] = values["ceiling.conflict_unresolved.5"]
    return values


def compare(item, value):
    """Return expected text, observed text and agreement at publication precision."""
    printed = item["printed"]
    if item["kind"] == "exact":
        expected = item["value"]
        if isinstance(value, set):
            value = sorted(value)
        return expected, value, value == expected

    op, number = "", printed
    if item["kind"] == "bound":
        op, number = printed.split(" ", 1)
        if op not in ("<", "<="):
            raise ValueError(f"unknown upper bound {op}")
    elif item["kind"] != "decimal":
        raise ValueError(f"unknown kind {item['kind']}")

    percent = number.endswith("%")
    limit = Decimal(number.removesuffix("%"))
    scale = 100 if percent else 1
    raw = as_decimal(value) * scale
    quantum = Decimal(1).scaleb(limit.as_tuple().exponent)
    rounded = raw.quantize(quantum, rounding=ROUND_HALF_UP)
    if op and (rounded < raw or (op == "<" and rounded == raw)):
        rounded += quantum
    if "e" in number:
        mantissa, exponent = format(rounded, "e").split("e")
        got = f"{mantissa}e{int(exponent)}"
    else:
        got = format(rounded, "f")
    if percent:
        got += "%"
    if op:
        got = f"{op} {got}"
    within = not op or (value < limit / scale if op == "<" else value <= limit / scale)
    matches = within and got == printed and Decimal(str(item["value"])) == limit / scale
    if op and not matches:
        got += f" (unrounded {raw}{'%' if percent else ''})"
    return printed, got, matches


# Each part measures one group of claims in its own empty directory and returns {item id: value}.
PARTS = [measurements, sealing_measurements, borea_measurements, meridian_measurements, full_mode.measurements]


def measure_all(work, full=False):
    values = {}
    parts = [part for part in PARTS if part is not full_mode.measurements]
    if full:
        parts.append(full_mode.measurements)
    for index, part in enumerate(parts):
        directory = work / f"part-{index}"
        directory.mkdir()
        for key, value in part(directory).items():
            if key in values:
                raise ValueError(f"item {key} is measured twice")
            values[key] = value
    return values


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected", type=Path, default=Path(__file__).with_name("expected.json"))
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--full", action="store_true", help="also run pytest, mypy and ruff")
    parser.add_argument("--manuscript", type=Path, help="check printed forms in a .docx or .txt manuscript")
    args = parser.parse_args()
    if args.manuscript and not args.full:
        parser.error("--manuscript requires --full")
    try:
        items = json.loads(args.expected.read_text())
        results = []
        with TemporaryDirectory() as work, localcontext() as context:
            context.prec = 70
            values = measure_all(Path(work), args.full)
            for item in items:
                if item.get("mode") == "full" and not args.full:
                    continue
                key = item["id"]
                if key in values:
                    expected, got, ok = compare(item, values.pop(key))
                else:
                    expected, got, ok = item["printed"], "missing measurement", False
                results.append(dict(id=key, expected=expected, got=got, status="PASS" if ok else "DIFF"))
            for key, value in values.items():
                results.append(dict(id=key, expected="missing expected item", got=str(value), status="DIFF"))
            if args.manuscript:
                results.extend(full_mode.manuscript_results(args.manuscript, items))
    except (ValueError, KeyError, OSError, InvalidOperation, subprocess.TimeoutExpired) as exc:
        if args.json:
            print(json.dumps({"ok": False, "error": str(exc)}))
        else:
            print(f"Paper check failed: {exc}", file=sys.stderr)
        return 1
    passed = all(row["status"] in ("PASS", "SKIP") for row in results)
    if args.json:
        print(json.dumps({"ok": passed, "items": results}))
    else:
        for row in results:
            print("{status} {id} expected {expected}, got {got}".format(**row))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
