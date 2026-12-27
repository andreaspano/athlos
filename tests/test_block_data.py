"""L'aderenza di una seduta (`interface/block_data.py`, `docs/aderenza.md`) e
la forma di una settimana del blocco."""

import math
from datetime import date

import numpy as np
import pandas as pd
import pytest

from training.interface.block_data import KM_SPORTS, _planned_runs, _week_shape, s_vol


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


# --- La forma di una settimana: chilometri col nastro, andatura senza ---

# La settimana 8 del mezzo 2.20, quella che ha fatto nascere il conto: due
# corse su strada e il tapis roulant di giovedi' in mezzo.
WEEK_8 = pd.DataFrame(
    [
        {"activity_id": 1, "start_time": "2026-12-15 18:00", "sport": "running", "total_distance_km": 10.50},
        {"activity_id": 2, "start_time": "2026-12-17 19:00", "sport": "treadmill", "total_distance_km": 8.55},
        {"activity_id": 3, "start_time": "2026-12-19 09:00", "sport": "running", "total_distance_km": 21.31},
    ]
).astype({"start_time": "datetime64[ns]"})

MONDAY_8 = date(2026, 12, 14)


def _samples(speed: float):
    """Dieci minuti a una velocita' sola, per ogni seduta che ne chiede."""

    def samples(activity_id: int) -> tuple[np.ndarray, np.ndarray]:
        return np.full(600, speed), np.ones(600)

    return samples


def test_the_treadmill_kilometres_are_in_the_total():
    """Il motivo del cambio: senza il nastro la settimana leggeva 31.81 km
    contro i 35 del piano, cioe' sotto, mentre ne ha corsi 40.36, cioe'
    sopra."""
    shape = _week_shape(WEEK_8, MONDAY_8, _samples(9.0))
    assert shape["done_km"] == pytest.approx(40.36)
    assert shape["sessions"] == 3


def test_the_treadmill_is_not_in_the_speed():
    """I quantili e i minuti in movimento escono dalla traccia di velocita',
    e quella del nastro non si legge: contano le due corse su strada, non la
    terza seduta."""
    shape = _week_shape(WEEK_8, MONDAY_8, _samples(9.0))
    assert shape["minutes"] == pytest.approx(20.0)
    assert shape["speed"]["median"] == pytest.approx(9.0)


def test_a_week_run_only_indoors_has_kilometres_and_no_speed():
    """Chilometri senza scatola: e' il caso che prima spariva del tutto."""
    indoor = WEEK_8[WEEK_8["sport"] == "treadmill"]
    shape = _week_shape(indoor, MONDAY_8, _samples(9.0))
    assert shape["done_km"] == pytest.approx(8.55)
    assert shape["sessions"] == 1
    assert shape["speed"] is None
    assert shape["minutes"] is None


def test_a_week_with_nothing_run_is_still_nothing():
    """Una settimana vuota non vale zero: non esiste, e il grafico non le
    disegna il punto."""
    shape = _week_shape(WEEK_8, date(2027, 1, 4), _samples(9.0))
    assert shape["done_km"] is None
    assert shape["sessions"] == 0


def test_the_other_sports_stay_out():
    """Allargare ai chilometri non vuol dire allargare a tutto: la bici e il
    trekking portano chilometri che non sono quelli di un blocco di corsa."""
    assert "cycling" not in KM_SPORTS
    assert "hiking" not in KM_SPORTS
    week = pd.concat(
        [
            WEEK_8,
            pd.DataFrame(
                [{"activity_id": 4, "start_time": "2026-12-16 18:00", "sport": "cycling", "total_distance_km": 30.0}]
            ).astype({"start_time": "datetime64[ns]"}),
        ]
    )
    assert _week_shape(week, MONDAY_8, _samples(9.0))["done_km"] == pytest.approx(40.36)


def test_a_planned_treadmill_session_counts_as_planned_kilometres():
    """Le due parti contano gli stessi sport: un piano che dichiara il nastro
    lo mette nel previsto, altrimenti l'esecuzione starebbe sopra il piano
    per costruzione."""
    plan = {
        "sessions": [
            {"day": date(2026, 12, 15), "sport": "running", "kind": "quality", "distance_km": 10},
            {"day": date(2026, 12, 17), "sport": "treadmill", "kind": "easy", "distance_km": 8},
            {"day": date(2026, 12, 16), "sport": "rest", "optional": "cycling"},
        ]
    }
    assert sum(r["planned_km"] for r in _planned_runs(plan)) == pytest.approx(18.0)
