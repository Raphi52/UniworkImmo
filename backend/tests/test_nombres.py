"""Nombres à la française des libellés (scoring.nombres) : virgule, espace fine des milliers, pas de « ,0 »."""

from __future__ import annotations

from decimal import Decimal

import pytest

from scoring.nombres import fr, m2, pct


@pytest.mark.parametrize("x, decimales, attendu", [
    (100.0, 1, "100"), (56.25, 1, "56,3"), (16.666, 1, "16,7"), (3974.5, 1, "3 974,5"), (5000, 0, "5 000"),
    (0.8123, 3, "0,812"), (0.81, 3, "0,81"), (Decimal("8"), 2, "8"), (Decimal("7.50"), 2, "7,5"), (-0.04, 1, "0"),
    (-12.5, 1, "-12,5"), (1234567.891, 2, "1 234 567,89"),
])
def test_fr(x, decimales, attendu):
    assert fr(x, decimales) == attendu


def test_unites():
    assert pct(100.0) == "100 %" and pct(16.666) == "16,7 %" and pct(33.3, 0) == "33 %"
    assert m2(3974.4) == "3 974 m²" and m2(3974.5, 1) == "3 974,5 m²"
