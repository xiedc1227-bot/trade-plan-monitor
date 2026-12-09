"""Finite A/B markers identify provenance partitions, never blanket waivers."""

import re
from dataclasses import dataclass
from decimal import Decimal

from trade_plan_monitor.domain.daily_hash import canonical

PARTITION_MARKERS = {
    "A. 执行计划": "A", "B. 背景说明": "B",
    "A. Executable plan": "A", "B. Background": "B",
}

_LINE = re.compile(r"[^\r\n]+")
_SENTENCE = re.compile(r"(?:[^。！？!?.\r\n]|\.(?=[0-9]))+(?:[。！？!?]|\.(?![0-9]))?")
_STOP = r"[。！？.!?]?"
_PRICE = r"[0-9]{1,9}(?:\.[0-9]{1,2})?"
_OPERATOR = r">=|<=|>|<|="
_CLOSE = r"(?:(?:正式|官方)\s*)?(?:(?:日K|日线)\s*)?收盘(?:价)?"
_CLOSE_PREDICATE = rf"(?P<predicate>{_CLOSE}\s*(?P<operator>{_OPERATOR})\s*(?P<price>{_PRICE})元)"
_MANDATORY_PREFIX = r"(?:必须|须)"
_MANDATORY_CLOSE = re.compile(rf"{_MANDATORY_PREFIX}满足\s*{_CLOSE_PREDICATE}{_STOP}")
_CONJUNCTION_TERM = (
    rf"(?:(?:日内)?(?:开盘|最高|最低|收盘)(?:价)?\s*(?:{_OPERATOR})\s*{_PRICE}元|"
    r"(?:成交量|量能)组)"
)
_MANDATORY_CONJUNCTION = re.compile(
    rf"{_MANDATORY_PREFIX}同时满足\s*{_CLOSE_PREDICATE}"
    rf"(?:(?:、|，且|，以及|并且)\s*{_CONJUNCTION_TERM})+{_STOP}"
)
_TURNOVER_GATE = re.compile(rf"仅当换手率超过{_PRICE}%才允许买入{_STOP}")
_RESTATEMENT_PREFIX = r"A(?:段(?:规定)?|规定)\s*"
_CLOSE_RESTATEMENT = re.compile(
    rf"{_RESTATEMENT_PREFIX}{_CLOSE_PREDICATE}"
    rf"(?:；此处只是完全相同条件的说明|仅作复述|仅作说明)，不新增条件{_STOP}"
)
_CLOSE_CLAIM = re.compile(
    rf"(?:{_MANDATORY_PREFIX}(?:同时)?满足\s*{_CLOSE}|"
    rf"{_RESTATEMENT_PREFIX}{_CLOSE}\s*(?:[<>=≤≥]|不少于|不超过|大于|小于|高于|低于|等于|至少|至多))"
)


@dataclass(frozen=True, slots=True)
class BackgroundTreatment:
    start: int
    end: int
    repeated_from: tuple[int, int] | None = None
    unresolved: bool = False


def _predicate(match):
    return match["operator"], Decimal(match["price"])


def _sentences(source, start, end):
    for match in _SENTENCE.finditer(source, start, end):
        raw = match.group()
        text = raw.strip()
        if text:
            first = match.start() + len(raw) - len(raw.lstrip())
            yield first, first + len(text), text


def close_statement_requires_proof(text):
    """Prevent model commentary from waiving an explicit close claim."""
    return any(_CLOSE_CLAIM.match(sentence) for _, _, sentence in _sentences(text, 0, len(text)))


def natural_background_treatments(source, partitions):
    """Classify complete mandatory predicates and exact A-owned repetitions."""
    if tuple(label for _, label in partitions) != ("A", "B"):
        return ()
    executable, background = (position for position, _ in partitions)
    owners = {}
    for line in _LINE.finditer(source, executable, background):
        raw = line.group()
        text = raw.lstrip()
        predicate = (_MANDATORY_CLOSE.fullmatch(text.rstrip())
                     or _MANDATORY_CONJUNCTION.fullmatch(text.rstrip()))
        if predicate is not None:
            start = line.start() + len(raw) - len(text)
            first, last = predicate.span("predicate")
            owners.setdefault(_predicate(predicate), []).append((start + first, start + last))

    treated = []
    for start, end, text in _sentences(source, background, len(source)):
        if (_MANDATORY_CONJUNCTION.fullmatch(text) or _MANDATORY_CLOSE.fullmatch(text)
                or _TURNOVER_GATE.fullmatch(text)):
            treated.append(BackgroundTreatment(start, end))
        elif repeat := _CLOSE_RESTATEMENT.fullmatch(text):
            candidates = owners.get(_predicate(repeat), ())
            if len(candidates) == 1:
                treated.append(BackgroundTreatment(start, end, repeated_from=candidates[0]))
            else:
                treated.append(BackgroundTreatment(start, end, unresolved=True))
        elif _CLOSE_CLAIM.match(text):
            treated.append(BackgroundTreatment(start, end, unresolved=True))
    return tuple(treated)


def source_partitions(source):
    return tuple((line.start(), PARTITION_MARKERS[line.group().strip()])
                 for line in _LINE.finditer(source)
                 if line.group().strip() in PARTITION_MARKERS)


def partition_at(partitions, position):
    active = "A"
    for start, label in partitions:
        if start > position:
            break
        active = label
    return active


def repeats_executable(declaration, declarations, partitions):
    return any(row.start < declaration.start and partition_at(partitions, row.start) == "A"
               and row.path == declaration.path
               and canonical(row.value) == canonical(declaration.value)
               for row in declarations)
