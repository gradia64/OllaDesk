"""Dialogo di un account di posta (0.8, A2): servizio, indirizzo, server,
password e «Prova la connessione».

La pagina «Posta» delle Impostazioni mostra l'elenco degli account e apre
questo dialogo per aggiungerne o modificarne uno. Il dialogo non scrive
niente: restituisce la voce (`entry()`) e la password scritta
(`password()`), che la pagina salva nel portachiavi solo con «Salva».
"""
from __future__ import annotations

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .. import mail_account
from ..i18n import _
from ..ollama_client import shutdown_workers
from .steppers import IntStepper


class MailCheckWorker(QThread):
    """«Prova la connessione»: accesso e cartelle, in un thread perché un
    server lento non blocchi la finestra."""

    ok = Signal(int, bool)      # cartelle, è Gmail
    failed = Signal(str)        # messaggio già spiegato all'utente

    def __init__(self, account, parent=None):
        super().__init__(parent)
        self._account = account
        self._box = None

    def run(self) -> None:
        from ..mail import MailError, Mailbox
        self._box = Mailbox(self._account)
        try:
            folders = self._box.folders()
            self.ok.emit(len(folders), self._box.gmail)
        except MailError as e:
            self.failed.emit(mail_account.explain(str(e), self._account))
        finally:
            self._box.close()

    def stop(self) -> None:
        if self._box is not None:
            self._box.abort()


class MailAccountDialog(QDialog):
    """Aggiunge (entry None) o modifica un account.

    `others`: gli altri account, per rifiutare un indirizzo già usato.
    `known_password`: la password già nota per l'indirizzo dell'account (nel
    portachiavi o scritta prima in questa sessione), "" se non c'è.
    """

    def __init__(self, entry: dict | None, others: list[dict], known_password: str = "",
                 parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle(_("Modifica l'account") if entry else _("Aggiungi un account"))
        self.setMinimumWidth(520)
        cur = entry or {}
        self._id = cur.get("id") or mail_account.new_id()
        self._others = others
        self._old_address = cur.get("address", "")
        self._known_password = known_password
        self._worker: MailCheckWorker | None = None

        lay = QVBoxLayout(self)
        form = QFormLayout()
        form.setSpacing(10)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.preset_combo = QComboBox(self)
        for p in mail_account.PRESETS:
            self.preset_combo.addItem(_(p.label), p.key)
        self.name_edit = QLineEdit(cur.get("name", "") if cur.get("name") != self._old_address
                                   else "", self)
        self.name_edit.setPlaceholderText(_("come l'indirizzo"))
        self.address_edit = QLineEdit(self._old_address, self)
        self.address_edit.setPlaceholderText(_("nome@esempio.it"))
        self.user_edit = QLineEdit(cur.get("username", ""), self)
        self.user_edit.setPlaceholderText(_("come l'indirizzo"))
        self.host_edit = QLineEdit(cur.get("host", ""), self)
        self.host_edit.setPlaceholderText("imap.esempio.it")
        self.port_spin = IntStepper(self)
        self.port_spin.setRange(1, 65535)
        self.port_spin.setValue(int(cur.get("port") or 993))
        self.port_spin.setMaximumWidth(240)
        self.security_combo = QComboBox(self)
        self.security_combo.addItem("TLS", "tls")
        self.security_combo.addItem("STARTTLS", "starttls")
        self.security_combo.setCurrentIndex(
            max(0, self.security_combo.findData(cur.get("security", "tls"))))
        self.security_combo.setMaximumWidth(240)
        self.password_edit = QLineEdit("", self)
        self.password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.password_edit.setPlaceholderText(
            _("lascia vuoto per mantenere quella nel portachiavi") if known_password
            else _("salvata solo nel portachiavi di sistema"))

        form.addRow(_("Servizio:"), self.preset_combo)
        form.addRow(_("Nome:"), self.name_edit)
        form.addRow(_("Indirizzo:"), self.address_edit)
        form.addRow(_("Nome utente:"), self.user_edit)
        form.addRow(_("Server IMAP:"), self.host_edit)
        form.addRow(_("Porta:"), self.port_spin)
        form.addRow(_("Sicurezza:"), self.security_combo)
        form.addRow(_("Password:"), self.password_edit)
        lay.addLayout(form)

        self.help = QLabel("", self)
        self.help.setObjectName("metaLabel")
        self.help.setWordWrap(True)
        self.help.setTextFormat(Qt.TextFormat.RichText)
        self.help.setOpenExternalLinks(True)
        lay.addWidget(self.help)

        row = QHBoxLayout()
        self.test_btn = QPushButton(_("Prova la connessione"), self)
        self.test_btn.clicked.connect(self.test_connection)
        row.addWidget(self.test_btn)
        row.addStretch(1)
        lay.addLayout(row)
        self.status = QLabel("", self)
        self.status.setWordWrap(True)
        lay.addWidget(self.status)

        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel, self)
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setText(_("OK"))
        self.buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(_("Annulla"))
        self.buttons.accepted.connect(self._on_ok)
        self.buttons.rejected.connect(self.reject)
        lay.addWidget(self.buttons)

        key = cur.get("preset") or ("custom" if cur.get("host") else "gmail")
        self.preset_combo.setCurrentIndex(max(0, self.preset_combo.findData(key)))
        self.preset_combo.currentIndexChanged.connect(lambda _i: self._preset_changed(True))
        self._preset_changed(not entry)

    def _preset_changed(self, fill: bool) -> None:
        """Un modello già pronto compila server, porta e sicurezza e li blocca;
        «Altro server IMAP» li lascia scrivere."""
        p = mail_account.preset(self.preset_combo.currentData() or "")
        if p is not None and fill and p.key != "custom":
            self.host_edit.setText(p.host)
            self.port_spin.setValue(p.port)
            self.security_combo.setCurrentIndex(self.security_combo.findData(p.security))
        free = p is not None and p.key == "custom"
        for wid in (self.host_edit, self.port_spin, self.security_combo):
            wid.setEnabled(free)
        self.help.setText(_(p.help) if p is not None else "")

    def entry(self) -> dict:
        address = self.address_edit.text().strip()
        return {
            "id": self._id,
            "name": self.name_edit.text().strip() or address,
            "preset": self.preset_combo.currentData() or "custom",
            "address": address,
            "username": self.user_edit.text().strip(),
            "host": self.host_edit.text().strip(),
            "port": self.port_spin.value(),
            "security": self.security_combo.currentData() or "tls",
        }

    def password(self) -> str:
        """La password scritta ("" = tenere quella che c'era)."""
        return self.password_edit.text()

    def _usable_password(self) -> str:
        typed = self.password_edit.text()
        if typed:
            return typed
        same = self.address_edit.text().strip().lower() == self._old_address.lower()
        return self._known_password if same else ""

    def _problem(self) -> str:
        e = self.entry()
        if not e["address"] or not e["host"]:
            return _("⚠ Indirizzo e server sono obbligatori.")
        if any(o["address"].lower() == e["address"].lower() for o in self._others):
            return _("⚠ Un altro account usa già questo indirizzo.")
        return ""

    def test_connection(self) -> None:
        if self._worker is not None:
            return
        problem = self._problem()
        if problem:
            self.status.setText(problem)
            return
        acc = mail_account.account_from_entry(self.entry(), self._usable_password())
        if acc is None:
            self.status.setText(_("⚠ Scrivi la password."))
            return
        self.test_btn.setEnabled(False)
        self.status.setText(_("Mi collego a {host}…").format(host=acc.host))
        w = MailCheckWorker(acc, self)
        w.ok.connect(self._on_ok_check)
        w.failed.connect(lambda err: self.status.setText("⚠ " + err))
        w.finished.connect(lambda: self.test_btn.setEnabled(True))
        w.finished.connect(w.deleteLater)
        w.finished.connect(self._clear_worker(w))
        self._worker = w
        w.start()

    def _clear_worker(self, w):
        def clear() -> None:
            if self._worker is w:
                self._worker = None
        return clear

    def _on_ok_check(self, folders: int, gmail: bool) -> None:
        msg = _("✓ Connessione riuscita: {n} cartelle.").format(n=folders)
        if gmail:
            msg += " " + _("Account Gmail: le ricerche usano tutta la posta.")
        self.status.setText(msg)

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
