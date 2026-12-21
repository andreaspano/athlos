"""Il disegno di una fascia (`interface/stats.py`)."""

import math

import pandas as pd
import pytest

from training.interface import stats


def test_band_edges_is_one_and_two_spreads_around_the_centre():
    assert stats.band_edges(10, 2) == {
        "low": 8.0, "high": 12.0, "outer_low": 6.0, "outer_high": 14.0
    }


def test_band_edges_stops_at_the_limits():
    """Il body battery al risveglio arriva a 100: due scarti sopra una media
    alta portavano la fascia a 118, e la barra ci costruiva sopra una scala
    piu' lunga del possibile (todo 46)."""
    edges = stats.band_edges(90, 8, limits=(0, 100))
    assert edges["high"] == 98.0
    assert edges["outer_high"] == 100.0


def test_band_edges_rounds_to_the_digits_of_the_measure():
    """Il punteggio di resistenza e' un intero a quattro cifre: una fascia
    "4841.8 - 5010.7" prometteva una precisione che il dato non ha (todo 48)."""
    edges = stats.band_edges(4926.25, 84.4, digits=0)
    assert edges == {"low": 4842, "high": 5011, "outer_low": 4757, "outer_high": 5095}
    assert all(isinstance(v, int) for v in edges.values())


@pytest.mark.parametrize(
    "centre, spread",
    [(None, 2), (10, None), (float("nan"), 2), (10, float("nan"))],
)
def test_band_edges_needs_both_a_centre_and_a_spread(centre, spread):
    assert stats.band_edges(centre, spread) is None


def test_band_is_the_mean_plus_and_minus_the_sample_spread():
    """Lo scarto tipo e' campionario (diviso `n-1`): la finestra e' un
    campione della storia di quella persona, non tutta."""
    series = pd.Series([1.0, 2.0, 3.0, 4.0, 5.0])
    spread = math.sqrt(2.5)
    assert stats.band(series, min_values=5) == stats.band_edges(3.0, spread)


def test_band_is_none_under_the_floor():
    """Sotto il pavimento lo scarto tipo sarebbe rumore, e la fascia non si
    disegna affatto: la pagina lo dice, invece di mostrare una banda finta."""
    thirteen = pd.Series([50.0] * 13)
    assert stats.band(thirteen, min_values=14) is None
    assert stats.band(pd.Series([50.0] * 14), min_values=14) is not None


def test_band_counts_measured_days_and_not_the_length_of_the_window():
    """Un giorno senza misura non e' uno zero: esce dal conto, non entra come
    valore."""
    window = pd.Series([50.0] * 13 + [None])
    assert stats.band(window, min_values=14) is None


def test_band_floor_keeps_minutes_from_going_negative():
    """I minuti in una zona partono da zero: una media bassa con uno scarto
    largo portava il bordo sotto, e non esistono minuti negativi."""
    series = pd.Series([2.0, 4.0, 60.0, 3.0, 5.0, 6.0])
    edges = stats.band(series, limits=(0, math.inf), digits=0, min_values=3)
    assert edges["outer_low"] == 0
