"""Campi comuni alle finestre di un progetto e di un'attività programmata:
cartelle e file, modello, casella di posta."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .. import config, context
from ..i18n import _
from .chat_area import FILE_FILTER


def select_data(combo: QComboBox, value) -> None:
    # findData(None) non trova la voce senza dato: si confronta a mano
    combo.setCurrentIndex(next((i for i in range(combo.count())
                                if combo.itemData(i) == value), 0))


def fill_models(combo: QComboBox, none_label: str, models: list[str], model: str) -> None:
    """`models` vuoto = server spento: non si sa che cosa è installato."""
    combo.addItem(none_label, "")
    for m in models:
        combo.addItem(m, m)
    if model and model not in models:
        combo.addItem(_("{model} (non installato)").format(model=model) if models else model, model)
    select_data(combo, model)


def fill_mailboxes(combo: QComboBox, accounts: list[dict], mailbox: str | None) -> None:
    """`mailbox`: None = spenta, "" = la predefinita."""
    combo.addItem(_("Spenta"), None)
    if accounts:
        combo.addItem(_("Casella predefinita"), "")
    for e in accounts:
        combo.addItem(e["name"], e["id"])
    if mailbox is not None and all(combo.itemData(i) != mailbox for i in range(combo.count())):
        combo.addItem(_("(casella non più configurata)"), mailbox)
    select_data(combo, mailbox)
    combo.setEnabled(combo.count() > 1)


class PathPicker(QWidget):
    changed = Signal()

    def __init__(self, paths: list[str], parent: QWidget | None = None):
        super().__init__(parent)
        self.list = QListWidget(self)
        self.list.setObjectName("projectPaths")
        self.list.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
        self.list.setTextElideMode(Qt.TextElideMode.ElideMiddle)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setFixedHeight(84)
        for p in paths:
            self._add(p)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(6)
        box.addWidget(self.list)
        row = QHBoxLayout()
        folder_btn = QPushButton(_("Aggiungi cartella…"), self)
        folder_btn.clicked.connect(self._pick_folder)
        file_btn = QPushButton(_("Aggiungi file…"), self)
        file_btn.clicked.connect(self._pick_files)
        self.remove_btn = QPushButton(_("Togli"), self)
        self.remove_btn.setEnabled(False)
        self.remove_btn.clicked.connect(self._remove_selected)
        self.list.itemSelectionChanged.connect(
            lambda: self.remove_btn.setEnabled(bool(self.list.selectedItems())))
        for b in (folder_btn, file_btn, self.remove_btn):
            b.setAutoDefault(False)
            row.addWidget(b)
        row.addStretch(1)
        box.addLayout(row)

    def paths(self) -> list[str]:
        return [self.list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.list.count())]

    def _add(self, path: str) -> None:
        p = Path(path)
        there = p.exists()
        item = QListWidgetItem(("📁 " if p.is_dir() else "📄 " if there else "⚠ ") + path)
        item.setData(Qt.ItemDataRole.UserRole, path)
        item.setToolTip(path if there else _("Non c'è più: {path}").format(path=path))
        self.list.addItem(item)

    def add_paths(self, paths: list[str]) -> None:
        refused = []
        for path in paths:
            p = Path(path)
            if path in self.paths():
                continue
            if self.list.count() >= config.MAX_PROJECT_PATHS or (
                    not p.is_dir() and context.classify(p) == "unknown"):
                refused.append(p.name)
                continue
            self._add(path)
        self.changed.emit()
        if refused:
            QMessageBox.information(
                self, self.window().windowTitle(),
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
        for item in self.list.selectedItems():
            self.list.takeItem(self.list.row(item))
        self.changed.emit()
