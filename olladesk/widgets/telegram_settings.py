"""Pagina «Telegram» delle Impostazioni: bot, chat a cui scrivere e prova.

Il token va solo nel portachiavi; in settings.json resta l'ID della chat.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .. import secrets_store, telegram
from ..i18n import _


class TelegramSettings(QWidget):
    def __init__(self, s: dict, parent: QWidget | None = None):
        super().__init__(parent)
        self._keyring_ok = secrets_store.available()
        self._saved = bool(secrets_store.load_telegram_token())
        self._remove = False
        self._worker: telegram.SendWorker | None = None

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        if not self._keyring_ok:
            lay.addWidget(self._label(_(
                "⚠ Portachiavi di sistema non disponibile: il token del bot si salva solo lì, "
                "quindi gli avvisi su Telegram non si possono attivare. Installa il modulo Python "
                "`keyring` con un portachiavi (KWallet, GNOME Keyring).")))
        form = QFormLayout()
        form.setSpacing(10)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        row = QHBoxLayout()
        self.token_edit = QLineEdit(self)
        self.token_edit.setEchoMode(QLineEdit.EchoMode.Password)
        row.addWidget(self.token_edit, 1)
        self.remove_btn = QPushButton(_("Rimuovi"), self)
        self.remove_btn.setToolTip(_("Elimina il token salvato: gli avvisi non partono più"))
        self.remove_btn.clicked.connect(self._forget)
        row.addWidget(self.remove_btn)
        form.addRow(_("Token del bot:"), row)
        self.chat_edit = QLineEdit(str(s.get("telegram_chat") or ""), self)
        self.chat_edit.setPlaceholderText("123456789")
        self.chat_edit.setToolTip(_("Il numero della chat con te, quello di un gruppo (comincia con "
                                    "«-») o il nome di un canale (@nome)"))
        form.addRow(_("ID della chat:"), self.chat_edit)
        lay.addLayout(form)

        lay.addWidget(self._label(_(
            "Il bot si crea su Telegram con @BotFather, che dà il token: meglio uno solo per "
            "OllaDesk. Poi apri il bot e premi «Avvia», altrimenti non può scriverti."), "metaLabel"))
        lay.addWidget(self._label("⚠ " + telegram.privacy_note()))

        row = QHBoxLayout()
        self.test_btn = QPushButton(_("Invia un messaggio di prova"), self)
        self.test_btn.clicked.connect(self.send_test)
        row.addWidget(self.test_btn)
        row.addStretch(1)
        lay.addLayout(row)
        self.status = self._label("")
        lay.addWidget(self.status)

        self.token_edit.textChanged.connect(self._sync)
        self.chat_edit.textChanged.connect(self._sync)
        self._sync()

    def _label(self, text: str, name: str = "") -> QLabel:
        label = QLabel(text, self)
        label.setObjectName(name)
        label.setWordWrap(True)
        label.setTextFormat(Qt.TextFormat.PlainText)
        return label

    def _sync(self) -> None:
        self.status.clear()
        self.token_edit.setPlaceholderText(
            _("il token verrà rimosso al salvataggio") if self._remove
            else _("lascia vuoto per mantenere quello nel portachiavi") if self._saved
            else _("salvato solo nel portachiavi di sistema"))
        self.token_edit.setEnabled(self._keyring_ok)
        self.remove_btn.setEnabled(self._saved and not self._remove)
        self.test_btn.setEnabled(self._worker is None and self._keyring_ok)

    def _forget(self) -> None:
        self._remove = True
        self.token_edit.clear()
        self._sync()

    def _token(self) -> str:
        typed = self.token_edit.text().strip()
        return typed or ("" if self._remove else secrets_store.load_telegram_token())

    def send_test(self) -> None:
        """Con i dati scritti ora, anche se non ancora salvati."""
        token, chat = self._token(), self.chat_edit.text().strip()
        if not token or not chat:
            self.status.setText("⚠ " + _("Scrivi il token del bot e l'ID della chat."))
            return
        self.status.setText(_("Invio in corso…"))
        w = telegram.SendWorker(token, chat, _("Messaggio di prova di OllaDesk: gli avvisi delle "
                                               "attività arriveranno qui."), self)
        self._worker = w
        w.done.connect(self._on_test)
        w.finished.connect(w.deleteLater)
        self.test_btn.setEnabled(False)
        w.start()

    def _on_test(self, code: str) -> None:
        self._worker = None
        self.test_btn.setEnabled(True)
        self.status.setText("⚠ " + telegram.explain(code) if code
                            else _("✓ Messaggio mandato: controlla su Telegram."))

    def workers(self) -> list:
        return [self._worker]

    def settings(self) -> dict:
        return {"telegram_chat": self.chat_edit.text().strip()}

    def save_token(self) -> bool:
        """False se il portachiavi rifiuta."""
        typed = self.token_edit.text().strip()
        if not typed and not self._remove:
            return True
        return secrets_store.save_telegram_token(typed)
