"""Software checks and location-specific checks of the author's manuscript."""

import os
import re
import subprocess
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile

ROOT = Path(__file__).resolve().parents[1]
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
M = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
NUMBER = re.compile(r"(?:<=?|>=?|=)?\s*[+-]?\d+(?:\.\d+)?(?:e[+-]?\d+)?(?:/\d+)?%?")
SECTION = re.compile(r"^(\d{1,2})(?:\.(\d{1,2}))?\.?\s+([A-Z].*)$")
TABLE = re.compile(r"^(Table [IVXLCDM]+)\.\s*(.*)$", re.I)
FIGURE = re.compile(r"^(Fig\. \d+)\.\s*(.*)$")


def measurements(work):
    env = {**os.environ, "HOME": str(work), "EVALOGY_HOME": str(work / "evalogy"),
           "PYTHONDONTWRITEBYTECODE": "1", "MYPY_CACHE_DIR": str(work / "mypy"),
           "RUFF_CACHE_DIR": str(work / "ruff"), "PYTEST_ADDOPTS": "-p no:cacheprovider"}
    values = {}
    for module, args, timeout in [("pytest", ["-q", "--durations=10", "-o", "faulthandler_timeout=60"], 1800), ("mypy", [], 300), ("ruff", ["check", "."], 120)]:
        try:
            run = subprocess.run([sys.executable, "-m", module, *args], cwd=ROOT, env=env,
                                 capture_output=True, timeout=timeout)
            value = True if run.returncode == 0 else f"exit {run.returncode}"
        except subprocess.TimeoutExpired:
            value = f"timeout after {timeout}s"
        values[f"software.{module}"] = value
    return values


def normalize(text):
    text = text.translate(str.maketrans("", "", "\u2009\u00a0\u202f"))
    text = unicodedata.normalize("NFKC", text).replace("−", "-").replace("≤", "<=")
    text = re.sub(r"(?<=\d)\s*×\s*10\s*\^?\s*([+-]?\d+)", r"e\1", text)
    text = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", text)
    return re.sub(r"(<=?)\s+", r"\1", text)


def blocks(path):
    if path.suffix.lower() == ".txt":
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            if line.strip():
                yield "line", line.strip()
    elif path.suffix.lower() == ".docx":
        try:
            with ZipFile(path) as archive:
                root = ElementTree.fromstring(archive.read("word/document.xml"))
        except (BadZipFile, KeyError, ElementTree.ParseError) as exc:
            raise ValueError(f"Invalid Word document: {exc}") from exc
        body = root.find(W + "body")
        if body is None:
            raise ValueError("Missing Word document body")
        for block in body:
            if block.tag not in (W + "p", W + "tbl"):
                continue
            paragraphs = ["".join(t.text or "" for t in p.iter() if t.tag in (W + "t", M + "t"))
                          for p in block.iter(W + "p")]
            yield ("table" if block.tag == W + "tbl" else "paragraph"), "\n".join(paragraphs).strip()
    else:
        raise ValueError("Manuscript must be a .txt or .docx file")


def numbered_location(number, subsection):
    roman = ""
    for value, symbol in [(1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"),
                          (90, "XC"), (50, "L"), (40, "XL"), (10, "X"), (9, "IX"),
                          (5, "V"), (4, "IV"), (1, "I")]:
        count, number = divmod(number, value)
        roman += symbol * count
    section = "Sec. " + roman
    return section, section + "-" + chr(64 + subsection) if 1 <= subsection <= 26 else ""


def manuscript_locations(path):
    locations = defaultdict(list)
    section = subsection = table = ""
    for kind, text in blocks(path):
        if not text:
            continue
        heading = SECTION.match(text) if kind != "table" else None
        caption = TABLE.match(text)
        figure = FIGURE.match(text)
        if text == "Abstract":
            section, subsection, table = "Abstract", "", ""
            continue
        if heading:
            section, subsection = numbered_location(int(heading[1]), int(heading[2] or 0))
            table = ""
            continue
        if section == "Sec. XI" and text in ("Construct", "Internal", "External", "Statistical conclusion"):
            subsection = f"{section} ({text})"
        if caption:
            table, text = caption[1], caption[2]
        elif figure:
            table, text = "", figure[2]
            locations[figure[1] + " caption"].append(text)
        elif kind == "paragraph" or (kind == "line" and text.endswith(".") and " " in text):
            # Plain-text exports lose table boundaries; a prose paragraph ends the flattened cells.
            table = ""
        for key in (section, subsection, table):
            if key:
                locations[key].append(text)
        if kind == "table":
            table = ""
    return {key: normalize("\n".join(lines)) for key, lines in locations.items()}


def manuscript_results(path, items):
    locations = manuscript_locations(path)
    for item in items:
        printed = item["printed"]
        number = normalize(printed)
        if not NUMBER.fullmatch(number):
            continue
        # A match must not be a digit inside a larger integer, decimal, exponent or percentage.
        left = r"(?<![<>=])" if number.startswith("<") else r"(?<![\w.+-])"
        pattern = re.compile(left + re.escape(number) + r"(?!\w|\.\d|%)")
        for location in item["locations"]:
            if re.fullmatch(r"Fig\. \d+", location):
                status, got = "SKIP", "image"
            elif location not in locations:
                status, got = "DIFF", "location missing"
            elif pattern.search(locations[location]):
                status, got = "PASS", printed
            else:
                status, got = "DIFF", "printed form missing"
            yield dict(id=f"manuscript.{item['id']}@{location}", expected=printed, got=got, status=status)
