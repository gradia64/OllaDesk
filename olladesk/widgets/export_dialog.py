"""Scelte per esportare una conversazione; cartella e nome si scelgono dopo,
nella finestra di salvataggio del sistema."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from ..export import FORMATS
from ..i18n import _


class ExportDialog(QDialog):
    """`ext`: formato proposto. `answering`: in quella chat c'è una risposta in
    corso, che nel file non ci sarà."""

    def __init__(self, title: str, ext: str, answering: bool = False,
                 parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle(_("Esporta conversazione"))
        self.setMinimumWidth(460)
        lay = QVBoxLayout(self)
        lay.setSpacing(10)
        name = self._label(title)
        font = name.font()
        font.setBold(True)
        name.setFont(font)
        lay.addWidget(name)

        form = QFormLayout()
        self.format_combo = QComboBox(self)
        for e, label in FORMATS:
            self.format_combo.addItem(label, e)
        self.format_combo.setCurrentIndex(max(0, self.format_combo.findData(ext)))
        form.addRow(_("Formato:"), self.format_combo)
        lay.addLayout(form)

        self.thinking_check = QCheckBox(_("Includi il ragionamento 🧠"), self)
        self.tools_check = QCheckBox(_("Includi gli strumenti usati 🔧"), self)
        lay.addWidget(self.thinking_check)
        lay.addWidget(self.tools_check)
        lay.addWidget(self._label(_(
            "Possono contenere testi di mail e file che nelle risposte non si vedono."), dim=True))
        lay.addWidget(self._label(_(
            "Di allegati e immagini resta solo il nome. La conversazione non cambia."), dim=True))
        if answering:
            lay.addWidget(self._label(_("La risposta in corso non entra nel file: per averla, "
                                        "esporta quando è finita."), dim=True))

        buttons = QDialogButtonBox(self)
        self.export_btn = buttons.addButton(_("Scegli dove salvare…"),
                                            QDialogButtonBox.ButtonRole.AcceptRole)
        self.export_btn.setDefault(True)
        buttons.addButton(_("Annulla"), QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)

    def _label(self, text: str, dim: bool = False) -> QLabel:
        label = QLabel(self)
        label.setTextFormat(Qt.TextFormat.PlainText)   # il titolo può contenere «<…>»
        label.setText(text)
        label.setWordWrap(True)
        if dim:
            label.setObjectName("metaLabel")
        return label

    def choices(self) -> tuple[str, bool, bool]:
        """Estensione, ragionamento, strumenti."""
        return (self.format_combo.currentData(), self.thinking_check.isChecked(),
                self.tools_check.isChecked())
