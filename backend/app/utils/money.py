from decimal import Decimal

TWOPLACES = Decimal("0.01")


def money(value: Decimal | int | str) -> Decimal:
    return Decimal(str(value)).quantize(TWOPLACES)
