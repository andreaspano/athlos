"""Le due righe che l'orchestratore mette in cima a un frammento e chi compone
il report toglie: il `verdict:` dell'agente (todo 92) e il francobollo del
todo 99. Sbagliarle vuol dire una card con una riga di servizio in cima, o una
card senza faccia."""

from datetime import date, datetime

import pytest

from training.api.app import _stamp, _verdict


def test_the_verdict_line_comes_off_and_the_body_stays():
    assert _verdict("verdict: high\n\nThe body held up.") == ("high", "The body held up.")


def test_the_word_is_read_whatever_the_case():
    assert _verdict("VERDICT: High\n\nText.") == ("high", "Text.")
    assert _verdict("verdict:high\nText.") == ("high", "Text.")


@pytest.mark.parametrize("word", ["terrible", "low", "medium", "high", "perfect"])
def test_the_five_words_of_the_scale(word):
    assert _verdict(f"verdict: {word}\n\nText.")[0] == word


def test_a_word_outside_the_scale_is_not_a_verdict():
    """E il giro e' fallito (`refresh._rejected`): sarebbe una card senza
    faccia."""
    body = "verdict: good\n\nText."
    assert _verdict(body) == (None, body)


def test_a_compound_word_is_not_eaten():
    """Senza l'ancora di fine riga, `verdict: medium-high` dava faccia
    "medium" e corpo "-high": fra "medium" e "-high" un confine di parola
    c'e'."""
    body = "verdict: medium-high\n\nText."
    assert _verdict(body) == (None, body)


def test_a_sentence_that_starts_with_one_of_the_words_keeps_its_words():
    """`verdict: high resting heart rate this week` perdeva tre parole."""
    body = "verdict: high resting heart rate this week"
    assert _verdict(body) == (None, body)


def test_the_word_must_be_on_the_verdict_line():
    """Spazi e tabulazioni, non `\\s`, che comprende il fine riga e accettava
    la parola sulla riga dopo."""
    body = "verdict:\nhigh\n\nText."
    assert _verdict(body) == (None, body)


def test_only_at_the_top():
    body = "The body held up.\n\nverdict: high"
    assert _verdict(body) == (None, body)


def test_a_fragment_written_before_todo_92_has_no_verdict():
    body = "Resting heart rate is where it usually is."
    assert _verdict(body) == (None, body)


def test_the_stamp_comes_off_with_its_two_dates():
    found, body = _stamp(
        "---\ndata_as_of: 2026-12-18\nwritten_at: 2026-12-19T08:15:00\n---\nText."
    )
    assert found == {
        "data_as_of": date(2026, 12, 18),
        "written_at": datetime(2026, 12, 19, 8, 15),
    }
    assert body == "Text."


def test_the_stamp_is_optional_in_both_its_fields():
    found, body = _stamp("---\nwritten_at: 2026-12-19T08:15:00\n---\nText.")
    assert found == {"written_at": datetime(2026, 12, 19, 8, 15)}
    assert body == "Text."


@pytest.mark.parametrize(
    "body",
    [
        "---\nauthor: someone\n---\nText.",            # una chiave che non scriviamo noi
        "---\nwritten_at: yesterday\n---\nText.",      # una data che non si legge
        "---\nwritten_at: 2026-12-19T08:15:00\nTesto senza chiusura",
        "# A heading\n\nText.",                        # nessun recinto
    ],
)
def test_a_fence_we_do_not_understand_is_text(body):
    """I frammenti di prima del todo 99 il recinto non ce l'hanno, e un `---`
    scritto da un agente in cima al suo markdown non deve sparire dalla card.
    Per sparire deve contenere soltanto le righe che scriviamo noi."""
    assert _stamp(body) == ({}, body)


def test_the_stamp_comes_off_before_the_verdict():
    """Chi compone il report toglie prima il recinto e poi il voto: il
    verdetto dell'agente comincia dove finisce il francobollo."""
    _, body = _stamp("---\nwritten_at: 2026-12-19T21:00:00\n---\nverdict: high\n\nText.")
    assert _verdict(body) == ("high", "Text.")
