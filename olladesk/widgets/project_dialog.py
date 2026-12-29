"""Finestra «Impostazioni del progetto» (0.11, G2): con cosa nascono le chat
del progetto e le istruzioni comuni.

Il dialogo non salva niente: `settings()` restituisce le scelte, che la
finestra principale passa al motore solo con «Salva».
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .. import config, context
from ..i18n import _
from .chat_area import FILE_FILTER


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

        self.paths = QListWidget(self)
        self.paths.setObjectName("projectPaths")
        self.paths.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
        self.paths.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.paths.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.paths.setFixedHeight(84)
        for p in s["paths"]:
            self._add_path(p)
        paths_box = QWidget(self)
        box = QVBoxLayout(paths_box)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(6)
        box.addWidget(self.paths)
        row = QHBoxLayout()
        folder_btn = QPushButton(_("Aggiungi cartella…"), self)
        folder_btn.clicked.connect(self._pick_folder)
        file_btn = QPushButton(_("Aggiungi file…"), self)
        file_btn.clicked.connect(self._pick_files)
        self.remove_btn = QPushButton(_("Togli"), self)
        self.remove_btn.clicked.connect(self._remove_selected)
        self.paths.itemSelectionChanged.connect(self._sync)
        for b in (folder_btn, file_btn, self.remove_btn):
            b.setAutoDefault(False)
            row.addWidget(b)
        row.addStretch(1)
        box.addLayout(row)
        form.addRow(_("Cartelle e file:"), paths_box)

        self.tools_combo = QComboBox(self)
        for level, label in (("off", _("Strumenti spenti")), ("read", _("Solo lettura")),
                             ("write", _("Scrivere file"))):
            self.tools_combo.addItem(label, level)
        self.tools_combo.setToolTip(_("Ogni modifica va confermata. «Accesso completo» si "
                                      "accende solo dentro una conversazione."))
        self._select(self.tools_combo, s["tools"])
        form.addRow(_("Strumenti 🔧:"), self.tools_combo)

        self.model_combo = QComboBox(self)
        self.model_combo.addItem(_("— da scegliere ogni volta —"), "")
        for m in models:
            self.model_combo.addItem(m, m)
        if s["model"] and s["model"] not in models:
            # senza elenco (Ollama spento) non si sa se è installato
            self.model_combo.addItem(
                _("{model} (non installato)").format(model=s["model"]) if models else s["model"],
                s["model"])
        self._select(self.model_combo, s["model"])
        form.addRow(_("Modello:"), self.model_combo)

        self.mail_combo = QComboBox(self)
        self.mail_combo.addItem(_("Spenta"), None)
        if mail_accounts:
            self.mail_combo.addItem(_("Casella predefinita"), "")
        for e in mail_accounts:
            self.mail_combo.addItem(e["name"], e["id"])
        mailbox = s["mail_account"] if s["mail"] else None
        if self.mail_combo.findData(mailbox) < 0 and mailbox is not None:
            self.mail_combo.addItem(_("(casella non più configurata)"), mailbox)
        self._select(self.mail_combo, mailbox)
        self.mail_combo.setEnabled(self.mail_combo.count() > 1)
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

    @staticmethod
    def _select(combo: QComboBox, value) -> None:
        # findData(None) non trova la voce senza dato: si confronta a mano
        combo.setCurrentIndex(next((i for i in range(combo.count())
                                    if combo.itemData(i) == value), 0))

    def _sync(self) -> None:
        n = len(self.instructions.toPlainText().strip())
        self.count.setText(
            _("Valgono in tutte le chat del progetto, anche in quelle che ci sono già. "
              "{n} caratteri su {max}.").format(n=n, max=config.MAX_PROJECT_INSTRUCTIONS))
        self.save_btn.setEnabled(n <= config.MAX_PROJECT_INSTRUCTIONS)
        self.remove_btn.setEnabled(bool(self.paths.selectedItems()))

    # -- cartelle e file

    def _paths(self) -> list[str]:
        return [self.paths.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.paths.count())]

    def _add_path(self, path: str) -> None:
        p = Path(path)
        there = p.exists()
        item = QListWidgetItem(("📁 " if p.is_dir() else "📄 " if there else "⚠ ") + path)
        item.setData(Qt.ItemDataRole.UserRole, path)
        item.setToolTip(path if there else _("Non c'è più: {path}").format(path=path))
        self.paths.addItem(item)

    def add_paths(self, paths: list[str]) -> None:
        refused = []
        for path in paths:
            p = Path(path)
            if path in self._paths():
                continue
            if self.paths.count() >= config.MAX_PROJECT_PATHS or (
                    not p.is_dir() and context.classify(p) == "unknown"):
                refused.append(p.name)
                continue
            self._add_path(path)
        if refused:
            QMessageBox.information(
                self, self.windowTitle(),
                _("Non aggiunti, perché il tipo non è supportato o le voci sono già {max}: "
                  "{names}").format(max=config.MAX_PROJECT_PATHS, names=", ".join(refused)))

    def _pick_folder(self) -> None:
        path = QFileDialog.getExistingDirectory(self, _("Aggiungi cartella"))
        if path:
            self.add_paths([path])

    def _pick_files(self) -> None:
        paths, _f = QFileDialog.getOpenFileNames(self, _("Aggiungi file"), "", _(FILE_FILTER))
        self.add_paths(paths)

    def _remove_selected(self) -> None:
        for item in self.paths.selectedItems():
            self.paths.takeItem(self.paths.row(item))
        self._sync()

    # -- esito

    def settings(self) -> dict:
        mailbox = self.mail_combo.currentData()
        return config.project_settings({
            "paths": self._paths(),
            "tools": self.tools_combo.currentData(),
            "model": self.model_combo.currentData(),
            "mail": mailbox is not None,
            "mail_account": mailbox or "",
            "calendar": self.calendar_check.isChecked(),
            "instructions": self.instructions.toPlainText(),
        })
