"""Barra laterale in stile ChatGPT: elenco conversazioni + azioni."""
from __future__ import annotations

import datetime
import unicodedata

from PySide6.QtCore import QEvent, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPushButton,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .. import __version__, icons, theme
from ..i18n import N_, _


# spazio orizzontale di una voce oltre al testo: margini (6 + 6) e padding
# (8 + 8) di QListWidget::item nel QSS di theme.py, più un po' di respiro
ITEM_CHROME_W = 34
PROJECT_ROLE = Qt.ItemDataRole.UserRole + 1    # id del progetto, sulla riga del progetto
INDENT_ROLE = Qt.ItemDataRole.UserRole + 2     # True: chat dentro un progetto aperto
INDENT = "      "                              # rientro delle chat di un progetto
FOLDER_ICON_W = 24                             # icona di un progetto e suo spazio
ADD_BTN_W = 24                                 # «+» in fondo alla riga di un progetto

# gruppi dell'elenco, dal più recente: (chiave, etichetta da tradurre)
DATE_GROUPS = (
    ("today", N_("Oggi")),
    ("yesterday", N_("Ieri")),
    ("week", N_("Ultimi 7 giorni")),
    ("month", N_("Ultimi 30 giorni")),
    ("older", N_("Più vecchie")),
)


def date_group(ts: float, now: datetime.datetime | None = None) -> str:
    """Gruppo di una conversazione dall'ultima modifica (giorni del calendario
    locale, non intervalli di 24 ore)."""
    now = now or datetime.datetime.now()
    try:
        day = datetime.datetime.fromtimestamp(float(ts or 0)).date()
    except (OverflowError, OSError, ValueError):
        return "older"
    days = (now.date() - day).days
    if days <= 0:
        return "today"   # anche date nel futuro (orologio spostato)
    if days == 1:
        return "yesterday"
    if days < 7:
        return "week"
    if days < 30:
        return "month"
    return "older"


def _fold(text: str) -> str:
    """Testo per la ricerca: senza maiuscole né accenti («Città» trova «citta»)."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


class ChatSidebar(QWidget):
    newChatRequested = Signal()
    chatSelected = Signal(str)      # id conversazione
    chatRenamed = Signal(str, str)  # id, nuovo titolo
    chatDeleted = Signal(str)       # id
    chatArchived = Signal(str, bool)  # id, True = archivia / False = ripristina
    chatExported = Signal(str)        # id: si sceglie formato e cartella
    chatMoved = Signal(str, str)      # id, progetto ("" = fuori dai progetti)
    projectCreated = Signal(str, str)  # nome, chat da metterci ("" = nessuna)
    newChatInProject = Signal(str)     # id del progetto
    projectRenamed = Signal(str, str)  # id, nuovo nome
    projectDeleted = Signal(str)       # id
    projectSettingsRequested = Signal(str)          # id
    projectSettingsFromChat = Signal(str, str)      # id del progetto, chat da cui copiarle
    modelsRequested = Signal()
    tasksRequested = Signal()
    companionRequested = Signal()
    settingsRequested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("sidebar")
        self.setFixedWidth(248)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 12, 10, 10)
        lay.setSpacing(8)

        header = QHBoxLayout()
        title = QLabel("OllaDesk", self)
        title.setStyleSheet("font-weight: 700; font-size: 14px;")
        header.addWidget(title)
        header.addStretch(1)
        version = QLabel(f"v{__version__}", self)
        version.setObjectName("metaLabel")
        version.setToolTip(_('Versione di OllaDesk: {version}').format(version=__version__))
        header.addWidget(version)
        lay.addLayout(header)

        # in cima ciò che crea (chat e progetto), sotto ciò che cambia
        # l'elenco (ricerca e archivio)
        top_row = QHBoxLayout()
        top_row.setSpacing(6)
        self.new_btn = QPushButton(_("Nuova chat"), self)
        self.new_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.new_btn.setToolTip(_("Nuova conversazione (Ctrl+N)"))
        self.new_btn.clicked.connect(self.newChatRequested.emit)
        top_row.addWidget(self.new_btn, 1)
        self.project_btn = QPushButton(self)
        self.project_btn.setObjectName("archiveBtn")     # stesso aspetto compatto
        self.project_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.project_btn.setToolTip(_("Nuovo progetto, per raggruppare le conversazioni"))
        self.project_btn.setAccessibleName(_("Nuovo progetto"))
        self.project_btn.clicked.connect(lambda: self._ask_new_project())
        self.project_btn.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Preferred)
        top_row.addWidget(self.project_btn)
        lay.addLayout(top_row)
        # stessa altezza di «Nuova chat»: l'emoji alzerebbe il pulsante
        self.project_btn.setFixedHeight(self.new_btn.sizeHint().height())

        # ricerca nei titoli: vale per l'elenco mostrato (conversazioni o archivio)
        self.search = QLineEdit(self)
        self.search.setObjectName("chatSearch")
        self.search.setPlaceholderText(_("Cerca conversazioni"))
        self.search.setToolTip(_("Filtra le conversazioni per titolo (Ctrl+K)"))
        self.search.setClearButtonEnabled(True)
        self._search_action = QAction(self.search)
        self.search.addAction(self._search_action, QLineEdit.ActionPosition.LeadingPosition)
        self.search.textChanged.connect(lambda _t: self.set_chats(self._chats, self._current_id))
        QShortcut(QKeySequence("Escape"), self.search, self.search.clear,
                  context=Qt.ShortcutContext.WidgetShortcut)
        search_row = QHBoxLayout()
        search_row.setSpacing(6)
        search_row.addWidget(self.search, 1)
        # passa dall'elenco principale all'archivio e ritorno; nascosto finché
        # non c'è nulla di archiviato
        self.archive_btn = QPushButton(self)
        self.archive_btn.setObjectName("archiveBtn")
        self.archive_btn.setCheckable(True)
        self.archive_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.archive_btn.clicked.connect(self._toggle_archive)
        # compatto: lo spazio della riga resta alla ricerca
        self.archive_btn.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Preferred)
        self.archive_btn.setMaximumWidth(64)
        self.archive_btn.setFixedHeight(self.new_btn.sizeHint().height())
        search_row.addWidget(self.archive_btn)
        lay.addLayout(search_row)

        # intestazione della vista «Archivio»: senza, l'elenco sembra quello solito
        self.archive_label = QLabel(_("🗄  Archivio: conversazioni archiviate"), self)
        self.archive_label.setObjectName("metaLabel")
        self.archive_label.setWordWrap(True)
        self.archive_label.hide()
        lay.addWidget(self.archive_label)

        self.list = QListWidget(self)
        self.list.setFrameShape(QListWidget.Shape.NoFrame)
        self.list.setIconSize(QSize(16, 16))     # cartelle dei progetti
        self.list.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        # i titoli si accorciano alla larghezza della colonna (_elide): mai
        # una barra orizzontale, nemmeno per un attimo durante un resize
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.viewport().installEventFilter(self)
        self.list.itemClicked.connect(self._on_clicked)
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self._on_menu)
        lay.addWidget(self.list, 1)

        self.models_btn = QPushButton(_("Modelli"), self)
        self.models_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.models_btn.setToolTip(_("Scarica o rimuovi modelli Ollama"))
        self.models_btn.clicked.connect(self.modelsRequested.emit)
        lay.addWidget(self.models_btn)

        self.tasks_btn = QPushButton(_("Attività"), self)
        self.tasks_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.tasks_btn.setToolTip(_("Attività programmate: richieste che partono da sole all'orario scelto (Ctrl+T)"))
        self.tasks_btn.clicked.connect(self.tasksRequested.emit)
        lay.addWidget(self.tasks_btn)

        self.companion_btn = QPushButton(_("Companion"), self)
        self.companion_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.companion_btn.setToolTip(_("OllaDesk dal telefono: attivazione, abbinamento, dispositivi (Ctrl+D)"))
        self.companion_btn.clicked.connect(self.companionRequested.emit)
        lay.addWidget(self.companion_btn)

        self.settings_btn = QPushButton(_("Impostazioni"), self)
        self.settings_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.settings_btn.clicked.connect(self.settingsRequested.emit)
        lay.addWidget(self.settings_btn)

        self._chats: list[dict] = []
        self._projects: list[dict] = []    # come da ChatEngine.projects()
        self._expanded: set[str] = set()   # progetti aperti nell'elenco
        self._new_in = ""                  # progetto della chat nuova, non ancora scritta
        self._revealed: tuple = (None, "")   # chat aperta e suo progetto, già mostrati
        self._show_archived = False   # vista «Archivio» al posto dell'elenco
        self._current_id: str | None = None
        self._n_archived = 0
        self._palette = theme.palette_for("dark")
        self.apply_icons("dark")

    def apply_icons(self, theme_name: str) -> None:
        """Icone dei pulsanti nei colori del tema (anche al cambio di tema)."""
        self._palette = theme.palette_for(theme_name)
        fg = self._palette["text"]
        for btn, name in ((self.new_btn, "plus"), (self.models_btn, "boxes"),
                          (self.tasks_btn, "clock"), (self.companion_btn, "smartphone"), (self.settings_btn, "settings")):
            icons.set_icon(btn, name, fg, 16)
            # QPushButton non ha uno spazio tra icona e testo: lo dà uno spazio
            # in testa all'etichetta, solo se l'icona c'è
            label = btn.text().strip()
            btn.setText(("  " if not btn.icon().isNull() else "") + label)
        icons.set_icon(self.project_btn, "folder-plus", fg, 16, fallback="📁")
        search_icon = icons.icon("search", self._palette["dim"], 14)
        if search_icon is not None:
            self._search_action.setIcon(search_icon)
        self._sync_archive_btn(self._n_archived)
        if self._chats or self._projects:
            self.set_chats(self._chats, self._current_id)   # colore delle intestazioni

    def focus_search(self) -> None:
        self.search.setFocus()
        self.search.selectAll()

    # ------------------------------------------------------------------ API

    def set_projects(self, projects: list[dict]) -> None:
        """Progetti da mostrare sopra le altre chat, già in ordine; l'elenco si
        aggiorna con il `set_chats` che segue."""
        self._projects = list(projects)
        self._expanded &= {p["id"] for p in projects}

    def set_new_chat_project(self, project_id: str) -> None:
        """Progetto in cui nascerà la chat nuova aperta ora ("" = nessuno): la
        sua riga resta evidenziata. L'elenco si aggiorna con `set_chats`."""
        self._new_in = project_id
        if project_id:
            self._expanded.add(project_id)

    def _project_of(self, chat: dict) -> str:
        pid = chat.get("project") or ""
        return pid if any(p["id"] == pid for p in self._projects) else ""

    def set_chats(self, chats: list[dict], current_id: str | None = None) -> None:
        self._chats = sorted(chats, key=lambda c: c.get("updated", 0), reverse=True)
        self._current_id = current_id
        archived = [c for c in self._chats if c.get("archived")]
        if self._show_archived and not archived:
            self._show_archived = False   # archivio svuotato: torna all'elenco
        shown = archived if self._show_archived else [
            c for c in self._chats if not c.get("archived")]
        query = _fold(self.search.text().strip())
        # la chat che si apre (o si sposta) deve vedersi: il suo progetto si
        # apre, una volta sola, così si può richiudere
        now_open = next((c for c in self._chats if c["id"] == current_id), None)
        reveal = (current_id, self._project_of(now_open) if now_open else "")
        if reveal != self._revealed:
            self._revealed = reveal
            if reveal[1]:
                self._expanded.add(reveal[1])
        # nell'archivio l'elenco è unico: i progetti stanno nell'elenco principale
        inside: dict[str, list[dict]] = {p["id"]: [] for p in self._projects}
        projects = [] if self._show_archived else self._projects
        if projects:
            for c in shown:
                if pid := self._project_of(c):
                    inside[pid].append(c)
            shown = [c for c in shown if not self._project_of(c)]
        if query:
            def found(chats):
                return [c for c in chats if query in _fold(c.get("title") or "")]
            shown = found(shown)
            # un progetto si trova per nome, con tutte le sue chat, o per una chat
            named = {p["id"] for p in projects if query in _fold(p["name"])}
            inside = {pid: cs if pid in named else found(cs) for pid, cs in inside.items()}
            projects = [p for p in projects if p["id"] in named or inside[p["id"]]]
        self._sync_archive_btn(len(archived))
        self.list.blockSignals(True)
        self.list.clear()
        if query and not shown and not projects:
            self._add_header(_("Nessun risultato"))
        if projects:
            self._add_header(_("Progetti"))
        for p in projects:
            opened = bool(query) or p["id"] in self._expanded
            self._add_project(p, len(inside[p["id"]]), opened)
            if opened:
                for c in inside[p["id"]]:
                    self._add_chat(c, indent=True)
                if not inside[p["id"]]:
                    self._add_header(INDENT + _("Nessuna conversazione"), bold=False)
        now = datetime.datetime.now()
        groups: dict[str, list[dict]] = {}
        for c in shown:
            groups.setdefault(date_group(c.get("updated", 0), now), []).append(c)
        for key, label in DATE_GROUPS:
            if key not in groups:
                continue
            self._add_header(_(label))
            for c in groups[key]:
                self._add_chat(c)
        self.list.blockSignals(False)

    def _add_chat(self, c: dict, indent: bool = False) -> None:
        item = QListWidgetItem()
        item.setData(Qt.ItemDataRole.UserRole, c["id"])
        item.setData(INDENT_ROLE, indent)
        item.setToolTip(c.get("title") or _("Conversazione"))
        item.setText(self._item_text(item))
        self.list.addItem(item)
        if c["id"] == self._current_id:
            self.list.setCurrentItem(item)

    def _add_project(self, p: dict, count: int, opened: bool) -> None:
        item = QListWidgetItem()
        item.setData(PROJECT_ROLE, p["id"])
        item.setData(INDENT_ROLE, count)
        item.setToolTip(p["name"])
        icon = icons.icon("folder-open" if opened else "folder", self._palette["dim"], 16)
        if icon is not None:
            item.setIcon(icon)
        item.setText(self._item_text(item))
        self.list.addItem(item)
        if self._current_id is None and p["id"] == self._new_in:
            self.list.setCurrentItem(item)
        # «+» in fondo alla riga; il resto lascia passare i clic all'elenco
        row = QWidget()
        lay = QHBoxLayout(row)
        lay.setContentsMargins(0, 0, 2, 4)
        lay.addStretch(1)
        add = QToolButton(row)
        add.setObjectName("projectAddBtn")
        add.setFixedSize(ADD_BTN_W, ADD_BTN_W)
        add.setCursor(Qt.CursorShape.PointingHandCursor)
        tip = _("Nuova chat nel progetto «{name}»").format(name=p["name"])
        add.setToolTip(tip)
        add.setAccessibleName(tip)
        icons.set_icon(add, "plus", self._palette["text"], 16, fallback="+")
        # in coda: la chat nuova ridisegna l'elenco, e con lui questo pulsante
        add.clicked.connect(lambda _c=False, pid=p["id"]: QTimer.singleShot(
            0, self, lambda: self.newChatInProject.emit(pid)))
        lay.addWidget(add)
        self.list.setItemWidget(item, row)

    def _add_header(self, text: str, bold: bool = True) -> None:
        """Intestazione di gruppo: non selezionabile, piccola e grigia."""
        item = QListWidgetItem(text)
        item.setFlags(Qt.ItemFlag.NoItemFlags)
        font = item.font()
        font.setPointSizeF(max(7.0, self.font().pointSizeF() - 1))
        font.setBold(bold)
        item.setFont(font)
        item.setForeground(QColor(self._palette["dim"]))
        self.list.addItem(item)

    def chat_ids(self) -> list[str]:
        """Id delle conversazioni mostrate, nell'ordine dell'elenco."""
        return [d for i in range(self.list.count())
                if (d := self.list.item(i).data(Qt.ItemDataRole.UserRole))]

    # -------------------------------------------------------------- interni

    def showing_archive(self) -> bool:
        return self._show_archived

    def _sync_archive_btn(self, n_archived: int) -> None:
        self._n_archived = n_archived
        fg = self._palette["text"]
        if self._show_archived:
            icons.set_icon(self.archive_btn, "arrow-left", fg, 16, fallback="←")
            self.archive_btn.setToolTip(_("Torna all'elenco delle conversazioni"))
        else:
            if icons.icon("archive", fg, 16) is None:
                self.archive_btn.setText(f"🗄 {n_archived}")
            else:
                icons.set_icon(self.archive_btn, "archive", fg, 16)
                self.archive_btn.setText(f" {n_archived}")
            self.archive_btn.setToolTip(
                _('Archivio: {n_archived} conversazioni archiviate, fuori dall\'elenco ma non '
                  'eliminate').format(n_archived=n_archived))
        self.archive_btn.setChecked(self._show_archived)
        self.archive_btn.setVisible(self._show_archived or n_archived > 0)
        self.archive_label.setVisible(self._show_archived)

    def _toggle_archive(self) -> None:
        self._show_archived = not self._show_archived
        self.set_chats(self._chats, self._current_id)

    def _item_text(self, item: QListWidgetItem) -> str:
        """Testo di una riga alla larghezza di ora; il tooltip ha quello intero."""
        full, extra = item.toolTip(), item.data(INDENT_ROLE)
        if item.data(PROJECT_ROLE):
            tail = f"  ({extra})"
            lead = "" if not item.icon().isNull() else "📁 "
            width = self.list.fontMetrics().horizontalAdvance(lead + tail)
            return lead + self._elide(full, width + FOLDER_ICON_W + ADD_BTN_W) + tail
        if extra:
            return INDENT + self._elide(full, self.list.fontMetrics().horizontalAdvance(INDENT))
        return self._elide(full)

    def _elide(self, text: str, used: int = 0) -> str:
        """Titolo accorciato con «…» alla larghezza in pixel della colonna.

        Un limite in caratteri non bastava: con lettere larghe (o in un'altra
        lingua) la voce superava la colonna e compariva la barra orizzontale.
        """
        avail = self.list.viewport().width() - ITEM_CHROME_W - used
        return self.list.fontMetrics().elidedText(
            text, Qt.TextElideMode.ElideRight, max(40, avail))

    def _reelide(self) -> None:
        for i in range(self.list.count()):
            item = self.list.item(i)
            if item.data(Qt.ItemDataRole.UserRole) or item.data(PROJECT_ROLE):
                item.setText(self._item_text(item))   # le altre sono intestazioni

    def eventFilter(self, obj, ev) -> bool:
        if obj is self.list.viewport() and ev.type() == QEvent.Type.Resize:
            self._reelide()
        return super().eventFilter(obj, ev)

    def _on_clicked(self, item: QListWidgetItem) -> None:
        chat_id = item.data(Qt.ItemDataRole.UserRole)
        if chat_id:
            self.chatSelected.emit(chat_id)
        elif project := item.data(PROJECT_ROLE):
            self._toggle_project(project)

    # -- progetti

    def _toggle_project(self, project_id: str) -> None:
        self._expanded ^= {project_id}
        bar = self.list.verticalScrollBar()
        at = bar.value()
        self.set_chats(self._chats, self._current_id)
        bar.setValue(at)

    def _ask_name(self, title: str, current: str = "") -> str:
        from PySide6.QtWidgets import QInputDialog

        name, ok = QInputDialog.getText(self, title, _("Nome del progetto:"), text=current)
        return name.strip() if ok else ""

    def _ask_new_project(self, chat_id: str = "") -> None:
        name = self._ask_name(_("Nuovo progetto"))
        if name:
            self.projectCreated.emit(name, chat_id)

    def _move_menu(self, menu: QMenu, chat_id: str) -> QMenu:
        """Sottomenu «Sposta in un progetto» del menu di una chat."""
        chat = next((c for c in self._chats if c["id"] == chat_id), {})
        here = self._project_of(chat)
        sub = menu.addMenu(_("📁  Sposta in un progetto"))
        for p in self._projects:
            act = sub.addAction(p["name"].replace("&", "&&"))
            act.setCheckable(True)
            act.setChecked(p["id"] == here)
            act.setEnabled(p["id"] != here)
            act.triggered.connect(lambda _c=False, pid=p["id"]: self.chatMoved.emit(chat_id, pid))
        if self._projects:
            sub.addSeparator()
        sub.addAction(_("Nuovo progetto…")).triggered.connect(
            lambda _c=False: self._ask_new_project(chat_id))
        if here:
            sub.addAction(_("Togli dal progetto")).triggered.connect(
                lambda _c=False: self.chatMoved.emit(chat_id, ""))
            menu.addAction(_("⚙  Usa le sue impostazioni per il progetto…")).triggered.connect(
                lambda _c=False: self.projectSettingsFromChat.emit(here, chat_id))
        return sub

    def _project_menu(self, pos, project_id: str) -> None:
        p = next((p for p in self._projects if p["id"] == project_id), None)
        if p is None:
            return
        menu = QMenu(self)
        act_settings = menu.addAction(_("⚙  Impostazioni del progetto…"))
        act_rename = menu.addAction(_("✏  Rinomina"))
        act_del = menu.addAction(_("🗑  Elimina il progetto"))
        chosen = menu.exec(self.list.mapToGlobal(pos))
        if chosen is act_settings:
            self.projectSettingsRequested.emit(project_id)
        elif chosen is act_rename:
            name = self._ask_name(_("Rinomina progetto"), p["name"])
            if name and name != p["name"]:
                self.projectRenamed.emit(project_id, name)
        elif chosen is act_del:
            from PySide6.QtWidgets import QMessageBox

            ret = QMessageBox.question(
                self, _("Elimina progetto"),
                _("Eliminare il progetto «{name}»?\n\nLe sue conversazioni non si eliminano: "
                  "tornano nell'elenco.").format(name=p["name"]),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No)
            if ret == QMessageBox.StandardButton.Yes:
                self.projectDeleted.emit(project_id)

    def _on_menu(self, pos) -> None:
        item = self.list.itemAt(pos)
        if item is not None and item.data(PROJECT_ROLE):
            self._project_menu(pos, item.data(PROJECT_ROLE))
            return
        if item is None or not item.data(Qt.ItemDataRole.UserRole):
            return
        chat_id = item.data(Qt.ItemDataRole.UserRole)
        menu = QMenu(self)
        act_rename = menu.addAction(_("✏  Rinomina"))
        if self._show_archived:
            act_archive = menu.addAction(_("↩  Ripristina"))
        else:
            self._move_menu(menu, chat_id)
            act_archive = menu.addAction(_("🗄  Archivia"))
        act_export = menu.addAction(_("💾  Esporta…"))
        act_del = menu.addAction(_("🗑  Elimina"))
        chosen = menu.exec(self.list.mapToGlobal(pos))
        if chosen is act_archive:
            self.chatArchived.emit(chat_id, not self._show_archived)
        elif chosen is act_export:
            self.chatExported.emit(chat_id)
        elif chosen is act_rename:
            from PySide6.QtWidgets import QInputDialog

            current = item.toolTip()   # titolo completo (il testo è abbreviato)
            name, ok = QInputDialog.getText(self, _("Rinomina conversazione"), _("Titolo:"), text=current)
            if ok and name.strip():
                self.chatRenamed.emit(chat_id, name.strip())
        elif chosen is act_del:
            from PySide6.QtWidgets import QMessageBox

            ret = QMessageBox.question(
                self,
                _("Elimina conversazione"),
                _('Eliminare definitivamente «{title}»?').format(title=item.toolTip()),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if ret == QMessageBox.StandardButton.Yes:
                self.chatDeleted.emit(chat_id)
