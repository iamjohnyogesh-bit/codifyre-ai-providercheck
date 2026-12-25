"""NPI validation.

An NPI is 10 digits. The first digit says who it belongs to: 1 for an
individual, 2 for an organisation. The tenth digit is a Luhn check digit
computed over the number with the constant prefix 80840 in front, which is the
health industry identifier for the NPI system itself.

A wrong check digit is worth catching early: a claim with a bad NPI is rejected
before anyone looks at the care, and the rejection reads like a payer problem
rather than a data problem.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

PREFIX = "80840"

INDIVIDUAL = "individual"
ORGANISATION = "organisation"


def luhn_sum(digits: str) -> int:
    """Luhn sum, doubling every second digit from the right."""
    total = 0
    for index, char in enumerate(reversed(digits)):
        value = int(char)
        if index % 2 == 1:
            value *= 2
            if value > 9:
                value -= 9
        total += value
    return total


def check_digit(nine_digits: str) -> str:
    """The tenth digit that makes 80840 + nine_digits pass Luhn."""
    for candidate in "0123456789":
        if luhn_sum(PREFIX + nine_digits + candidate) % 10 == 0:
            return candidate
    raise RuntimeError("no check digit found")  # pragma: no cover - Luhn always has one


def normalise(raw: str) -> str:
    """Digits only: strips spaces, dashes and a leading apostrophe from a spreadsheet."""
    text = (raw or "").strip().lstrip("'")
    return "".join(char for char in text if char.isdigit())


@dataclass
class NpiResult:
    raw: str
    value: str
    valid: bool
    reason: str = ""
    kind: Optional[str] = None

    @property
    def ok(self) -> bool:
        return self.valid


def validate(raw: str) -> NpiResult:
    """Check one NPI and say exactly why it fails when it does."""
    value = normalise(raw)
    if not (raw or "").strip():
        return NpiResult(raw=raw or "", value="", valid=False, reason="NPI is missing")
    if not value:
        return NpiResult(raw=raw, value="", valid=False, reason="NPI has no digits")
    if len(value) != 10:
        return NpiResult(
            raw=raw, value=value, valid=False,
            reason=f"NPI has {len(value)} digits, needs 10",
        )
    first = value[0]
    if first not in ("1", "2"):
        return NpiResult(
            raw=raw, value=value, valid=False,
            reason=f"NPI starts with {first}; it must start with 1 (individual) or 2 (organisation)",
        )
    expected = check_digit(value[:9])
    if value[9] != expected:
        return NpiResult(
            raw=raw, value=value, valid=False,
            reason=f"check digit is {value[9]}, should be {expected}",
        )
    return NpiResult(
        raw=raw,
        value=value,
        valid=True,
        kind=INDIVIDUAL if first == "1" else ORGANISATION,
    )


def kind_of(value: str) -> Optional[str]:
    result = validate(value)
    return result.kind if result.valid else None


def is_valid(raw: str) -> bool:
    return validate(raw).valid


def fix(raw: str) -> Optional[str]:
    """The NPI with a corrected tenth digit, when the first nine are usable."""
    value = normalise(raw)
    if len(value) != 10 or value[0] not in ("1", "2"):
        return None
    return value[:9] + check_digit(value[:9])


def examples(count: int = 5) -> List[str]:
    """A few valid NPIs, for docs and tests."""
    seeds = ["123456789", "124531959", "192204351", "234567891", "153812345"]
    return [seed + check_digit(seed) for seed in seeds[:count]]
