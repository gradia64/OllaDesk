"""Finestra «Impostazioni del progetto» (0.11, G2): con cosa nascono le chat
del progetto e le istruzioni comuni.

Il dialogo non salva niente: `settings()` restituisce le scelte, che la
finestra principale passa al motore solo con «Salva».
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

from .. import config
from ..i18n import _
from .access_fields import PathPicker, fill_mailboxes, fill_models, select_data


class ProjectSettingsDialog(QDialog):
    """`settings`: come da `ChatEngine.project_settings`. `models`: nomi dei
    modelli installati (vuoto se Ollama non risponde). `mail_accounts`: gli
    account configurati. `from_chat`: le scelte arrivano da una chat e non
    sono ancora del progetto."""

    def __init__(self, name: str, settings: dict, models: list[str], mail_accounts: list[dict],
                 calendar: bool, from_chat: bool = False, parent: QWidget | None = None):
        super().__init__(parent)
        s = config.project_settings(settings)
        self.setWindowTitle(_("Impostazioni del progetto «{name}»").format(name=name))
        self.setMinimumWidth(640)
        lay = QVBoxLayout(self)
        lay.setSpacing(10)
        intro = QLabel(
            (_("Scelte copiate dalla conversazione: controllale, valgono solo dopo «Salva».") + "\n"
             if from_chat else "")
            + _("Le chat nuove del progetto nascono così. Quelle che ci sono già non cambiano, "
                "tranne che per le istruzioni."), self)
        intro.setWordWrap(True)
        lay.addWidget(intro)

        form = QFormLayout()
        form.setSpacing(10)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        lay.addLayout(form)

        picker = PathPicker(s["paths"], self)
        self.paths, self.remove_btn, self.add_paths = picker.list, picker.remove_btn, picker.add_paths
        self._picker = picker
        form.addRow(_("Cartelle e file:"), picker)

        self.tools_combo = QComboBox(self)
        for level, label in (("off", _("Strumenti spenti")), ("read", _("Solo lettura")),
                             ("write", _("Scrivere file"))):
            self.tools_combo.addItem(label, level)
        self.tools_combo.setToolTip(_("Ogni modifica va confermata. «Accesso completo» si "
                                      "accende solo dentro una conversazione."))
        select_data(self.tools_combo, s["tools"])
        form.addRow(_("Strumenti 🔧:"), self.tools_combo)

        self.model_combo = QComboBox(self)
        fill_models(self.model_combo, _("— da scegliere ogni volta —"), models, s["model"])
        form.addRow(_("Modello:"), self.model_combo)

        self.mail_combo = QComboBox(self)
        fill_mailboxes(self.mail_combo, mail_accounts, s["mail_account"] if s["mail"] else None)
        form.addRow(_("Posta ✉:"), self.mail_combo)

        self.calendar_check = QCheckBox(_("Il modello può usare il calendario"), self)
        self.calendar_check.setChecked(s["calendar"])
        self.calendar_check.setEnabled(calendar or s["calendar"])
        form.addRow(_("Calendario 📅:"), self.calendar_check)

        self.instructions = QPlainTextEdit(s["instructions"], self)
        self.instructions.setObjectName("projectInstructions")
        self.instructions.setPlaceholderText(
            _("Per esempio: nel riepilogo scrivi le date come 2026-12-31."))
        self.instructions.setTabChangesFocus(True)
        self.instructions.setMinimumHeight(90)
        self.instructions.textChanged.connect(self._sync)
        self.count = QLabel(self)
        self.count.setObjectName("metaLabel")
        self.count.setWordWrap(True)
        form.addRow(_("Istruzioni:"), self.instructions)
        # riga a sé: dentro un layout annidato il testo a capo finiva sul riquadro
        form.addRow("", self.count)
        for i in range(form.rowCount()):
            label = form.itemAt(i, QFormLayout.ItemRole.LabelRole)
            if label is not None and label.widget() is not None:
                label.widget().ensurePolished()     # larghezza col carattere del tema
                label.widget().setMinimumWidth(label.widget().sizeHint().width())

        self.buttons = QDialogButtonBox(self)
        self.save_btn = self.buttons.addButton(_("Salva"), QDialogButtonBox.ButtonRole.AcceptRole)
        self.buttons.addButton(_("Annulla"), QDialogButtonBox.ButtonRole.RejectRole)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        lay.addWidget(self.buttons)
        self._sync()

    def showEvent(self, event) -> None:
        # Qt limita l'altezza iniziale a due terzi dello schermo senza contare
        # le righe a capo: i pulsanti finivano sopra l'elenco delle cartelle
        self.setMinimumHeight(self.layout().totalHeightForWidth(self.minimumWidth()))
        super().showEvent(event)

    def _sync(self) -> None:
        n = len(self.instructions.toPlainText().strip())
        self.count.setText(
            _("Valgono in tutte le chat del progetto, anche in quelle che ci sono già. "
              "{n} caratteri su {max}.").format(n=n, max=config.MAX_PROJECT_INSTRUCTIONS))
        self.save_btn.setEnabled(n <= config.MAX_PROJECT_INSTRUCTIONS)

    # -- esito

    def settings(self) -> dict:
        mailbox = self.mail_combo.currentData()
        return config.project_settings({
            "paths": self._picker.paths(),
            "tools": self.tools_combo.currentData(),
            "model": self.model_combo.currentData(),
            "mail": mailbox is not None,
            "mail_account": mailbox or "",
            "calendar": self.calendar_check.isChecked(),
            "instructions": self.instructions.toPlainText(),
        })
