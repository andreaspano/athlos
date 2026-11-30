---
status: done
---

# Via i test

La cartella `tests/` non serve piu': 36 file, circa 8100 righe di pytest che
nessuno lancia. La skill `atodo` lo dice gia' ("This repo has no test suite")
e verifica con import, build del frontend e la pagina aperta nel browser. I
test restano a costo pieno — ogni cambio di firma li rompe, ogni todo che
tocca `refresh` o `bench` se li porta dietro — senza dare niente in cambio.

Si toglie la cartella e tutto quello che c'e' solo per lei.

## Cosa va via

- **`tests/`** intera, `conftest.py` compreso, e `.pytest_cache/` alla radice.
- **`Makefile`**: il target `test` (righe 3-7, commento compreso) e `test`
  dalla riga `.PHONY`. Attenzione: gli `@test -n ...` dentro gli altri target
  sono il comando di shell `test`, non c'entrano e restano.
- **`pyproject.toml`**:
  - la sezione `[tool.pytest.ini_options]` (`testpaths`, `pythonpath`);
  - `pytest` dal gruppo `dev`;
  - `httpx` dal gruppo `dev` **se** serve solo al `TestClient` dei test: in
    `src/` non c'e' nessun `import httpx`, ma va verificato che nessuna
    dipendenza di runtime lo richieda come extra. `ipython` resta.
  - poi `uv lock` perche' `uv.lock` segua.
- **`.claude/settings.local.json`**: il permesso
  `Bash(timeout 600 python -m pytest tests/test_refresh.py tests/test_bench.py -q)`.
- **`.claude/commands/acommit.md`**: il tipo di commit "test" ("if it only
  touches tests") non ha piu' senso; toglierlo.

## Cosa controllare prima

- **Il diff non committato su `tests/test_local_text.py`** (38 righe, insieme
  a 25 righe in `src/training/api/ollama.py`). Quello su `ollama.py` e' codice
  vero e va deciso a parte — committato o scartato — prima di aprire il ramo;
  quello sui test sparisce con la cartella.
- **Docstring e commenti in `src/`** che rimandano a un test per nome
  ("vedi `test_bench.py`", "il test lo blocca"): `grep -rn "test_\|pytest\|tests/" src frontend/src`
  e riscriverli perche' stiano in piedi da soli, o toglierli.
- **I todo chiusi** che citano i test restano come sono: sono storia.

## Verifica

- `grep -rn "pytest\|tests/" --exclude-dir=.venv --exclude-dir=node_modules --exclude-dir=todo .`
  non trova piu' niente.
- `uv sync` e `uv run python -c "import training"` vanno.
- `make api` parte; `make test` risponde che il target non esiste.

## Revert

```bash
git revert -m 1 $(git log main --merges --grep="^Merge branch 'todo_103'$" --format=%H -1)
```

Effetti fuori dal repo: il permesso pytest tolto da `.claude/settings.local.json`,
che git non traccia, non torna col revert (e' innocuo: senza i test non serve);
dopo il revert serve un `uv sync` per rimettere `pytest` nel `.venv`.

Dopo il revert, rifare il merge di `todo_103` non riporta le modifiche (git le
considera gia' unite): per riaverle serve il revert del revert.
