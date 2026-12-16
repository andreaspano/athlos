---
status: done
---

# Un passo solo: l'agente risponde, il file lo scrive Python

Dopo il todo 105 un giro costa circa 11k gettoni per una card del corpo,
16k il Summary, 35k la Training: circa 95k al giorno, 3,2 milioni al mese.
Circa l'80% sono **riletture della cache**, e vengono da un motivo solo:
ogni giro fa **2-3 passi** (chiamate al modello), e a ogni passo il modello
riceve di nuovo tutto il contesto. I passi ci sono perche' l'agente usa gli
strumenti:

- **Read del frammento vecchio**: lo strumento Write rifiuta di
  sovrascrivere un file che non ha letto;
- **Read del piano della settimana** (la Training, `_planned`);
- **Read dei frammenti degli altri** (il Summary);
- **Write** del frammento, e un ultimo passo per chiudere dopo lo strumento.

Questo todo toglie gli strumenti: **tutto quello che serve entra nel
prompt, l'agente risponde con il testo, e il file lo scrive Python**. Ogni
giro diventa un passo solo.

Atteso: circa 5-6k per una card del corpo, 12-15k la Training, circa
40-50k al giorno, 1,5-1,8 milioni al mese. Toglie anche il guasto visto il
15 dicembre (todo 105): la Fitness che scrive il testo giusto come risposta e
niente file. Con questo todo rispondere diventa il comportamento giusto.

## 1. Tutto nel prompt

- **I fatti** ci sono gia' (todo 105, `Section.facts`).
- **Il piano della settimana**, per la Training del giorno: `_planned` oggi
  mette il percorso del file e chiede di leggerlo; deve mettere il
  **contenuto**, fra due tag come i fatti. Le regole del todo 64 restano:
  niente piano, nessuna frase (ne' che c'e' ne' che manca).
- **I frammenti degli altri**, per il Summary (giorno e settimana): i
  quattro del corpo (`health`, `load`, `recovery`, `fitness`) e, per la
  settimana, quelli che `w7_summary` legge oggi. **Senza il recinto delle
  date** del todo 99: lo toglie Python con la stessa funzione che usa chi
  compone il report (`app`), cosi' l'agente non deve piu' saltarlo. **La
  Training del giorno non entra**: `07_summary` dice di non leggerla, e non
  dargliela e' il modo sicuro. Un frammento che manca non entra: il Summary
  oggi gia' non gira se un'altra sezione e' fallita in questo giro
  (`_run`).

## 2. Niente strumenti, il file lo scrive Python

- `run_claude` per i report lancia con `--tools ""` (nessuno strumento) e
  **senza** `--allowedTools`. `tools:` nel front matter degli agenti dei
  report diventa vuoto o sparisce: da verificare quale delle due il comando
  installato rispetta.
- Il testo e' il campo `result` della risposta JSON. `_write_section` lo
  scrive in `<sezione>.md` con `write_text` (atomica), poi il francobollo
  come oggi (`_stamp`).
- **I controlli che oggi fa `_unwritten` diventano controlli sul testo**: un
  testo vuoto e' un giro fallito e il frammento vecchio resta. Un testo che
  comincia con `## `, con un recinto di codice o con un preambolo evidente
  ("Here is the section") e' fallito anche lui: si scrive niente piuttosto
  che una card con la frase sbagliata in cima. Da tenere stretto, non
  ingegnoso: due o tre regole, scritte accanto al perche'.
- **La riga del voto** della Training (`verdict: ...`, todo 92) resta nella
  risposta, prima del testo: Python la scrive com'e', e `app._verdict` la
  toglie come oggi. Va controllata qui: una parola fuori dalle cinque vuol
  dire niente faccia, come in `app`.
- `_allowed_tools` e la sua spiegazione del doppio slash non servono piu' ai
  report. Restano dove servono a `p_week` (vedi sotto).

## 3. Le istruzioni degli agenti

- `_style.md`, "What you produce": niente piu' "Write it to the file the
  prompt names, with Write. Read the file first if it already exists". Al
  suo posto: **rispondi con il corpo della sezione e basta**, senza niente
  prima o dopo. "No preamble, no sign-off" c'e' gia' e diventa la regola che
  conta.
- `05_training`: "The prompt names the file of the week's plan" diventa "the
  prompt gives you the week's plan".
- `07_summary` e `w7_summary`: "read `health.md`, ..." diventa "they are in
  the prompt"; il paragrafo sul recinto delle date si toglie (non arriva
  piu'), quello su `training.md` resta come regola di soggetto.
- `VERDICT_LINE` in `refresh.py`: "Begin the file with" diventa "Begin your
  reply with".

## Fuori da questo todo

- **`p_week`**: scrive un file lungo con front matter e tabella, in una
  cartella di prova, con i suoi controlli (`weekplans.check`), e legge il
  blocco in `plan/` e la settimana prima. Si puo' portare alla stessa
  strada, ma e' un altro lavoro: qui resta com'e', con i suoi strumenti.
- Il modello e lo sforzo: restano quelli del todo 105.

## Effetti fuori dal repo

- i frammenti in `summary/` che la verifica riscrive.

## Verifica

- `make daily_report DAY=<oggi> --no-update` due volte: tutte le sezioni
  `done`, e nel registro (`make tokens`) **`turns` uguale a 1** per ogni
  sezione, con i gettoni scritti qui sotto contro quelli del todo 105;
- lo stesso per la settimana del lunedi' scorso
  (`training-weekly-report --week <lunedi>`);
- la pagina Day e la pagina Week: i testi come prima, in paragrafi, la
  faccia della Training c'e', nessuna frase di preambolo in cima;
- la Training di un giorno con piano e di uno senza: con il piano lo cita,
  senza non ne parla;
- un giro fallito di proposito (per esempio un `result` vuoto simulato in
  una prova a mano, non nel codice): la sezione e' `failed` e il frammento
  vecchio e' ancora li'.

## Fatto

- `tools:` **vuoto** e' la forma che il comando rispetta (provato il
  2026-12-16 su due agenti finti, `claude` 2.1.224): con `tools:` vuoto
  l'agente risponde «NOTOOLS», togliendo la chiave li ha tutti. Nel comando
  c'e' comunque `--tools ""`.
- Un giro costa 3,5-4k gettoni per una card del corpo, 3,3k il Summary, 10k
  la Training: il giorno intero 28,6k contro i circa 95k del todo 105. La
  settimana 26,5k contro i circa 81k. `turns` e' 1 per ogni sezione.
- Il verdetto della Training resta in cima al frammento anche per il Summary
  della settimana, come quando il file lo apriva l'agente: `w7_summary` ha
  una riga che dice cos'e'.

## Revert

```bash
git revert -m 1 $(git log main --merges --grep="^Merge branch 'todo_106'$" --format=%H -1)
```

Effetti fuori dal repo: i frammenti riscritti dalla verifica restano quelli
nuovi — il report del 2026-12-16 in `summary/01.daily/` e quello della
settimana del 2026-12-07 in `summary/02.weekly/`. Sono testi scritti dagli
stessi agenti sugli stessi dati, quindi il codice vecchio se li rilegge
senza accorgersene; per riavere i precedenti serve rifare quei due report.
Nel registro dei gettoni (`claude_tokens.jsonl`, fuori dal repo) restano le
righe dei giri di prova.

Dopo il revert, rifare il merge di `todo_106` non riporta le modifiche (git le
considera gia' unite): per riaverle serve il revert del revert.
