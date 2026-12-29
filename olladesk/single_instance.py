"""Una sola OllaDesk per cartella di configurazione (0.11, P3).

Due copie aperte scriverebbero le stesse chat e, con le attività
programmate, le eseguirebbero due volte.

- **Lucchetto**: `flock` su `olladesk.lock`. Lo toglie il kernel quando il
  processo finisce, anche per un crash: niente file rimasti da cancellare a
  mano. Il file resta sul disco, vuoto, e da solo non blocca niente.
- **Richiamo**: chi apre OllaDesk una seconda volta scrive su un socket
  locale alla copia aperta, che mostra la finestra, e poi esce.
"""
from __future__ import annotations

import errno
import fcntl
import hashlib
import os
import socket
import time
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QObject
from PySide6.QtNetwork import QLocalServer

from . import config

LOCK_NAME = "olladesk.lock"
WAIT = 8.0            # secondi: la copia aperta può essere in chiusura, o appena partita
REPLY_TIMEOUT = 2.0
_MAX_REQUEST = 4096


def _socket_path() -> Path:
    """Nella cartella temporanea dell'utente (XDG_RUNTIME_DIR), con un nome per
    ogni configurazione; il percorso di un socket ha un limite di 107 byte."""
    folder = config.config_dir()
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if runtime and os.path.isdir(runtime):
        key = hashlib.sha256(str(folder.resolve()).encode()).hexdigest()[:16]
        return Path(runtime) / f"olladesk-{key}.sock"
    return folder / "olladesk.sock"


class SingleInstance(QObject):
    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._fd: int | None = None
        self._server: QLocalServer | None = None
        self._on_show: Callable[[], bool] | None = None

    def acquire(self) -> bool:
        """True se questa è l'unica copia. Dove il lucchetto non si può usare
        (disco di rete, permessi) si parte lo stesso, come prima."""
        try:
            fd = os.open(config.config_dir() / LOCK_NAME, os.O_RDWR | os.O_CREAT, 0o600)
        except OSError:
            return True
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as e:
            os.close(fd)
            return e.errno not in (errno.EWOULDBLOCK, errno.EACCES)
        self._fd = fd
        return True

    def listen(self, on_show: Callable[[], bool]) -> None:
        """`on_show` mostra la finestra; False se l'app si sta chiudendo, e
        allora chi chiede aspetta e parte al suo posto."""
        if self._fd is None:
            return          # senza lucchetto il socket potrebbe essere di un'altra copia
        self._on_show = on_show
        path = str(_socket_path())
        QLocalServer.removeServer(path)      # rimasto da un crash: il lucchetto è nostro
        self._server = QLocalServer(self)
        self._server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        self._server.newConnection.connect(self._on_connection)
        self._server.listen(path)

    def _on_connection(self) -> None:
        while self._server is not None and (conn := self._server.nextPendingConnection()):
            conn.disconnected.connect(conn.deleteLater)
            conn.readyRead.connect(lambda c=conn: self._on_request(c))
            if conn.canReadLine():
                self._on_request(conn)

    def _on_request(self, conn) -> None:
        if not conn.canReadLine():
            if conn.bytesAvailable() > _MAX_REQUEST:
                conn.abort()
            return
        words = bytes(conn.readLine(_MAX_REQUEST).data()).decode("utf-8", "replace").split()
        if words[:1] == ["show"]:
            if len(words) > 1:
                # Wayland: senza il permesso avuto da chi ha premuto l'icona, la
                # finestra lampeggerebbe soltanto; Qt lo legge da qui
                os.environ["XDG_ACTIVATION_TOKEN"] = words[1]
            if self._on_show is not None and self._on_show():
                conn.write(b"ok\n")
                conn.flush()
        conn.disconnectFromServer()

    def close(self) -> None:
        """Toglie socket e lucchetto."""
        if self._server is not None:
            self._server.close()
            self._server = None
        if self._fd is not None:
            os.close(self._fd)
            self._fd = None


def _ask_to_show() -> bool:
    token = os.environ.get("XDG_ACTIVATION_TOKEN", "")
    try:
        with socket.socket(socket.AF_UNIX) as s:
            s.settimeout(REPLY_TIMEOUT)
            s.connect(str(_socket_path()))
            s.sendall(f"show {token}\n".encode())
            return s.recv(16).startswith(b"ok")
    except OSError:
        return False


def start(instance: SingleInstance, wait: float = WAIT) -> str:
    """"first": parti; "shown": la copia aperta ha mostrato la finestra, esci;
    "stuck": c'è un'altra copia ma non risponde."""
    deadline = time.monotonic() + wait
    while True:
        if instance.acquire():
            return "first"
        if _ask_to_show():
            return "shown"
        if time.monotonic() >= deadline:
            return "stuck"
        time.sleep(0.2)
