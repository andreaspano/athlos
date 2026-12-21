# I test

Dieci-e-rotti test, e tutti della stessa specie: **funzioni pure che
restituiscono numeri**. Nessuna fixture, nessun server, nessun doppio di
Garmin, nessuna cartella temporanea — si lanciano con `make test` in meno di
un secondo, con l'orologio sbagliato e senza rete.

Non sono il ritorno della cartella che il todo 103 ha tolto. Quella erano 36
file e 8100 righe che seguivano le firme dell'API, del refresh e del banco di
prova: si rompevano a ogni cambio di firma, e per questo nessuno le lanciava.
Qui le firme non c'entrano. Quello che si fissa e' **l'aritmetica**, cioe' la
cosa che nessun controllo del todo 103 sa vedere — "importa, compila, apri la
pagina" non distingue una fascia giusta da una fascia spostata di un sigma.

Ognuno di questi copre un guasto che il codice racconta di aver gia' avuto, o
una regola che il README promette:

- `test_stats.py` — il disegno di una fascia: i limiti (la batteria oltre 100
  del todo 46), i decimali (la resistenza a quattro cifre del todo 48), il
  pavimento sotto cui non si disegna, lo scarto tipo campionario;
- `test_score.py` — la faccia di una card: da che parte sta il male misura per
  misura, chi non vota, e la scala **centrata** del carico (+1/0/-1), che e'
  gia' stata invertita una volta;
- `test_laps.py` — il ritmo di un giro, che sul nastro non si da' (todo 107);
- `test_block_data.py` — `s_vol`, simmetrica in scala logaritmica: strafare
  pesa quanto fare meno (`docs/aderenza.md`);
- `test_fragments.py` — le due righe che l'orchestratore mette e chi compone
  toglie: il `verdict:` del todo 92 e il francobollo del todo 99. Qui il
  guasto e' testuale e non numerico, ma e' lo stesso genere di cosa: una
  regola scritta in un'espressione regolare che una card mostra in cima;
- `test_week_trend.py` — la carta di controllo del Trend della Week: il centro
  e' x-bar-bar, e la fascia si allarga dove la media sta su meno giorni.

Chi importa `daily_data`, `block_data` o `app` si tira dietro
`garmin/config.py`, che all'import legge `data.yaml` e `user/config.yaml`: su
una macchina senza configurazione quei file non partono. `test_stats.py`,
`test_score.py` e `test_laps.py` no — non dipendono da niente.
