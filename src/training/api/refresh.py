"""Chi scrive i report: il tasto Refresh della Day (todo 41, riscritto dal 44
e dal 47), i due giri di cron e, dal todo 53, anche il report della
settimana.

Dal todo 44 il report non lo scrive piu' un agente solo: ogni sezione ha il
suo (`api/sections.py`) e scrive il proprio frammento nella cartella del
periodo — `summary/01.daily/<giorno>/`, `summary/02.weekly/<lunedi>/`. Qui
c'e' chi li lancia e chi ne tiene lo stato.

**Un ciclo solo per il giorno e per la settimana** (todo 53): cambiano le
sezioni, la cartella, i fatti e la voce, e sono tutte cose che stanno in
`sections.Report`. Due cicli quasi uguali che divergono nel tempo sono il
modo sicuro di avere due difetti diversi.

Gli agenti girano **in fila**, non insieme: a parita' di lavoro i gettoni
sono gli stessi, ma un giro che va storto si ferma invece di bruciare le
sessioni rimaste, e non si rischiano i limiti di frequenza. Un giro completo
sono otto agenti da circa un minuto l'uno.

Dal todo 47 a lanciare non e' piu' solo il tasto: le righe di cron
(`deploy/crontab`) fanno il giro del mattino e quello della sera, che non
sono uguali, e il lunedi e la domenica ci si attacca la settimana. Da li'
vengono tre cose che il tasto da solo non chiedeva:

- il **momento**, che e' la voce con cui Next e Summary parlano;
- il lock **su file**, perche' il guardiano in memoria vale dentro un solo
  processo e il giro di cron e' un processo diverso dall'API;
- l'esito dello **scaricamento** nello stato, perche' senza nessuno a
  guardare un login scaduto scriverebbe report su dati vecchi in silenzio.

I fatti si preparano **una volta sola** (in un file temporaneo): otto
letture vorrebbero dire otto sincronizzazioni del database e della salute.
Dal todo 105 gli agenti non aprono quel file: ognuno riceve nel prompt il
suo ritaglio (`Section.facts`), e ogni giro lascia il suo conto in
`TOKEN_LOG_FILENAME`.

**E dal todo 106 non aprono niente affatto**: girano senza strumenti, tutto
quello che serve sta nel prompt (i fatti, il piano della settimana, i
frammenti degli altri) e il frammento lo scrive questo modulo con quello che
l'agente risponde. Ogni giro e' cosi' **un passo solo** invece di due o tre,
e un passo in meno e' tutto il contesto riletto in meno.

Lo stato resta in memoria: se il server si riavvia torna `idle`. Lo stdin e'
chiuso, cosi' un login Garmin scaduto non si ferma ad aspettare una
password."""

import argparse
import contextlib
import fcntl
import json
import math
import os
import shutil
import subprocess
import tempfile
import threading
from collections.abc import Iterator
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from training.api.cache import invalidate
from training.api.plans import week_plan_path
from training.garmin.files import write_json, write_text
from training.api.sections import (
    DAILY,
    LOCAL_FROM,
    LOCAL_UNTIL,
    WEEKLY,
    Report,
    Section,
    moment_at,
    week_moment_at,
)

# Quanto si da' a un agente prima di considerarlo perso. Uno solo, non il
# giro intero: in fila otto agenti lenti farebbero piu' di un'ora.
TIMEOUT_SECONDS = 10 * 60
# Il tempo per scaricare i dati nuovi da Garmin, prima degli agenti.
UPDATE_TIMEOUT_SECONDS = 15 * 60
# Le righe finali dell'output tenute quando qualcosa fallisce.
MESSAGE_LINES = 5

# Le regole che valgono per tutte le sezioni (voce, numeri, fasce) stanno in
# un file solo invece che copiate in otto prompt: `--append-system-prompt-file`
# le attacca al prompt dell'agente. Provato il 2026-10-20 su un agente finto:
# con il flag risponde la parola del file, senza no.
STYLE_FILE = ".claude/agents/_style.md"

# **Lo sforzo di ogni giro di Claude** (todo 105), per i report e per i
# piani. Il modello sta invece nel front matter di ogni agente (`model:`),
# accanto alle istruzioni scritte per lui. Prima nessuno dei due era fissato
# e ogni giro prendeva il default del comando in quel momento: lo stesso
# agente girava su Opus, Sonnet o Fable, e scriveva 1k gettoni o 7k.
# Deciso da Andrea il 15 dicembre: Sonnet, sforzo basso. Un valore che il
# comando non conosce fa fallire il giro, e si vede: nessuna ricaduta sul
# default.
EFFORT = "low"

# **Il registro dei gettoni** (todo 105): una riga JSON per ogni giro di
# Claude, nella cartella dei dati accanto al lock (`LOCK_FILENAME`), non nel
# repo. Prima i gettoni si sapevano solo scavando nei transcript di
# `~/.claude/projects/`. Lo legge `print_tokens` (`make tokens`).
TOKEN_LOG_FILENAME = "claude_tokens.jsonl"

# Il token con cui gli agenti si autenticano (todo in corso): un token OAuth
# dell'abbonamento, generato con `claude setup-token` e messo in un file fuori
# dal repo. Prima ci si appoggiava al login di claude.ai su disco, che scade e
# lascia i giri di cron a secco senza dirlo; il token e' di lungo periodo e
# conta sugli stessi limiti dell'abbonamento, non a consumo. Il file e' una
# riga `export CLAUDE_CODE_OAUTH_TOKEN="..."`, cosi' lo si puo' anche fare
# `source` a mano; qui lo si legge e basta. Se il file non c'e' si torna al
# login come prima.
TOKEN_FILE = Path.home() / "adrive" / "tokens" / "anthropic_token"

_lock = threading.Lock()


def _oauth_token() -> str | None:
    """Il token di `TOKEN_FILE`, o niente se il file manca o non ha la riga."""
    try:
        text = TOKEN_FILE.read_text()
    except OSError:
        return None
    for line in text.splitlines():
        if "CLAUDE_CODE_OAUTH_TOKEN" in line and "=" in line:
            return line.split("=", 1)[1].strip().strip('"').strip("'") or None
    return None


def _agent_env() -> dict[str, str]:
    """L'ambiente con cui si lancia `claude`, per i report e per i piani.

    **Via `ANTHROPIC_API_KEY`.** `claude` quella chiave la preferisce al
    login e lo dice su stderr («takes precedence over your claude.ai
    login»): da cron e dal servizio non c'e', ma lanciando `make
    daily_report` da una sessione di Claude Code — che la mette — l'agente
    andrebbe a pescare da un credito a consumo invece che dall'abbonamento,
    e quando quello e' esaurito esce 1 con «Credit balance is too low».

    **Dentro il token dell'abbonamento** (vedi `TOKEN_FILE`): messo
    nell'ambiente, `claude` lo preferisce al login di claude.ai su disco.
    E' lo stesso abbonamento, quindi i costi non cambiano; cambia che il
    giro non dipende piu' da una sessione di login che scade. Senza file si
    va col login, come prima."""
    env = {name: value for name, value in os.environ.items() if name != "ANTHROPIC_API_KEY"}
    token = _oauth_token()
    if token:
        env["CLAUDE_CODE_OAUTH_TOKEN"] = token
    return env

# Il guardiano "un lavoro alla volta" di `_state` vale dentro **un processo
# solo**: l'API e il comando da terminale (quello che lanciano i timer del
# todo 47) sono processi diversi, e senza questo file partirebbero due
# `make update_activity` e due serie di agenti sugli stessi frammenti. Il
# lock sta nella cartella dei dati, accanto ad `activities.db`, e non si
# aspetta mai: chi lo trova occupato se ne va. Vale anche fra giorno e
# settimana: il giro del lunedi li fa uno dopo l'altro, non insieme.
LOCK_FILENAME = ".refresh.lock"


def run_claude(
    agent: str, options: list[str], prompt: str, repo_root: Path
) -> tuple[str | None, dict, str]:
    """Lancia un agente di Claude e rende l'eventuale problema, il conto del
    giro (il modello e i gettoni, da `--output-format json`, todo 105) e
    **quello che l'agente ha risposto**.

    E' l'unico posto che lancia `claude` per i report e per i piani
    (`weekplans`): lo sforzo (`EFFORT`), stdin chiuso, il timeout, l'ambiente
    dell'abbonamento. **Se il giro e' andato lo dice il chiamante**, che sa
    cosa doveva tornare: qui si sa solo com'e' uscito il comando.

    La risposta e' il campo `result` del JSON. Per i report (todo 106) **e'
    il testo della sezione**, e il file lo scrive Python; per `p_week`, che
    gli strumenti ce li ha ancora, e' quello che l'agente racconta di aver
    fatto, e non la guarda nessuno.

    Il conto viene anche dai giri falliti, se il comando ha fatto in tempo a
    darlo: un giro che spende e poi non scrive costa lo stesso."""
    claude = shutil.which("claude")
    if claude is None:
        return "The claude command is not on the PATH of the API.", {}, ""
    command = [
        claude, "-p", "--agent", agent,
        "--effort", EFFORT, "--output-format", "json",
        *options,
        "--", prompt,
    ]
    try:
        result = subprocess.run(
            command, cwd=repo_root, stdin=subprocess.DEVNULL, capture_output=True,
            text=True, timeout=TIMEOUT_SECONDS, env=_agent_env(),
        )
    except subprocess.TimeoutExpired:
        return f"{agent} did not finish in {TIMEOUT_SECONDS // 60} minutes.", {}, ""
    answer = _answer(result.stdout)
    usage = _usage(answer)
    said = answer.get("result") if isinstance(answer.get("result"), str) else ""
    if result.returncode != 0 or answer.get("is_error"):
        tail = "\n".join(said.strip().splitlines()[-MESSAGE_LINES:]) if said else _tail(result)
        return tail or f"{agent} exited with {result.returncode}.", usage, ""
    return None, usage, said


def _answer(stdout: str) -> dict:
    """La risposta JSON di `claude -p --output-format json`, o niente."""
    try:
        answer = json.loads(stdout)
    except ValueError:
        return {}
    return answer if isinstance(answer, dict) else {}


def _usage(answer: dict) -> dict:
    """Il conto di un giro: i quattro numeri di `usage` e i modelli che li
    hanno spesi, da `modelUsage`.

    I modelli sono piu' d'uno anche quando l'agente ne ha uno: `claude` usa
    un modello piccolo per i suoi lavori di contorno, e lo mette nella stessa
    lista. Quello dell'agente e' quello che ha speso di piu'."""
    if not answer:
        return {}
    usage = answer.get("usage") or {}
    models = answer.get("modelUsage") or {}
    spent = {
        name: sum(
            int(numbers.get(k) or 0)
            for k in ("inputTokens", "outputTokens", "cacheReadInputTokens",
                      "cacheCreationInputTokens")
        )
        for name, numbers in models.items()
        if isinstance(numbers, dict)
    }
    return {
        "model": max(spent, key=spent.get) if spent else None,
        "models": sorted(spent),
        "input": int(usage.get("input_tokens") or 0),
        "cache_write": int(usage.get("cache_creation_input_tokens") or 0),
        "cache_read": int(usage.get("cache_read_input_tokens") or 0),
        "output": int(usage.get("output_tokens") or 0),
        "turns": answer.get("num_turns"),
    }


def log_tokens(data_dir: Path, **row) -> None:
    """Una riga del registro dei gettoni (`TOKEN_LOG_FILENAME`).

    In coda al file, una riga per giro: due processi (l'API e un timer) non
    scrivono mai insieme perche' tengono lo stesso lock, e una riga sola
    scritta in un colpo non si mescola comunque. **Un registro che non si
    scrive non ferma il report**: il testo conta piu' del suo conto."""
    row = {"at": datetime.now().isoformat(timespec="seconds"), **row}
    try:
        path = Path(data_dir) / TOKEN_LOG_FILENAME
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row, default=str) + "\n")
    except OSError:
        return


def _slice(payload: dict, paths: tuple[str, ...]) -> dict:
    """La parte dei fatti che una sezione riceve (`Section.facts`).

    Un percorso e' una chiave, o due col punto in mezzo. **Una chiave che nei
    fatti di quel periodo non c'e' si lascia fuori**: e' una misura che manca
    anche alla pagina, e l'agente la tratta come tale. Che i nomi siano
    giusti lo dice la verifica del todo 105, non questa funzione."""
    out: dict = {}
    for path in paths:
        top, _, sub = path.partition(".")
        if top not in payload:
            continue
        if not sub:
            out[top] = payload[top]
            continue
        inner = payload[top]
        if isinstance(inner, dict) and sub in inner:
            out.setdefault(top, {})[sub] = inner[sub]
    return out


@contextlib.contextmanager
def _claim(data_dir: Path) -> Iterator[bool]:
    """Prende il lock dei lavori, se e' libero. Rende vero a chi l'ha preso e
    falso a chi l'ha trovato occupato; il file resta, e' il lock a sparire."""
    path = Path(data_dir) / LOCK_FILENAME
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = path.open("w")
    try:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            yield False
            return
        yield True
    finally:
        handle.close()


def _blank_section() -> dict:
    return {"status": "idle", "started": None, "finished": None, "message": None}


def _blank_state() -> dict:
    return {
        "status": "idle",
        "kind": DAILY.name,
        "day": None,
        "moment": None,
        "started": None,
        "finished": None,
        "message": None,
        "download": None,
        "sections": {section.key: _blank_section() for section in DAILY.run_order},
    }


_state: dict = _blank_state()


def status() -> dict:
    """Lo stato del lavoro, una copia: quello d'insieme e quello di ogni
    sezione."""
    with _lock:
        copy = dict(_state)
        copy["sections"] = {key: dict(value) for key, value in _state["sections"].items()}
        return copy


def start(
    subject: date,
    repo_root: Path,
    summary_dir: Path,
    data_dir: Path,
    keys: tuple[str, ...] | None = None,
    kind: Report = DAILY,
) -> dict:
    """Lancia il lavoro per `subject` — un giorno, o il lunedi di una
    settimana — se non ce n'e' gia' uno in corso. Rende lo stato: quello
    nuovo, o quello del lavoro che sta gia' girando.

    `keys` sono le sezioni da rifare, nell'ordine di `kind.run_order`; senza,
    si rifanno tutte: il tasto della pagina vuol dire "rifai tutto" a
    qualunque ora, e i sottoinsiemi dei giri li scelgono i timer."""
    sections = [s for s in kind.run_order if keys is None or s.key in keys]
    with _lock:
        if _state["status"] == "running":
            copy = dict(_state)
            copy["sections"] = {k: dict(v) for k, v in _state["sections"].items()}
            return copy
        now = datetime.now()
        # Prima di sovrascriverlo: serve a sapere se le sezioni che ci sono
        # gia' parlano dello stesso tipo di report.
        was = _state["kind"]
        _state.update(
            status="running",
            kind=kind.name,
            day=subject,
            moment=_moment_of(kind, subject, now),
            started=now,
            finished=None,
            message=None,
            download=None,
        )
        # Le sezioni sono quelle del report che si sta scrivendo: dopo un
        # giro settimanale lo stato non deve raccontare le chiavi del
        # giorno. Quelle che non si rifanno restano com'erano: lo stato dice
        # quello che e' successo l'ultima volta, non una bugia.
        #
        # **Qui non si azzera niente.** Le sezioni che si rifanno le azzera
        # `_run`, dopo aver preso il lock: azzerarle adesso vuol dire perdere
        # il resoconto del giro precedente anche quando questo giro non parte
        # affatto, perche' il lock e' di un altro processo. Un 'load' fallito
        # col suo messaggio diventava sei sezioni 'idle' senza che nessun
        # agente avesse girato.
        known = _state["sections"] if was == kind.name else {}
        _state["sections"] = {
            s.key: known.get(s.key, _blank_section()) for s in kind.run_order
        }
        started = _state["started"]
    thread = threading.Thread(
        target=_run,
        args=(kind, subject, started, repo_root, summary_dir, data_dir, tuple(sections)),
        kwargs={"by": "button"},
        daemon=True,
    )
    thread.start()
    return status()


def _moment_of(kind: Report, subject: date, when: datetime) -> str:
    """Il momento di default: per il giorno lo da' l'orologio, per la
    settimana il fatto che sia finita o no."""
    if kind is WEEKLY:
        return week_moment_at(subject, when.date())
    return moment_at(when)


def _set(key: str, **fields) -> None:
    with _lock:
        _state["sections"][key].update(**fields)


def _run(
    kind: Report,
    subject: date,
    started: datetime,
    repo_root: Path,
    summary_dir: Path,
    data_dir: Path,
    sections: tuple[Section, ...],
    update: bool = True,
    moment: str | None = None,
    by: str = "hand",
) -> dict | None:
    """Il lavoro vero: i dati, i fatti del periodo, gli agenti in fila.

    Rende `None` senza fare niente se un altro lavoro sta gia' girando, qui o
    in un altro processo. Altrimenti rende il **resoconto di questo giro**:
    `message`, `download` e com'e' finita ogni sezione che ha girato.

    Il resoconto e' il valore di ritorno e non lo stato globale, perche' lo
    stato globale ne tiene uno solo — l'ultimo — mentre `backfill` ne legge
    uno per periodo: le sezioni del periodo prima venivano contate come
    scritte in quello dopo.

    Qualunque guasto lascia comunque uno stato terminale (vedi il `finally`):
    lo stato e' l'unico modo che ha la pagina di sapere com'e' andata, e un
    `OSError` da `subprocess`, dalla scrittura dei fatti o da `mkdir` lo
    lasciava a 'running' per sempre, con ogni Refresh successivo rifiutato
    dal guardiano di `start()` fino al riavvio dell'API.

    `by` e' chi ha lanciato il giro — `timer`, `button`, `backfill` o
    `hand` — e finisce solo nel registro dei gettoni (todo 105): i picchi di
    dicembre erano riprove a mano, e niente lo diceva.

    Il momento e' la voce con cui Next e Summary parlano, non chi gira: di
    suo lo decide `_moment_of`, e lo si puo' imporre per riscrivere una
    sezione con la voce dell'altro giro.

    **La settimana non scarica mai** (todo 53): gira in coda al giro del
    giorno, che ha appena chiamato Garmin, e un secondo scaricamento sarebbe
    solo un'altra occasione di fallire."""
    moment = moment or _moment_of(kind, subject, started)
    update = update and kind.downloads
    # Lo stato deve avere le voci di **questo** report: `start()` le ha gia'
    # messe, ma il comando da terminale chiama `_run` direttamente e senza
    # questo troverebbe le chiavi dell'altro tipo (il primo giro settimanale
    # e' morto cosi', su `KeyError: 'summary_end'`).
    with _lock:
        if _state["kind"] != kind.name:
            _state["kind"] = kind.name
            _state["sections"] = {s.key: _blank_section() for s in kind.run_order}
        else:
            for section in kind.run_order:
                _state["sections"].setdefault(section.key, _blank_section())
    failed: list[str] = []
    message = None
    download = None
    results: dict[str, dict] = {}
    # Se si muore prima di decidere, e' un guasto.
    outcome = "failed"
    claimed = False
    try:
        with _claim(data_dir) as mine:
            if not mine:
                message = "Another refresh is already running."
                return None
            claimed = True
            # Il lock e' nostro: da qui le sezioni che si rifanno ripartono
            # da zero (vedi `start()`).
            with _lock:
                for section in sections:
                    _state["sections"][section.key] = _blank_section()
            with tempfile.TemporaryDirectory() as tmp:
                facts = Path(tmp) / f"{kind.name}-{subject.isoformat()}.json"
                ok, problem, download = _prepare(
                    kind, subject, repo_root, data_dir, facts, update
                )
                with _lock:
                    _state["download"] = download
                if not ok:
                    message = problem
                else:
                    # Una volta per giro, non una per sezione: e' lo stesso
                    # file di fatti per tutte (todo 99).
                    data_as_of = _data_as_of(facts)
                    folder = Path(summary_dir) / kind.folder / subject.isoformat()
                    folder.mkdir(parents=True, exist_ok=True)
                    # Il piano della settimana (todo 14) lo leggono **due**
                    # sezioni, e per due date diverse: Next, che prescrive la
                    # seduta del giorno dopo, e Training del giorno (todo
                    # 64), che giudica quella di oggi. Il percorso lo sceglie
                    # `_prompt` sezione per sezione: la stessa data per
                    # entrambe sarebbe sbagliata per una delle due, e la sera
                    # i due giorni cadono perfino in settimane diverse.
                    # Niente file, nessuna frase nel prompt: un piano che non
                    # c'e' non deve diventare un'istruzione da inventare.
                    for section in sections:
                        # Chi legge i frammenti degli altri (il Summary) non
                        # gira se in questo giro qualcuno e' fallito: dei
                        # suoi leggerebbe il testo del giro prima e
                        # mescolerebbe due giorni in un verdetto, dichiarando
                        # 'done'. Meglio nessun Summary nuovo che uno falso.
                        if section.reads_fragments and failed:
                            problem = (
                                "not run: " + ", ".join(failed) + " failed in this run"
                            )
                            _set(
                                section.key, status="failed", started=None,
                                finished=datetime.now(), message=problem,
                            )
                            results[section.key] = {"status": "failed", "message": problem}
                            failed.append(section.key)
                            continue
                        began = datetime.now()
                        _set(
                            section.key, status="running", started=began,
                            finished=None, message=None,
                        )
                        good, problem = _write_section(
                            kind, section, subject, moment, repo_root, facts, folder,
                            Path(summary_dir), Path(data_dir), by,
                        )
                        # Il francobollo va sul testo appena scritto, dopo
                        # che `_write_section` l'ha scritto (todo 99): su un
                        # frammento fallito resta quello del giro che l'aveva
                        # scritto, che e' la verita' — quel testo viene da
                        # quei dati.
                        if good:
                            _stamp(folder / f"{section.key}.md", data_as_of, began)
                        _set(
                            section.key,
                            status="done" if good else "failed",
                            finished=datetime.now(),
                            message=problem,
                        )
                        results[section.key] = {
                            "status": "done" if good else "failed",
                            "message": problem,
                        }
                        if not good:
                            failed.append(section.key)
        if failed and not message:
            message = "These sections kept their previous text: " + ", ".join(failed)
        outcome = "failed" if (failed or message) else "done"
        return {"message": message, "download": download, "sections": results}
    except BaseException as exc:
        message = f"The run stopped: {type(exc).__name__}: {exc}"
        raise
    finally:
        # Anche il giro che non e' partito ha il suo stato terminale: lo dice
        # il messaggio, non il silenzio.
        if claimed or message:
            with _lock:
                _state.update(status=outcome, finished=datetime.now(), message=message)


def _data_as_of(facts: Path) -> str | None:
    """Fin dove arrivavano i dati con cui questo giro ha scritto.

    E' `health_data_up_to` dei fatti del giorno — l'ultima data che ha un
    sonno o una frequenza a riposo, cioe' le due cose che l'orologio porta
    al risveglio (`daily_data.build_daily_data`). I fatti della settimana
    non ce l'hanno, e allora non c'e': il campo e' facoltativo e la
    settimana non scarica niente di suo (todo 53).

    Si legge una volta per giro e non una per sezione: e' lo stesso file per
    tutte, e aprirlo sei volte sarebbe sei volte lo stesso JSON."""
    try:
        payload = json.loads(facts.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    value = payload.get("health_data_up_to")
    return value if isinstance(value, str) else None


def _stamp(fragment: Path, data_as_of: str | None, written_at: datetime) -> None:
    """Mette in cima al frammento il front matter del todo 99: da quali dati
    e' stato scritto, e quando.

    **Lo mette l'orchestratore, non chi scrive il testo.** Sono due fatti che
    il modello non conosce — la data dei dati sta nei fatti e l'ora e'
    quella del giro — e chiederglieli nel prompt vorrebbe dire fidarsi di un
    modello da otto miliardi di parametri per la riga che serve ad
    accorgersi che il modello ha sbagliato.

    **E non sostituisce l'`mtime`**, lo mette al riparo: `written_at` lo
    ricava oggi `app._fragment_sections` dall'`mtime` del file, che e' giusto
    finche' nessuno copia la cartella. Un `cp -r` di backup la riscrive tutta
    e fa sembrare scritti adesso dei testi di settembre.

    Il recinto e' quello delle settimane di `summary/05.plan/`, e il
    `verdict:` dell'agente (todo 92) resta dov'era, sotto: chi legge toglie
    prima il recinto e poi il verdetto, e i frammenti scritti prima — che il
    recinto non ce l'hanno — si leggono come sempre."""
    try:
        body = fragment.read_text(encoding="utf-8")
    except OSError:
        return
    lines = ["---"]
    if data_as_of:
        lines.append(f"data_as_of: {data_as_of}")
    lines.append(f"written_at: {written_at.isoformat(timespec='seconds')}")
    lines.append("---")
    try:
        write_text(fragment, "\n".join(lines) + "\n" + body)
    except OSError:
        # Il testo c'e' ed e' quello che conta: un frammento senza francobollo
        # si legge come quelli di prima del todo 99.
        return


def _jsonable(value):
    """Lo stesso valore con i `NaN` e gli infiniti al posto giusto, cioe'
    `null`.

    `json.dumps` li scrive nudi (`NaN`), che non e' JSON: un parser severo si
    ferma li', e questo file lo leggono gli agenti. Su quaranta giorni e
    dieci settimane dell'archivio ce n'erano otto e sei."""
    if isinstance(value, dict):
        return {k: _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def _facts(kind: Report, subject: date, data_dir: Path) -> dict:
    """I fatti del periodo, gli stessi che riceve la pagina."""
    if kind is WEEKLY:
        from training.api.weekly import weekly_payload

        return weekly_payload(subject, data_dir)
    from training.api.daily import daily_payload

    return daily_payload(subject, data_dir)


def _prepare(
    kind: Report,
    subject: date,
    repo_root: Path,
    data_dir: Path,
    facts: Path,
    update: bool = True,
) -> tuple[bool, str | None, dict | None]:
    """Scarica i dati nuovi e scrive i fatti del periodo in `facts`. Rende se
    si puo' andare avanti, l'eventuale motivo per cui no, e com'e' andato lo
    scaricamento.

    `update_activity` chiama Garmin: se fallisce (niente rete, login scaduto)
    non ci si ferma, si va avanti con i dati locali. **Ma lo si dice**: da
    quando a lanciare sono i timer (todo 47) non c'e' nessuno a guardare, e
    un login scaduto farebbe scrivere report su dati di tre giorni fa senza
    che niente lo segnali. L'esito finisce in `download`, e da li' nello
    stato che la pagina mostra. Con `update` falso non si chiama affatto: si
    riscrive il testo sui dati che ci sono gia'.

    I fatti sono quelli di `api/daily.daily_payload` e
    `api/weekly.weekly_payload`, cioe' **gli stessi che riceve la pagina**,
    non quelli di `make daily_data`: quel JSON non ha il blocco `fitness`, e
    l'agente di Fitness scriveva che i punteggi non c'erano mentre la card
    accanto li mostrava."""
    download = None
    if update:
        try:
            done = subprocess.run(
                ["make", "update_activity"],
                cwd=repo_root, stdin=subprocess.DEVNULL, capture_output=True,
                text=True, timeout=UPDATE_TIMEOUT_SECONDS, check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            download = {"ok": False, "message": f"The download could not run: {exc}"}
        else:
            download = {"ok": done.returncode == 0, "message": None}
            if done.returncode != 0:
                download["message"] = (
                    _tail(done) or f"make update_activity exited with {done.returncode}."
                )
        # I file sono cambiati sotto la cache: senza questo i fatti sarebbero
        # quelli di prima dello scaricamento.
        invalidate(data_dir)
    try:
        payload = _facts(kind, subject, data_dir)
    except Exception as exc:  # noqa: BLE001 - qualunque cosa, il lavoro si ferma qui
        return False, f"The facts could not be built: {exc}", download
    # Atomica come ogni altra scrittura: questo file lo apre un sottoprocesso
    # `claude` subito dopo, ed era l'unico JSON del progetto scritto dritto
    # sul posto.
    write_json(facts, _jsonable(payload))
    return True, None, download


def _planned(
    kind: Report,
    section: Section,
    subject: date,
    summary_dir: Path | None,
) -> str:
    """La frase che mette il piano della settimana nel prompt, vuota per le
    sezioni che non lo leggono e per i giorni che non ne hanno uno.

    **La legge una sezione sola: il Training del giorno** (todo 64). Giudica
    la seduta di oggi, e senza il piano giudicava solo contro le sedute
    passate — da cui verdetti come «nothing was planned» (vero del file
    dell'orologio) su un giorno che un piano ce l'aveva, e nove chilometri
    lodati dove ne erano previsti cinque.

    Erano due: anche Next lo leggeva, come punto di partenza di quello che
    prescriveva, e per una data diversa — la sera, il giorno dopo. Da cui il
    percorso calcolato qui, sezione per sezione, e non una volta per tutte in
    `_run`. Next non c'e' piu', ne' nel giorno (todo 66) ne' nella settimana
    (todo 69), e **nessuno prescrive piu' niente**: il piano si segue come e'
    scritto.

    Le altre sezioni il piano non lo vedono: Health, Recovery, Load e Fitness
    raccontano dei numeri, e quello che era previsto non li cambia. Il
    Training della settimana resta fuori: li' il confronto e' con la forma
    dei sette giorni, un'altra domanda.

    Un piano che non c'e' rende la stringa vuota, e il prompt torna quello di
    sempre: all'agente non si dice ne' che un piano esiste ne' che non esiste.
    Dirgli "per questo giorno non c'era un piano" sarebbe peggio di tacere —
    e' la frase che sul 27 ottobre ha sviato il verdetto. Vale anche per un
    file che non si riesce a leggere: e' un piano che per l'agente non c'e'.

    **Nel prompt ci va il contenuto** (todo 106), fra due tag come i fatti, e
    non piu' il percorso con l'ordine di aprirlo. Quel Read era un passo di
    modello in piu', cioe' tutto il contesto della Training ricevuto due
    volte, per un file che Python ha gia' sottomano."""
    if summary_dir is None:
        return ""
    if not section.reads_plan:
        return ""
    plan = week_plan_path(summary_dir, subject)
    if plan is None:
        return ""
    try:
        text = plan.read_text(encoding="utf-8").strip()
    except OSError:
        return ""
    if not text:
        return ""
    return (
        f"The plan for the week is below, between <plan> tags: the session it lists for "
        f"{subject.isoformat()} is what this one was meant to be. Judge the session "
        f"against it as well as against the past ones.\n\n"
        f"<plan>\n{text}\n</plan>\n\n"
    )


# La riga del voto, che la Training scrive in cima al suo frammento (todo
# 92): da li' la toglie `_verdict` in `api/app.py`, e diventa la faccia nella
# cornice della card.
#
# **Sta nel prompt e non solo nel file dell'agente** perche' `_style.md` —
# che l'orchestratore attacca *dopo* il file dell'agente — dice "solo il
# corpo, nessun preambolo", e quella riga sembra un preambolo. Provato: col
# solo file dell'agente il frammento tornava senza. Il prompt e' l'ultima
# cosa che l'agente legge ed e' la piu' specifica, e chiedere qui una cosa
# che qui si toglie tiene le due meta' nello stesso posto.
VERDICT_LINE = (
    "Begin your reply with one line, `verdict: ` and one of terrible, low, medium, high, "
    "perfect, then a blank line, then your text. That line is not part of the body: it is "
    "taken off when the report is composed, and becomes the face on your card. Your agent "
    "file says how to choose the word. "
)


def _fragments(kind: Report, section: Section, folder: Path) -> str:
    """I frammenti che `section` riceve nel prompt (todo 106), ognuno fra due
    tag col nome della sua sezione.

    Li legge il Summary, del giorno e della settimana, e quali sono lo dice
    il registro (`Section.fragments`): quelli del corpo per il giorno, anche
    la Training per la settimana. Prima il prompt dava la cartella e l'agente
    apriva i file con Read — quattro o cinque passi di modello, cioe' il
    contesto intero riletto a ogni file.

    **Il francobollo del todo 99 lo toglie qui**, con la stessa funzione di
    chi compone il report (`app._stamp`): sono due date messe dal programma,
    non parte della sezione, e finora l'agente aveva l'ordine di saltarle da
    solo. Un ordine che non si puo' sbagliare e' meglio di uno da rispettare.

    **Un frammento che manca o e' vuoto non entra**, e non si dice che manca:
    il Summary non gira affatto se una sezione di questo giro e' fallita
    (`_run`), quindi qui i buchi sono sezioni di un giro che non c'e' stato —
    e un elenco di assenze diventerebbe il soggetto del verdetto.

    Il verdetto della Training (todo 92) resta in cima al suo frammento: alla
    settimana arriva come arrivava quando il file lo apriva l'agente."""
    # Importato qui e non in testa: `app` importa questo modulo, e in testa
    # sarebbe un giro chiuso. Quando si arriva a chiamarla, `app` e' gia'
    # caricato (l'API) oppure si carica adesso (il comando da terminale).
    from training.api.app import _stamp as _strip_stamp

    blocks = []
    for key in section.fragments:
        other = kind.by_key[key]
        try:
            body = (folder / f"{key}.md").read_text(encoding="utf-8").strip()
        except OSError:
            continue
        _, body = _strip_stamp(body)
        body = body.strip()
        if not body:
            continue
        blocks.append(f'<section name="{other.title}">\n{body}\n</section>')
    return "\n\n".join(blocks)


def _prompt(
    kind: Report,
    section: Section,
    subject: date,
    moment: str,
    facts: dict,
    folder: Path,
    summary_dir: Path | None = None,
    fragments: str = "",
) -> str:
    """Il prompt di una sezione: il periodo, la voce del giro, **i suoi
    fatti** o i frammenti degli altri, e il piano della settimana se lo
    legge.

    **I fatti stanno nel prompt** (todo 105), ritagliati da `Section.facts`.
    Prima il prompt dava il percorso del file intero e l'agente lo leggeva
    con Read: un passo in piu', e tutto il periodo per ogni sezione. I file
    degli agenti continuano a dire "the facts file": e' lo stesso JSON, solo
    la sua parte. Chi legge i frammenti (il Summary) i fatti non li riceve
    affatto: il suo soggetto sono le sezioni, e nel prompt ci sono quelle.

    **E l'agente risponde, non scrive** (todo 106): il file lo scrive Python
    con quello che torna (`_write_section`). Dire "scrivi nel file con Write"
    costava due passi — il Read del frammento vecchio che Write pretende, e
    un ultimo giro per chiudere dopo lo strumento — e a sforzo basso capitava
    (15 dicembre, Fitness) che l'agente rispondesse il testo giusto e non
    scrivesse niente: un giro fallito con il testo buttato. Adesso rispondere
    **e'** il comportamento giusto.

    Il percorso del file resta nel prompt, come una cosa che l'agente sa e
    non deve fare: e' il suo frammento, e sapere come si chiama aiuta a non
    scrivere un titolo."""
    where = (
        "Reply with the body of the section (no `## ` heading) and nothing else: your reply "
        f"is the text, and the program writes it to {folder / f'{section.key}.md'} for you. "
        "You have no tools and nothing to open."
    )
    if section.writes_verdict:
        where = VERDICT_LINE + where
    # Il piano in coda al prompt e non in mezzo alla prima frase: adesso e'
    # un blocco fra due tag come i fatti, non una frase.
    planned = _planned(kind, section, subject, summary_dir)
    when = kind.moment_lines[moment]
    period = kind.period(subject)
    if section.reads_fragments:
        return (
            f"Write the {section.title} part of the {kind.what} for {period}. "
            f"{when} "
            "The other sections are already written, and they are below, each between "
            f"<section> tags: they are your input. {where}\n\n"
            f"{fragments}"
        )
    return (
        f"Write the {section.title} section of the {kind.what} for {period}. "
        f"{when} "
        f"{where}\n\n"
        "Your part of the facts file is below, as JSON: it is everything you need about the "
        "numbers, so do not look for another facts file.\n\n"
        f"<facts>\n{json.dumps(facts, ensure_ascii=False, separators=(',', ':'))}\n</facts>"
        f"\n\n{planned}"
    ).rstrip() + "\n"


def _write_local_section(
    section: Section,
    subject: date,
    repo_root: Path,
    folder: Path,
    summary_dir: Path,
    data_dir: Path,
) -> tuple[bool, str | None]:
    """Il frammento scritto **dal modello di casa**, in pezzi: un paragrafo
    per misura e uno in cima che li apre, cuciti da Python.

    I fatti e il piano della settimana si prendono con le stesse due chiamate
    dell'endpoint della pagina Test (`app.get_local_section`), che e' il
    percorso provato da settimane. **Non si rilegge il JSON temporaneo** che
    `_prepare` scrive per l'agente di Claude: la' ci passa `_jsonable`, quindi
    le date diventano stringhe, e il ritaglio della soglia una data se
    l'aspetta.

    **Se ollama non risponde la sezione fallisce, e si vede.** Nessuna
    ricaduta su Claude: `_cli` esce 1 per qualunque sezione non `done` e il
    timer ha `OnFailure=athlos-alert@`, quindi la notifica parte e la card di
    quel giorno resta vuota. Una ricaduta silenziosa darebbe un report
    completo in cui non si sa chi ha scritto cosa, che e' peggio di una card
    che manca.

    La forma e' quella che la spezzata produce: cinque-sette paragrafi, il
    verdetto in cima. Non si attaccano in un blocco — l'ordine e il numero li
    decide Python, ed e' il punto di tutta questa strada."""
    # Importati qui e non in testa: il modulo lo carica anche il CLI del
    # backfill, e `ollama` si tira dietro la macchina delle sezioni spezzate.
    from training.api import ollama
    from training.api.daily import daily_payload
    from training.api.plans import load_week_plan

    try:
        wanted = ollama.SECTIONS[section.local]
    except KeyError:
        return False, f"No local section {section.local!r} for {section.key}."
    try:
        payload = daily_payload(subject, data_dir)
        # Il piano della settimana lo guarda la Load; le altre tre lo
        # ignorano. Un giorno fuori da un blocco rende `None`, che e' il caso
        # normale e non un guasto.
        week = load_week_plan(summary_dir, subject)
        text, model = ollama.section_text(wanted, subject, payload, repo_root, week)
    except ollama.OllamaError as exc:
        return False, f"The local model did not write {section.key}: {exc}"
    except OSError as exc:
        return False, f"Could not write {section.key} with the local model: {exc}"
    fragment = folder / f"{section.key}.md"
    body = text.strip()
    if not body:
        return False, f"{model} wrote {fragment.name} empty."
    try:
        write_text(fragment, body + "\n")
    except OSError as exc:
        return False, f"Could not write {fragment.name}: {exc}"
    return True, f"written by {model}"


def _write_section(
    kind: Report,
    section: Section,
    subject: date,
    moment: str,
    repo_root: Path,
    facts: Path,
    folder: Path,
    summary_dir: Path,
    data_dir: Path,
    by: str = "hand",
) -> tuple[bool, str | None]:
    """Il frammento di una sezione, scritto da chi lo scrive, e com'e' andata.

    **Due scrittori, e la sezione dice qual e' il suo.** Le quattro card del
    corpo del giorno — Health, Load, Recovery e Fitness — fra `LOCAL_FROM`
    e `LOCAL_UNTIL` le scrive il modello di casa (`section.local`); tutto il
    resto, e tutti i giorni fuori da quella finestra, un agente di Claude.

    La data non e' un dettaglio: `backfill_reports` rifa' giorni passati, e
    senza il confronto riscriverebbe con llama le card che Claude ha scritto
    in ottobre. Il perche' per esteso sta accanto a `LOCAL_FROM`."""
    if section.local and LOCAL_FROM <= subject < LOCAL_UNTIL:
        return _write_local_section(section, subject, repo_root, folder, summary_dir, data_dir)
    try:
        payload = json.loads(facts.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return False, f"The facts could not be read: {exc}"
    problem, usage, said = run_claude(
        section.agent,
        [
            "--append-system-prompt-file", str(repo_root / STYLE_FILE),
            # **Nessuno strumento** (todo 106): l'agente risponde e basta. Con
            # gli strumenti ogni giro faceva due o tre passi — il Read del
            # frammento vecchio che Write pretende, il Read del piano o dei
            # frammenti degli altri, e un ultimo passo per chiudere — e a ogni
            # passo il modello si rileggeva tutto il contesto: circa l'80% dei
            # gettoni di un giro erano riletture della cache. `--tools ""`
            # spegne tutto il set (`""` e' proprio il modo che il comando
            # documenta), e il front matter degli agenti dei report ha `tools:`
            # vuoto, che e' la forma che il comando rispetta: togliere la
            # chiave invece li ridarebbe tutti.
            "--tools", "",
        ],
        _prompt(kind, section, subject, moment, _slice(payload, section.facts), folder,
                summary_dir, _fragments(kind, section, folder)),
        repo_root,
    )
    if problem is None:
        problem = _rejected(section, said)
    if problem is None:
        try:
            write_text(folder / f"{section.key}.md", said.strip() + "\n")
        except OSError as exc:
            problem = f"Could not write {section.key}.md: {exc}"
    log_tokens(
        data_dir, report=kind.name, period=subject.isoformat(), section=section.key,
        agent=section.agent, moment=moment, by=by, ok=problem is None, message=problem,
        **usage,
    )
    return problem is None, problem


# Un preambolo si riconosce dalla prima riga: "Here is the section", "Here's
# the Health section". Due parole e non una frase intera, perche' il seguito
# cambia ogni volta e il principio no.
_PREAMBLE = ("here is", "here's", "here are")


def _rejected(section: Section, said: str) -> str | None:
    """Perche' la risposta dell'agente non si scrive, o niente.

    Dal todo 106 il frammento lo scrive Python, quindi non c'e' piu' un file
    da controllare: i controlli che erano su quello (`_unwritten`: scritto
    adesso, non vuoto) diventano controlli sul testo, e **si scrive niente
    piuttosto che una card con la frase sbagliata in cima**. Il frammento
    vecchio resta dov'e', che e' quello che succedeva quando l'agente non
    scriveva.

    Poche regole, tenute strette: niente testo, un titolo o un recinto di
    codice al posto del corpo, un preambolo. Tutte e tre sono cose che si
    vedono in cima alla card e che chi compone il report non toglie —
    `_style.md` le vieta gia', e questo e' il controllo che quel divieto sia
    stato rispettato. Niente di piu' ingegnoso: un controllo sul contenuto
    del testo diventerebbe un secondo redattore, e sbaglierebbe."""
    body = said.strip()
    if not body:
        return f"{section.agent} replied with nothing."
    # Il voto della Training sta davanti al corpo (todo 92) e si toglie prima
    # di guardare com'e' fatto il corpo. **La parola si controlla qui** con la
    # stessa regola di chi compone il report: una delle cinque o niente faccia,
    # e una card senza faccia e' un pezzo di questa sezione che manca.
    if section.writes_verdict:
        # Importato qui per il giro chiuso, come in `_fragments`.
        from training.api.app import _verdict

        word, body = _verdict(body)
        if word is None:
            return f"{section.agent} did not begin with a `verdict:` line of the five words."
        if not body:
            return f"{section.agent} replied with a verdict and no text."
    first = body.splitlines()[0].strip().lower()
    if body.startswith("#"):
        return f"{section.agent} replied with a heading instead of the body."
    if body.startswith("```"):
        return f"{section.agent} replied inside a code fence."
    if first.startswith(_PREAMBLE):
        return f"{section.agent} replied with a preamble: {first[:60]!r}."
    return None


def _tail(result: subprocess.CompletedProcess) -> str:
    """Le ultime righe di quello che ha detto il processo, per il messaggio
    d'errore.

    **Lo stdout per primo**, e prima guardava stderr. `claude` su stderr mette
    gli avvisi — quello sui connettori di claude.ai, che compare sempre quando
    c'e' una chiave d'ambiente — e l'errore che conta su stdout: «Credit
    balance is too low» restava nascosto dietro un avviso che non c'entrava
    niente, e per un giro il guasto e' sembrato un problema di connettori.
    Qui si chiama solo quando l'uscita non e' zero, quindi su stdout c'e' un
    errore e non il lavoro fatto."""
    lines = (result.stdout.strip() or result.stderr.strip()).splitlines()
    return "\n".join(lines[-MESSAGE_LINES:])


def _verdict_keys(kind: Report) -> tuple[str, ...]:
    """Le sezioni che leggono i frammenti degli altri invece dei numeri.

    Oggi e' il Summary, per il giorno e per la settimana, e si ricava dal
    registro invece di battere "summary" qui: il giorno in cui i verdetti
    tornano due (lo sono stati fino al todo 66) questa funzione li trova
    tutti e due da sola."""
    return tuple(s.key for s in kind.run_order if s.reads_fragments)


def section_keys(
    name: str | None, moment: str | None = None, kind: Report = DAILY
) -> tuple[str, ...] | None:
    """Le chiavi da rifare: una sola col nome di una sezione **piu' i
    verdetti**, quelle del giro con un momento, tutte senza niente. Alza
    `KeyError` su un nome che non esiste.

    Il nome di una sezione vince sul momento: chiedere una sezione sola e'
    piu' preciso di chiedere un giro.

    **Una sezione sola non e' mai sola** (todo 99). Chiedere una card
    riscarica i dati di tutti (`_prepare`) e riscrive il testo di una: le
    altre restano a parlare dei dati di prima, e la peggiore e' il Summary,
    che di suo non ha numeri e legge soltanto i frammenti degli altri. Il 23
    novembre 2026 il tasto della card Health ha rifatto `health.md` alle
    09:21 e lasciato un Summary delle 08:16 che quella Health la citava: due
    verita' nella stessa cartella, e quella in cima sbagliata.
    Chi chiede una card si ritrova quindi anche i verdetti, che
    `run_order` mette gia' in coda.

    **Il momento no.** I giri dei timer sono insiemi decisi a mano (todo 66:
    la mattina il corpo, la sera la seduta) e ognuno porta gia' i verdetti
    che gli spettano: aggiungerli qui vorrebbe dire scrivere il Summary
    anche la sera, che e' esattamente la sovrapposizione che il todo 66 ha
    tolto.

    **E chi chiede un verdetto resta solo**: domandare il Summary vuol dire
    il Summary, non le quattro card sotto."""
    if name is not None:
        asked = kind.by_key[name]
        if asked.reads_fragments:
            return (asked.key,)
        return (asked.key, *_verdict_keys(kind))
    if moment is not None:
        return kind.moments[moment]
    return None


def _written(folder: Path, key: str, kind: Report = DAILY) -> bool:
    """Vero se la sezione ha gia' un testo, **anche sotto un nome vecchio**.

    I nomi vecchi stanno nel registro (`Report.old_fragments`) e li conosce
    anche chi compone il report (`app._fragment_path`). Qui non li guardava
    nessuno, e il backfill rifaceva il Summary di ogni periodo che l'aveva
    solo come `summary_evening.md` o `summary_end.md`: sul disco sono 89
    giorni e 13 settimane, cioe' un centinaio di sessioni di agente spese per
    riscrivere un testo che c'era."""
    names = (key, *kind.old_fragments.get(key, ()))
    return any(
        (path := folder / f"{name}.md").exists() and path.stat().st_size > 0
        for name in names
    )


def _subjects(kind: Report, start: date, end: date) -> list[date]:
    """I periodi dell'intervallo, dal piu' vecchio: i giorni, o i lunedi."""
    step = kind.step
    current = start
    out = []
    while current <= end:
        out.append(current)
        current += step
    return out


def _last_complete(kind: Report, today: date) -> date:
    """L'ultimo periodo **concluso** prima di `today`: ieri, o il lunedi'
    della settimana prima di quella in corso.

    E' il confine del backfill. I giri del registro (`Report.backfill`)
    aprono con il momento di chiusura — `end` per la settimana, `evening`
    per il giorno — che dice all'agente che il periodo e' finito. Su un
    periodo ancora aperto quella riga e' falsa, e il testo esce come un
    verdetto su qualcosa che deve ancora succedere (todo 56).

    Il confine della settimana e' il lunedi', non le 22 della domenica: a
    chiudere la settimana e' il giro delle 22, e un backfill lanciato dopo
    non deve rifare quello che il timer ha appena scritto."""
    return kind.start_of(today) - kind.step


def backfill(
    kind: Report,
    start: date,
    end: date,
    repo_root: Path,
    summary_dir: Path,
    data_dir: Path,
) -> dict[str, Any]:
    """Riscrive i report di un intervallo nella forma di oggi (todo 50).

    **Salta le sezioni che esistono gia'**, non i periodi: un backfill
    interrotto riprende da dove si era fermato, e rilanciarlo su un periodo
    gia' fatto non costa niente. Per rifare un periodo da capo restano
    `--day`/`--week` e `--section`.

    **Non scarica mai**: i dati storici sono gia' su disco, e una chiamata a
    Garmin per ognuno degli ottanta giorni sarebbe sbagliata.

    **Se il lock e' occupato si ferma**: il giro dei timer ha la precedenza,
    e il backfill si rilancia dopo. Rende il riepilogo — periodi toccati,
    sezioni scritte, saltate e fallite — e dice se si e' fermato."""
    subjects = _subjects(kind, start, end)
    # I periodi non ancora conclusi si lasciano fuori, e si contano: un
    # backfill che annuncia otto settimane e ne riscrive sette deve dirlo.
    limite = _last_complete(kind, date.today())
    left_out = [s for s in subjects if s > limite]
    subjects = [s for s in subjects if s <= limite]
    tally: dict[str, Any] = {
        "subjects": len(subjects), "written": 0, "skipped": 0,
        "failed": [], "stopped": None, "touched": 0,
        "left_out": len(left_out),
    }
    for index, subject in enumerate(subjects):
        folder = Path(summary_dir) / kind.folder / subject.isoformat()
        worked = False
        for moment, keys in kind.backfill:
            missing = [k for k in keys if not _written(folder, k, kind)]
            tally["skipped"] += len(keys) - len(missing)
            if not missing:
                continue
            sections = tuple(s for s in kind.run_order if s.key in missing)
            started = datetime.now()
            outcome = _run(
                kind, subject, started, repo_root, summary_dir, data_dir,
                sections, update=False, moment=moment, by="backfill",
            )
            if outcome is None:
                tally["stopped"] = subject
                return tally
            worked = True
            # Il resoconto e' quello di **questo** periodo. Leggendolo dallo
            # stato globale, un periodo in cui `_prepare` era fallito — e
            # quindi nessuna sezione aveva girato — si contava con gli stati
            # 'done' del periodo prima: sei sezioni scritte, cartella mai
            # creata, e il comando usciva 0 annunciando il successo.
            for section in sections:
                row = outcome["sections"].get(section.key)
                if row and row["status"] == "done":
                    tally["written"] += 1
                else:
                    reason = (row or {}).get("message") or outcome["message"] or "non scritta"
                    tally["failed"].append(f"{subject} {section.key}: {reason}")
        tally["touched"] += int(worked)
    return tally


def _day(text: str) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"data non valida: {text!r} (serve YYYY-MM-DD)")


def _backfill_cli(kind: Report, args, last: date, parser: argparse.ArgumentParser) -> None:
    """Il ramo `--from` del comando: cicla l'intervallo e esce.

    Non convive con `--section` ne' con `--moment`: quelli scelgono cosa
    rifare di un periodo solo, qui i giri li decide il registro
    (`Report.backfill`)."""
    from training.api.context import REPO_ROOT, SUMMARY_DIR
    from training.garmin.config import DATA_DIR

    if args.section or args.moment:
        parser.error("--from non si usa insieme a --section o --moment")
    # Il soggetto di un periodo solo non si usa con un intervallo: prima
    # veniva ignorato in silenzio, cioe' `--day 2026-10-01 --from 2026-09-01`
    # faceva una cosa diversa da quella che si era chiesta senza dirlo.
    subject_flag = "--week" if kind is WEEKLY else "--day"
    if getattr(args, subject_flag.lstrip("-")) is not None:
        parser.error(f"{subject_flag} non si usa insieme a --from")
    # Il backfill riscrive periodi **conclusi**: il presente lo scrive gia'
    # il comando senza `--from`, che e' quello che lanciano i timer.
    ultimo = _last_complete(kind, date.today())
    start, end = args.start, args.end or ultimo
    if kind is WEEKLY:
        if start.weekday() != 0 or end.weekday() != 0:
            parser.error("con --from e --to servono due lunedi'")
    if end < start:
        parser.error(f"l'intervallo e' al contrario: {start} ... {end}")
    if end > ultimo:
        quello = "la settimana" if kind is WEEKLY else "il giorno"
        comando = "training-weekly-report" if kind is WEEKLY else "training-daily-report"
        parser.error(
            f"il backfill arriva al {ultimo}, l'ultimo periodo finito: {quello} dopo e'"
            f" ancora in corso, e chiuderla adesso vorrebbe dire giudicarla prima del"
            f" tempo. Per il presente c'e' {comando} senza --from."
        )

    quanti = len(_subjects(kind, start, end))
    quale, tocchi = ("settimane", "toccate") if kind is WEEKLY else ("giorni", "toccati")
    print(f"Riscrivo {quanti} {quale}, dal {start} al {end}. Le sezioni gia' scritte si saltano.")
    tally = backfill(kind, start, end, REPO_ROOT, SUMMARY_DIR, DATA_DIR)
    print(
        f"  {tally['touched']} {quale} {tocchi}, {tally['written']} sezioni scritte, "
        f"{tally['skipped']} gia' c'erano"
    )
    if tally["left_out"]:
        print(
            f"  {tally['left_out']} {quale} lasciate fuori: non sono ancora finite."
            if kind is WEEKLY
            else f"  {tally['left_out']} giorni lasciati fuori: non sono ancora finiti."
        )
    if tally["failed"]:
        print(f"  {len(tally['failed'])} fallite: " + ", ".join(tally["failed"][:10]))
    if tally["stopped"]:
        print(
            f"  Fermato al {tally['stopped']}: un altro lavoro ha il lock. "
            "Rilancia lo stesso comando quando ha finito, riprende da li'."
        )
    raise SystemExit(1 if (tally["failed"] or tally["stopped"]) else 0)


def _cli(kind: Report) -> None:
    """Rifa' un report da terminale, senza passare dall'API.

    Lo stesso lavoro del tasto Refresh, ma in primo piano e senza server:
    serve per rifare un report a mano, per provare l'impianto, ed e' quello
    che lanciano i timer (`--moment`, todo 47 e 53). Stampa come e' andata
    sezione per sezione, ed esce 1 se qualcuna e' fallita **o se i dati non
    si sono scaricati** (todo 81).

    Se un altro lavoro sta gia' girando — il tasto della pagina, o il giro
    di cron dell'altro momento — non si mette in coda: lo dice ed esce 0,
    cosi' nel registro un accavallamento non si legge come un guasto."""
    from training.api.context import REPO_ROOT, SUMMARY_DIR
    from training.garmin.config import DATA_DIR

    weekly = kind is WEEKLY
    parser = argparse.ArgumentParser(
        description=f"Rifa' il report {'settimanale' if weekly else 'giornaliero'}, "
        "una sezione o tutte."
    )
    parser.add_argument(
        "--week" if weekly else "--day",
        type=_day,
        help="il lunedi della settimana (YYYY-MM-DD); di default quella di oggi"
        if weekly
        else "il giorno (YYYY-MM-DD); di default oggi",
    )
    parser.add_argument("--section", help="una sola sezione: " + ", ".join(kind.by_key))
    parser.add_argument(
        "--moment",
        choices=tuple(kind.moments),
        help="il giro di un timer invece di tutte le sezioni ("
        + "; ".join(f"{name} = {', '.join(keys)}" for name, keys in kind.moments.items())
        + "). Da' anche la voce a Next e Summary, che senza la prendono "
        "dal periodo: con --section riscrive quella sezione sola con la "
        "voce del giro scelto.",
    )
    if not weekly:
        parser.add_argument(
            "--no-update",
            action="store_true",
            help="non richiamare Garmin: riscrive il testo sui dati che ci sono gia'",
        )
    quale = "il lunedi" if weekly else "il giorno"
    parser.add_argument(
        "--from",
        dest="start",
        type=_day,
        help=f"riscrive tutto l'intervallo invece di un periodo solo: {quale} da cui "
        "partire (todo 50). Salta le sezioni che esistono gia' e non scarica niente.",
    )
    parser.add_argument(
        "--to",
        dest="end",
        type=_day,
        help="l'ultimo dell'intervallo di --from; di default l'ultimo possibile",
    )
    args = parser.parse_args()
    today = date.today()
    if weekly:
        # Di default la settimana di oggi: il giro del lunedi apre quella
        # che comincia, quello della domenica chiude quella che finisce in
        # giornata, e sono la stessa. Per una settimana vecchia, `--week`.
        subject = args.week or (today - timedelta(days=today.weekday()))
        if subject.weekday() != 0:
            parser.error(f"il {subject} non e' un lunedi'")
        if subject > today:
            parser.error(f"la settimana del {subject} non e' ancora cominciata")
    else:
        subject = args.day or today
        if subject > today:
            parser.error(f"il {subject} non e' ancora arrivato")
    if args.start:
        _backfill_cli(kind, args, subject, parser)
    try:
        keys = section_keys(args.section, args.moment, kind)
    except KeyError:
        parser.error(
            f"sezione sconosciuta: {args.section!r} (ce ne sono {', '.join(kind.by_key)})"
        )
    sections = tuple(s for s in kind.run_order if keys is None or s.key in keys)

    what = f"della settimana del {subject}" if weekly else f"del {subject}"
    print(f"Report {what}: {len(sections)} sezioni, una alla volta.")
    outcome = _run(
        kind,
        subject,
        datetime.now(),
        REPO_ROOT,
        SUMMARY_DIR,
        DATA_DIR,
        sections,
        not getattr(args, "no_update", False),
        args.moment,
        # Con `--moment` lancia un timer (`deploy/crontab`), senza una mano:
        # chi riscrive un giro a mano con `--moment` finisce fra i timer, e
        # il registro lo sa solo cosi'.
        "timer" if args.moment else "hand",
    )
    if outcome is None:
        # Esce 1, non 0: il report di questo periodo **non e' stato scritto**,
        # e chi lancia e' un timer con `OnFailure=athlos-alert@`. Uscendo 0
        # systemd registrava un successo per un giro che non ha fatto niente,
        # che e' lo stesso silenzio sui dati vecchi che il docstring di
        # `_prepare` dice di non voler permettere.
        print("Ce n'e' gia' uno in corso: non faccio niente.")
        raise SystemExit(1)
    if outcome["download"] and not outcome["download"]["ok"]:
        print(f"  dati     non scaricati  {outcome['download']['message']}")
    for section in sections:
        row = outcome["sections"].get(section.key) or {"status": "non girata", "message": None}
        note = f"  {row['message']}" if row["message"] else ""
        print(f"  {section.key:15} {row['status']}{note}")
    print(outcome["message"] or "Fatto.")
    # Esce 1 anche quando lo scaricamento e' fallito, non solo quando e'
    # fallita una sezione (todo 81). Il report c'e' lo stesso — `_prepare`
    # va avanti con i dati locali apposta — ma e' scritto su dati che non
    # sono quelli di oggi, e chi lancia deve poterlo sapere senza leggere
    # il registro: il 21 ottobre due giri hanno scritto su dati vecchi
    # (`uv: not found`) uscendo 0, e non se n'e' accorto nessuno.
    download = outcome["download"]
    stale = bool(download) and not download["ok"]
    broken = bool(outcome["message"]) or any(
        row["status"] != "done" for row in outcome["sections"].values()
    )
    raise SystemExit(1 if broken or stale else 0)


def main() -> None:
    """Il report del giorno da terminale (`training-daily-report`)."""
    _cli(DAILY)


def week_main() -> None:
    """Il report della settimana da terminale (`training-weekly-report`)."""
    _cli(WEEKLY)


_TOKEN_FIELDS = ("input", "cache_write", "cache_read", "output")


def print_tokens(days: int = 14) -> None:
    """Il registro dei gettoni (todo 105), sommato: per giorno, poi per
    agente e modello, sugli ultimi `days` giorni. Il giorno e' quello del
    giro, non quello del report: un backfill di ottobre fatto oggi costa
    oggi. `make tokens`, `make tokens DAYS=30`."""
    from training.garmin.config import DATA_DIR

    path = Path(DATA_DIR) / TOKEN_LOG_FILENAME
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        print(f"Nessun registro in {path}: nessun giro di Claude da quando c'e' il todo 105.")
        return
    since = (date.today() - timedelta(days=days - 1)).isoformat()
    by_day: dict[str, dict] = {}
    by_agent: dict[tuple[str, str], dict] = {}
    for line in lines:
        try:
            row = json.loads(line)
        except ValueError:
            continue
        day = str(row.get("at", ""))[:10]
        if day < since:
            continue
        for table, key in (
            (by_day, day),
            (by_agent, (row.get("agent") or "?", row.get("model") or "?")),
        ):
            total = table.setdefault(key, {"runs": 0, "failed": 0, "hand": 0,
                                           **dict.fromkeys(_TOKEN_FIELDS, 0)})
            total["runs"] += 1
            total["failed"] += 0 if row.get("ok") else 1
            total["hand"] += 1 if row.get("by") in ("hand", "button", "backfill") else 0
            for field in _TOKEN_FIELDS:
                total[field] += int(row.get(field) or 0)

    def line_of(label: str, total: dict) -> str:
        whole = sum(total[f] for f in _TOKEN_FIELDS)
        return (
            f"{label:32} {total['runs']:4} {total['failed']:4} {total['hand']:4} "
            + " ".join(f"{total[f]:>10,}" for f in _TOKEN_FIELDS)
            + f" {whole:>10,}"
        )

    head = (
        f"{'':32} {'giri':>4} {'ko':>4} {'mano':>4} "
        + " ".join(f"{f:>10}" for f in _TOKEN_FIELDS)
        + f" {'totale':>10}"
    )
    print(f"Gettoni di Claude dal {since} ({path})\n")
    print(head)
    for day in sorted(by_day):
        print(line_of(day, by_day[day]))
    print("\n" + head)
    for agent, model in sorted(by_agent):
        print(line_of(f"{agent} {model}", by_agent[(agent, model)]))
