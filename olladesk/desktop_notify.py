"""Notifiche del desktop con un clic che dice quale notifica era.

`QSystemTrayIcon.messageClicked` su Plasma non arriva (il plugin della tray di
KDE mostra il messaggio ma non riporta il clic) e altrove non dice di quale
notifica si tratta. Qui si parla con org.freedesktop.Notifications sul bus di
sessione, attraverso jeepney: su Linux arriva insieme a `keyring`. Se manca,
`show` risponde False e chi chiama usa la tray.

Tutto nel thread della GUI: il socket è seguito da un QSocketNotifier, nessuna
attesa per la risposta del server delle notifiche.
"""
from __future__ import annotations

import os

from PySide6.QtCore import QObject, QSocketNotifier, Signal

NAME = "org.freedesktop.Notifications"
PATH = "/org/freedesktop/Notifications"
MAX_SHOWN = 50          # notifiche ricordate per il clic


def _connect():
    if os.environ.get("OLLADESK_TEST"):       # i test non scrivono sul desktop vero
        raise OSError("OLLADESK_TEST")
    from jeepney.io.blocking import open_dbus_connection
    return open_dbus_connection(bus="SESSION")


class DesktopNotifier(QObject):
    clicked = Signal(str, str)        # chiave, token di attivazione ("" se non c'è)
    failed = Signal(str, str, bool)   # chiave, titolo, avviso: il server l'ha rifiutata

    def __init__(self, app_id: str, icon: str, parent=None, connect=_connect):
        super().__init__(parent)
        self._app_id, self._icon, self._connect = app_id, icon, connect
        self._conn = None
        self._watch: QSocketNotifier | None = None
        self._waiting: dict[int, tuple[str, str, bool]] = {}   # richiesta → notifica
        self._shown: dict[int, str] = {}                       # id del server → chiave
        self._tokens: dict[int, str] = {}

    def show(self, key: str, title: str, body: str, action: str, warning: bool = False) -> bool:
        """Manda la notifica. False se il servizio non si raggiunge."""
        for _attempt in range(2):     # la seconda dopo un bus riavviato
            try:
                self._open()
                self._send(key, title, body, action, warning)
                return True
            except Exception:
                self.close()
        return False

    def _open(self) -> None:
        if self._conn is not None:
            return
        from jeepney import DBusAddress, MatchRule, message_bus
        conn = self._connect()
        self._conn = conn
        self._address = DBusAddress(PATH, bus_name=NAME, interface=NAME)
        for member in ("ActionInvoked", "ActivationToken"):
            conn.send(message_bus.AddMatch(MatchRule(
                type="signal", sender=NAME, interface=NAME, member=member, path=PATH)))
        self._watch = QSocketNotifier(conn.sock.fileno(), QSocketNotifier.Type.Read, self)
        self._watch.activated.connect(self._read)

    def _send(self, key: str, title: str, body: str, action: str, warning: bool) -> None:
        from jeepney import new_method_call
        msg = new_method_call(self._address, "Notify", "susssasa{sv}i", (
            "OllaDesk", 0, self._icon, title, body, ["default", action],
            {"desktop-entry": ("s", self._app_id), "urgency": ("y", 1)}, 10_000))
        serial = next(self._conn.outgoing_serial)
        self._conn.send(msg, serial=serial)
        self._waiting[serial] = (key, title, warning)

    def _read(self) -> None:
        while self._conn is not None:
            try:
                msg = self._conn.receive(timeout=0)
            except TimeoutError:
                return
            except Exception:         # bus chiuso: si riapre alla prossima notifica
                self.close()
                return
            self._handle(msg)

    def _handle(self, msg) -> None:
        from jeepney import HeaderFields, MessageType
        fields = msg.header.fields
        kind = msg.header.message_type
        if kind in (MessageType.method_return, MessageType.error):
            waiting = self._waiting.pop(fields.get(HeaderFields.reply_serial), None)
            if waiting is None:
                return
            if kind == MessageType.error:
                self.failed.emit(*waiting)
                return
            self._shown[msg.body[0]] = waiting[0]
            while len(self._shown) > MAX_SHOWN:
                del self._shown[next(iter(self._shown))]
            return
        # i segnali riguardano le notifiche di tutte le app: solo le nostre
        if kind != MessageType.signal or not msg.body or msg.body[0] not in self._shown:
            return
        member = fields.get(HeaderFields.member)
        if member == "ActivationToken":
            self._tokens[msg.body[0]] = msg.body[1]
        elif member == "ActionInvoked":
            self.clicked.emit(self._shown.pop(msg.body[0]), self._tokens.pop(msg.body[0], ""))

    def close(self) -> None:
        if self._watch is not None:
            self._watch.setEnabled(False)
            self._watch.deleteLater()
            self._watch = None
        if self._conn is not None:
            try:
                self._conn.close()
            except Exception:
                pass
            self._conn = None
        self._waiting.clear()
        self._shown.clear()
        self._tokens.clear()


def use_activation_token(token: str) -> None:
    """Su Wayland una finestra va in primo piano solo con il permesso di chi ha
    ricevuto il clic: Qt lo legge da qui alla prossima `activateWindow`."""
    if token:
        os.environ["XDG_ACTIVATION_TOKEN"] = token
