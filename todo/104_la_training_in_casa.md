---
status: todo
---

# La card Training dello Snap la scrive il modello di casa

Dal 21 novembre (`sections.LOCAL_FROM`) le quattro card del corpo del giorno
le scrive llama, in pezzi cuciti da Python. La quinta card dello Snap del
giorno, **Training**, la scrive ancora Claude (`05_training`, giro della
sera). Questo todo la porta in casa, sulla stessa strada delle altre quattro.

**Stessa regola del todo 102: prima il banco, poi la produzione.** Il giorno
e' passato a llama dopo un mese di confronto; la settimana non e' passata
perche' il banco ha detto no. La Training non fa eccezione, e ha una ragione
in piu' per essere misurata: e' l'unica card che **giudica**, e porta la
faccia del voto (todo 92).

## Perche' la Training e' diversa dalle altre quattro

Le quattro del corpo raccontano misure. La Training no, e la spezzata deve
tenerne conto:

- **Il piano.** `reads_plan=True`: il primo metro e' la seduta che la
  settimana chiedeva quel giorno. Senza piano, del piano non si parla affatto
  (regola di `05_training`).
- **Il voto.** `writes_verdict=True`: la riga `verdict: <parola>` in cima,
  che `app._verdict` toglie e trasforma nella faccia. `_write_local_section`
  oggi non la scrive: senza, la card resta senza faccia.
- **I casi di forma**: nessuna seduta (giorno di riposo, con o senza piano),
  piu' sedute nello stesso giorno, `compared_with.median` nullo (niente
  confronto).
- **Il giro della sera**, non quello del mattino: l'asserzione in
  `sections.py` che le sezioni locali siano tutte del mattino va allargata.

## 1. La spezzata: `training_split`

In `.ollama/agents/05_training_split/`, con i prompt ricavati da
`.claude/agents/05_training.md`. I pezzi seguono i paragrafi che
`05_training` chiede gia' (vedi le istruzioni del 30 novembre, un paragrafo
per punto):

1. **chiesto contro fatto** — solo se c'e' il piano;
2. **come e' stata corsa** — la forma, le due meta', le zone;
3. **contro le sedute passate** — solo se `median` non e' nullo;
4. **cosa portarsi via** — una frase;

piu' l'apertura se serve, e il caso "nessuna seduta" come pezzo a parte.
Quali pezzi entrano lo decide Python dai fatti, non il modello: e' il punto
della spezzata.

**Il voto lo decide una domanda a parte**, una parola fra le cinque,
controllata da Python: una parola fuori lista vuol dire niente faccia, non
una faccia inventata. Da decidere implementando se il modello vede i
paragrafi gia' scritti prima di votare (la coerenza voto-testo e' una regola
di `05_training`): raccomandazione si'.

Si aggiunge a `ollama.SECTIONS`, cosi' la pagina Test la sa chiedere.

## 2. Il banco della Training

`bench_tune.DEFAULT_SECTIONS` oggi ha le quattro del corpo. La Training
vuole:

- il suo corpus: le `training.md` di Claude in `summary/01.daily/` da quando
  il prompt di `05_training` e' fermo — **attenzione**: il prompt e' cambiato
  il 30 novembre (paragrafi), e prima ancora col todo 92 (voto). I testi
  vecchi sono un blocco unico, quindi l'allineamento paragrafo-pezzo di
  `bench_score` non trova niente da allineare. Va scelto: corpus dei testi
  vecchi e allineamento per frase, oppure aspettare due-tre settimane di
  testi nuovi. Raccomandazione: aspettare, e nel frattempo far girare llama
  in parallelo sulla pagina Test.
- il voto nel punteggio: un voto di llama diverso da quello di Claude e' un
  errore, da pesare.

## 3. La produzione — solo se il banco dice si'

- `Section("training", ..., local="training_split")`;
- **una data sua**, non `LOCAL_FROM`: `LOCAL_FROM` dice "da quando le
  quattro del corpo", e riusarla farebbe riscrivere a `backfill_reports` le
  Training di Claude dal 21 novembre in poi. Serve un `local_from` per
  sezione, o una costante `TRAINING_LOCAL_FROM`;
- `_write_local_section` scrive la riga del voto quando
  `section.writes_verdict`;
- il piano del giorno arriva gia' (`load_week_plan`), va passato ai pezzi;
- se ollama non risponde la card resta vuota e parte l'alert, come per le
  altre: nessuna ricaduta su Claude.

## Una decisione che pesa e non e' di questo todo

Il cancello del banco e' quello che ha fermato la settimana: «gli errori di
llama non sono piu' di quelli di Claude», con grave e leggero pesati uguali.
Se nel frattempo si decide il peso (todo 102, strada 2), vale anche qui.

## Effetti fuori dal repo

- i testi di prova del banco in `bench/` (corpus e giri di taratura);
- dalla data di passaggio, le `training.md` in `summary/01.daily/` scritte
  da llama.

## Verifica

- pagina Test: la Training di llama accanto a quella di Claude, su un giorno
  con piano, uno senza, un riposo e uno con due sedute;
- `make bench_tune` sulla Training, con il numero contro il pavimento di
  Claude scritto qui sotto;
- dopo la produzione: `make daily_report SECTION=training` su un giorno
  dalla data di passaggio, e la card con la faccia nello Snap.
