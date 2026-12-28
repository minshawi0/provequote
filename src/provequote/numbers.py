"""Check that every number in a claim is in the source: the same number, a fair rounding, or a unit conversion."""

import re
from dataclasses import dataclass

# unit -> (kind, size in the kind's base unit). Units convert only inside one kind.
_UNITS = [
    (r"km/h|kph|kmh|kilomet(?:er|re)s? (?:per|an) hour", "speed", 1 / 3.6),
    (r"mph|miles? (?:per|an) hour", "speed", 0.44704),
    (r"m/s|met(?:er|re)s? per second", "speed", 1),
    (r"km²|km2|km\^2|sq(?:uare)? (?:km|kilomet(?:er|re)s?)", "area", 1e6),
    (r"sq(?:uare)? (?:mi|miles?)", "area", 2_589_988.11),
    (r"m²|m2|m\^2|sq(?:uare)? (?:m|met(?:er|re)s?)", "area", 1),
    (r"hectares?|ha", "area", 1e4),
    (r"acres?", "area", 4046.8564),
    (r"km|kilomet(?:er|re)s?", "length", 1000),
    (r"cm|centimet(?:er|re)s?", "length", 0.01),
    (r"mm|millimet(?:er|re)s?", "length", 0.001),
    (r"miles?", "length", 1609.344),
    (r"feet|foot|ft", "length", 0.3048),
    (r"inch(?:es)?", "length", 0.0254),
    (r"yards?", "length", 0.9144),
    (r"m|met(?:er|re)s?", "length", 1),
    (r"kg|kilos?|kilograms?", "mass", 1),
    (r"tonnes?|metric tons?", "mass", 1000),
    (r"lbs?|pounds?", "mass", 0.45359237),
    (r"g|grams?", "mass", 0.001),
    (r"°\s?C|degrees? Celsius", "temperature", "C"),
    (r"°\s?F|degrees? Fahrenheit", "temperature", "F"),
    (r"percentage points?", "percentage points", 1),
    (r"%|percent|per cent", "percent", 1),
    (r"seconds?", "time", 1),
    (r"minutes?", "time", 60),
    (r"hours?", "time", 3600),
    (r"days?", "time", 86400),
    (r"weeks?", "time", 604800),
    (r"months?", "months", 1),
    (r"years?", "months", 12),
]
_SCALES = {"thousand": 1e3, "million": 1e6, "billion": 1e9, "trillion": 1e12, "K": 1e3, "M": 1e6, "B": 1e9, "bn": 1e9}
_NUMBER = re.compile(
    r"(?<![\w.,])(?P<money>[$€£])? ?(?P<sign>[-−])?"
    r"(?P<digits>[0-9]{1,3}(?:,[0-9]{3})+(?:\.[0-9]+)?|[0-9]+(?:\.[0-9]+)?)"
    r"(?![0-9]|[.,][0-9])"
    r"(?:(?P<short>K|M|B|bn)(?!\w)|\s?-?(?P<scale>(?i:thousand|million|billion|trillion))\b)?"
    r"(?:[\s-]?(?:" + "|".join(f"(?P<u{i}>(?i:{p}))" for i, (p, _, _) in enumerate(_UNITS)) + r")(?![\w²³^/]))?")
_RANGE = re.compile(r"\s*(?:-|–|to)\s*")
_BETWEEN = re.compile(r"\bbetween\s+[$€£]?$", re.IGNORECASE)
MAX_ROUNDING = 0.05


@dataclass
class NumberCheck:
    text: str
    supported: bool


@dataclass
class _Quantity:
    text: str
    span: tuple[int, int]
    digits: str
    value: float
    scale: float
    money: str
    unit: int | None

    @property
    def kind(self) -> tuple[str, str]:
        return self.money, _UNITS[self.unit][1] if self.unit is not None else ""


def _quantities(text: str) -> list[_Quantity]:
    out: list[_Quantity] = []
    for m in _NUMBER.finditer(text):
        unit = next((i for i in range(len(_UNITS)) if m[f"u{i}"]), None)
        word = m["short"] or (m["scale"] or "").lower()
        digits = m["digits"].replace(",", "")
        out.append(_Quantity(m[0].strip(), m.span(), digits, float(digits) * (-1 if m["sign"] else 1),
                             _SCALES.get(word, 1), m["money"] or "", unit))
    for a, b in zip(out, out[1:], strict=False):  # "5 to 6 million km": the first number shares scale and unit
        gap = text[a.span[1]:b.span[0]]
        in_range = _RANGE.fullmatch(gap) or (gap.strip() == "and" and _BETWEEN.search(text[:a.span[0]]))
        if a.unit is None and a.scale == 1 and in_range:
            a.unit, a.scale, a.money = b.unit, b.scale, a.money or b.money
    return out


def _convert(value: float, source: int | None, target: int | None) -> float:
    if source is None or target is None or source == target:
        return value
    a, b = _UNITS[source][2], _UNITS[target][2]
    if isinstance(a, str):
        return value * 9 / 5 + 32 if a == "C" else (value - 32) * 5 / 9
    return value * a / b


def _supports(claim: _Quantity, source: _Quantity) -> bool:
    if claim.kind != source.kind:
        return False
    said = claim.value * claim.scale
    real = _convert(source.value * source.scale, source.unit, claim.unit)
    if abs(said - real) <= 1e-9 * max(1, abs(real)):
        return True
    if claim.kind[1] == "percent" and said in (0, 100):  # 99.6% is not "100%"
        return False
    # Rounding: half of the last digit that was said, and never more than 5%.
    decimals = len(claim.digits.partition(".")[2])
    step = 10.0**-decimals
    if claim.unit != source.unit and not decimals:  # a converted "29,000 feet" is rounded to thousands
        step = 10.0 ** (len(claim.digits) - len(claim.digits.rstrip("0")))
    return abs(said - real) <= min(step / 2 * claim.scale, MAX_ROUNDING * abs(real)) * (1 + 1e-9)


def check_numbers(claim: str, source: str) -> list[NumberCheck]:
    """One result per number in the claim. Number words ("three") are not checked."""
    have, said = _quantities(source), _quantities(claim)
    out = [(q.span[0], NumberCheck(q.text, any(_supports(q, s) for s in have))) for q in said]
    # Anything else with a digit in it (T1546.004, 1.2.3, 1,5) must be in the source exactly as written.
    for m in re.finditer(r"\S*[0-9]\S*", claim):
        if any(m.start() < q.span[1] and q.span[0] < m.end() for q in said):
            continue
        word = m[0].strip(".,;:!?()[]\"'“”‘’")
        exact = re.search(rf"(?<![\w.]){re.escape(word)}(?!\w|[.,][0-9])", source, re.IGNORECASE)
        out.append((m.start(), NumberCheck(word, bool(exact))))
    return [n for _, n in sorted(out, key=lambda x: x[0])]
