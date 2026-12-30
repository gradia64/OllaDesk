"""Server nelle Impostazioni (0.12): elenco, server in uso e dialogo di uno.

Come gli account di posta: le modifiche restano qui finché non si preme
«Salva» (`settings()`). L'elenco non è mai vuoto e gli indirizzi non si
ripetono, così `servers.sync` ritrova sempre quello in uso.
"""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .. import servers
from ..i18n import _
from ..ollama_client import ApiWorker, shutdown_workers


class ServerDialog(QDialog):
    """Aggiunge (entry None) o modifica un server; `others` sono gli altri."""

    def __init__(self, entry: dict | None, others: list[dict], parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle(_("Modifica il server") if entry else _("Aggiungi un server"))
        self.setMinimumWidth(480)
        cur = entry or {}
        self._id = cur.get("id") or servers.new_id()
        self._model, self._old_host = cur.get("model", ""), cur.get("host", "")
        self._others = others
        self._worker: ApiWorker | None = None

        lay = QVBoxLayout(self)
        form = QFormLayout()
        form.setSpacing(10)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.name_edit = QLineEdit(cur.get("name", ""), self)
        self.name_edit.setMaxLength(servers.MAX_NAME)
        self.name_edit.setPlaceholderText(_("es. Ollama, Colibrì"))
        form.addRow(_("Nome:"), self.name_edit)
        self.host_edit = QLineEdit(self._old_host, self)
        self.host_edit.setPlaceholderText(servers.DEFAULT_HOST)
        self.host_edit.setToolTip(_("Indirizzo di un server con le API di Ollama"))
        form.addRow(_("Indirizzo:"), self.host_edit)
        lay.addLayout(form)

        row = QHBoxLayout()
        self.test_btn = QPushButton(_("Prova la connessione"), self)
        self.test_btn.clicked.connect(self._test)
        row.addWidget(self.test_btn)
        row.addStretch(1)
        lay.addLayout(row)
        self.status = QLabel("", self)
        self.status.setObjectName("metaLabel")
        self.status.setTextFormat(Qt.TextFormat.PlainText)     # testo del server
        self.status.setWordWrap(True)
        lay.addWidget(self.status)

        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel, self)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        lay.addWidget(self.buttons)
        # l'esito della prova vale per l'indirizzo provato
        self.host_edit.textChanged.connect(self._forget_test)

    def entry(self) -> dict:
        host = servers.normalize_host(self.host_edit.text())
        name = " ".join(self.name_edit.text().split())
        # il predefinito era un modello dell'altro indirizzo
        model = self._model if host == self._old_host else ""
        return {"id": self._id, "name": name or host, "host": host, "model": model}

    def problem(self) -> str:
        """Perché la voce non va bene, o ""."""
        e = self.entry()
        if not e["host"]:
            return _("Indirizzo non valido: scrivilo come http://localhost:11434.")
        same = next((o for o in self._others if servers.same_server(o["host"], e["host"])), None)
        if same is not None:
            return _("Questo indirizzo è già nell'elenco: {name}.").format(name=same["name"])
        if any(o["name"].casefold() == e["name"].casefold() for o in self._others):
            return _("C'è già un server con questo nome.")
        return ""

    def accept(self) -> None:
        problem = self.problem()
        if problem:
            self._forget_test()
            self.status.setText("⚠ " + problem)
            return
        super().accept()

    def _forget_test(self, *_a) -> None:
        if self._worker is not None:
            shutdown_workers([self._worker], timeout_ms=0)
            self._worker = None
        self.test_btn.setEnabled(True)
        self.status.clear()

    def _test(self) -> None:
        self._forget_test()
        host = self.entry()["host"]
        if not host:
            self.status.setText("⚠ " + self.problem())
            return
        self.test_btn.setEnabled(False)
        self.status.setText(_("Mi collego a {host}…").format(host=host))
        w = ApiWorker(host, "/api/version", self)
        self._worker = w
        w.ready.connect(lambda d: self._tested(w, d))
        w.failed.connect(lambda err: self._tested(w, None, err))
        w.start()

    def _tested(self, w: ApiWorker, data: object, err: str = "") -> None:
        if self._worker is not w:
            return
        self.test_btn.setEnabled(True)
        version = data.get("version") if isinstance(data, dict) else None
        if isinstance(version, str) and version:
            self.status.setText(_("✓ Il server risponde: versione {version}.").format(
                version=version[:60]))
        else:
            self.status.setText("⚠ " + (err or _(
                "Il server risponde, ma non con le API di Ollama.")))

    def done(self, r: int) -> None:
        shutdown_workers([self._worker])
        self._worker = None
        super().done(r)


class ServerSettings(QWidget):
    """Elenco dei server con quello in uso."""

    changed = Signal()       # elenco o server in uso

    def __init__(self, settings: dict, parent: QWidget | None = None):
        super().__init__(parent)
        s = {k: settings.get(k) for k in ("servers", "server", "host")}
        servers.sync(s)
        self._servers, self._active = s["servers"], s["server"]

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.list = QListWidget(self)
        self.list.setFixedHeight(112)
        self.list.itemDoubleClicked.connect(lambda _i: self._edit())
        self.list.currentRowChanged.connect(lambda _r: self._buttons())
        lay.addWidget(self.list)
        row = QHBoxLayout()
        self.add_btn = QPushButton(_("Aggiungi"), self)
        self.add_btn.clicked.connect(self._add)
        self.edit_btn = QPushButton(_("Modifica"), self)
        self.edit_btn.clicked.connect(self._edit)
        self.remove_btn = QPushButton(_("Rimuovi"), self)
        self.remove_btn.clicked.connect(self._remove)
        self.use_btn = QPushButton(_("Usa questo"), self)
        self.use_btn.setToolTip(_("Si cambia anche dallo stato in alto a destra nella finestra"))
        self.use_btn.clicked.connect(self._use)
        for b in (self.add_btn, self.edit_btn, self.remove_btn, self.use_btn):
            row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)
        self._fill(self._active)

    def settings(self) -> dict:
        return {"servers": [dict(e) for e in self._servers], "server": self._active,
                "host": self.host()}

    def host(self) -> str:
        """Indirizzo del server in uso."""
        return next(e["host"] for e in self._servers if e["id"] == self._active)

    def put(self, e: dict) -> None:
        """Aggiunge la voce, o sostituisce quella con lo stesso id."""
        if any(o["id"] == e["id"] for o in self._servers):
            self._servers = [e if o["id"] == e["id"] else o for o in self._servers]
        else:
            self._servers = self._servers + [e]
        self._fill(e["id"])
        self.changed.emit()

    def _fill(self, select: str) -> None:
        self.list.clear()
        for e in self._servers:
            text = f"{e['name']} — {e['host']}"
            if e["id"] == self._active:
                text += " · " + _("in uso")
            if e["model"]:
                text += " · " + e["model"]
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, e["id"])
            # altezza esplicita come per gli account di posta
            item.setSizeHint(QSize(0, max(self.list.fontMetrics().height(), 16) + 2 * 8 + 6))
            self.list.addItem(item)
            if e["id"] == select:
                self.list.setCurrentItem(item)
        self._buttons()

    def _selected(self) -> dict | None:
        item = self.list.currentItem()
        sid = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        return next((e for e in self._servers if e["id"] == sid), None)

    def _buttons(self) -> None:
        e = self._selected()
        self.edit_btn.setEnabled(e is not None)
        self.remove_btn.setEnabled(e is not None and len(self._servers) > 1)
        self.use_btn.setEnabled(e is not None and e["id"] != self._active)

    def _open(self, e: dict | None) -> None:
        dlg = ServerDialog(e, [o for o in self._servers if o is not e], self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.put(dlg.entry())
        dlg.deleteLater()

    def _add(self) -> None:
        self._open(None)

    def _edit(self) -> None:
        e = self._selected()
        if e is not None:
            self._open(e)

    def _remove(self) -> None:
        e = self._selected()
        if e is None or len(self._servers) < 2:
            return
        self._servers = [o for o in self._servers if o is not e]
        if e["id"] == self._active:
            self._active = self._servers[0]["id"]
        self._fill(self._active)
        self.changed.emit()

    def _use(self) -> None:
        e = self._selected()
        if e is not None:
            self._active = e["id"]
            self._fill(e["id"])
            self.changed.emit()
