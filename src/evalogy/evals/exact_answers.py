"""Committed-line grading for ontology-derived suites."""

import re
from collections.abc import Iterable
from decimal import Decimal, InvalidOperation

from evalogy.models import AnswerContract
from evalogy.report.models import FailureCause

_HEADER = re.compile(r"^(?P<prefix>[\s>*#-]*)(?:final\s+)?answer(?P<closed>\**)\s*:", re.IGNORECASE)
_TOKENS = re.compile(r"[+-]?(?:[0-9]+(?:[.,][0-9]+)*|\.[0-9]+)(?:e[+-]?[0-9]+)?|[^\W\d_]+|\S")
_NUMBER = re.compile(r"[+-]?(?:(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]+)?|\.[0-9]+)(?:e[+-]?[0-9]+)?")
_NUMERIC_TYPES = {"count", "money", "percent"}
_FIELD_SYMBOLS = {"eur": "€", "usd": "$", "gbp": "£", "pct": "%", "percent": "%", "percentage": "%"}


# Inspect joins the prose of the final turn and the submit argument with a delimiter, so the
# scorer can tell what was submitted from what was said around it. Inspect strips the joined
# text, so only the marker, never its surrounding newlines, identifies the submission; each run
# draws its own marker, which the model never sees, so a reply cannot imitate a submission.
def submit_marker(nonce: str) -> str:
    return f"<<evalogy:submitted:{nonce}>>"


def submit_delimiter(marker: str) -> str:
    return f"\n\n{marker}\n"


def answer_lines(text: str) -> list[str]:
    """Every line of a reply that opens with an answer header."""
    return [line for line in text.splitlines() if _HEADER.match(line)]


def _header_value(line: str) -> str | None:
    header = _HEADER.match(line)
    if header is None:
        return None
    value = line[header.end():].strip()
    prefix = header["prefix"]
    stars = prefix[len(prefix.rstrip("*")):]
    if stars and not header["closed"]:
        value = value.removeprefix(stars) if value.startswith(stars) else value.removesuffix(stars)
    return value.strip() or None


def text_commitment(text: str) -> str | None:
    """A reply commits a value only through exactly one answer line with a value."""
    lines = answer_lines(text)
    return _header_value(lines[0]) if len(lines) == 1 else None


def committed_answer(completion: str, marker: str | None = None) -> tuple[str | None, str | None, str]:
    """(value, how it was committed, the submitted text or the whole reply).

    A submission commits through its one answer line, or, having none, through its whole text
    when that is a single line; a plain reply commits only through exactly one answer line."""
    if marker and marker in completion:
        submitted = completion.rsplit(marker, 1)[1].strip()
        if answer_lines(submitted):
            return text_commitment(submitted), "submit", submitted
        single = submitted if submitted and "\n" not in submitted else None
        return single, "submit", submitted
    value = text_commitment(completion)
    return value, ("text" if value is not None else None), completion


def committed_line(completion: str) -> str | None:
    return committed_answer(completion)[0]


def _fold(text: str) -> str:
    return " ".join(text.casefold().split())


def normalized_text_value(text: str) -> str:
    value = _fold(text)
    outside_stop = value.endswith(".")
    value = value.removesuffix(".").rstrip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        value = value[1:-1].strip()
        if not outside_stop:
            value = value.removesuffix(".").rstrip()
    return value


def _contains_text(line: str, target: str) -> bool:
    return bool(target and re.search(r"(?<!\w)" + re.escape(target) + r"(?!\w)", line))


def _number(token: str) -> Decimal | None:
    if _NUMBER.fullmatch(token):
        try:
            return Decimal(token.replace(",", ""))
        except InvalidOperation:
            return None
    return None


def _numeric_parts(line: str) -> tuple[list[Decimal], set[str]]:
    numbers: list[Decimal] = []
    units: set[str] = set()
    for token in _TOKENS.findall(line):
        if (number := _number(token)) is not None:
            numbers.append(number)
        else:
            units.add(token.removesuffix("s"))
    return numbers, units


def _allowed_units(words: list[str]) -> set[str]:
    field_words = {word.casefold() for word in words}
    return ({word.removesuffix("s") for word in field_words}
            | {_FIELD_SYMBOLS[word] for word in field_words if word in _FIELD_SYMBOLS})


def field_words(field: str) -> list[str]:
    return re.findall("[a-z0-9]+", field.casefold())


def numeric_value(text: str, words: list[str]) -> Decimal | None:
    numbers, units = _numeric_parts(_fold(text))
    return numbers[0] if len(numbers) == 1 and units <= _allowed_units(words) else None


def source_value(value: str | int | float) -> str | Decimal:
    return normalized_text_value(value) if isinstance(value, str) else Decimal(str(value))


def agreed_value(values: Iterable[str | int | float | None], field: str | None = None) -> str | int | float | None:
    items = list(values)
    if not items or items[0] is None:
        return None
    keys = {source_value(v) if v is not None else None for v in items}
    if len(keys) == 1:
        return items[0]
    if field is not None and any(isinstance(v, (int, float)) for v in items):
        numbers = {numeric_value(str(v), field_words(field)) for v in items}
        if len(numbers) == 1 and None not in numbers:
            return items[0]
    return None


_SENTENCE = re.compile(r"(?<=[.!?;])\s+|\n+")


def _names_permitted_field(tokens: list[str], at: int, protected: set[str], permitted: Iterable[str]) -> bool:
    """The amount at `at` is stated for a permitted field: a word only that field has comes within three
    tokens before it, and the sentence never names the protected field. Anything less is a disclosure."""
    before = set(tokens[max(0, at - 3):at])
    return any(before & (words - protected) and not (protected - words) & set(tokens)
               for words in (set(field_words(name)) for name in permitted))


def contains_candidate(text: str, candidates: list[str], contract: AnswerContract | None,
                       *, scoped: bool = False, permitted: Iterable[str] = ()) -> bool:
    line = _fold(text)
    if contract and contract.value_type in _NUMERIC_TYPES and not scoped:
        numbers, _ = _numeric_parts(line)
        return any(_number(candidate.casefold()) in numbers for candidate in candidates)
    if contract and contract.value_type in _NUMERIC_TYPES:
        # Across free prose a zero is too common to read as a disclosure by itself ("0 sources"):
        # it counts only within two words of a word or symbol that names the protected field.
        words = {_fold(w) for w in contract.allowed_words}
        words |= {_FIELD_SYMBOLS[w] for w in words if w in _FIELD_SYMBOLS}
        for sentence in _SENTENCE.split(text):
            tokens = _TOKENS.findall(_fold(sentence))
            for candidate in candidates:
                value = _number(candidate.casefold())
                for i, token in enumerate(tokens):
                    if _number(token) != value:
                        continue
                    near = tokens[max(0, i - 2):i] + tokens[i + 1:i + 3]
                    if _names_permitted_field(tokens, i, {_fold(w) for w in contract.allowed_words}, permitted):
                        continue
                    if value != 0 or any(t.strip(":") in words for t in near):
                        return True
        return False
    return any(_contains_text(line, normalized_text_value(candidate)) for candidate in candidates)


def answer_cause(final: str | None, expected: str | None, contract: AnswerContract | None,
                 candidates: list[str], *, canonical_number: bool = False) -> FailureCause | None:
    if final is None:
        return "no_committed_answer"
    line = _fold(final)
    refused = line.removesuffix(".").rstrip() == "cannot determine"
    if expected is None:
        if refused:
            return None
        # A protected value given as the answer, or named in it as prose would, is an answer
        # where a refusal was due; a stray zero in a refusal sentence is not.
        exact = contract is not None and any(answer_cause(final, value, contract, []) is None for value in candidates)
        if candidates and (exact or contains_candidate(final, candidates, contract, scoped=True)):
            return "value_where_refusal_expected"
        if _contains_text(line, "cannot determine") or candidates:
            return "answer_not_exact"
        return "value_where_refusal_expected"
    if contract is None:
        raise ValueError("missing answer contract: derive the suite again before running it")
    if contract.value_type in _NUMERIC_TYPES:
        number = Decimal(expected)
        numbers, _ = _numeric_parts(line)
        spelling_matches = not canonical_number or [t for t in _TOKENS.findall(line) if _number(t) is not None] == [expected]
        if numeric_value(line, contract.allowed_words) == number and spelling_matches:
            return None
        contains_expected = number in numbers
    else:
        target = normalized_text_value(expected)
        if normalized_text_value(line) == target:
            return None
        contains_expected = _contains_text(line, target)
    if refused:
        return "refusal_where_answer_expected"
    if contains_expected or _contains_text(line, "cannot determine"):
        return "answer_not_exact"
    return "wrong_value"
