"""La faccia di una card (`api/score.py`): da che parte sta il male, chi non
vota, e la scala centrata del carico."""

import pytest

from training.api.score import centred, step, verdict

# Una fascia qualunque, con i suoi due anelli.
BAND = {"low": 40.0, "high": 60.0, "outer_low": 30.0, "outer_high": 70.0}


@pytest.mark.parametrize(
    "value, expected",
    [(50, 0), (40, 0), (60, 0), (65, 1), (70, 1), (75, 2), (35, -1), (25, -2)],
)
def test_step_reads_a_measure_where_above_is_good(value, expected):
    """La prontezza: sopra la fascia e' una buona notizia, sotto no."""
    assert step(value, BAND, "readiness") == expected


@pytest.mark.parametrize(
    "value, expected",
    [(50, 0), (65, -1), (75, -2), (35, 1), (25, 2)],
)
def test_step_reads_a_measure_where_above_is_bad(value, expected):
    """La frequenza a riposo: la stessa fascia, letta dall'altra parte."""
    assert step(value, BAND, "resting_hr") == expected


def test_fitness_scores_read_upwards():
    """Sopra la fascia i punteggi di forma stanno ancora salendo, ed e' una
    buona notizia: la stessa lettura della prontezza, non quella del battito."""
    assert step(75, BAND, "vo2max") == 2
    assert step(25, BAND, "endurance") == -2


@pytest.mark.parametrize(
    "value, band, key",
    [
        (None, BAND, "readiness"),       # la misura non c'e'
        (50, None, "readiness"),          # la fascia non c'e': troppi pochi giorni
        (50, {}, "readiness"),
        (50, {"low": None, "high": None}, "readiness"),
        (50, BAND, "weight_kg"),          # misura fuori dalle due tabelle
    ],
)
def test_step_does_not_vote_when_it_cannot_say(value, band, key):
    """**Non votare e' diverso da votare zero**: una misura che non si sa
    leggere non deve tirare la media verso il centro."""
    assert step(value, band, key) is None


def test_a_direction_from_outside_wins_over_the_tables():
    """La bilancia porta la sua (`body_data.GOOD_HIGH`), e sarebbe sbagliato
    copiarla in `score.py` per poi tenerle d'accordo a mano."""
    assert step(75, BAND, "weight_kg", good_high=False) == -2
    assert step(75, BAND, "weight_kg", good_high=True) == 2


@pytest.mark.parametrize(
    "value, expected",
    [(50, 1), (40, 1), (60, 1), (65, 0), (35, 0), (75, -1), (25, -1)],
)
def test_the_load_is_read_from_its_centre(value, expected):
    """Il carico non ha un lato buono: tanto e' troppo e poco e' poco, e il
    bene sta dove uno di solito sta. Da cui +1 dentro, 0 fuori, -1 ben fuori —
    e un carico che **non arriva mai a `perfect` ne' a `terrible`**."""
    assert centred(value, BAND) == expected


def test_the_load_never_reaches_the_ends_of_the_scale():
    """La promessa del README, letta attraverso le parole e non i gradini."""
    words = {verdict([centred(v, BAND)]) for v in (50, 65, 75, 25)}
    assert words == {"high", "medium", "low"}


@pytest.mark.parametrize(
    "steps, word",
    [([2], "perfect"), ([1], "high"), ([0], "medium"), ([-1], "low"), ([-2], "terrible")],
)
def test_verdict_turns_a_step_into_its_word(steps, word):
    assert verdict(steps) == word


def test_verdict_is_the_mean_of_those_who_voted():
    assert verdict([2, 0]) == "high"
    assert verdict([1, 1, None, None]) == "high"


def test_verdict_rounds_halves_towards_zero():
    """Fra `medium` e `high` a meta' strada si dice la cosa piu' prudente."""
    assert verdict([0, 1]) == "medium"
    assert verdict([0, -1]) == "medium"


def test_a_card_where_nobody_votes_has_no_face():
    """L'assenza di misure non e' un verdetto."""
    assert verdict([]) is None
    assert verdict([None, None]) is None
