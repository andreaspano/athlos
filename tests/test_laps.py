"""Il ritmo di un giro (`interface/laps.py`)."""

import pytest

from training.interface.laps import _pace_s_per_km


def test_pace_is_the_time_over_the_distance():
    assert _pace_s_per_km(300, 1000) == 300.0
    assert _pace_s_per_km(330, 1100) == 300.0


@pytest.mark.parametrize(
    "time_s, distance_m",
    [(300, 0), (300, None), (0, 1000), (None, 1000), (300, -5)],
)
def test_pace_is_none_where_it_cannot_be_said(time_s, distance_m):
    """Un giro fermo, o senza distanza: sul nastro la distanza la indovina il
    polso e il ritmo che ne esce e' sbagliato (todo 107)."""
    assert _pace_s_per_km(time_s, distance_m) is None
