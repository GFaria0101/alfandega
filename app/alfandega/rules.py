"""Assessment rules. Pure functions: no database, no clock, no network."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

DUTY_FREE_UP_TO = 150_00
INSPECT_ABOVE = 10_000_00
VAT_BPS = 2300


@dataclass(frozen=True)
class Item:
    hs_code: str
    quantity: int
    unit_value_cents: int

    @property
    def chapter(self) -> str:
        return self.hs_code[:2]

    @property
    def value_cents(self) -> int:
        return self.quantity * self.unit_value_cents


@dataclass(frozen=True)
class Assessment:
    channel: str
    duty_cents: int
    vat_cents: int
    reasons: tuple[str, ...]

    @property
    def status(self) -> str:
        return "RELEASED" if self.channel == "GREEN" else "HELD"


def _share(amount: int, bps: int) -> int:
    """Basis points of an amount in cents, rounded half up. Integers only."""
    return (amount * bps + 5_000) // 10_000


def assess(items: Sequence[Item], rates: Mapping[str, int], restricted: Mapping[str, str]) -> Assessment:
    value = sum(item.value_cents for item in items)
    chapters = sorted({item.chapter for item in items})

    forbidden = [f"restricted goods: {restricted[c]}" for c in chapters if c in restricted]
    doubts = [f"no tariff for chapter {c}" for c in chapters if c not in rates and c not in restricted]
    if value > INSPECT_ABOVE:
        doubts.append("value above the inspection threshold")

    duty = 0
    if value > DUTY_FREE_UP_TO:
        duty = sum(_share(item.value_cents, rates.get(item.chapter, 0)) for item in items)

    channel = "RED" if forbidden else "YELLOW" if doubts else "GREEN"
    return Assessment(channel, duty, _share(value + duty, VAT_BPS), tuple(forbidden + doubts))
