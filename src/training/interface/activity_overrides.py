"""Le correzioni di Andrea su un'attivita', come mappa `{"<activity_id>":
"<valore>"}` in un file sotto `json/`.

Il terreno (todo 35) e il tipo di corsa (todo 36) usano esattamente questo
meccanismo — validazione, lucchetto, file temporaneo piu' `os.replace` — e
stava scritto due volte, identico a meno del nome del file e dei valori
ammessi."""

import threading
from collections.abc import Callable
from pathlib import Path

from training.garmin.files import read_json, write_json


def override_store(
    filename: str, allowed: tuple[str, ...], label: str
) -> tuple[Callable[[Path], dict[str, str]], Callable[[Path, int, str | None], None]]:
    """La coppia `(load, save)` di un file di correzioni: `load(data_dir)`
    rende la mappa, `save(data_dir, activity_id, value)` la corregge — con
    `None` la toglie, tornando alla stima — sotto il lucchetto di questo
    file soltanto."""
    lock = threading.Lock()

    def path_of(data_dir: Path) -> Path:
        return Path(data_dir) / "json" / filename

    def load(data_dir: Path) -> dict[str, str]:
        return read_json(path_of(data_dir), default={})

    def save(data_dir: Path, activity_id: int, value: str | None) -> None:
        if value is not None and value not in allowed:
            raise ValueError(f"Unknown {label}: {value}")
        path = path_of(data_dir)
        with lock:
            overrides = load(data_dir)
            if value is None:
                overrides.pop(str(activity_id), None)
            else:
                overrides[str(activity_id)] = value
            path.parent.mkdir(parents=True, exist_ok=True)
            write_json(path, overrides)

    return load, save
