"""La carta di controllo del Trend della Week
(`daily_data._week_trend_points`): la settimana e' il sottogruppo, il centro
e' x-bar-bar, la fascia sono i limiti."""

import math
from datetime import date, timedelta

import pandas as pd

from training.interface.daily_data import MIN_WEEK_DAYS, _week_trend_points

FIRST = date(2026, 1, 5)  # un lunedi'


def _health(values: dict[date, float]) -> pd.DataFrame:
    """Una tabella di salute con una colonna sola, come la legge il Trend."""
    index = pd.date_range(FIRST, periods=21, freq="D")
    column = [values.get(stamp.date()) for stamp in index]
    return pd.DataFrame({"readiness": column}, index=index)


def _week(day: int, *values: float) -> dict[date, float]:
    start = FIRST + timedelta(days=day)
    return {start + timedelta(days=i): v for i, v in enumerate(values)}


def test_the_point_of_a_week_is_the_mean_of_its_measured_days():
    health = _health(_week(0, 40.0, 50.0, 60.0))
    points, _ = _week_trend_points(health, "readiness", FIRST, 1, 1, True)
    assert points[0]["monday"] == "2026-01-05"
    assert points[0]["value"] == 50.0
    assert points[0]["days"] == 3


def test_the_centre_is_the_mean_of_the_weekly_means():
    """x-bar-bar, non la media di tutti i giorni messi in fila: sono diverse
    quando le settimane hanno un numero di giorni diverso, e per una carta di
    controllo ogni settimana pesa una."""
    health = _health({
        **_week(0, 10.0, 20.0, 30.0),      # media 20
        **_week(7, 25.0, 30.0, 35.0),      # media 30
        **_week(14, 90.0, 100.0, 110.0),   # media 100
    })
    _, centre = _week_trend_points(health, "readiness", FIRST, 3, 1, True)
    # Tre settimane cosi' separano le tre risposte possibili: la media delle
    # medie e' 50, la mediana delle medie 30, e la media dei nove giorni 50 —
    # con due sole settimane le prime due coincidono e il test non direbbe
    # niente.
    assert centre == 50.0


def test_the_band_widens_where_the_mean_rests_on_fewer_days():
    """Ogni settimana divide lo scarto tipo aggregato per la radice dei
    **suoi** giorni."""
    health = _health({**_week(0, 48.0, 50.0, 52.0), **_week(7, 46.0, 48.0, 50.0, 52.0, 54.0, 56.0)})
    points, centre = _week_trend_points(health, "readiness", FIRST, 2, 1, True)
    thin, thick = points[0], points[1]
    assert thin["days"] == 3 and thick["days"] == 6
    assert (thin["band"]["high"] - thin["band"]["low"]) > (
        thick["band"]["high"] - thick["band"]["low"]
    )
    # E la fascia e' centrata sul centro, non sul punto della settimana.
    assert thin["band"]["low"] < centre < thin["band"]["high"]


def test_the_band_is_the_pooled_spread_over_the_root_of_the_days():
    """La varianza dentro ogni settimana, mediata su tutte, e poi la radice."""
    health = _health({**_week(0, 48.0, 50.0, 52.0), **_week(7, 40.0, 50.0, 60.0)})
    points, centre = _week_trend_points(health, "readiness", FIRST, 2, 1, True)
    pooled = math.sqrt((4.0 + 100.0) / 2)  # le due varianze campionarie
    sterr = pooled / math.sqrt(3)
    assert points[0]["band"]["high"] == round(centre + sterr, 3)


def test_a_week_under_the_floor_has_no_band():
    """Sotto `MIN_WEEK_DAYS` giorni misurati la fascia non si disegna."""
    health = _health(_week(0, *[50.0] * (MIN_WEEK_DAYS - 1)))
    points, _ = _week_trend_points(health, "readiness", FIRST, 1, 1, True)
    assert points[0]["days"] == MIN_WEEK_DAYS - 1
    assert points[0]["band"] is None


def test_a_week_with_nothing_measured_breaks_the_line():
    """Il punto resta, con `value` a `None`: la linea si spezza nel buco
    invece di unire i due estremi di un vuoto che non e' mai stato misurato."""
    health = _health({**_week(0, 50.0, 50.0, 50.0), **_week(14, 50.0, 50.0, 50.0)})
    points, _ = _week_trend_points(health, "readiness", FIRST, 3, 1, True)
    assert [p["value"] for p in points] == [50.0, None, 50.0]
    assert points[1]["days"] == 0
    assert points[1]["band"] is None
