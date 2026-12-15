"""Montos en centavos enteros para no comparar flotantes."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal


def to_cents(value) -> int:
    """Convierte "1234.50", 1234.5 o 150 a centavos (int). Redondea a 2 decimales."""
    if value is None:
        raise ValueError("Monto vacío")
    dec = Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return int(dec * 100)


def cents_to_amount(cents: int) -> float:
    """Centavos a número para el API de pey (MXN con 2 decimales)."""
    return float(Decimal(int(cents)) / Decimal(100))


def format_mxn(cents: int) -> str:
    dec = Decimal(int(cents)) / Decimal(100)
    return f"${dec:,.2f} MXN"
