"""Pagina «Calendario» delle Impostazioni (0.9): elenco degli account CalDAV
e dialogo per aggiungerne o modificarne uno, con «Prova la connessione».

Le modifiche restano nella pagina finché non si preme «Salva»: allora la
finestra delle Impostazioni chiama `save_passwords` e prende `settings()`.
"""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt, QThread, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .. import calendar_account, secrets_store
from ..calendar_dav import CalendarError, Calendars, server_url
from ..i18n import _
from ..ollama_client import shutdown_workers


class CalendarCheckWorker(QThread):
    """«Prova la connessione»: accesso ed elenco dei calendari. Non legge gli
    eventi e non scrive niente."""

    ok = Signal(list)           # [(nome, scrivibile)]
    failed = Signal(str)        # messaggio già spiegato all'utente

    def __init__(self, account, parent=None):
        super().__init__(parent)
        self._account = account
        self._cals = Calendars(account)

    def run(self) -> None:
        try:
            self.ok.emit([(c.name, c.writable) for c in self._cals.list()])
        except CalendarError as e:
            self.failed.emit(calendar_account.explain(str(e), self._account))

    def stop(self) -> None:
        self._cals.abort()


class CalendarAccountDialog(QDialog):
    """Aggiunge (entry None) o modifica un account. Non scrive niente:
    restituisce la voce (`entry()`) e la password scritta (`password()`).

    `others`: gli altri account. `password_for`: la password già nota per una
    voce, "" se non c'è."""

    def __init__(self, entry: dict | None, others: list[dict], password_for,
                 parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle(_("Modifica l'account") if entry else _("Aggiungi un account"))
        self.setMinimumWidth(520)
        cur = entry or {}
        self._id = cur.get("id") or calendar_account.new_id()
        self._others = others
        self._password_for = password_for
        self._worker: CalendarCheckWorker | None = None
        self._checked: CalendarCheckWorker | None = None    # la prova di questi campi

        lay = QVBoxLayout(self)
        form = QFormLayout()
        form.setSpacing(10)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.preset_combo = QComboBox(self)
        for p in calendar_account.PRESETS:
            self.preset_combo.addItem(_(p.label), p.key)
        name = cur.get("name", "")
        self.name_edit = QLineEdit(
            "" if entry and name == calendar_account.default_name(entry) else name, self)
        self.name_edit.setPlaceholderText(_("facoltativo"))
        self.url_edit = QLineEdit(cur.get("url", ""), self)
        self.url_edit.setPlaceholderText("cloud.esempio.it")
        self.user_edit = QLineEdit(cur.get("username", ""), self)
        self.password_edit = QLineEdit("", self)
        self.password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        form.addRow(_("Servizio:"), self.preset_combo)
        form.addRow(_("Nome:"), self.name_edit)
        form.addRow(_("Server:"), self.url_edit)
        form.addRow(_("Nome utente:"), self.user_edit)
        form.addRow(_("Password:"), self.password_edit)
        lay.addLayout(form)

        self.help = QLabel("", self)
        self.help.setObjectName("metaLabel")
        self.help.setWordWrap(True)
        self.help.setTextFormat(Qt.TextFormat.RichText)
        lay.addWidget(self.help)

        row = QHBoxLayout()
        self.test_btn = QPushButton(_("Prova la connessione"), self)
        self.test_btn.clicked.connect(self.test_connection)
        row.addWidget(self.test_btn)
        row.addStretch(1)
        lay.addLayout(row)
        self.status = QLabel("", self)
        self.status.setWordWrap(True)
        # nomi dei calendari ed errori arrivano dal server: mai come HTML
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        lay.addWidget(self.status)

        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel, self)
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setText(_("OK"))
        self.buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(_("Annulla"))
        self.buttons.accepted.connect(self._on_ok)
        self.buttons.rejected.connect(self.reject)
        lay.addWidget(self.buttons)

        self.preset_combo.setCurrentIndex(
            max(0, self.preset_combo.findData(cur.get("preset") or "nextcloud")))
        self.preset_combo.currentIndexChanged.connect(lambda _i: self._preset_changed(True))
        self.url_edit.textChanged.connect(lambda _t: self._password_hint())
        self.user_edit.textChanged.connect(lambda _t: self._password_hint())
        for field in (self.url_edit, self.user_edit, self.password_edit):
            field.textChanged.connect(lambda _t: self._forget_check())
        self._preset_changed(not entry)
        self._password_hint()

    def _preset_changed(self, fill: bool) -> None:
        """Un servizio con un solo server lo compila e lo blocca."""
        p = calendar_account.preset(self.preset_combo.currentData() or "")
        if p is None:
            return
        # l'indirizzo compilato da un altro modello non resta nel campo
        ready = self.url_edit.text() in {q.url for q in calendar_account.PRESETS}
        if fill and (p.url or ready):
            self.url_edit.setText(p.url)
        self.url_edit.setEnabled(not p.fixed)
        self.help.setText(_(p.help))

    def _password_hint(self) -> None:
        self.password_edit.setPlaceholderText(
            _("lascia vuoto per mantenere quella nel portachiavi") if self._known_password()
            else _("salvata solo nel portachiavi di sistema"))

    def _known_password(self) -> str:
        """Vale solo per lo stesso server e lo stesso utente."""
        e = calendar_account.clean_entry(self.entry())
        return self._password_for(e) if e else ""

    def entry(self) -> dict:
        return {"id": self._id, "name": self.name_edit.text().strip(),
                "preset": self.preset_combo.currentData() or "custom",
                "url": self.url_edit.text().strip(), "username": self.user_edit.text().strip()}

    def password(self) -> str:
        """La password scritta ("" = tenere quella che c'era)."""
        return self.password_edit.text().strip()

    def _problem(self) -> str:
        e = self.entry()
        if not e["url"] or not e["username"]:
            return _("⚠ Server e nome utente sono obbligatori.")
        try:
            server_url(e["url"])
        except CalendarError as err:
            return "⚠ " + calendar_account.explain(str(err))
        key = calendar_account.password_key(calendar_account.clean_entry(e))
        if any(calendar_account.password_key(o) == key for o in self._others):
            return _("⚠ Un altro account usa già questo server con questo nome utente.")
        return ""

    def test_connection(self) -> None:
        if self._worker is not None:
            return
        problem = self._problem()
        acc = None if problem else calendar_account.account_from_entry(
            self.entry(), self.password() or self._known_password())
        if acc is None:
            self.status.setText(problem or _("⚠ Scrivi la password."))
            return
        self.test_btn.setEnabled(False)
        self.status.setText(_("Mi collego a {host}…").format(
            host=calendar_account.server_name(acc.url)))
        w = CalendarCheckWorker(acc, self)
        self._checked = w
        w.ok.connect(lambda cals: self._on_checked(cals) if self._checked is w else None)
        w.failed.connect(lambda err: self.status.setText("⚠ " + err) if self._checked is w else None)
        w.finished.connect(lambda: self.test_btn.setEnabled(True))
        w.finished.connect(w.deleteLater)
        w.finished.connect(self._clear_worker(w))
        self._worker = w
        w.start()

    def _forget_check(self) -> None:
        """I campi sono cambiati: l'esito della prova, anche se deve ancora
        arrivare, riguarda i dati di prima."""
        self._checked = None
        self.status.clear()

    def _clear_worker(self, w):
        def clear() -> None:
            if self._worker is w:
                self._worker = None
        return clear

    def _on_checked(self, cals: list) -> None:
        if not cals:
            self.status.setText(_("⚠ Accesso riuscito, ma l'account non ha calendari."))
            return
        names = [n if writable else _("{name} (sola lettura)").format(name=n)
                 for n, writable in cals]
        shown = ", ".join(names[:8]) + ("…" if len(names) > 8 else "")
        self.status.setText(_("✓ Connessione riuscita. Calendari: {names}").format(names=shown))

    def _on_ok(self) -> None:
        problem = self._problem()
        if problem:
            self.status.setText(problem)
            return
        self.accept()

    def done(self, r: int) -> None:
        # un QThread distrutto in esecuzione fa abortire il processo
        shutdown_workers([self._worker])
        super().done(r)


class CalendarSettings(QWidget):
    """Il contenuto della pagina «Calendario»."""

    def __init__(self, s: dict, parent: QWidget | None = None):
        super().__init__(parent)
        self._keyring_ok = secrets_store.available()
        self._s = {"calendar_accounts": calendar_account.entries(s), "calendar_default": ""}
        first = calendar_account.default_entry(s)
        self._s["calendar_default"] = first["id"] if first else ""
        self._saved = {calendar_account.password_key(e) for e in self._entries()}
        self._typed: dict[str, str] = {}        # password_key → password scritta qui

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        if not self._keyring_ok:
            note = QLabel(_(
                "⚠ Portachiavi di sistema non disponibile: la password del calendario si "
                "salva solo lì, quindi il calendario non si può attivare. Installa il modulo "
                "Python `keyring` con un portachiavi (KWallet, GNOME Keyring)."), self)
            note.setWordWrap(True)
            lay.addWidget(note)
        self.list = QListWidget(self)
        self.list.setMinimumHeight(110)
        self.list.itemDoubleClicked.connect(lambda _i: self.edit())
        self.list.currentRowChanged.connect(lambda _r: self._buttons())
        lay.addWidget(self.list)
        row = QHBoxLayout()
        self.add_btn = QPushButton(_("Aggiungi"), self)
        self.add_btn.clicked.connect(self.add)
        self.edit_btn = QPushButton(_("Modifica"), self)
        self.edit_btn.clicked.connect(self.edit)
        self.remove_btn = QPushButton(_("Rimuovi"), self)
        self.remove_btn.clicked.connect(self.remove)
        self.default_btn = QPushButton(_("Predefinito"), self)
        self.default_btn.setToolTip(_("Account in cui finiscono gli eventi nuovi. Il modello legge gli appuntamenti di tutti."))
        self.default_btn.clicked.connect(self.make_default)
        for b in (self.add_btn, self.edit_btn, self.remove_btn, self.default_btn):
            row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)
        self.status = QLabel("", self)
        self.status.setObjectName("metaLabel")
        self.status.setWordWrap(True)
        lay.addWidget(self.status)
        self.remote = QLabel("", self)
        self.remote.setWordWrap(True)
        lay.addWidget(self.remote)
        self._fill()

    def _entries(self) -> list[dict]:
        return self._s["calendar_accounts"]

    def settings(self) -> dict:
        return {"calendar_accounts": list(self._entries()),
                "calendar_default": self._s["calendar_default"]}

    def set_ollama_host(self, host: str) -> None:
        note = calendar_account.remote_ollama_note(host)
        self.remote.setText(note)
        self.remote.setVisible(bool(note))

    def password_for(self, e: dict) -> str:
        """La password scritta in questa finestra o quella salvata, per lo
        stesso server e lo stesso utente."""
        key = calendar_account.password_key(e)
        if key in self._typed:
            return self._typed[key]
        return secrets_store.load_calendar_password(key) if key in self._saved else ""

    def _fill(self, select: str = "") -> None:
        self.list.clear()
        for e in self._entries():
            base = calendar_account.default_name(e)
            text = base if e["name"] == base else f"{e['name']} — {base}"
            if e["id"] == self._s["calendar_default"]:
                text += "  · " + _("predefinito")
            if not self.password_for(e):
                text += "  · " + _("senza password")
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, e["id"])
            # altezza esplicita: vedi SettingsDialog._fill_mail_list
            item.setSizeHint(QSize(0, max(self.list.fontMetrics().height(), 16) + 2 * 8 + 6))
            self.list.addItem(item)
            if e["id"] == select:
                self.list.setCurrentItem(item)
        if self.list.currentRow() < 0 and self.list.count():
            self.list.setCurrentRow(0)
        self.status.setText(
            "" if self._entries() else _("Nessun account: aggiungine uno per usare 📅."))
        self._buttons()

    def selected(self) -> dict | None:
        item = self.list.currentItem()
        aid = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        return next((e for e in self._entries() if e["id"] == aid), None)

    def _buttons(self) -> None:
        e, ok = self.selected(), self._keyring_ok
        self.add_btn.setEnabled(ok)
        self.edit_btn.setEnabled(ok and e is not None)
        self.remove_btn.setEnabled(ok and e is not None)
        self.default_btn.setEnabled(ok and e is not None and e["id"] != self._s["calendar_default"])

    def open_dialog(self, e: dict | None) -> CalendarAccountDialog:
        others = [o for o in self._entries() if e is None or o["id"] != e["id"]]
        return CalendarAccountDialog(e, others, self.password_for, self)

    def apply_dialog(self, dlg: CalendarAccountDialog) -> None:
        e = calendar_account.put_entry(self._s, dlg.entry())
        if dlg.password():
            self._typed[calendar_account.password_key(e)] = dlg.password()
        self._fill(e["id"])

    def _run(self, e: dict | None) -> None:
        dlg = self.open_dialog(e)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.apply_dialog(dlg)
        dlg.deleteLater()

    def add(self) -> None:
        self._run(None)

    def edit(self) -> None:
        e = self.selected()
        if e is not None and self._keyring_ok:
            self._run(e)

    def remove(self) -> None:
        """Toglie l'account dall'elenco (e la sua password con «Salva»)."""
        e = self.selected()
        if e is not None:
            self._typed.pop(calendar_account.password_key(e), None)
            calendar_account.remove_entry(self._s, e["id"])
            self._fill()

    def make_default(self) -> None:
        e = self.selected()
        if e is not None:
            self._s["calendar_default"] = e["id"]
            self._fill(e["id"])

    def save_passwords(self) -> bool:
        """Con «Salva»: le password scritte vanno nel portachiavi, quelle degli
        account tolti o cambiati si cancellano. False se il portachiavi
        rifiuta (la password non va mai nel file)."""
        if not self._keyring_ok:
            return True
        now = {calendar_account.password_key(e) for e in self._entries()}
        results = [secrets_store.save_calendar_password(k, pw)
                   for k, pw in self._typed.items() if k in now]
        if not all(results):
            return False
        left = [k for k in sorted(self._saved - now) if not secrets_store.save_calendar_password(k, "")]
        if left:
            QMessageBox.warning(
                self, _("Portachiavi"),
                _("La password di questi account è rimasta nel portachiavi: {addresses}. "
                  "Puoi toglierla dal programma del portachiavi.").format(addresses=", ".join(left)))
        return True
