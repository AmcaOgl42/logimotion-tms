"""Geldbeträge: immer Decimal, in der Datenbank als ganze Cent. Nie Float."""
import re
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import BigInteger
from sqlalchemy.types import TypeDecorator

CENT = Decimal("0.01")
NULL = Decimal("0.00")


def runde(v: Decimal) -> Decimal:
    """Kaufmännisch auf 2 Stellen."""
    return Decimal(v).quantize(CENT, rounding=ROUND_HALF_UP)


def summe(werte) -> Decimal:
    return sum(werte, NULL)


def lese_betrag(text: str) -> Decimal:
    """Liest '1.234,56', '1234,56', '1234.56' oder '1.234 €'. Unklares (z. B. '12.5') wird abgelehnt."""
    s = re.sub(r"[\s€]", "", text or "").replace("−", "-")
    m = re.fullmatch(r"([+-]?)(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d{1,2}))?", s) or re.fullmatch(r"([+-]?)(\d+)\.(\d{2})", s)
    if not m:
        raise ValueError(f"Betrag nicht lesbar: „{text}“. Beispiel: 1.234,56")
    vz, ganz, nach = m.groups()
    betrag = Decimal(f"{ganz.replace('.', '')}.{(nach or '').ljust(2, '0')}")
    return -betrag if vz == "-" else betrag


class Geld(TypeDecorator):
    """Decimal in Python, ganze Cent in der Datenbank. SQLite würde Numeric sonst als Float speichern."""
    impl = BigInteger
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if isinstance(value, float):
            raise TypeError("Geldbetrag als Float ist nicht erlaubt")
        cent = Decimal(value) * 100
        if cent != cent.to_integral_value():
            raise ValueError(f"Betrag hat mehr als 2 Nachkommastellen: {value}")
        return int(cent)

    def process_result_value(self, value, dialect):
        return None if value is None else Decimal(int(value)).scaleb(-2)
