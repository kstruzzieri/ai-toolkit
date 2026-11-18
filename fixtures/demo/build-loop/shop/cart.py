"""A small shopping cart."""


class Cart:
    def __init__(self) -> None:
        self._lines: list[tuple[str, int, int]] = []

    def add(self, sku: str, price_cents: int, qty: int = 1) -> None:
        self._lines.append((sku, price_cents, qty))

    def total(self) -> int:
        return sum(price for _sku, price, _qty in self._lines)
