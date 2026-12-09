"""Bulk recalculation title and notify helpers (D15; AC-DSH-19 to AC-DSH-21)."""

import pytest

from printlog.ui.dashboard import recalculate_title, recalculated_message


@pytest.mark.parametrize(
    ("n", "expected"),
    [
        (1, "¿Recalcular 1 trabajo con los precios actuales?"),
        (2, "¿Recalcular 2 trabajos con los precios actuales?"),
        (3, "¿Recalcular 3 trabajos con los precios actuales?"),
        (201, "¿Recalcular 201 trabajos con los precios actuales?"),
        (1234, "¿Recalcular 1.234 trabajos con los precios actuales?"),
        (1234567, "¿Recalcular 1.234.567 trabajos con los precios actuales?"),
    ],
)
def test_recalculate_title(n, expected):
    assert recalculate_title(n) == expected


@pytest.mark.parametrize(
    ("changed", "expected"),
    [
        (0, "Los trabajos ya tenían los precios actuales."),
        (1, "Se recalculó 1 trabajo."),
        (3, "Se recalcularon 3 trabajos."),
        (201, "Se recalcularon 201 trabajos."),
        (1234, "Se recalcularon 1.234 trabajos."),
    ],
)
def test_recalculated_message(changed, expected):
    assert recalculated_message(changed) == expected
