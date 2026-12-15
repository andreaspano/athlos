---
status: done
---

# Gettoni stabili: modello fisso, fatti per sezione, conto per giro

Dal 14 dicembre le quattro card del corpo del giorno sono tornate a Claude
(`sections.LOCAL_UNTIL`), e il giorno costa circa **165k gettoni** (le quattro
card, Summary e Training), piu' circa 175k la domenica per la settimana.
Misurato il 15 dicembre dai transcript in `~/.claude/projects/`: 185 giri in
31 giorni, mediana per giro circa 30k, massimo circa 45k. Circa il 60% sono
letture di cache, circa il 35% scritture di cache, circa il 4% testo scritto.

Il conto di un giro non e' gia' stabile perche' **dipende da cose che il
repo non decide**. Questo todo le fissa, toglie il pezzo piu' grosso del
costo fisso, e fa si' che il conto si legga senza scavare nei transcript.

## 1. Modello e sforzo fissati per agente

**Il problema.** Nessun file in `.claude/agents/` ha una riga `model:`, e
`refresh._write_section` lancia `claude -p --agent ...` senza `--model`: ogni
giro prende il default del comando in quel momento. Nei transcript lo stesso
agente gira su modelli diversi: `02_load` 6 volte su Opus e 4 su Sonnet,
`05_training` 38 su Opus e 12 su Fable. Lo sforzo non e' fissato neanche lui,
e l'uscita oscilla: `02_load` di norma scrive circa 1k gettoni, una volta
7,7k.

**Il lavoro.**

- `model:` nel front matter di ogni agente dei report (`0*_`, `w*_`,
  `p_week`): sta nel file dell'agente, accanto alle istruzioni che sono
  scritte per quel modello;
- lo sforzo passato da `_write_section` (opzione della riga di comando o
  variabile in `_agent_env`, da verificare con la versione di `claude`
  installata), uguale per tutti i giri dei report;
- se il comando non conosce il modello o lo sforzo, il giro fallisce e lo
  dice, come per un agente che non scrive il frammento: **nessuna ricaduta
  silenziosa sul default**, che e' proprio quello che si toglie.

**Deciso** (Andrea, 15 dicembre): **Sonnet** (`model: sonnet`) per tutti gli
agenti dei report, giorno, settimana e `p_week`, e sforzo **`low`** per tutti
i giri (`claude --effort low`). Un modello solo per cominciare. Se dopo una
settimana Training e Summary, che giudicano e non raccontano, escono piatte,
si passano quelle due a Opus: una riga nel loro file.

## 2. A ogni agente solo i fatti suoi

**Il problema.** `_prepare` scrive **un** file di fatti per il periodo
(`daily_payload` per intero, cioe' quello che riceve la pagina) e
`_prompt` dice a ogni agente di leggere quello. Health legge anche le
sedute, Training anche l'HRV. E' la gran parte dei circa 10k gettoni di
scrittura di cache per giro, ed e' il pezzo che cresce nei giorni con piu'
attivita'.

**Il lavoro.**

- un ritaglio per sezione, con le chiavi che servono a ciascuna, dichiarato
  accanto alla sezione in `sections.py`. Va scritto per esteso, non
  ricavato dal nome della sezione, per la stessa ragione di `Section.local`;
- `_prepare` scrive un file per sezione (o `_prompt` passa il ritaglio),
  sempre atomico come oggi;
- le sezioni che leggono i frammenti (Summary) tengono l'accesso ai fatti
  interi solo se servono davvero: da verificare leggendo `07_summary` e
  `w7_summary`;
- **la stessa cosa la fa gia' il modello di casa**:
  `app.get_local_section` passa a ogni card solo i suoi fatti. Si guarda
  li' prima di inventare un secondo ritaglio, e se si puo' se ne usa uno
  solo.

**Il rischio** e' quello del docstring di `_prepare`: un agente che non
trova una chiave scrive che la misura manca mentre la card accanto la
mostra. Il ritaglio va controllato contro quello che la card mostra, sezione
per sezione.

**Di passaggio, se costa poco.** Con i fatti piccoli si possono mettere
direttamente nel prompt invece che in un file da leggere. In piu', se
l'orchestratore sposta il frammento vecchio prima del giro, l'agente non
deve rileggerlo per poterlo sovrascrivere. Insieme portano la maggior parte
dei giri da 3-4 passi a uno. Non e' obbligatorio per chiudere il todo.

## 3. Il conto di ogni giro

**Il problema.** Oggi i gettoni si sanno solo leggendo i transcript, come
si e' fatto per scrivere questo todo. I picchi (4 e 15 dicembre, 530–630k)
sono riprove a mano e test, non i giri dei timer, ma niente lo mostra.

**Il lavoro.**

- `_write_section` lancia con `--output-format json` e legge dalla
  risposta l'uso dei gettoni e il modello. Il controllo che il frammento
  esista e non sia vuoto resta com'e';
- una riga per giro in un registro: giorno, ora, rapporto, sezione, agente,
  modello, i quattro numeri (ingresso, scrittura cache, lettura cache,
  uscita), esito, e **chi ha lanciato** (timer o a mano: il giro lo sa da
  `--moment`). Il registro sta dove sta gia' lo stato dei giri, non nel
  repo;
- un `make tokens` (o simile) che stampa il totale per giorno e per agente
  dal registro.

**Fuori da questo todo:** un tetto giornaliero che rifiuta le riprove a
mano. Prima servono due settimane di registro per sapere dove metterlo.

## Effetti fuori dal repo

- il registro dei gettoni, nuovo;
- dalla consegna, i frammenti in `summary/` scritti tutti con il modello
  scelto al punto 1.

## Verifica

- `make daily_report DAY=<oggi> --no-update` (o la stessa cosa da riga di
  comando): tutte le sezioni `done`, una riga per sezione nel registro, con
  il modello atteso;
- lo stesso giorno, rifatto due volte: i totali dei due giri differiscono
  di poco;
- le card nella pagina Day: stessi contenuti di prima, nessuna misura
  data per mancante che la card mostra;
- il costo fisso per giro (scrittura cache) piu' basso di prima, con il
  numero scritto qui sotto.

## Com'e' andata (15 dicembre)

Misurato dal registro nuovo, su 2026-12-15 (giorno) e sulla settimana del
2026-12-07, tutti i giri su `claude-sonnet-5` a sforzo `low`:

| sezione | prima (media dei transcript) | dopo (min-max) |
|---|---|---|
| Health | ~27k | 10,4-10,8k |
| Load | ~28k | 11,0-11,8k |
| Recovery | ~25k | 10,4-10,5k |
| Fitness | ~26k | 11,3-11,9k |
| Summary | ~19k | 16,2-16,5k |
| Training | ~39k | 34,3-35,8k |
| giorno intero | ~165k | ~95k |
| settimana (sei sezioni) | ~175k | ~81k |

Il costo fisso per giro (scrittura di cache) e' sceso da circa 10k a circa
1,5k per le card del corpo. La Training resta la piu' cara: legge il piano e
il suo frammento, tre passi.

Scelte fatte implementando:

- i fatti vanno **nel prompt**, non in un file per sezione: toglie anche il
  passo di lettura;
- il frammento vecchio **non** si sposta prima del giro: la card resterebbe
  bianca per il minuto in cui l'agente scrive, e oggi mostra il testo di
  prima;
- il prompt dice per esteso di scrivere il file con Write: al primo giro a
  sforzo basso la Fitness ha scritto il testo giusto come risposta e niente
  file. Dopo la correzione, 15 sezioni su 15 scritte in tre giri;
- `p_week` passa dallo stesso lanciatore (`refresh.run_claude`) e lascia la
  sua riga nel registro. Non e' stato fatto girare: riscriverebbe i piani.
- "chi ha lanciato" e' `timer` per ogni giro con `--moment`, anche a mano.

## Revert

```bash
git revert -m 1 $(git log main --merges --grep="^Merge branch 'todo_105'$" --format=%H -1)
```

Effetti fuori dal repo: il file `claude_tokens.jsonl` nella cartella dei dati
resta, e' innocuo: il codice vecchio non lo legge. I frammenti di
`summary/01.daily/2026-12-15/` e `summary/02.weekly/2026-12-07/` riscritti
dalla verifica, con Sonnet, restano quelli.

Dopo il revert, rifare il merge di `todo_105` non riporta le modifiche (git le
considera gia' unite): per riaverle serve il revert del revert.
