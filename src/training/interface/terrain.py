"""Il terreno delle attivita' a piedi (todo 35): pista, strada, sterrato,
sentiero, montagna.

Il terreno si stima dai dati che ci sono gia' (tipo Garmin, `sub_sport`,
salita per km) e Andrea lo puo' correggere dalla Day in React. La stima si
calcola in lettura e non sta in `activities.db`; le correzioni stanno in
`activity_terrain.json` nella cartella dati, accanto a `activity_names.json`,
perche' `db.rebuild()` cancella il database e le perderebbe."""

from training.interface.activity_overrides import override_store
from training.interface.grade import EQUIV_SPEED_SPORTS

TERRAINS = ("track", "road", "gravel", "trail", "mountain")

# Le soglie sulla salita per km, guardate sulle attivita' fino al
# 2026-10-11. Le escursioni hanno la mediana a 68 m/km (un quarto sotto i
# 51, un quarto sopra gli 87): a 60 si dividono circa a meta' fra sentiero e
# montagna. Le corse hanno il 90% sotto i 24 m/km: a 25 restano "trail" solo
# la ventina di corse piu' collinari (Piombino 44, i giri del 09/2026 sopra
# i 30), nessuna arriva a 60.
MOUNTAIN_M_PER_KM = 60
TRAIL_M_PER_KM = 25

_TERRAIN_FILENAME = "activity_terrain.json"


def has_terrain(sport: str | None) -> bool:
    """Solo gli sport a piedi hanno un terreno. Il tapis roulant non e' fra
    loro da quando e' uno sport a se' (todo 45): sotto non c'e' terreno."""
    return sport in EQUIV_SPEED_SPORTS


def guess_terrain(
    sport: str | None,
    sub_sport: str | None,
    garmin_type: str | None,
    distance_km: float | None,
    ascent_m: float | None,
) -> str | None:
    """Il terreno stimato, o `None` per gli sport senza terreno. Lo sterrato
    non si stima mai: dove i dati non decidono, e' strada."""
    if not has_terrain(sport):
        return None
    if garmin_type == "track_running" or sub_sport == "track":
        return "track"
    if garmin_type == "mountaineering":
        return "mountain"
    climb = _climb_per_km(distance_km, ascent_m)
    if climb is not None and climb >= MOUNTAIN_M_PER_KM:
        return "mountain"
    if garmin_type == "trail_running" or sub_sport == "trail" or sport == "hiking":
        return "trail"
    if climb is not None and climb >= TRAIL_M_PER_KM:
        return "trail"
    return "road"


def _climb_per_km(distance_km: float | None, ascent_m: float | None) -> float | None:
    # I NaN di pandas arrivano qui come float: `x == x` e' falso solo per NaN.
    if distance_km is None or ascent_m is None or distance_km != distance_km or ascent_m != ascent_m:
        return None
    if distance_km <= 0:
        return None
    return ascent_m / distance_km


# Le correzioni di Andrea, `{"<activity_id>": "<terrain>"}`, e la loro
# scrittura: con `None` la toglie (si torna alla stima).
load_terrain_overrides, save_terrain_override = override_store(
    _TERRAIN_FILENAME, TERRAINS, "terrain"
)
