---
status: done
---

# I km del nastro tornano sulla card e nei totali

Il todo 45 ha deciso che del tapis roulant la distanza **si nasconde**: via
dalla pagina, dai report e dai totali per sport. La ragione era buona — sul
nastro l'orologio stima i chilometri dal movimento del polso, e in salita
sbaglia di molto: la seduta del 2026-10-20, 5x(5' a 8 km/h + 5' a 5 km/h al
15%), e' tornata come 3.31 km a 3.7 km/h, e il report l'ha liquidata come
"walking with some jogging in it".

Ma il rimedio era piu' largo del male. Il danno l'aveva fatto il **ritmo**:
3.7 km/h letti come una passeggiata. Il numero in se' — 8.5 km stasera, 66
minuti — non ha mai mentito a nessuno, e nasconderlo lascia un trattino dove
Andrea cerca la misura della seduta. Il 17 dicembre 2026 la domanda e' stata
esattamente questa: "perche' non vedo i km nella sessione di oggi?".

## La riga di confine

Non e' piu' "questo sport ha una distanza" ma **"questo sport ha un passo"**:
`sports.DISTANCELESS_SPORTS` diventa `PACELESS_SPORTS`, e `has_distance()`
diventa `has_pace()`. Il tapis roulant ci sta ancora dentro.

**I chilometri passano** (card, striscia della settimana, totali per sport,
tabella dei giri, elenchi nei fatti). **Il ritmo no**: velocita' media,
passo dei giri, velocita' equivalente, le due meta' della seduta, la
velocita' nel grafico. La differenza e' fra riportare una stima e ricavarci
sopra un giudizio.

**Il coach dice i chilometri e basta**: il fatto cambia nome —
`distance_unreliable` diventa `pace_unreliable`, che e' quello che vuole dire
— e il prompt di `05_training` passa da "non nominare ne' distanza ne' passo"
a "riporta i chilometri come riporti i minuti, e non ricavarne mai un passo".
La prima stesura del 17 dicembre lasciava fuori gli 8.55 km mentre la card
accanto li mostrava, e la domanda e' arrivata subito.

**Niente frasi su quello che manca.** Il prompt vietava gia' di commentare
l'assenza di un piano; adesso vieta anche quella del passo. La prima prova
l'ha riscritta lo stesso ("no pace to hold against that band") perche' il
divieto **citava la frase**: un esempio testuale la suggerisce invece di
toglierla. Riscritto come regola — nessuna frase ha per soggetto il passo che
manca — alla prova dopo era sparita.

**Il blocco non cambia**: `block_data` conta solo `running`. Un blocco si
misura in chilometri su strada, a un passo, e il nastro non ne ha uno.

## Fatto

- `interface/sports.py`: `PACELESS_SPORTS`, `has_pace()`.
- `api/app.py`: `_DISTANCE_FIELDS` diventa `_SPEED_FIELDS` (via la velocita'
  media e l'equivalente, resta la distanza); il grafico invariato.
- `interface/laps.py`: la colonna dei chilometri resta, quella del ritmo no.
- `interface/weekly_data.py`: i totali per sport sommano il nastro, sotto la
  sua chiave, cosi' i suoi chilometri non si mescolano con quelli su strada.
- `interface/daily_data.py`: distanza nei fatti e negli elenchi; restano
  fuori `grade_adjusted_speed_kmh` e le due meta' di `execution`.
- `interface/run_chart.py`, `interface/block_data.py`: `has_pace` e commenti.
- `.claude/agents/05_training.md`, `README.md`: il coach e la nota sul nastro.
- `frontend/TrainingCard.tsx`: cinque riquadri anche sul nastro — al posto
  della velocita' media vanno le calorie, non un trattino. Nella tabella dei
  giri le colonne si accendono una per una (`measured`, `paced`).

## Verifica

- 2026-12-17, tapis roulant "Tapiru": `/api/activities/25428090708` da'
  `total_distance_km: 8.545`, `avg_speed_kmh: null`, `equiv_speed_kmh: null`.
- Totali della settimana del 14 dicembre: `treadmill` 1 seduta, 66 min,
  **8.5 km**, accanto a `running` 10.5 km.
- Fatti del giorno: `distance_km: 8.55`, `pace_unreliable: true`,
  `grade_adjusted_speed_kmh: null`, `execution` con la sola cadenza.
- `make daily_report DAY=2026-12-17 SECTION=training`: il commento dice
  "8.55 km in 66 minutes at an average heart rate of 127", senza passo e
  senza una frase sul passo che manca.
- `npm run build` pulito; API riavviata (`athlos-api.service`).
- La tabella dei giri sul nastro non si e' potuta provare sui dati: nessuna
  delle 24 sedute a tapis roulant dello storico e' strutturata.
