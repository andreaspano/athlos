"""Gli sport come si leggono a schermo: etichette e file delle icone.

Le usa l'API (`training.api`, todo 33), e da li' la pagina in React. Le
icone stanno nella cartella `icons/` della radice del repo."""

# Le chiavi sono quelle di `activities.sport` (vedi `db.GARMIN_TYPE_TO_SPORT`).
SPORT_ICON_FILES = {
    "walking": "walking.png",
    "running": "running.png",
    "treadmill": "treadmill.png",
    "cycling": "cycling.png",
    "hiking": "trekking.png",
    "cross_country_skiing": "backcountry_ski.png",
    "rock_climbing": "climbing.png",
}

# Gli sport senza un passo. Sul tapis roulant la distanza la stima il polso
# dal movimento del braccio, e in salita sbaglia di molto: una seduta a 15% di
# pendenza torna con tre chilometri e una media da passeggiata.
#
# **I chilometri si mostrano e si sommano lo stesso** (todo 107): sono il
# numero che Andrea cerca sulla card e nei totali, e una stima e' meglio del
# trattino che c'era prima. Quello che non si ricava da quella stima e' un
# **ritmo**: velocita' media, passo dei giri, velocita' equivalente, le due
# meta' della seduta e il giudizio del coach restano fuori — era li' che la
# stima faceva danno (todo 45: una seduta a ripetute al 15% liquidata come
# "walking with some jogging in it", letta a 3.7 km/h).
PACELESS_SPORTS = {"treadmill"}

# L'icona dei giorni di riposo: la striscia della settimana la mette nei
# giorni senza attivita', e la scheda Training nei "Rest day". Grigia, per
# restare indietro rispetto ai colori degli sport.
REST_ICON_FILE = "rest.png"


def sport_label(value: str | None) -> str:
    """Il nome di uno sport (o di un sotto-tipo) come si legge a schermo.

    Nei dati gli sport sono chiavi: `cross_country_skiing`. A schermo diventano
    "Cross country skiing": iniziale maiuscola e basta. Passa di qui ogni
    etichetta, cosi' lo stesso sport si legge uguale nella striscia della
    settimana, nelle linguette e nella scheda Training."""
    if not value:
        return "?"
    return value.replace("_", " ").capitalize()


def has_pace(sport: str | None) -> bool:
    """Se di questo sport la velocita' (e il passo) si puo' leggere.

    I chilometri si mostrano per tutti; qui si decide solo se da quei
    chilometri si ricava un ritmo. Vedi `PACELESS_SPORTS`."""
    return sport not in PACELESS_SPORTS
