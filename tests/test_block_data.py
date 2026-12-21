"""L'aderenza di una seduta (`interface/block_data.py`, `docs/aderenza.md`)."""

import math

import pytest

from training.interface.block_data import s_vol


def test_on_target_is_one():
    assert s_vol(1.0) == 1.0


def test_half_and_double_are_zero():
    assert s_vol(0.5) == 0.0
    assert s_vol(2.0) == 0.0


@pytest.mark.parametrize("ratio", [1.1, 1.25, 1.5, 1.9])
def test_overshooting_weighs_as_much_as_falling_short(ratio):
    """Simmetrica in scala logaritmica: fare il 25% in piu' vale fare il 25%
    in meno, che e' il punto di `max(0, 1 - |ln r| / ln 2)`."""
    assert s_vol(ratio) == pytest.approx(s_vol(1 / ratio))


@pytest.mark.parametrize("ratio", [2.5, 4.0, 0.25, 0.1])
def test_beyond_half_or_double_it_stops_at_zero(ratio):
    """Si ferma a zero e non scende sotto: una seduta non puo' aderire meno di
    per niente, e un numero negativo nella media peserebbe come una punizione."""
    assert s_vol(ratio) == 0.0


@pytest.mark.parametrize("ratio", [0.0, -1.0])
def test_nothing_done_is_zero_and_not_an_error(ratio):
    """Una seduta saltata ha rapporto zero, e `ln 0` non esiste: il caso si
    tratta prima di arrivare al logaritmo."""
    assert s_vol(ratio) == 0.0


def test_the_curve_is_the_one_the_doc_writes():
    assert s_vol(1.5) == pytest.approx(1 - math.log(1.5) / math.log(2))
