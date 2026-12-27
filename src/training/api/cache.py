"""Le attivita' e la salute di una cartella dati, tenute in memoria per un
minuto.

`list_activities()` (db.py) chiama `sync()`, che scandisce la cartella di
export, e `load_health_db()` chiama `sync_health()`, che guarda l'mtime di
ogni file di salute (decine di migliaia, circa un secondo): a ogni richiesta
renderebbero lenta ogni chiamata.

FastAPI serve gli endpoint sincroni su piu' thread: il lock evita che due
richieste insieme facciano due scansioni (e due `sync()` sullo stesso
database)."""

import threading
import time
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from training.interface.block_data import race_pace_km, speed_samples
from training.interface.daily_data import trend_data, week_trend_data
from training.interface.db import list_activities, load_activity_records
from training.interface.health_db import load_health_db

# Un minuto: un'attivita' scaricata mentre il server gira compare da se',
# senza riavviarlo.
ACTIVITIES_TTL_SECONDS = 60


class _Cached:
    """Un lettore tenuto in memoria per `ACTIVITY_TTL_SECONDS`, con il suo
    lucchetto.

    **Uno per lettore, non uno per tutti**: la salute impiega un secondo e le
    attivita' non devono aspettarla. Era scritto due volte, identico a meno
    del lettore e di quale coppia lock/dizionario toccava, e `invalidate`
    doveva ricordarsi di svuotare entrambi a mano."""

    def __init__(self, loader):
        self._loader = loader
        self._lock = threading.Lock()
        self._store: dict[Path, tuple[float, pd.DataFrame]] = {}

    def get(self, data_dir: Path) -> pd.DataFrame:
        """Il frame, riletto al piu' una volta al minuto per cartella dati.
        Rende una copia: chi la riceve puo' filtrarla e aggiungere colonne
        senza sporcare la cache."""
        key = Path(data_dir)
        with self._lock:
            cached = self._store.get(key)
            if cached is None or time.monotonic() - cached[0] > ACTIVITIES_TTL_SECONDS:
                cached = (time.monotonic(), self._loader(key))
                self._store[key] = cached
        return cached[1].copy()

    def forget(self, data_dir: Path) -> None:
        with self._lock:
            self._store.pop(Path(data_dir), None)


_ACTIVITIES = _Cached(list_activities)
_HEALTH = _Cached(load_health_db)

# Il ritmo gara di ogni seduta (todo 96), **senza scadenza**: a differenza dei
# due lettori qui sopra questo non guarda una cartella che cambia, ma una
# seduta gia' letta, e una seduta gia' letta non cambia piu'. La chiave porta
# anche il bersaglio, che viene dal goal e non dall'attivita': cambiando goal i
# numeri sono altri, e i vecchi restano validi per il goal vecchio.
#
# Serve perche' il conto legge i `records` di ogni corsa del blocco: a blocco
# pieno sono una cinquantina di sedute da tre-cinquemila campioni, cioe' un
# quarto di milione di righe per richiesta, e il grafico si ridisegna a ogni
# cambio di settimana.
_RACE_PACE: dict[tuple[Path, int, float], float] = {}
_RACE_PACE_LOCK = threading.Lock()

# I campioni di velocita' di una seduta (la forma del blocco, nella Training
# della Week), **senza scadenza** e per la stessa ragione del ritmo gara: una
# seduta gia' letta non cambia piu'. Qui la chiave e' la sola seduta, che il
# liscio e la soglia sono costanti del modulo e non dipendono dal goal.
#
# Si tengono i due vettori e non i cinque numeri: i quantili di una settimana
# si fanno sui campioni di tutte le sue corse impilati, e cinque numeri per
# seduta non si rimettono insieme. Sono `float32`, un paio di migliaia di
# campioni per seduta: un blocco intero sta in qualche megabyte, contro il
# quarto di milione di righe da rileggere a ogni richiesta.
_SPEEDS: dict[tuple[Path, int], tuple[np.ndarray, np.ndarray]] = {}
_SPEEDS_LOCK = threading.Lock()


def load_activities(data_dir: Path) -> pd.DataFrame:
    """Le attivita' come `list_activities()`, dalla cache."""
    return _ACTIVITIES.get(data_dir)


def load_health(data_dir: Path) -> pd.DataFrame:
    """La salute come `load_health_db()`, dalla cache."""
    return _HEALTH.get(data_dir)


def race_pace_of(data_dir: Path, activity_id: int, target_kmh: float) -> float:
    """Il tratto continuo piu' lungo a ritmo gara di una seduta, dalla cache.

    Il lucchetto e' solo attorno al dizionario: il conto si fa fuori, perche'
    tenerlo dentro bloccherebbe ogni altra richiesta per tutta la lettura dei
    campioni. Due richieste insieme sulla stessa seduta lo fanno due volte, che
    costa un po' di lavoro e niente di sbagliato — e' la stessa scelta che fa
    `_Cached` fra le cartelle dati diverse."""
    key = (Path(data_dir), int(activity_id), float(target_kmh))
    with _RACE_PACE_LOCK:
        found = _RACE_PACE.get(key)
    if found is not None:
        return found
    records = load_activity_records(
        activity_id, data_dir, columns=("distance_km", "equiv_speed_kmh")
    )
    value = race_pace_km(records, target_kmh)
    with _RACE_PACE_LOCK:
        _RACE_PACE[key] = value
    return value


def speed_samples_of(data_dir: Path, activity_id: int) -> tuple[np.ndarray, np.ndarray]:
    """La velocita' equivalente di una seduta e i secondi di ogni campione,
    dalla cache. Lo stesso lucchetto corto di `race_pace_of`: il conto si fa
    fuori dal lock."""
    key = (Path(data_dir), int(activity_id))
    with _SPEEDS_LOCK:
        found = _SPEEDS.get(key)
    if found is not None:
        return found
    records = load_activity_records(activity_id, data_dir, columns=("equiv_speed_kmh",))
    value = speed_samples(records)
    with _SPEEDS_LOCK:
        _SPEEDS[key] = value
    return value


# Il Trend (giorno e settimana), tenuto per la stessa finestra di
# `_Cached` qui sopra: la pagina chiede sempre la serie e i grafici della
# stessa finestra in due richieste separate, e senza questa cache
# `trend_data`/`week_trend_data` rifacevano da capo le statistiche di tutti
# i pannelli due volte per ogni apertura della vista.
_DAILY_TREND: dict[tuple[Path, date, date], tuple[float, dict]] = {}
_DAILY_TREND_LOCK = threading.Lock()
_WEEKLY_TREND: dict[tuple[Path, date, date], tuple[float, dict]] = {}
_WEEKLY_TREND_LOCK = threading.Lock()


def daily_trend_of(start: date, end: date, data_dir: Path) -> dict:
    """Il trend del giorno fra `start` e `end`, dalla cache."""
    key = (Path(data_dir), start, end)
    with _DAILY_TREND_LOCK:
        cached = _DAILY_TREND.get(key)
        if cached is not None and time.monotonic() - cached[0] <= ACTIVITIES_TTL_SECONDS:
            return cached[1]
    value = trend_data(start, end, data_dir, load_activities(data_dir), load_health(data_dir))
    with _DAILY_TREND_LOCK:
        _DAILY_TREND[key] = (time.monotonic(), value)
    return value


def weekly_trend_of(first: date, to: date, data_dir: Path) -> dict:
    """Il trend della settimana fra `first` e `to`, dalla cache."""
    key = (Path(data_dir), first, to)
    with _WEEKLY_TREND_LOCK:
        cached = _WEEKLY_TREND.get(key)
        if cached is not None and time.monotonic() - cached[0] <= ACTIVITIES_TTL_SECONDS:
            return cached[1]
    value = week_trend_data(first, to, data_dir, load_activities(data_dir), load_health(data_dir))
    with _WEEKLY_TREND_LOCK:
        _WEEKLY_TREND[key] = (time.monotonic(), value)
    return value


def invalidate(data_dir: Path) -> None:
    """Dimentica attivita' e salute di una cartella dati: la prossima richiesta le
    rilegge. Dopo una scrittura (il terreno, todo 35; il tipo di corsa, todo
    36) e alla fine di un Refresh (todo 41), cosi' la modifica si vede subito
    e non dopo un minuto.

    Il ritmo gara va via con loro: un Refresh puo' aver scaricato sedute nuove,
    e soprattutto un `make rebuild` riscrive i campioni da cui quel numero
    viene."""
    _ACTIVITIES.forget(data_dir)
    _HEALTH.forget(data_dir)
    root = Path(data_dir)
    with _DAILY_TREND_LOCK:
        for key in [k for k in _DAILY_TREND if k[0] == root]:
            del _DAILY_TREND[key]
    with _WEEKLY_TREND_LOCK:
        for key in [k for k in _WEEKLY_TREND if k[0] == root]:
            del _WEEKLY_TREND[key]
    with _RACE_PACE_LOCK:
        for key in [k for k in _RACE_PACE if k[0] == root]:
            del _RACE_PACE[key]
    with _SPEEDS_LOCK:
        for key in [k for k in _SPEEDS if k[0] == root]:
            del _SPEEDS[key]
