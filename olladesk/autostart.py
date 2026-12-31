"""Avvio di OllaDesk con la sessione (0.12, P6).

L'unica fonte è il file in ``~/.config/autostart``: niente copia nelle
impostazioni, così vale anche ciò che l'utente cambia dalle impostazioni del
desktop, che tolgono il file o ci scrivono `Hidden=true`.
"""
from __future__ import annotations

import os
import shlex
import shutil
import sys
from pathlib import Path

from . import app_update, config

FILE_NAME = "io.github.gradia64.OllaDesk.desktop"
TRAY_ARG = "--tray"         # parte senza finestra, con la sola icona


def path() -> Path:
    # accanto alla cartella di OllaDesk: i test non toccano quella vera
    return config.config_dir().parent / "autostart" / FILE_NAME


def command() -> list[str]:
    """Come riavviare la copia in esecuzione, con percorsi assoluti: la
    sessione può avere un PATH diverso dal terminale."""
    method = app_update.install_method()
    if method == "appimage":
        return [os.environ["APPIMAGE"]]     # il file, non il punto di montaggio
    if method == "source":
        return [sys.executable, str(Path(__file__).resolve().parent.parent / "main.py")]
    found = shutil.which("olladesk")
    return [os.path.abspath(found)] if found else [sys.executable, "-m", "olladesk"]


def _escape(text: str) -> str:
    """Valore di tipo stringa in un file .desktop."""
    return text.replace("\\", "\\\\").replace("\n", "\\n").replace("\t", "\\t")


def _quote(arg: str) -> str:
    """Un argomento di Exec: tra virgolette, con i caratteri riservati protetti
    come chiede lo standard. systemd, che lo legge su Plasma e GNOME, non trova
    lo stesso un programma con `%` o `\\` nel percorso."""
    for c in '\\"`$':
        arg = arg.replace(c, "\\" + c)
    return _escape('"' + arg.replace("%", "%%") + '"')


def _entry(cmd: list[str], tray: bool) -> str:
    args = [_quote(a) for a in cmd] + ([TRAY_ARG] if tray else [])
    return "\n".join([
        "[Desktop Entry]", "Type=Application", "Version=1.0", "Name=OllaDesk",
        "Icon=io.github.gradia64.OllaDesk",
        # programma tolto o AppImage spostata: la sessione lo salta in silenzio
        "TryExec=" + _escape(cmd[0]),
        "Exec=" + " ".join(args),
        "Terminal=false", "StartupNotify=false", "X-GNOME-Autostart-enabled=true", ""])


def _read() -> dict[str, str]:
    try:
        lines = path().read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return {}
    out, inside = {}, False
    for line in lines:
        if line.startswith("["):
            inside = line.strip() == "[Desktop Entry]"
        elif inside and "=" in line and not line.startswith("#"):
            key, _sep, value = line.partition("=")
            out.setdefault(key.strip(), value.strip())
    return out


def state() -> tuple[bool, bool]:
    """(parte con la sessione, ridotta nella tray)."""
    e = _read()
    on = (bool(e.get("Exec")) and e.get("Hidden", "").lower() != "true"
          and e.get("X-GNOME-Autostart-enabled", "").lower() != "false")
    if not on:
        return False, False
    try:
        args = shlex.split(e["Exec"])        # "--tray" fra virgolette è lo stesso argomento
    except ValueError:
        args = e["Exec"].split()
    return True, TRAY_ARG in args


def set_state(on: bool, tray: bool) -> bool:
    """Crea o toglie il file. False se il disco non lo permette."""
    target = path()
    try:
        if not on:
            target.unlink(missing_ok=True)
            return True
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_name(target.name + ".tmp")
        tmp.write_text(_entry(command(), tray), encoding="utf-8")
        os.replace(tmp, target)
        return True
    except OSError:
        return False


def refresh() -> None:
    """All'avvio: un'AppImage nuova ha un altro nome, e il file indicherebbe
    ancora la vecchia. Si aggiorna solo se il programma indicato non c'è più o
    se si passa da un'AppImage a un'altra: chi prova i sorgenti non deve
    ritrovarseli all'accesso al posto del pacchetto installato."""
    on, tray = state()
    if not on:
        return
    cmd, saved = command(), _read().get("TryExec", "")
    if not saved or saved == _escape(cmd[0]):
        return          # senza TryExec il file è dell'utente: non si tocca
    moved = app_update.install_method() == "appimage" and saved.lower().endswith(".appimage")
    if moved or not os.path.exists(saved.replace("\\\\", "\\")):
        set_state(True, tray)
