"""I conti che Day, Week e bilancia fanno tutti allo stesso modo: il valore
pronto per il JSON, la media di una finestra, e il **disegno di una fascia**.

Cinque funzioni e nessuna dipendenza dentro il progetto: qui c'e' il
meccanismo, non la politica. Quanto indietro guarda una fascia e quanti
valori le servono li decide chi chiama — `BASELINE_LONG` e `MIN_BAND_DAYS`
per la Day, `BAND_WEEKS` e `MIN_BAND_WEEKS` per la Week (todo 52),
`MIN_BAND_WEIGHINS` per la bilancia (todo 97) — perche' sono scelte di
lettura e cambiano da pagina a pagina. Questo modulo sa solo fare il conto.

**Perche' esiste.** Erano sparse fra `daily_data.py` e `weekly_data.py`, che
cosi' dipendevano l'uno dall'altro: `daily_data` prendeva `_value`, `_mean` e
`_week_stats` da `weekly_data` in testa al modulo, e `weekly_data` si
riprendeva `_band` da `daily_data` dentro cinque funzioni — importato li' e
non in testa, che in testa sarebbe stato un giro chiuso e Python si sarebbe
fermato all'avvio. Un import dentro una funzione per aggirare un ciclo e' il
ciclo che resta, scritto in modo da non farsi vedere; e `body_data.py` faceva
il terzo, con `from ... daily_data import _band as _history_band`. Tirate
fuori, le tre dipendenze diventano una sola freccia e i tre moduli chiamano
`stats.band` per nome.

Si importa **il modulo, non i nomi** (`from training.interface import stats`,
poi `stats.value(...)`): `value`, `mean` e `window` sono parole che in
`daily_data` sono gia' variabili locali in sei posti — `window = window(...)`
avrebbe funzionato una volta sola e poi alzato `TypeError` al giro dopo.
Qualificare non e' verbosita': e' quello che rende impossibile l'ombra."""

import math
from datetime import date, timedelta
from typing import Any

import numpy as np
import pandas as pd

# I giorni misurati che servono perche' uno scarto tipo voglia dire qualcosa:
# sotto, la fascia non si da' affatto. E' il default di `band()` e sta qui
# accanto a lei; la Week e la bilancia hanno i loro pavimenti e li passano.
MIN_BAND_DAYS = 14


def value(raw: Any, digits: int = 1) -> Any:
    """Il valore pronto per il JSON: NaN e None diventano None, i numeri
    arrotondati, il resto (testo) com'e'.

    Gli interi di numpy vanno dichiarati: `np.float64` e' un `float` per
    Python, `np.int64` non e' un `int`, e passando di qui intatto faceva
    fallire `json.dumps` (la potenza massima, che e' una colonna di interi)."""
    if raw is None or (isinstance(raw, float) and pd.isna(raw)):
        return None
    if isinstance(raw, (int, float, np.integer)):
        rounded = round(float(raw), digits)
        return int(rounded) if digits == 0 else rounded
    return raw


def mean(series: pd.Series, digits: int = 1) -> dict[str, Any]:
    """Media e numero di giorni su cui e' fatta; `None` su zero giorni."""
    values = series.dropna()
    return {"mean": value(values.mean(), digits) if len(values) else None, "days": int(len(values))}


def window(health: pd.DataFrame, column: str, end: date, days: int) -> pd.Series:
    """I `days` giorni che finiscono il giorno prima di `end` (escluso)."""
    index = pd.date_range(end - timedelta(days=days), end - timedelta(days=1), freq="D")
    return health.reindex(index)[column]


def band_edges(
    centre: float | None,
    spread: float | None,
    limits: tuple[float, float] | None = None,
    digits: int = 1,
) -> dict[str, Any] | None:
    """La forma di una fascia: `centre` piu' e meno `spread` (`low`, `high`) e
    piu' e meno due (`outer_low`, `outer_high`), fermata a `limits` e
    arrotondata.

    Qui sta il **disegno** della fascia, non da dove viene la sua larghezza. La
    Day passa lo scarto tipo dei giorni della finestra (`band`), il Trend della
    Week l'errore standard della media dei giorni della settimana
    (`daily_data._week_trend_points`): una funzione sola che sa la forma, due
    che sanno la larghezza.

    `None` se il centro o la larghezza non ci sono."""
    if centre is None or spread is None or pd.isna(centre) or pd.isna(spread):
        return None
    floor, ceiling = limits or (-math.inf, math.inf)

    def edge(raw: float) -> Any:
        return value(min(max(raw, floor), ceiling), digits)

    return {
        "low": edge(centre - spread),
        "high": edge(centre + spread),
        "outer_low": edge(centre - 2 * spread),
        "outer_high": edge(centre + 2 * spread),
    }


def band(
    series: pd.Series,
    limits: tuple[float, float] | None = None,
    digits: int = 1,
    min_values: int = MIN_BAND_DAYS,
) -> dict[str, Any] | None:
    """Dove sta di solito una misura: la media della finestra piu' e meno uno
    scarto tipo (`low`, `high`) e piu' e meno due (`outer_low`,
    `outer_high`). Dentro la prima sta la normalita', fuori dalla seconda c'e'
    poco da discutere. La finestra e' quella di `avg_28d`, cosi' la media e la
    fascia raccontano lo stesso periodo.

    Con `limits` la fascia si ferma dove si ferma la misura: il body battery
    al risveglio ha una media alta e uno scarto largo, e due scarti sopra
    portavano la fascia a 118 su una batteria che arriva a 100 (todo 46). La
    barra ci costruiva sopra una scala piu' lunga del possibile.

    `digits` sono quelli della misura, non della media: il punteggio di
    resistenza e' un intero a quattro cifre, e una fascia "4841.8 - 5010.7"
    prometteva una precisione che il dato non ha (todo 48).

    Garmin una fascia la manda solo per l'HRV (`daily_data._hrv_baseline`);
    queste si calcolano dallo storico. Non sono soglie d'allarme - quello del
    battito a riposo scatta a `RHR_RISE_BPM` sopra la media per
    `RHR_RISE_DAYS` giorni di fila - ma dicono dove la misura sta di solito.
    `None` sotto `min_values` valori, dove lo scarto tipo sarebbe rumore: di
    suo sono i giorni di `MIN_BAND_DAYS`, ma la stessa funzione serve le
    fasce della settimana (todo 52), dove i valori sono dodici medie
    settimanali e ne bastano meno, e quelle della bilancia (todo 97), dove ne
    bastano tre.

    **Lo scarto tipo e' quello campionario** (`Series.std()`, cioe' diviso
    `n-1`): la finestra e' un campione della storia di quella persona, non
    tutta."""
    values = series.dropna()
    if len(values) < min_values:
        return None
    return band_edges(values.mean(), values.std(), limits, digits)
