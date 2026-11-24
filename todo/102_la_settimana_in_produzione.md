---
status: failed
---

# La settimana di casa in produzione, e il banco che la autorizza

Secondo tempo del **todo 101**, che costruisce le quattro spezzate della
settimana — `w1_health_split`, `w2_load_split`, `w3_recovery_split`,
`w4_fitness_split` — e si ferma alla pagina Test. Qui si decide se sono
abbastanza buone da sostituire Claude, e se si', si mettono al loro posto.

**I due pezzi stanno in quest'ordine e non nell'altro.** Il giorno e' passato
al modello di casa il 21 novembre 2026 dopo un mese di confronto cominciato
il 26 ottobre, non dopo una lettura a occhio. Fare la settimana senza quel
confronto vorrebbe dire prendere la stessa decisione con meno di quanto si
aveva per la prima. E c'e' una ragione in piu' che il giorno non aveva: **una
card della settimana sbagliata si vede per sette giorni.** Il numero sbagliato
del sonno del 23 novembre e' stato trovato in giornata perche' la Day la si
apre ogni mattina; la Week la si apre di meno, e un errore ci resta.

## 1. Il banco della settimana

Oggi il banco e' **solo del giorno**: `bench_tune._facts_of` chiama
`daily_payload`, e `CORPUS_FROM`/`CORPUS_TO` (26 ottobre - 20 novembre)
delimitano giorni di `summary/01.daily/`. Per la settimana non c'e' ne'
corpus ne' punteggio.

Il materiale c'e': sul disco stanno **16 settimane** scritte da Claude, dal
3 agosto al 16 novembre. Quattro card l'una fanno **64 testi**, lo stesso
ordine di grandezza dei 104 del giorno.

Quello che il banco della settimana vuole, e che non ha:

- `_facts_of` che smista fra giorno e settimana, come fa gia'
  `refresh._facts`;
- un corpus suo, con i suoi estremi: lunedi, non giorni;
- `bench_score` che allinea paragrafo e pezzo passa da `ollama.asked(split,
  facts)` ed e' quindi gia' generico — **da verificare, non da dare per
  buono**.

**Un buco noto, e questo e' il posto per chiuderlo.** `bench_score._numbers`
raccoglie solo le cifre: la sua docstring dice che *«quelli in parole non si
prendono: eight hours nine non si vede, e non e' un problema»*. E' il motivo
per cui il difetto del sonno del 23 novembre 2026 e' passato — quel
paragrafo e' l'unico che il suo numero lo scrive in parole, e il banco quelle
non le guarda. Adesso che `sleep_clock` sta nei fatti, un confronto per
sottostringa lo prenderebbe. **Cambia i punteggi gia' calcolati**, quindi e'
una decisione di Andrea e non dell'implementatore: se la risposta e' no, il
buco resta scritto qui.

## 2. La produzione

Solo se il banco dice di si'.

1. **`_write_local_section` prende `kind`** e chiama `_facts(kind, ...)` al
   posto di `daily_payload`. Attenzione alla ragione scritta nella sua
   docstring: **non** si rilegge il JSON temporaneo di `_prepare`, perche'
   la' le date sono passate da `_jsonable` e sono diventate stringhe.
   `_facts` rende il dizionario vivo, quindi va bene.
2. **L'asserzione cambia verso.** Oggi `sections.py` dice
   `assert not any(s.local for s in WEEK_SECTIONS)`, e le quattro
   `WEEK_SECTIONS` prendono il loro `local=`. Quella sotto — «le sezioni che
   scrive il modello di casa sono tutte del giro del mattino» — vale per il
   giorno; per la settimana l'equivalente e' che stiano nel giro unico della
   domenica.
3. **Una data, `WEEK_LOCAL_FROM`**, un lunedi, per la ragione per cui esiste
   `LOCAL_FROM` e che sta scritta accanto a lui: `backfill_reports` rifa'
   periodi passati, e senza la data un backfill di settembre riscriverebbe
   con llama le settimane che Claude ha scritto — cambiando il report a
   posteriori e **cancellando dal disco il corpus del punto 1**. La data va
   scelta dopo la fine del corpus, non prima.

## Il giro della domenica

Le quattro sezioni di casa stanno tutte nel giro unico della domenica sera
(`WEEK_MOMENT_SECTIONS`, todo 68), in coda a quello del giorno. Quattro
spezzate fanno **23 chiamate al modello** invece di quattro ad agente: con i
tempi del giorno sono un paio di minuti in piu' su un giro che gira alle 21
e non ha nessuno che lo aspetta. Non e' un problema, ma va guardato la prima
domenica.

E vale la regola del giorno: **se ollama non risponde la sezione fallisce e
si vede**, nessuna ricaduta su Claude. Il perche' sta nella docstring di
`_write_local_section` — un report completo in cui non si sa chi ha scritto
cosa e' peggio di una card che manca.

## Effetti fuori dal repo

Dal punto 2 in poi i frammenti di `summary/02.weekly/<lunedi>/` li scrive
llama. Quelli gia' sul disco restano di Claude e non si toccano: e' il
mestiere della data del punto 3, ed e' anche quello che tiene in vita il
corpus del punto 1. Un revert del codice non riscrive i frammenti che llama
avra' gia' scritto — per tornare indietro su una settimana va rifatta.

---

## Il banco c'e', e dice no (23 novembre 2026)

**Il punto 1 e' fatto e il punto 2 no, perche' il cancello del punto 2 ha
risposto.** Non e' un guasto: e' il todo che funziona come era scritto —
«solo se il banco dice di si'».

### Quello che il punto 1 ha portato

`bench_tune.Bench` tiene le quattro cose per cui il giorno e la settimana
sono diversi, e la cartella e il passo vengono da `sections.DAILY` /
`WEEKLY` invece di essere riscritti. `Bench.facts_of` chiama
`refresh._facts`, cioe' **lo smistamento che c'era gia'**. Il corpus sono i
lunedi', `WEEK_CORPUS_FROM`/`WEEK_CORPUS_TO` sono il 3 agosto e il 16
novembre, e `claude_text` legge la cartella del periodo invece di
`01.daily` scritto a mano. Si lancia con `make bench_tune WEEKLY=1`.

**L'allineamento paragrafo-pezzo era da verificare e si e' verificato da
se'**: il controllo «numeri nello stesso paragrafo» morde solo quando un
paragrafo e' stato appaiato al suo pezzo, e ha morso 85 volte. Se
`ollama.asked` non avesse allineato, quel numero sarebbe zero.

### Il numero

| | testi | gravi | leggeri | punteggio |
|---|---|---|---|---|
| **Claude**, il pavimento | 64 | **16** | 2 | **0.259** |
| **llama**, giorni di taratura | 40 | 1 | 54 | 0.430 |
| **llama**, tenuti da parte | 24 | **0** | 40 | **0.500** |

Per sezione: Health 0.281, Recovery 0.394, Fitness 0.562, Load 0.588.
Per tipo: *numeri nello stesso paragrafo* 85, *parla di se'* 9, *persona
sbagliata* 1.

`0.500` contro `0.259`: **per la definizione che il banco usa — «gli errori
di ollama non sono piu' di quelli di Claude» — la risposta e' no**, e il
punto 2 non si fa.

### Ma la forma degli errori e' rovesciata, e questa e' la decisione

I 16 errori di Claude sono **gravi**: numeri che nei fatti non c'erano. I 94
di llama sono **zero gravi sui tenuti da parte** e 85 volte lo stesso errore
leggero — piu' di un numero in un paragrafo.

Cioe': **llama non inventa niente e scrive troppi numeri; Claude ne scrive
pochi e qualcuno lo inventa.** Il punteggio da' ragione a Claude, la natura
degli errori darebbe ragione a llama. Il banco non sa pesare questa
differenza, ed e' una cosa da decidere e non da calcolare.

Tre strade, in ordine di quanto mi convincono:

1. **Tarare, poi riaprire il cancello** — ma non col recinto di adesso: vedi
   la sezione qui sotto, il ciclo e' stato lanciato e il risultato cambia
   questa raccomandazione.
2. **Rivedere il peso fra grave e leggero.** Se un numero inventato conta
   come dieci «un numero di troppo», la settimana passerebbe. Ha senso — e
   **cambia tutti i punteggi del giorno**, quindi e' una decisione tua e non
   la prendo io.
3. **Passare comunque**, sulla forza dello zero errori gravi. La sconsiglio:
   una card della settimana sbagliata si vede per sette giorni, ed e' la
   ragione per cui questo todo e' il secondo tempo e non il primo.

### Una cosa in piu', trovata misurando

Il buco di `bench_score._numbers` — guarda solo le cifre — **morde la
settimana piu' del giorno**. Il paragrafo del sonno che il todo 101 ha
scritto chiede la durata in parole (*seven hours and four minutes*), quindi
il controllo «troppi numeri» su quel paragrafo non vede niente e quello
«numero inventato» nemmeno. Gli 85 sono quindi un conto **per difetto**.
Chiuderlo resta la decisione scritta sopra al punto 1.

## Il ciclo e' stato lanciato, e ha trovato un guasto nel recinto

`make bench_tune WEEKLY=1`, giro `2026-11-23-2113`, quattro giri prima di
fermarsi per tre senza miglioramenti.

| giro | taratura | tenuti da parte | gravi | esito |
|---|---|---|---|---|
| 0 | 0.43 | 0.500 | 1 | la partenza |
| 1 | 0.43 | **0.438** | 1 | **tenuto** |
| 2 | 0.51 | 0.579 | 10 | respinto |
| 3 | 0.49 | 0.458 | 6 | respinto |
| 4 | 0.46 | 0.442 | 5 | respinto |

Da 0.500 a 0.438 in un giro, poi niente. **Il pavimento resta 0.259 e il
cancello resta chiuso.**

Ma la cosa che conta non e' quel numero: **tutti e quattro i cambi
dell'editor hanno toccato `_style.md`**, e nessuno ha toccato un file della
settimana. `_style.md` e' il file che si attacca al prompt di **tutte e
otto** le sezioni, le quattro del giorno comprese, e questo giro misurava
solo la settimana.

Il cambio del giro 1 — «Few numbers» diventato «One number to a paragraph» —
e' stato misurato anche sul giorno, su nove giorni e sulle stesse quattro
sezioni:

| | taratura | tenuti da parte | gravi | leggeri | Fitness |
|---|---|---|---|---|---|
| **con** il cambio | 0.208 | 0.100 | 2 | 10 | 0.556 |
| **senza** (com'era) | 0.142 | 0.075 | 1 | 8 | 0.344 |

**Peggiora il giorno su ogni colonna.** Il ciclo l'ha tenuto perche' sulla
settimana guadagnava, e del giorno non sapeva niente: ha ottimizzato un file
condiviso contro un corpus solo. Il cambio e' stato rimesso a posto —
`_style.md` sul disco e' quello di prima — e resta nello scatto del giro
(`bench/tuning/2026-11-23-2113/`) per chi lo volesse rileggere.

### Quindi, prima di rilanciare il ciclo sulla settimana

**Il recinto dell'editor va stretto.** Oggi gli si da' `.ollama/agents/` e li'
dentro c'e' anche il file di tutti: tarare la settimana puo' guastare il
giorno senza che niente lo dica, ed e' appena successo. Due modi, e il primo
e' quello che consiglio:

- **l'editor della settimana vede solo le sue cartelle** (`w*_split/`), e
  `_style.md` resta fuori dai file modificabili. Una riga nel recinto dei
  permessi di `edit()`;
- oppure **il ciclo misura tutti e due i corpus** e tiene un cambio solo se
  nessuno dei due peggiora. E' piu' giusto e costa il doppio del tempo per
  giro.

Finche' non c'e' una delle due, `make bench_tune WEEKLY=1` **non va
rilanciato**: il giro che ne esce puo' sembrare un progresso e portarsi
dietro una regressione nel report che si legge ogni mattina.

## Il recinto, e il ciclo rifatto (24 novembre 2026)

`Bench.editable()` dice **quali cartelle di `.ollama/agents/` l'editor di
quel periodo puo' cambiare**, e si ricava dai prompt delle sue sezioni
(`bench.prompt_files`) invece di essere elencata. Il giorno ha tutta la
cartella, `_style.md` compreso, e resta com'era: il giro del giorno decide
sulla misura del giorno, quindi quel file lo puo' cambiare. La settimana ha
solo le sue quattro. `_fence()` lo dice anche a parole nel messaggio
all'editor, perche' un recinto raccontato piu' largo di quello dei permessi
fa spendere dieci minuti su una modifica che viene rifiutata.

Ciclo rifatto: giro `2026-11-24-1044`, dodici giri, fermato per tre senza
miglioramenti.

| giro | taratura | tenuti da parte | gravi | file toccato | esito |
|---|---|---|---|---|---|
| 0 | 0.430 | 0.450 | 1 | — | la partenza |
| 3 | 0.445 | 0.438 | 1 | `w2_load_split/_measure.md` | tenuto |
| 4 | 0.438 | 0.425 | 1 | `w3_recovery_split/_measure.md` | tenuto |
| 5 | 0.385 | 0.375 | 1 | `w4_fitness_split/_threshold.md` | tenuto |
| **8** | **0.340** | **0.362** | 1 | `w2_load_split/_measure.md` | **il migliore** |

**Da 0.450 a 0.362.** Il pavimento e' 0.259, quindi **il cancello resta
chiuso e il punto 2 non si fa** — ma lo scarto si e' quasi dimezzato, da
+0.191 a +0.103, e gli errori gravi sono rimasti **uno** in tutti e dodici i
giri: llama continua a non inventare niente.

**Il recinto ha tenuto: undici modifiche su undici dentro le cartelle della
settimana**, nessuna a `_style.md`. Cinque a `w2_load_split/_measure.md` —
la Load era la sezione peggiore, 0.588 — e tre a `w4_fitness_split/vo2max.md`.
La Health non e' stata toccata mai, che era gia' la migliore.

E che il giorno non si sia mosso **non e' una deduzione, e' un'impronta**:
`bench.fingerprint` e' lo hash di quello che il modello legge davvero,
`_style.md` compreso, e le quattro del giorno sono identiche prima e dopo
(`006541e03acf`, `0dfef58fc742`, `25d3b228eff5`, `c436a6f302da`). Cambiate
solo tre delle quattro della settimana. Niente da rimisurare.

### Che cosa resta

Il cancello. 0.362 contro 0.259 con un errore grave solo da una parte e
sedici dall'altra: la decisione del peso fra grave e leggero — la strada 2
qui sopra — e' quella che ha ancora senso, ed e' tua. Rilanciare il ciclo
sulla settimana ora e' sicuro ma rende poco: tre giri su dodici hanno
guadagnato e gli ultimi quattro niente.
