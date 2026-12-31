"""Finestra principale: sidebar + area chat + barra modelli/stato.

Conversazioni, invio e generazione sono del `ChatEngine` (engine.py): la
finestra raccoglie l'input (testo, allegati, ricerca web, modello) e mostra
gli eventi del motore che riguardano la conversazione visualizzata.
"""
from __future__ import annotations

import html
import time
from pathlib import Path

from PySide6.QtCore import QStandardPaths, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QActionGroup, QDesktopServices, QGuiApplication, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QSizePolicy,
    QSystemTrayIcon,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from . import (__version__, app_update, calendar_account, companion, config, desktop_notify,
               export, icons, mail_account, mail_jobs, servers, task_text, telegram, theme, tools,
               updater, web_search)
from .i18n import _
from .engine import ChatEngine, chat_mail_account, chat_tools_level, failure_hint, gpu_note
from .ollama_client import GpuCheckWorker, GpuFreeWorker, shutdown_workers
from .task_report import TaskReporter
from .task_runner import TaskRunner
from .widgets.chat_area import ChatArea
from .widgets.model_manager import ModelManagerDialog
from .widgets.ollama_update import OllamaUpdateDialog
from .widgets.companion_dialog import CompanionDialog
from .widgets.settings_dialog import SettingsDialog
from .widgets.export_dialog import ExportDialog
from .widgets.project_dialog import ProjectSettingsDialog
from .widgets.sidebar import ChatSidebar
from .widgets.task_dialog import TaskDialog, TasksDialog
from .workers import WorkerRegistry

TRAY_WAIT = 30          # secondi: all'accesso il pannello può arrivare dopo


class _ClickableFrame(QFrame):
    """Riquadro che si comporta come un pulsante (indicatore di stato)."""

    clicked = Signal()

    def mouseReleaseEvent(self, ev) -> None:  # noqa: N802 (API Qt)
        if ev.button() == Qt.MouseButton.LeftButton and self.rect().contains(ev.position().toPoint()):
            self.clicked.emit()
        super().mouseReleaseEvent(ev)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("OllaDesk")
        self.resize(1120, 740)
        self.setMinimumSize(860, 560)

        self.settings = config.load_settings()
        # condivisione dell'API della 0.2.x: prima che il motore si colleghi,
        # l'indirizzo che puntava all'istanza della condivisione torna al
        # predefinito (lo salva _explain_share_removed, insieme alla nota)
        self._legacy_share_port = config.legacy_share_port()
        self._share_host_reset = (
            self._legacy_share_port is not None
            and config.reset_share_host(self.settings, self._legacy_share_port)
        )
        self.engine = ChatEngine(self.settings, self)
        # conversazione visualizzata: None = pagina di benvenuto; un id non
        # ancora salvato è una conversazione nuova (nasce al primo messaggio)
        self._view_id: str | None = None
        self._new_project = ""         # progetto in cui nascerà la chat nuova
        self._project_warnings: list[str] = []    # sue impostazioni che non valgono più
        self._project_paths: set[str] = set()     # allegati messi da lui, non dall'utente
        # chat in cui si è già avvisato che Ollama è altrove (✉, M6)
        self._mail_remote_warned: set[str] = set()
        self._calendar_remote_warned: set[str] = set()      # lo stesso per 📅
        self._app_update_worker: app_update.AppUpdateCheckWorker | None = None
        self._ollama_update_worker: updater.UpdateCheckWorker | None = None
        self._ollama_version = ""   # versione del server, se raggiungibile
        self._app_update: dict | None = None   # release più recente trovata
        # modello da scegliere quando arriva l'elenco: il predefinito del server
        self._preferred_model: str | None = self.engine.server()["model"] or None
        self._gpu_worker = None        # controllo o liberazione della GPU prima di un invio
        self._workers = WorkerRegistry()
        self._export_ext, self._export_dir = ".md", ""   # ultime scelte, finché è aperta
        # l'invio partito da questa finestra svuota l'input al commit; uno
        # partito dal telefono no (la bozza sul PC resta)
        self._clear_input_for: str | None = None
        self._resolved_theme = theme.resolve_theme(self.settings["theme"])
        self.tray: QSystemTrayIcon | None = None
        self._really_quit = False      # True solo da «Esci» nel menu della tray
        self._closing = False          # chiusura vera cominciata: non si torna indietro
        self._tray_hint_shown = False
        self._recheck_on_show = False
        self._companion = companion.CompanionServer(self.engine, self)
        self._companion.state_changed.connect(self._on_companion_state)

        self._build_ui()
        self._apply_icons()
        self._connect_signals()
        self._shortcuts()

        # il tema è già applicato da olladesk.app prima di creare la finestra
        self.chat_area.set_send_on_enter(self.settings["send_on_enter"])
        self.chat_area.set_thinking(self.settings["thinking"])

        # segue il cambio tema scuro/chiaro del desktop (modalità "Sistema")
        try:
            QGuiApplication.styleHints().colorSchemeChanged.connect(self._on_scheme_changed)
        except Exception:
            pass

        # avvio: pagina predefinita di benvenuto; le conversazioni salvate si
        # aprono solo se l'utente le sceglie dalla colonna di sinistra
        self._archive_idle_chats()
        self.sidebar.set_projects(self.engine.projects())
        self.sidebar.set_chats(self.engine.chats(), None)

        self._status_timer = QTimer(self)
        self._status_timer.setInterval(30_000)
        self._status_timer.timeout.connect(self._check_server)
        self._status_timer.start()
        self._tasks_dlg: TasksDialog | None = None
        self.task_runner = TaskRunner(self.engine, self)
        self.task_runner.finished.connect(self._on_task_finished)
        self._reporter = TaskReporter(self.task_runner, self._workers, self)
        self.task_runner.start()
        self._notified: dict[str, str] = {}    # attività notificate → chat, fino al clic
        self._notifier = desktop_notify.DesktopNotifier(
            "io.github.gradia64.OllaDesk",
            str(Path(__file__).resolve().parent / "assets" / "olladesk.svg"), self)
        self._notifier.clicked.connect(self._on_notification_clicked)
        self._notifier.failed.connect(self._on_notification_failed)
        QTimer.singleShot(150, self._check_server)
        QTimer.singleShot(150, self._refresh_models)
        # dopo l'avvio, per non rallentarlo: al massimo una volta al giorno
        QTimer.singleShot(3000, self._maybe_check_app_update)
        # tray e companion web: attivate dopo il primo disegno
        self._sync_tray()
        legacy_port = self._legacy_share_port
        if legacy_port is not None:
            QTimer.singleShot(800, lambda: self._explain_share_removed(legacy_port))
        if config.settings_backup() is not None:
            QTimer.singleShot(800, self._explain_settings_backup)
        QTimer.singleShot(800, self._sync_companion)

    # -------------------------------------------------------------------- UI

    def _build_ui(self) -> None:
        central = QWidget(self)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self.sidebar = ChatSidebar(central)
        root.addWidget(self.sidebar)

        self.main_pane = QWidget(central)
        pane_lay = QVBoxLayout(self.main_pane)
        pane_lay.setContentsMargins(0, 0, 0, 0)
        pane_lay.setSpacing(0)

        # barra superiore
        top = QFrame(self.main_pane)
        top.setObjectName("topBar")
        top.setFixedHeight(52)
        top_lay = QHBoxLayout(top)
        top_lay.setContentsMargins(10, 6, 14, 6)
        top_lay.setSpacing(8)

        self.burger = QToolButton(top)
        self.burger.setText("☰")
        self.burger.setToolTip(_("Mostra/nascondi la barra laterale (Ctrl+B)"))
        top_lay.addWidget(self.burger)
        # sempre a portata di mano, anche con la barra laterale chiusa
        self.new_chat_btn = QToolButton(top)
        self.new_chat_btn.setObjectName("newChatBtn")
        self.new_chat_btn.setText("＋")
        self.new_chat_btn.setToolTip(_("Nuova conversazione (Ctrl+N)"))
        self.new_chat_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        top_lay.addWidget(self.new_chat_btn)

        self.model_combo = QComboBox(top)
        self.model_combo.setMinimumWidth(260)
        self.model_combo.setToolTip(_("Modello da usare per la conversazione"))
        # all'avvio nessun modello è scelto: il selettore mostra il
        # segnaposto (indice -1) finché l'utente non ne sceglie uno o apre
        # una conversazione salvata, che ripristina il suo
        self.model_combo.setPlaceholderText(_("Seleziona il modello"))
        top_lay.addWidget(self.model_combo, 0)

        self.reload_models_btn = QToolButton(top)
        self.reload_models_btn.setText("↻")
        self.reload_models_btn.setToolTip(_("Ricarica l'elenco dei modelli installati"))
        top_lay.addWidget(self.reload_models_btn)
        # capacità del modello scelto (da /api/show): immagini, ragionamento,
        # strumenti. Nascoste finché Ollama non le ha dette
        self.cap_badges: dict[str, QLabel] = {}
        for cap, tip in (
            ("vision", _("Legge le immagini allegate")),
            ("thinking", _("Ragiona prima di rispondere (pulsante del ragionamento nell'input)")),
            ("tools", _("Supporta gli strumenti (tool calling)")),
        ):
            badge = QLabel(top)
            badge.setObjectName("capBadge")
            badge.setToolTip(tip)
            badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            badge.setFixedHeight(22)
            badge.hide()
            top_lay.addWidget(badge, 0, Qt.AlignmentFlag.AlignVCenter)
            self.cap_badges[cap] = badge

        top_lay.addStretch(1)
        # companion web attiva: clic per abbinare un telefono
        self.companion_btn = QToolButton(top)
        self.companion_btn.setText("📱")
        self.companion_btn.hide()
        top_lay.addWidget(self.companion_btn)
        # compare solo quando GitHub ha una versione più recente di OllaDesk
        self.app_update_btn = QToolButton(top)
        self.app_update_btn.setObjectName("appUpdateBtn")
        self.app_update_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.app_update_btn.hide()
        top_lay.addWidget(self.app_update_btn)
        # stato di Ollama: cliccabile, apre il menu con versione, aggiornamento,
        # modelli e indirizzo del server
        self.status_box = _ClickableFrame(top)
        self.status_box.setObjectName("statusBox")
        self.status_box.setCursor(Qt.CursorShape.PointingHandCursor)
        self.status_box.setToolTip(_("Server in uso: clic per cambiarlo, per i modelli e gli aggiornamenti"))
        status_lay = QHBoxLayout(self.status_box)
        status_lay.setContentsMargins(8, 3, 8, 3)
        status_lay.setSpacing(6)
        self.status_dot = QLabel("●", self.status_box)
        self.status_dot.setProperty("status", "offline")
        self.status_label = QLabel(_("connessione…"), self.status_box)
        self.status_label.setObjectName("statusLabel")
        # compare quando c'è una versione di Ollama più recente di quella in uso
        self.ollama_badge = QLabel(self.status_box)
        self.ollama_badge.setObjectName("ollamaBadge")
        self.ollama_badge.hide()
        status_lay.addWidget(self.status_dot)
        status_lay.addWidget(self.status_label)
        status_lay.addWidget(self.ollama_badge)
        self.status_box.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Preferred)
        top_lay.addWidget(self.status_box)

        pane_lay.addWidget(top)
        pane_lay.addWidget(self._sep(top))

        self.chat_area = ChatArea(
            self._resolved_theme, self.settings["show_timestamps"], self.main_pane
        )
        pane_lay.addWidget(self.chat_area, 1)
        self.chat_area.set_suggestions_visible(self.settings.get("show_suggestions", True))

        root.addWidget(self.main_pane, 1)
        self.setCentralWidget(central)

    @staticmethod
    def _sep(parent: QWidget) -> QFrame:
        line = QFrame(parent)
        line.setFrameShape(QFrame.Shape.HLine)
        line.setStyleSheet("background: rgba(128,128,128,0.25); max-height: 1px; border: none;")
        return line

    def _connect_signals(self) -> None:
        self.sidebar.newChatRequested.connect(self._new_chat)
        self.sidebar.chatSelected.connect(self._open_chat)
        self.sidebar.chatRenamed.connect(self._rename_chat)
        self.sidebar.chatDeleted.connect(self._delete_chat)
        self.sidebar.chatArchived.connect(self._archive_chat)
        self.sidebar.chatExported.connect(self._export_chat)
        self.sidebar.chatMoved.connect(self._move_chat)
        self.sidebar.projectCreated.connect(self._create_project)
        self.sidebar.newChatInProject.connect(self._new_chat_in)
        self.sidebar.projectSettingsRequested.connect(self._project_settings)
        self.sidebar.projectSettingsFromChat.connect(self._project_settings)
        self.sidebar.projectRenamed.connect(self._rename_project)
        self.sidebar.projectDeleted.connect(self._delete_project)
        self.sidebar.modelsRequested.connect(self._open_models)
        self.sidebar.tasksRequested.connect(self._open_tasks)
        self.sidebar.companionRequested.connect(self._open_companion)
        self.sidebar.settingsRequested.connect(self.open_settings)

        self.chat_area.sendRequested.connect(self._on_send)
        self.chat_area.stopRequested.connect(self._on_stop)
        self.chat_area.thinkingToggled.connect(self._on_thinking_toggled)
        self.chat_area.thinkLevelChosen.connect(self._on_think_level)
        self.chat_area.toolsLevelChanged.connect(self._on_tools_level)
        self.chat_area.mailToggled.connect(self._on_mail_toggled)
        self.chat_area.calendarToggled.connect(self._on_calendar_toggled)
        self.chat_area.mailAccountChosen.connect(self._on_mail_account_chosen)
        self._show_mail_accounts()
        self.chat_area.changeDecided.connect(self._on_change_decided)
        self.chat_area.undoRequested.connect(self._on_undo_requested)
        self.chat_area.unshareRequested.connect(self._on_unshare)

        self.burger.clicked.connect(self._toggle_sidebar)
        self.new_chat_btn.clicked.connect(self._new_chat)
        self.status_box.clicked.connect(self._show_status_menu)
        self.reload_models_btn.clicked.connect(self._refresh_models)
        self.app_update_btn.clicked.connect(self._show_app_update)
        self.companion_btn.clicked.connect(self._open_companion)
        self.model_combo.currentIndexChanged.connect(self._on_model_changed)

        e = self.engine
        e.chats_changed.connect(self._on_chats_changed)
        e.chat_deleted.connect(self._on_chat_deleted)
        e.user_message_added.connect(self._on_user_message)
        e.busy_changed.connect(self._on_busy_changed)
        e.search_started.connect(self._on_search_started)
        e.search_finished.connect(self._on_search_finished)
        e.generation_started.connect(self._on_generation_started)
        e.text_chunk.connect(self._on_text_chunk)
        e.think_chunk.connect(self._on_think_chunk)
        e.tool_activity.connect(self._on_tool_activity)
        e.quiet.connect(
            lambda cid, secs: self.chat_area.stream_quiet(secs) if self._viewing(cid) else None)
        e.change_requested.connect(self._on_change_requested)
        e.change_resolved.connect(self._on_change_resolved)
        e.answer_undone.connect(self._on_answer_undone)
        e.shared_changed.connect(
            lambda cid: self._refresh_shared() if cid == self._view_id else None)
        e.generation_finished.connect(self._on_generation_finished)
        e.notice.connect(self._on_notice)
        e.status_changed.connect(self._on_status_changed)
        e.server_changed.connect(self._on_server_changed)
        e.models_loading.connect(self._on_models_loading)
        e.models_changed.connect(self._set_models)
        e.caps_changed.connect(self._show_model_caps)
        e.caps_changed.connect(self._refresh_shared)
        e.think_level_changed.connect(self._show_think_level)   # anche dal telefono

    def _shortcuts(self) -> None:
        for seq, fn in (
            ("Ctrl+N", self._new_chat),
            ("Ctrl+B", self._toggle_sidebar),
            ("Ctrl+K", self._focus_chat_search),
            ("Ctrl+,", self.open_settings),
            ("F1", lambda: self.open_settings("help")),
            ("Ctrl+M", self._open_models),
            ("Ctrl+T", self._open_tasks),
            ("Ctrl+D", self._open_companion),
        ):
            sc = QShortcut(QKeySequence(seq), self)
            sc.activated.connect(fn)

    # ------------------------------------------------------------------- tema

    def _on_scheme_changed(self, *_a) -> None:
        if self.settings["theme"] == "system":
            self._apply_theme_now()

    def _apply_theme_now(self) -> None:
        self._resolved_theme = theme.apply_theme(
            QGuiApplication.instance(), self.settings["theme"], self.settings["font_size"]
        )
        # aggiorna tema/orario/icone dell'area chat PRIMA di ricreare i messaggi
        self.chat_area.refresh_theme(self._resolved_theme, self.settings["show_timestamps"])
        self._apply_icons()
        self._rerender_messages()

    def _apply_icons(self) -> None:
        """Icone della barra superiore e della barra laterale nel tema in uso."""
        t = theme.palette_for(self._resolved_theme)
        dim = t["dim"]
        icons.set_icon(self.burger, "panel-left", dim, 18, fallback="☰")
        icons.set_icon(self.new_chat_btn, "plus", dim, 20, fallback="＋")
        icons.set_icon(self.reload_models_btn, "refresh-cw", dim, 16, fallback="↻")
        icons.set_icon(self.companion_btn, "smartphone", dim, 18, fallback="📱")
        icons.set_icon(self.app_update_btn, "circle-arrow-up", t["accent"], 16)
        self.sidebar.apply_icons(self._resolved_theme)
        name = self.model_combo.currentData()
        self._render_caps((self.engine.model_caps(name) or []) if name else [])

    def _rerender_messages(self) -> None:
        # la risposta in corso non è ancora in current_chat: dopo i messaggi
        # salvati si ricrea la sua bolla dal testo già ricevuto
        chat = self.current_chat
        if chat:
            self._render_chat(chat)
            if self._viewing_active():
                self._show_partial()

    # ------------------------------------------------------------- connessione

    @property
    def _online(self) -> bool | None:
        return self.engine.online()

    @property
    def _version(self) -> str:
        return self.engine.version()

    def _check_server(self) -> None:
        self.engine.check_server()

    def _on_status_changed(self, online: bool, version: str) -> None:
        name = html.escape(self.engine.server()["name"])
        if online:
            self.status_dot.setProperty("status", "online")
            # la versione che dichiara Colibrì è quella delle API, non la sua
            self.status_label.setText(name if servers.is_colibri(version)
                                      else f"{name} {html.escape(version)}")
        else:
            self.status_dot.setProperty("status", "offline")
            self.status_label.setText(f"{name}: {_('offline')}" if len(servers.entries(self.settings)) > 1
                                      else _("offline"))
        self._repolish(self.status_dot)
        self._ollama_version = version if online else ""
        self._sync_ollama_badge()
        if online:
            self._maybe_check_ollama_update()

    # ------------------------------------------------- aggiornamento di Ollama

    def _ollama_update_available(self) -> str:
        """Versione più recente di Ollama da proporre, o "".

        Solo con un server su questa macchina: l'aggiornamento installa Ollama
        qui, non sull'host remoto.
        """
        latest = str(self.settings.get("ollama_latest") or "")
        if (not latest or not self._ollama_version
                or servers.is_colibri(self._ollama_version)     # non è Ollama
                or not updater.is_local_host(self.engine.host)):
            return ""
        try:
            return latest if updater.is_newer(latest, self._ollama_version) else ""
        except ValueError:
            return ""

    def _sync_ollama_badge(self) -> None:
        latest = self._ollama_update_available()
        if latest:
            self.ollama_badge.setText(f"⬆ {latest}")
            self.ollama_badge.setToolTip(
                _('È disponibile Ollama {latest} (in uso: {current}): clic per aggiornare').format(
                    latest=latest, current=self._ollama_version))
        self.ollama_badge.setVisible(bool(latest))

    def _maybe_check_ollama_update(self) -> None:
        if (self._ollama_update_worker is not None
                or servers.is_colibri(self._ollama_version)
                or not updater.is_local_host(self.engine.host)
                or not app_update.due_for_check(self.settings, prefix="ollama_update")):
            return
        w = updater.UpdateCheckWorker(self)
        w.ready.connect(self._on_ollama_release)
        w.failed.connect(lambda _e: None)   # controllo silenzioso: si riprova al prossimo avvio
        w.finished.connect(w.deleteLater)
        w.finished.connect(self._workers.clear_ref(self, "_ollama_update_worker", w))
        self._ollama_update_worker = w
        self._workers.track(w)
        w.start()

    def _on_ollama_release(self, tag: str) -> None:
        self.settings["ollama_latest"] = tag
        self.settings["ollama_update_last_check"] = config.now()
        config.save_settings(self.settings)
        self._sync_ollama_badge()

    def _show_status_menu(self) -> None:
        menu = self._status_menu()
        menu.exec(self.status_box.mapToGlobal(self.status_box.rect().bottomLeft()))
        menu.deleteLater()

    def _status_menu(self) -> QMenu:
        def plain(text: str) -> str:
            return text.replace("&", "&&")      # non è una lettera sottolineata

        menu = QMenu(self)
        host, server = self.engine.host, self.engine.server()
        name = plain(server["name"])
        if self._ollama_version:
            head = _('{server} {version} · {host}').format(
                server=name, version=self._ollama_version, host=host)
        else:
            head = _('{server} non raggiungibile · {host}').format(server=name, host=host)
        title = menu.addAction(head)
        title.setEnabled(False)
        menu.addSeparator()
        known = servers.entries(self.settings)
        if len(known) > 1:
            group = QActionGroup(menu)
            for e in known:
                a = menu.addAction(plain(e["name"]))
                a.setToolTip(e["host"])
                a.setCheckable(True)
                a.setChecked(e["id"] == self.settings.get("server"))
                a.setActionGroup(group)
                a.triggered.connect(lambda _c=False, sid=e["id"]: self._switch_server(sid))
            menu.addSeparator()
        model = self.current_model()
        if model and server["id"]:
            a = menu.addAction(_("Usa {model} nelle nuove chat su {server}").format(
                model=plain(model), server=name))
            a.setCheckable(True)
            a.setChecked(server["model"] == model)
            a.triggered.connect(lambda on, sid=server["id"], m=model: self._set_default_model(
                sid, m if on else ""))
            menu.addSeparator()
        latest = self._ollama_update_available()
        if updater.is_local_host(host) and not servers.is_colibri(self._ollama_version):
            label = (_('⬆  Aggiorna Ollama a {latest}…').format(latest=latest) if latest
                     else _("Verifica aggiornamenti di Ollama…"))
            menu.addAction(label, self._open_ollama_update)
        menu.addAction(_("Modelli…"), self._open_models)
        menu.addAction(_("Aggiungi o modifica i server…"), self.open_settings)
        return menu

    # ------------------------------------------------------- cambio di server

    def _switch_server(self, server_id: str) -> None:
        """Passa a un altro server; durante una risposta, dalla prossima."""
        new = dict(self.settings)
        if server_id == self.settings.get("server") or not servers.select(new, server_id):
            return
        self.settings = new
        config.save_settings(new)
        self.engine.set_settings(new)
        if self.engine.server_waiting():
            self.chat_area.add_system_note(
                _("{server} si usa dalla prossima risposta: questa finisce su {current}.").format(
                    server=servers.current(new)["name"], current=self.engine.server()["name"]))

    def _set_default_model(self, server_id: str, model: str) -> None:
        servers.set_model(self.settings, server_id, model)
        config.save_settings(self.settings)

    def _on_server_changed(self) -> None:
        """Il motore è passato a un altro server: elenco e stato da rifare. La
        chat aperta resta, con il suo modello se è nata qui."""
        server, chat = self.engine.server(), self.current_chat
        self.status_label.setText(_("connessione…"))
        self._ollama_version = ""
        self._sync_ollama_badge()
        self._set_models([])
        here = chat is not None and chat.get("server") == server["id"]
        self._preferred_model = (chat["model"] if here else server["model"]) or None
        self._check_server()      # se risponde, il motore ricarica i modelli

    def _offer_server(self, chat: dict) -> None:
        """La chat aperta ha usato un altro server: lo dice e offre di passarci."""
        e = servers.entry(self.settings, chat.get("server"))
        if e is None or e["id"] == self.settings.get("server"):
            return
        self.chat_area.add_system_note(
            _("Questa conversazione ha usato {server} ({model}).").format(
                server=e["name"], model=chat.get("model") or "?"),
            (_("Passa a {server}").format(server=e["name"]),
             lambda: self._switch_server(e["id"])))

    def _open_ollama_update(self) -> None:
        dlg = OllamaUpdateDialog(self.engine.host, self._ollama_version or "?", self)
        dlg.box.latestFound.connect(self._on_ollama_release)
        dlg.exec()
        dlg.deleteLater()

    @staticmethod
    def _repolish(w: QWidget) -> None:
        w.style().unpolish(w)
        w.style().polish(w)

    # ----------------------------------------------------------------- modelli

    def model_names(self) -> list[str]:
        return self.engine.chat_model_names()

    def _refresh_models(self) -> None:
        self.engine.refresh_models()

    def _on_models_loading(self, loading: bool) -> None:
        self.reload_models_btn.setEnabled(not loading)

    def _set_models(self, names: list[str]) -> None:
        self.model_combo.blockSignals(True)
        self.model_combo.clear()
        if not names:
            self.model_combo.addItem(_("— nessun modello —"))
            self.model_combo.setEnabled(False)
        else:
            self.model_combo.setEnabled(True)
            for m in self.engine.chat_models():
                det = m.get("details", {})
                label = m["name"]
                extra = " · ".join(x for x in (det.get("parameter_size", ""), det.get("quantization_level", "")) if x)
                self.model_combo.addItem(label, m["name"])
                if extra:
                    self.model_combo.setItemData(
                        self.model_combo.count() - 1, f"{label}\n{extra}", Qt.ItemDataRole.ToolTipRole
                    )
            # addItem sul combo vuoto seleziona la prima voce: si torna al
            # segnaposto, a meno che il modello scelto prima del
            # ricaricamento sia ancora installato
            idx = self.model_combo.findData(self._preferred_model) if self._preferred_model else -1
            self.model_combo.setCurrentIndex(idx)
            self._preferred_model = self.model_combo.currentData()
        self.model_combo.blockSignals(False)
        self._show_model_caps()   # con i segnali bloccati _on_model_changed non scatta

    def _on_model_changed(self, _idx: int) -> None:
        name = self.model_combo.currentData()
        if name:
            self._preferred_model = name
        self._show_model_caps()

    # capacità del modello: i badge accanto al selettore
    _CAP_ICONS = {"vision": ("eye", "👁"), "thinking": ("brain", "🧠"), "tools": ("wrench", "🔧")}

    def _show_model_caps(self) -> None:
        # capacità chieste dal motore a /api/show insieme all'elenco: finché
        # non arrivano niente badge (caps_changed li aggiorna)
        name = self.model_combo.currentData()
        self._render_caps((self.engine.model_caps(name) or []) if name else [])
        self._show_think_level()
        # pulsante dei tool solo con un modello che sa usarli, e se c'è
        # almeno un tool (con il registro vuoto non farebbe nulla)
        self.chat_area.set_tools_available(
            bool(name) and self.engine.tools_supported(name))
        self.chat_area.set_mail_available(
            bool(name) and self.engine.tools_supported(name) and self.engine.mail_available())
        self.chat_area.set_calendar_available(
            bool(name) and self.engine.tools_supported(name) and self.engine.calendar_available())

    def _render_caps(self, caps: list[str]) -> None:
        t = theme.palette_for(self._resolved_theme)
        for cap, badge in self.cap_badges.items():
            name, emoji = self._CAP_ICONS[cap]
            ic = icons.icon(name, t["dim"], 14)
            if ic is None:
                badge.setText(emoji)
            else:
                badge.setPixmap(ic.pixmap(14, 14))
            badge.setVisible(cap in caps)

    def current_model(self) -> str | None:
        return self.model_combo.currentData() if self.model_combo.isEnabled() else None

    def _open_models(self) -> None:
        if self._busy():
            self.chat_area.add_system_note(
                _("Attendi la fine della risposta (o premi ■ per interrompere) prima di gestire i modelli.")
            )
            return
        dlg = ModelManagerDialog(self.engine, self, self.current_model())
        dlg.exec()
        changed = dlg.changed
        # distrutto a ogni chiusura (prima restava figlio della finestra per
        # sempre); i worker ancora bloccati sono già stati parcheggiati
        dlg.deleteLater()
        if changed:
            self._refresh_models()

    # ------------------------------------------------------- attività programmate

    def _open_tasks(self) -> None:
        """Non blocca la finestra: l'attività si segue nella sua chat."""
        if self._tasks_dlg is None:
            self._tasks_dlg = TasksDialog(self.task_runner, self._edit_task, self)
            self._tasks_dlg.chatRequested.connect(self._open_task_chat)
        self._tasks_dlg.refresh()
        self._tasks_dlg.show()
        self._tasks_dlg.raise_()
        self._tasks_dlg.activateWindow()

    def _edit_task(self, task: dict | None) -> dict | None:
        e = self.engine
        dlg = TaskDialog(
            task or {"model": self.current_model() or e.server()["model"] or ""},
            e.chat_model_names(), mail_account.entries(self.settings), e.calendar_available(),
            tools_ok=lambda m: None if e.model_caps(m) is None else e.tools_supported(m),
            host=e.host, telegram_ok=telegram.configured(self.settings), parent=self._tasks_dlg)
        fields = dlg.fields() if dlg.exec() == QDialog.DialogCode.Accepted else None
        dlg.deleteLater()
        return fields

    def _on_task_finished(self, task_id: str, result: dict) -> None:
        """Notifica dell'esito. Non se l'ha fermata l'utente, se ha la chat
        davanti o se si riprova tra poco: allora conta l'esito dopo."""
        t = self.task_runner.task(task_id)
        if t is None or not t["notify"] or result["outcome"] == "stopped" or result.get("retry"):
            return
        chat_id = t["chat"] if result.get("reason") != "save" else ""
        if self.isActiveWindow() and chat_id and chat_id == self._view_id:
            return
        warning = result["outcome"] == "failed"
        body = task_text.notification(result, time.time())
        self._notified[task_id] = chat_id
        if not self._notifier.show(task_id, t["name"], body, _("Apri la chat"), warning):
            self._notify_from_tray(task_id, t["name"], body, warning)

    def _notify_from_tray(self, task_id: str, title: str, body: str, warning: bool) -> None:
        """Riserva quando il servizio delle notifiche non si raggiunge."""
        if self.tray is None:
            QApplication.alert(self)      # evidenziata nella barra del desktop
            return
        icon = QSystemTrayIcon.MessageIcon
        self.tray.showMessage(title, body, icon.Warning if warning else icon.Information, 10_000)

    def _on_notification_failed(self, task_id: str, title: str, warning: bool) -> None:
        t = self.task_runner.task(task_id)
        if t is not None:
            self._notify_from_tray(task_id, title, task_text.notification(t["result"], time.time()),
                                   warning)

    def _on_notification_clicked(self, task_id: str, token: str) -> None:
        # una seconda notifica della stessa attività: la chat è la stessa
        t = self.task_runner.task(task_id)
        chat_id = self._notified.pop(task_id, "") or (t["chat"] if t is not None else "")
        desktop_notify.use_activation_token(token)
        self._show_task_result(task_id, chat_id)

    def _on_tray_message_clicked(self) -> None:
        """La tray non dice quale notifica: con più di una si apre l'elenco."""
        notified, self._notified = self._notified, {}
        if not notified:
            self.show_from_outside()
            return
        task_id, chat_id = list(notified.items())[-1]
        self._show_task_result(task_id, chat_id if len(notified) == 1 else "")

    def _show_task_result(self, task_id: str, chat_id: str) -> None:
        """La chat con la risposta, o l'elenco delle attività con il perché."""
        if not self.show_from_outside():
            return
        t = self.task_runner.task(task_id)
        failed = t is not None and t["result"].get("outcome") == "failed"
        if not failed and self.engine.chat(chat_id) is not None:
            self._open_chat(chat_id)
            return
        self._open_tasks()
        self._tasks_dlg.select(task_id)

    def _open_task_chat(self, chat_id: str) -> None:
        self._open_chat(chat_id)
        self.raise_()
        self.activateWindow()

    # -------------------------------------------------------------- conversazioni

    @property
    def current_chat(self) -> dict | None:
        """Conversazione visualizzata (None se nuova o pagina di benvenuto)."""
        return self.engine.chat(self._view_id)

    def _viewing(self, chat_id: str) -> bool:
        return chat_id == "" or chat_id == self._view_id

    def _render_chat(self, chat: dict) -> None:
        self.chat_area.clear_messages()
        self.chat_area.set_tools(chat_tools_level(chat))
        self.chat_area.set_mail(chat.get("mail") is True, chat_mail_account(chat))
        self.chat_area.set_calendar(chat.get("calendar") is True)
        msgs = chat["messages"]
        for i, m in enumerate(msgs):
            is_answer = m["role"] == "assistant"
            if is_answer and isinstance(m.get("notice"), str) and not any(
                    m.get(k) for k in ("content", "thinking", "tool_rounds", "mail_job")):
                self.chat_area.add_system_note(m["notice"])     # solo una nota: niente bolla vuota
                continue
            sources = web_search.answer_sources(msgs, i) if is_answer else None
            calls = tools.calls_view(m.get("tool_rounds")) if is_answer else None
            self.chat_area.add_message(
                m["role"], m.get("display", m.get("content", "")), m.get("ts"),
                m.get("attachments"), bool(m.get("web")), m.get("stats"),
                thinking=m.get("thinking", ""), sources=sources, tool_calls=calls,
                job=mail_jobs.report_view(m.get("mail_job")) if is_answer else None,
                undo_index=i if is_answer and m.get("undo")
                and self.engine.has_undo(chat["id"], m) else None,
            )
            if is_answer and isinstance(m.get("notice"), str):
                self.chat_area.add_system_note(m["notice"])   # perché è finita così
        self._refresh_shared(chat)

    def _refresh_shared(self, chat: dict | None = None) -> None:
        """Riga «Condivisi in questa chat» della conversazione visualizzata:
        chip attenuati se i 🔧 sono spenti o il modello non li usa."""
        if chat is None:
            chat = self.engine.chat(self._view_id) if self._view_id else None
        if chat is None:
            self.chat_area.set_shared([], False)
            return
        active = (chat_tools_level(chat) != "off"
                  and self.engine.tools_supported(chat.get("model") or ""))
        self.chat_area.set_shared(self.engine.shared_items(chat["id"]), active)

    def _on_unshare(self, path: str) -> None:
        if self._view_id:
            self.engine.unshare(self._view_id, path)

    # durante una generazione si può navigare: la risposta continua in
    # background e si ritrova riaprendo la sua conversazione

    def _set_new_project(self, project_id: str) -> None:
        """Progetto in cui nascerà la prossima chat nuova ("" = nessuno)."""
        name = next((p["name"] for p in self.engine.projects() if p["id"] == project_id), "")
        self._new_project = project_id if name else ""
        if not name:
            # le cartelle del progetto non devono finire in un'altra chat
            if self._project_paths:
                self.chat_area.remove_attachments(self._project_paths)
            self._project_paths, self._project_warnings = set(), []
        self.sidebar.set_new_chat_project(self._new_project)
        self.chat_area.set_new_chat_project(name, self._project_warnings)

    def _new_chat_in(self, project_id: str) -> None:
        """«+» accanto a un progetto: la barra di scrittura è già pronta con le
        sue impostazioni, e prima di inviare si può cambiare tutto."""
        self._new_chat()
        start = self.engine.project_start(project_id)
        self._project_warnings = start["warnings"]
        self._set_new_project(project_id)
        if start["model"]:
            # se l'elenco dei modelli non c'è ancora si sceglie quando arriva
            self._preferred_model = start["model"]
            if self.model_combo.isEnabled():
                self.model_combo.setCurrentIndex(self.model_combo.findData(start["model"]))
        self.chat_area.set_tools(start["tools"])
        self.chat_area.set_mail(start["mail"], start["mailbox"])
        self.chat_area.set_calendar(start["calendar"])
        mine = {a["path"] for a in self.chat_area.attachments()}
        self.chat_area.add_attachment_paths([a["path"] for a in start["attachments"]])
        self._project_paths = {a["path"] for a in self.chat_area.attachments()} - mine
        self.sidebar.set_chats(self.engine.chats(), None)

    def _project_settings(self, project_id: str, chat_id: str = "") -> None:
        """Finestra delle impostazioni; con `chat_id` parte da quelle della chat."""
        p = next((p for p in self.engine.projects() if p["id"] == project_id), None)
        current = (self.engine.settings_from_chat(chat_id) if chat_id
                   else self.engine.project_settings(project_id))
        if p is None or current is None:
            return
        dlg = ProjectSettingsDialog(
            p["name"], current, self.engine.chat_model_names(),
            mail_account.entries(self.settings), self.engine.calendar_available(),
            from_chat=bool(chat_id), parent=self)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return
        if not self.engine.set_project_settings(project_id, dlg.settings()):
            self._project_failed()
        elif self._new_project == project_id:
            self._new_chat_in(project_id)     # la chat nuova aperta ora le prende subito

    def _new_chat(self) -> None:
        self._view_id = None
        self._set_new_project("")
        # come all'avvio: il predefinito del server o, senza, nessun modello:
        # il selettore torna al segnaposto invece di tenere quello dell'ultima
        # chat vista (senza modelli installati resta «— nessun modello —»)
        self._preferred_model = self.engine.server()["model"] or None
        if self.model_combo.isEnabled():
            self.model_combo.setCurrentIndex(
                self.model_combo.findData(self._preferred_model) if self._preferred_model else -1)
        self.chat_area.clear_messages()
        self.chat_area.set_tools("off")   # spenti di default in ogni chat nuova
        self.chat_area.set_mail(False)
        self.chat_area.set_calendar(False)
        self._refresh_shared()
        self.sidebar.set_chats(self.engine.chats(), None)
        self._sync_busy_ui()
        self.chat_area.focus_input()

    def _open_chat(self, chat_id: str) -> None:
        chat = self.engine.chat(chat_id)
        if chat is None:
            # elencata ma il file è mancante: ripulisci l'indice
            self.engine.delete_chat(chat_id)
            if self._view_id == chat_id:
                self._view_id = None
                self._set_new_project("")
                self.chat_area.clear_messages()
                self.chat_area.set_tools("off")
                self.chat_area.set_mail(False)
                self.chat_area.set_calendar(False)
                self._refresh_shared()
            self.sidebar.set_chats(self.engine.chats(), self._view_id)
            self.chat_area.add_system_note(_("⚠ Conversazione non leggibile dal disco: rimossa dall'elenco."))
            return
        self._view_id = chat_id
        self._set_new_project("")
        self._render_chat(chat)
        if self._viewing_active():
            self._show_partial()
        self._sync_busy_ui()
        # ripristina il modello con cui era nata la conversazione
        model = chat.get("model")
        if model and not self.model_combo.isEnabled():
            self._preferred_model = model     # quando arriva l'elenco, non quello di prima
        elif model:
            idx = self.model_combo.findData(model)
            if idx >= 0:
                self.model_combo.setCurrentIndex(idx)
        self._offer_server(chat)
        self.sidebar.set_chats(self.engine.chats(), chat_id)
        self.chat_area.focus_input()

    def _rename_chat(self, chat_id: str, title: str) -> None:
        self.engine.rename_chat(chat_id, title)
        self.sidebar.set_chats(self.engine.chats(), chat_id)

    def _archive_idle_chats(self) -> None:
        """Archiviazione automatica (Impostazioni), all'avvio e quando cambia."""
        try:
            days = int(self.settings.get("archive_after_days") or 0)
        except (TypeError, ValueError):
            days = 0
        self.engine.archive_idle(days)

    def _archive_chat(self, chat_id: str, archived: bool) -> None:
        # la chat aperta resta aperta: archiviare la toglie solo dall'elenco
        self.engine.set_archived(chat_id, archived)
        self.sidebar.set_chats(self.engine.chats(), self._view_id)

    # -- esportazione

    def _export_chat(self, chat_id: str) -> None:
        chat = self.engine.chat(chat_id)
        if chat is None:
            QMessageBox.warning(self, _("Esporta conversazione"),
                                _("Impossibile leggere la conversazione."))
            return
        answering = self.engine.busy() and self.engine.active_chat_id() == chat_id
        dlg = ExportDialog(chat.get("title") or _("Conversazione"), self._export_ext,
                           answering, self)
        ok = dlg.exec() == ExportDialog.DialogCode.Accepted
        ext, thinking, with_tools = dlg.choices()
        dlg.deleteLater()
        if not ok:
            return
        self._export_ext = ext
        folder = self._export_dir or QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.DocumentsLocation)
        chosen, _f = QFileDialog.getSaveFileName(
            self, _("Esporta conversazione"),
            str(Path(folder) / export.file_name(chat.get("title"), ext)),
            f"{dict(export.FORMATS)[ext]} (*{ext})")
        if not chosen:
            return
        path, ext = export.target_path(chosen, ext)
        # con l'estensione aggiunta qui, la finestra di salvataggio non ha
        # potuto chiedere se sostituire il file
        if str(path) != chosen and path.exists() and QMessageBox.question(
                self, _("Esporta conversazione"),
                _("«{name}» esiste già. Sostituirlo?").format(name=path.name),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No) != QMessageBox.StandardButton.Yes:
            return
        self._export_dir = str(path.parent)
        w = export.ExportWorker(chat, path, ext, thinking, with_tools, self)
        w.done.connect(self._on_exported)
        w.finished.connect(w.deleteLater)
        self._workers.track(w)
        w.start()

    def _on_exported(self, path: str, error: str) -> None:
        if self._closing:
            return
        box = QMessageBox(QMessageBox.Icon.Warning if error else QMessageBox.Icon.Information,
                          _("Esporta conversazione"), "", parent=self)
        box.setTextFormat(Qt.TextFormat.PlainText)
        open_btn = None
        if error:
            box.setText(_("Esportazione non riuscita: {error}").format(error=error))
        else:
            box.setText(_("Conversazione esportata in {path}").format(path=path))
            open_btn = box.addButton(_("Apri il file"), QMessageBox.ButtonRole.ActionRole)
        box.setDefaultButton(box.addButton(QMessageBox.StandardButton.Close))
        box.exec()
        clicked = box.clickedButton()
        box.deleteLater()
        if open_btn is not None and clicked is open_btn:
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    def _create_project(self, name: str, chat_id: str) -> None:
        project = self.engine.create_project(name)
        if project is None:
            self._project_failed()
        elif chat_id:
            self._move_chat(chat_id, project)

    def _move_chat(self, chat_id: str, project_id: str) -> None:
        if not self.engine.move_chat(chat_id, project_id):
            QMessageBox.warning(self, _("Progetti"), _(
                "La conversazione non è stata spostata: spazio esaurito o permessi mancanti?"))

    def _rename_project(self, project_id: str, name: str) -> None:
        if self.engine.rename_project(project_id, name):
            return
        same = config.project_name(name).casefold()
        if any(p["name"].casefold() == same for p in self.engine.projects()):
            QMessageBox.information(self, _("Rinomina progetto"),
                                    _("C'è già un progetto con questo nome."))
        else:
            self._project_failed()

    def _delete_project(self, project_id: str) -> None:
        if not self.engine.delete_project(project_id):
            self._project_failed()

    def _project_failed(self) -> None:
        QMessageBox.warning(self, _("Progetti"), _("Impossibile salvare i progetti su disco: "
                                                   "spazio esaurito o permessi mancanti?"))

    def _delete_chat(self, chat_id: str) -> None:
        self.engine.delete_chat(chat_id)
        if self._view_id == chat_id:
            self._view_id = None
            self._set_new_project("")
            self.chat_area.clear_messages()
            self.chat_area.set_tools("off")
            self.chat_area.set_mail(False)
            self.chat_area.set_calendar(False)
            self._refresh_shared()
        self.sidebar.set_chats(self.engine.chats(), None)

    def _focus_chat_search(self) -> None:
        if not self.sidebar.isVisible():
            self._toggle_sidebar()
        self.sidebar.focus_search()

    def _toggle_sidebar(self) -> None:
        self.sidebar.setVisible(not self.sidebar.isVisible())

    # ------------------------------------------------------------- invio/stream

    def _busy(self) -> bool:
        return self.engine.busy()

    def _viewing_active(self) -> bool:
        """La conversazione visualizzata è quella in elaborazione."""
        return (self.engine.busy() and self._view_id is not None
                and self.engine.active_chat_id() == self._view_id)

    def _sync_busy_ui(self) -> None:
        # ■ solo sulla conversazione che sta rispondendo: dalle altre il
        # pulsante resta ➤ e l'invio spiega perché non parte
        self.chat_area.set_streaming(self._viewing_active())

    def _show_partial(self) -> None:
        """Bolla della risposta in corso, ricostruita dal testo già ricevuto."""
        if self.engine.phase() == "search":
            self.chat_area.begin_stream(config.now()).show_status(_("🌐 Ricerca web in corso…"))
            return
        self.chat_area.begin_stream(config.now())
        text, think = self.engine.partial()
        if think:
            self.chat_area.stream_thinking(think)
        calls = self.engine.partial_tools()
        if calls:
            self.chat_area.stream_tool_calls(calls)
            self.chat_area.stream_job(mail_jobs.progress_view(self.engine.job_progress()))
        if text:
            self.chat_area.stream_text(text)
        change = self.engine.pending_change()
        if change is not None:
            self.chat_area.show_change(change)

    def _on_send(self, text: str, gpu_checked: bool = False) -> None:
        if self._busy():
            task = self.engine.running_task()
            if task and not self._viewing_active():
                self.chat_area.add_system_note(
                    _("È in corso l'attività programmata «{name}»: attendi la fine, oppure apri "
                      "la sua chat e premi ■.").format(name=task))
            elif not self._viewing_active():
                self.chat_area.add_system_note(
                    _("Il PC sta già rispondendo in un'altra conversazione (forse dal "
                    "telefono): attendi la fine oppure aprila e premi ■.")
                )
            return
        model = self.current_model()
        if not model and self.model_combo.isEnabled():
            # modelli installati ma nessuno scelto (segnaposto dell'avvio)
            self.chat_area.add_system_note(
                _("Nessun modello selezionato: scegline uno dal selettore in alto, poi invia di nuovo.")
            )
            self.model_combo.setFocus()
            return
        if not model:
            self.chat_area.add_system_note(
                _("Nessun modello disponibile.\n"
                "Scaricalo dalla sezione «Modelli» (Ctrl+M) o controlla che {server} sia "
                "avviato.").format(server=self.engine.server()["name"])
            )
            return
        refusal = self.engine.send_refusal(model)
        if refusal:
            self.chat_area.add_system_note(_('Invio non possibile: {refusal}.').format(refusal=refusal))
            return
        if not gpu_checked and self._check_gpu(text, model):
            return      # si riprende quando gli altri server hanno risposto
        atts = self.chat_area.attachments()
        web_on = self.chat_area.web_search_active()
        self.chat_area.clear_attachments()
        if self._view_id is None:
            self._view_id = self.engine.new_chat_id()
        self._clear_input_for = self._view_id
        self.engine.send(
            self._view_id, text, model, attachments=atts, web=web_on,
            think=bool(self.settings.get("thinking", True)),
            tools=self.chat_area.tools_level(),
            mail=self.chat_area.mail_active(),
            mailbox=self.chat_area.mail_account_id(),
            calendar=self.chat_area.calendar_active(),
            project=self._new_project,
        )
        self._project_paths = set()      # inviati: ora sono della chat
        self._set_new_project("")

    # Ollama e Colibrì non sanno l'uno dell'altro: se uno tiene un modello
    # nella GPU, l'altro parte quasi senza ed è lentissimo (2026-12-30)

    def _check_gpu(self, text: str, model: str) -> bool:
        """Chiede agli altri server di questo PC se occupano la GPU, prima di
        inviare. False se non c'è niente da chiedere."""
        if self._gpu_worker is not None:
            return True      # controllo già in corso per questo invio
        rivals = servers.gpu_rivals(self.settings, self.engine.host)
        if not rivals:
            return False
        view, host = self._view_id, self.engine.host
        w = GpuCheckWorker(host, model, rivals, self)
        self._run_gpu(w, lambda busy: self._on_gpu_checked(busy, text, view, host))
        return True

    def _run_gpu(self, w, ready) -> None:
        def done(result) -> None:
            # prima di `ready`, che può inviare o avviare l'altro worker
            self._workers.clear_ref(self, "_gpu_worker", w)()
            if not self._closing:
                ready(result)
        w.ready.connect(done)
        w.finished.connect(w.deleteLater)
        w.finished.connect(self._workers.clear_ref(self, "_gpu_worker", w))
        self._gpu_worker = w
        self._workers.track(w)
        w.start()

    def _on_gpu_checked(self, busy: list, text: str, view: str | None, host: str) -> None:
        if view != self._view_id or host != self.engine.host:
            return      # intanto si è passati ad altro: il testo è ancora nell'input
        choice = self._ask_gpu(busy) if busy else "send"
        if view != self._view_id:
            return      # eliminata dal telefono con la domanda aperta
        if choice == "send":
            self._on_send(text, gpu_checked=True)
        elif choice == "free":
            note = self.chat_area.add_system_note(_("Libero la GPU…"))

            def freed(ok: bool) -> None:
                try:
                    note.dismiss()
                except RuntimeError:      # già chiusa con ✕, o chat ridisegnata
                    pass
                if view != self._view_id or host != self.engine.host:
                    return
                if ok:
                    self._on_send(text, gpu_checked=True)
                else:
                    self.chat_area.add_system_note(
                        _("La GPU è ancora occupata: forse un altro programma sta usando quel "
                          "modello. Il messaggio non è partito: riprova tra poco."))
            self._run_gpu(GpuFreeWorker(busy, self), freed)

    def _ask_gpu(self, busy: list) -> str:
        """"free", "send" o "" (annullato)."""
        box = QMessageBox(QMessageBox.Icon.Warning, _("GPU occupata"),
                          gpu_note(busy, self.engine.server()["name"]), parent=self)
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setInformativeText(
            _("Liberandola, un altro programma che usa quel modello dovrà ricaricarlo."))
        free = box.addButton(_("Libera la GPU e invia"), QMessageBox.ButtonRole.AcceptRole)
        send = box.addButton(_("Invia comunque"), QMessageBox.ButtonRole.AcceptRole)
        box.addButton(_("Annulla"), QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(send)
        box.exec()
        clicked = box.clickedButton()
        box.deleteLater()
        return "free" if clicked is free else "send" if clicked is send else ""

    def _on_stop(self) -> None:
        self.engine.stop()

    # ------------------------------------------------- eventi del motore

    def _on_chats_changed(self) -> None:
        self.sidebar.set_projects(self.engine.projects())
        if self._new_project:
            if any(p["id"] == self._new_project for p in self.engine.projects()):
                self._set_new_project(self._new_project)    # forse rinominato
            else:
                self._new_chat()     # eliminato: niente sue impostazioni
        self.sidebar.set_chats(self.engine.chats(), self._view_id)

    def _on_chat_deleted(self, chat_id: str) -> None:
        # eliminata anche dal telefono: la finestra non resta su una chat
        # che non esiste più
        if self._view_id == chat_id:
            self._view_id = None
            self._set_new_project("")
            self.chat_area.clear_messages()
            self.chat_area.set_tools("off")
            self.chat_area.set_mail(False)
            self.chat_area.set_calendar(False)
            self._refresh_shared()
            self._sync_busy_ui()

    def _on_user_message(self, chat_id: str, msg: dict) -> None:
        if not self._viewing(chat_id):
            return
        self.chat_area.add_message(
            "user", msg["display"], msg["ts"], msg["attachments"] or None, msg["web"]
        )
        if chat_id == self._clear_input_for:
            self._clear_input_for = None
            self.chat_area.clear_input()
        self._refresh_shared()

    def _on_busy_changed(self, busy: bool) -> None:
        self._sync_busy_ui()
        if not busy:
            self._clear_input_for = None
            self.chat_area.focus_input()

    def _on_search_started(self, chat_id: str) -> None:
        if self._viewing(chat_id):
            placeholder = self.chat_area.begin_stream(config.now())
            placeholder.show_status(_("🌐 Ricerca web in corso…"))

    def _on_search_finished(self, chat_id: str) -> None:
        if self._viewing(chat_id):
            self.chat_area.end_stream(discard_empty=True)

    def _on_generation_started(self, chat_id: str) -> None:
        if self._viewing(chat_id):
            chat = self.engine.chat(chat_id)
            if chat is not None:
                # la prima risposta con la posta fissa la casella della chat
                self.chat_area.set_mail(chat.get("mail") is True, chat_mail_account(chat))
                self.chat_area.set_calendar(chat.get("calendar") is True)
            self.chat_area.begin_stream(config.now())

    def _on_text_chunk(self, chat_id: str, chunk: str) -> None:
        if self._viewing(chat_id):
            self.chat_area.stream_text(chunk)

    def _on_tool_activity(self, chat_id: str, _event: dict) -> None:
        if self._viewing(chat_id):
            self.chat_area.stream_tool_calls(self.engine.partial_tools())
            self.chat_area.stream_job(mail_jobs.progress_view(self.engine.job_progress()))

    def _on_change_requested(self, chat_id: str, view: dict) -> None:
        # anche con la finestra in secondo piano: la risposta è ferma finché
        # l'utente non sceglie
        QApplication.alert(self)
        if self._viewing(chat_id):
            self.chat_area.show_change(view)
        elif view.get("kind") == "command":
            self.chat_area.add_system_note(
                _("Il modello vuole eseguire un comando in un'altra conversazione e aspetta "
                  "la tua conferma: aprila per vedere il comando."))
        elif view.get("kind") in ("event", "event_delete"):
            self.chat_area.add_system_note(
                _("Il modello vuole aggiungere o cancellare un evento del calendario in un'altra "
                  "conversazione e aspetta la tua conferma: aprila per vederlo."))
        else:
            self.chat_area.add_system_note(
                _("Il modello vuole modificare un file in un'altra conversazione e aspetta "
                  "la tua conferma: aprila per vedere la modifica."))

    def _on_change_resolved(self, chat_id: str, info: dict) -> None:
        if self._viewing(chat_id):
            self.chat_area.clear_change(info.get("id"))

    def _on_change_decided(self, req_id: int, decision: str) -> None:
        self.engine.resolve_change(req_id, decision)

    def _on_undo_requested(self, index: int) -> None:
        chat_id = self._view_id
        if chat_id is None:
            return
        if self.engine.busy():
            self.chat_area.add_system_note(
                _("Attendi la fine della risposta in corso, poi annulla le modifiche."))
            return
        status = self.engine.undo_status(chat_id, index)
        if status is None:
            self._rerender_view()
            self.chat_area.add_system_note(
                _("Le modifiche di questa risposta non si possono più annullare."))
            return
        if status.get("later"):
            self.chat_area.add_system_note(
                _("Una risposta successiva ha cambiato gli stessi file: annulla prima "
                  "le sue modifiche."))
            return
        text = _("Rimettere i file com'erano prima di questa risposta? "
                 "Operazioni da annullare: {n}.").format(n=status["count"])
        if status["changed"]:
            text += "\n\n" + _("Questi file sono cambiati dopo la risposta: annullando "
                                "perdi anche quelle modifiche.") + "\n" + "\n".join(
                "• " + label for label in status["changed"][:15])
        if status.get("commands"):
            # R3: i comandi girano liberi, il registro non li copre
            text += "\n\n" + _("I comandi eseguiti in questa risposta ({n}) non sono "
                                "compresi: quello che hanno fatto resta.").format(
                n=status["commands"])
        box = QMessageBox(QMessageBox.Icon.Question, _("Annulla le modifiche"), text,
                          QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, self)
        box.button(QMessageBox.StandardButton.Yes).setText(_("Annulla le modifiche"))
        box.button(QMessageBox.StandardButton.No).setText(_("Lascia così"))
        box.setDefaultButton(QMessageBox.StandardButton.No)
        if box.exec() != QMessageBox.StandardButton.Yes:
            return
        result = self.engine.undo_answer(chat_id, index)
        if result is None:
            return
        if result["failed"]:
            self.chat_area.add_system_note(
                _("Non è stato possibile ripristinare: {files}.").format(
                    files=", ".join(result["failed"])))
        if result["in_trash"]:
            self.chat_area.add_system_note(
                _("Sono nel cestino del sistema, da cui puoi ripristinarli: {files}.").format(
                    files=", ".join(result["in_trash"])))

    def _show_undo_button(self, chat_id: str) -> None:
        """Dopo il salvataggio della risposta: se ha cambiato dei file, la sua
        bolla riceve «Annulla le modifiche»."""
        chat = self.engine.chat(chat_id)
        if not self._viewing(chat_id) or chat is None or not chat["messages"]:
            return
        index = len(chat["messages"]) - 1
        if chat["messages"][index].get("role") != "assistant" or \
                not chat["messages"][index].get("undo"):
            return
        if not self.chat_area.mark_last_answer_undo(index):
            self._rerender_view()   # bolla scartata (fermata senza testo)

    def _on_answer_undone(self, chat_id: str, _index: int) -> None:
        if self._viewing(chat_id) and not self.engine.busy():
            self._rerender_view()

    def _rerender_view(self) -> None:
        chat = self.engine.chat(self._view_id) if self._view_id else None
        if chat is not None:
            self._render_chat(chat)

    def _on_think_chunk(self, chat_id: str, chunk: str) -> None:
        if self._viewing(chat_id):
            self.chat_area.stream_thinking(chunk)

    def _on_generation_finished(self, chat_id: str, outcome: str, stats: str, err: str) -> None:
        if not self._viewing(chat_id):
            return
        # la risposta si salva subito dopo questo segnale
        QTimer.singleShot(0, self, lambda cid=chat_id: self._show_undo_button(cid))
        # il segnale arriva prima del salvataggio della risposta: l'ultimo
        # messaggio è ancora quello dell'utente, con i risultati web
        chat = self.engine.chat(chat_id)
        msgs = chat["messages"] if chat else []
        sources = web_search.answer_sources(msgs, len(msgs))
        calls = self.engine.partial_tools()
        if outcome != "done":
            # un giro interrotto non viene salvato: la bolla mostra solo i completi
            calls = [c for c in calls if c["state"] == "done"]
        # sempre, anche vuoto: dopo uno stop nel primo giro il blocco
        # restava su «… in corso» in una risposta ormai ferma
        self.chat_area.stream_tool_calls(calls)
        self.chat_area.stream_job(mail_jobs.report_view(self.engine.job_report()))
        if calls:
            urls = {s["url"] for s in sources}
            sources += [s for s in web_search.tool_sources(calls) if s["url"] not in urls]
        if outcome == "done":
            self.chat_area.end_stream(stats or None, sources=sources)
            return
        # interrotta o fallita: la bolla resta solo se ha ricevuto testo o se
        # ha già agito (un comando partito, una bozza salvata)
        self.chat_area.end_stream(discard_empty=not self.engine.keeps_answer(), sources=sources)
        if outcome != "failed":
            return
        extra = ""
        # solo se la richiesta aveva davvero "think": false: con 🧠 attivo il
        # campo non viene inviato, e «thinking» in un altro errore non c'entra
        if self.engine.think_off_sent() and "think" in err.lower():
            extra = (
                _("\n\nSuggerimento: il modello potrebbe non accettare il campo «think»: "
                "riattiva il pulsante 🧠 nell'input.")
            )
        hint = failure_hint(err, self.engine.server()["name"])
        self.chat_area.add_system_note(err + extra + ("\n\n" + hint if hint else ""))

    def _on_notice(self, chat_id: str, text: str) -> None:
        if self._viewing(chat_id):
            self.chat_area.add_system_note(text)

    # ------------------------------------------------------- strumenti on/off

    def _on_tools_level(self, level: str) -> None:
        # una chat già salvata ricorda subito la scelta; una nuova la
        # riceve con il primo messaggio
        if self._view_id and self.engine.chat(self._view_id) is not None:
            self.engine.set_chat_tools(self._view_id, level)
            self._refresh_shared()

    def _on_mail_account_chosen(self, account_id: str) -> None:
        if self._view_id and self.engine.chat(self._view_id) is not None:
            self.engine.set_chat_mail_account(self._view_id, account_id)

    def _show_mail_accounts(self) -> None:
        self.chat_area.set_mail_accounts(
            mail_account.entries(self.settings),
            (mail_account.default_entry(self.settings) or {}).get("id", ""))

    def _on_mail_toggled(self, on: bool) -> None:
        # come i 🔧: una chat salvata ricorda subito, una nuova al primo invio
        if self._view_id and self.engine.chat(self._view_id) is not None:
            self.engine.set_chat_mail(self._view_id, on)
        if on:
            # M6: alla prima accensione nella chat, se Ollama è altrove
            key = self._view_id or ""
            note = mail_account.remote_ollama_note(self.settings.get("host", ""))
            if note and key not in self._mail_remote_warned:
                self._mail_remote_warned.add(key)
                self.chat_area.add_system_note(note)

    def _on_calendar_toggled(self, on: bool) -> None:
        # come ✉: una chat salvata ricorda subito, una nuova al primo invio
        if self._view_id and self.engine.chat(self._view_id) is not None:
            self.engine.set_chat_calendar(self._view_id, on)
        if on:
            key = self._view_id or ""
            note = calendar_account.remote_ollama_note(self.settings.get("host", ""))
            if note and key not in self._calendar_remote_warned:
                self._calendar_remote_warned.add(key)
                self.chat_area.add_system_note(note)

    # ------------------------------------------------------- thinking on/off

    def _on_thinking_toggled(self, on: bool) -> None:
        self.settings["thinking"] = on
        config.save_settings(self.settings)

    def _show_think_level(self) -> None:
        name = self.model_combo.currentData() or ""
        self.chat_area.set_think_info(
            self.engine.thinking_info(name), self.engine.think_level(name))

    def _on_think_level(self, level: str) -> None:
        name = self.model_combo.currentData()
        if name and self.engine.set_think_level(name, level):
            # come la casella di ✉: scegliere un livello accende il ragionamento
            self.chat_area.think_btn.setChecked(True)
        elif name:
            self.chat_area.add_system_note("⚠ " + (
                _("Livello di ragionamento non salvato: controlla lo spazio e i permessi "
                  "del disco.") if self.engine.think_level_declared(name, level)
                else _("Questo modello non ha più il livello di ragionamento scelto.")))
        self._show_think_level()   # rifiutato: torna quello vero

    # --------------------------------------------------------------- tray

    def _sync_tray(self) -> None:
        """Crea o rimuove l'icona della tray in base alle impostazioni."""
        if self.settings.get("tray_icon", True) and QSystemTrayIcon.isSystemTrayAvailable():
            if self.tray is None:
                self._build_tray()
        elif self.tray is not None:
            self.tray.hide()
            self.tray.deleteLater()
            self.tray = None

    def start(self, hidden: bool = False) -> None:
        """Primo disegno. `hidden`: resta solo l'icona nella tray. All'accesso
        il pannello può comparire dopo OllaDesk: la tray si aspetta, e se non
        arriva si mostra la finestra, altrimenti l'app sarebbe irraggiungibile."""
        wanted = self.settings.get("tray_icon", True)
        self._recheck_on_show = hidden
        if not hidden or not wanted:
            self.show_from_outside() if hidden else self.show()
        if not wanted or self.tray is not None:
            return
        timer, left = QTimer(self), [TRAY_WAIT]

        def check() -> None:
            left[0] -= 1
            if not self._closing:
                self._sync_tray()
                if self.tray is None and left[0] > 0 and self.settings.get("tray_icon", True):
                    return
                if self.tray is None and hidden and not self.isVisible():
                    self.show_from_outside()
            timer.stop()
            timer.deleteLater()
        timer.timeout.connect(check)
        timer.start(1000)

    def _build_tray(self) -> None:
        icon_path = Path(__file__).resolve().parent / "assets" / "olladesk.svg"
        self.tray = QSystemTrayIcon(QIcon(str(icon_path)), self)
        self.tray.setToolTip("OllaDesk")
        menu = QMenu(self)
        act_toggle = QAction(_("Mostra / nascondi"), menu)
        act_toggle.triggered.connect(self._toggle_from_tray)
        menu.addAction(act_toggle)
        menu.addSeparator()
        act_quit = QAction(_("Esci"), menu)
        act_quit.triggered.connect(self._quit_from_tray)
        menu.addAction(act_quit)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.messageClicked.connect(self._on_tray_message_clicked)
        self.tray.show()

    def _on_tray_activated(self, reason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
            QSystemTrayIcon.ActivationReason.MiddleClick,
        ):
            self._toggle_from_tray()

    def _toggle_from_tray(self) -> None:
        if self.isVisible() and not self.isMinimized():
            self.hide()
            return
        self.show_from_outside()

    def show_from_outside(self) -> bool:
        """Mostra la finestra, anche per una seconda OllaDesk appena aperta
        (`single_instance`). False se l'app si sta chiudendo."""
        if self._closing:
            return False
        self.show()
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.raise_()
        self.activateWindow()
        if self._recheck_on_show:
            # partita con la sessione: il portachiavi poteva essere ancora chiuso
            self._recheck_on_show = False
            self.engine.recheck_accounts()
            QTimer.singleShot(0, self, self._show_model_caps)
        return True

    def _quit_from_tray(self) -> None:
        self._really_quit = True
        self.close()

    # ------------------------------------- condivisione API (rimossa nella 0.3)

    def _explain_settings_backup(self) -> None:
        """settings.json era illeggibile: si è ripartiti dai predefiniti."""
        self.chat_area.add_system_note(
            _("⚠ Il file delle impostazioni era illeggibile (non è JSON valido): "
              "OllaDesk è ripartito dalle impostazioni predefinite. Il file com'era è "
              "conservato in:\n{path}").format(path=config.settings_backup())
        )

    def _explain_share_removed(self, port: int) -> None:
        """Una volta sola: la condivisione dell'API non c'è più."""
        extra = ""
        if self._share_host_reset:
            extra = _(
                "\nIl campo «Server Ollama» puntava alla porta {port}, quella "
                "dell'istanza che avviava la condivisione: è stato riportato a {host}. "
                "Se il tuo Ollama usa un altro indirizzo, cambialo nelle impostazioni (Ctrl+,)."
            ).format(port=port, host=self.settings["host"])
        self.chat_area.add_system_note(
            _("ℹ La condivisione dell'API Ollama in rete è stata rimossa: per usare "
            "OllaDesk dal telefono attiva la «Companion web» (voce «📱 Companion» "
            "della barra laterale, Ctrl+D), che chiede un abbinamento. Per i client di terze parti "
            "vedi il README (OLLAMA_HOST nel servizio di sistema).") + extra
        )
        config.save_settings(self.settings)   # le chiavi share_* escono dal file

    # ------------------------------------------------------ companion web

    def _sync_companion(self) -> None:
        """Avvia o arresta il server companion secondo le impostazioni."""
        if self.settings.get("companion"):
            self._companion.start(int(self.settings.get("companion_port", 8765)))
        else:
            self._companion.stop()

    def _on_companion_state(self, state: str, detail: str) -> None:
        if state == "running":
            urls = self._companion.urls()
            where = "\n  ".join(urls) if urls else _("(nessun indirizzo di rete trovato)")
            self.companion_btn.setToolTip(
                _('Companion web attiva, sul telefono apri:\n  {where}\nClic per '
                  'abbinare un dispositivo (Ctrl+D)').format(where=where)
            )
            self.companion_btn.show()
        elif state == "error":
            self.companion_btn.hide()
            self.chat_area.add_system_note(
                _("⚠ Companion web non avviata: {detail}.\nScegli un'altra porta nella "
                  'finestra «Companion» (Ctrl+D).').format(detail=detail)
            )
        else:
            self.companion_btn.hide()

    def _open_companion(self) -> None:
        """Finestra della companion: attivazione, abbinamento, dispositivi."""
        dlg = CompanionDialog(self._companion, self.settings, self._apply_companion, self)
        dlg.exec()
        dlg.deleteLater()

    def _apply_companion(self, enabled: bool, port: int) -> None:
        """Scelte fatte nella finestra della companion: salvate e applicate subito."""
        self.settings["companion"] = enabled
        self.settings["companion_port"] = port
        self._sync_companion()
        if enabled and self._companion.state() == "error":
            # porta occupata: su disco resta spenta, altrimenti a ogni avvio
            # si ripresenterebbe lo stesso errore
            self.settings["companion"] = False
        config.save_settings(self.settings)

    # ------------------------------------------------ aggiornamenti OllaDesk

    def _maybe_check_app_update(self) -> None:
        if self._app_update_worker is not None or not app_update.due_for_check(self.settings):
            return
        w = app_update.AppUpdateCheckWorker(self)
        w.ready.connect(self._on_app_release)
        w.failed.connect(lambda _e: None)   # controllo silenzioso: si riprova al prossimo avvio
        w.finished.connect(w.deleteLater)
        w.finished.connect(self._workers.clear_ref(self, "_app_update_worker", w))
        self._app_update_worker = w
        self._workers.track(w)
        w.start()

    def _on_app_release(self, release: object) -> None:
        self.settings["app_update_last_check"] = config.now()
        config.save_settings(self.settings)
        self._set_app_update(app_update.newer_release(release if isinstance(release, dict) else None))

    def _set_app_update(self, release: dict | None) -> None:
        """Mostra (o nasconde) l'avviso di nuova versione nella barra superiore."""
        if release and release["version"] == self.settings.get("app_update_skip"):
            release = None
        self._app_update = release
        if release:
            # con le icone la freccia è l'icona; senza, resta nel testo
            arrow = "" if icons.available() else "⬆ "
            self.app_update_btn.setText(f"{arrow}OllaDesk {release['version']}")
            self.app_update_btn.setToolTip(
                _('È disponibile OllaDesk {new} (in uso: {current})').format(new=release['version'], current=__version__)
            )
        self.app_update_btn.setVisible(bool(release))

    def _show_app_update(self) -> None:
        release = self._app_update
        if not release:
            return
        method = app_update.install_method()
        box = QMessageBox(self)
        box.setWindowTitle(_("Aggiornamento di OllaDesk"))
        box.setIcon(QMessageBox.Icon.Information)
        box.setText(
            _('È disponibile OllaDesk {new} (in uso: {current}).').format(new=release['version'], current=__version__)
        )
        box.setInformativeText(app_update.update_hint(method, release["version"]))
        open_btn = box.addButton(_("Apri la pagina di download"), QMessageBox.ButtonRole.AcceptRole)
        skip_btn = box.addButton(_("Salta questa versione"), QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(_("Più tardi"), QMessageBox.ButtonRole.RejectRole)
        box.exec()
        clicked = box.clickedButton()
        box.deleteLater()
        if clicked is open_btn:
            url = release["url"] if method != "arch" else app_update.download_page(method)
            QDesktopServices.openUrl(QUrl(url))
        elif clicked is skip_btn:
            self.settings["app_update_skip"] = release["version"]
            config.save_settings(self.settings)
            self._set_app_update(None)

    # ---------------------------------------------------------------- impostazioni

    def open_settings(self, page: str | None = None) -> None:
        """Impostazioni; `page` = "help" apre direttamente l'Aiuto (F1)."""
        if self._busy():
            self.chat_area.add_system_note(
                _("Attendi la fine della risposta (o premi ■ per interrompere) prima di aprire le impostazioni.")
            )
            return
        dlg = SettingsDialog(
            self.settings, self.model_names, self.settings["theme"], self._version, self
        )
        dlg.applied.connect(self._apply_settings)
        # «Verifica ora» nelle impostazioni: l'esito aggiorna anche l'avviso
        dlg.appReleaseChecked.connect(self._on_app_release)
        if page == "help":
            dlg.show_page(dlg.help_page)
        dlg.exec()
        dlg.deleteLater()

    def _apply_settings(self, s: dict) -> None:
        self.settings = dict(s)
        self.engine.set_settings(self.settings)
        self._show_model_caps()   # ✉ e 📅 compaiono o spariscono con i loro account
        self._show_mail_accounts()
        box = self.chat_area.mail_account_id()
        if self._view_id is None and box and self.chat_area.mail_active() \
                and mail_account.entry(self.settings, box) is None:
            # la chat nuova aperta ora aveva una casella che non c'è più
            self.chat_area.set_mail(False)
            self.chat_area.add_system_note("⚠ " + _("la casella di posta non è più configurata"))
        if not s.get("app_update_check", True):
            self._set_app_update(None)   # controllo disattivato: via l'avviso
        self._apply_theme_now()
        self.chat_area.set_send_on_enter(s["send_on_enter"])
        self.chat_area.set_thinking(s.get("thinking", True))
        self.chat_area.set_suggestions_visible(s.get("show_suggestions", True))
        # ricontatta il server e ricarica i modelli
        self.engine.reset_status()
        self._check_server()
        self._refresh_models()
        # tray e companion possono essere cambiate nelle impostazioni
        self._sync_tray()
        self._sync_companion()
        self._archive_idle_chats()
        self.sidebar.set_chats(self.engine.chats(), self._view_id)

    # -------------------------------------------------------------------- chiusura

    def closeEvent(self, ev) -> None:  # noqa: N802 (API Qt)
        # con l'icona nella tray la chiusura riduce la finestra: l'app resta
        # attiva (stream e companion web inclusi); si esce davvero solo
        # con «Esci» dal menu della tray (o senza tray configurata)
        if (
            self.tray is not None
            and self.settings.get("close_to_tray", True)
            and not self._really_quit
        ):
            ev.ignore()
            self.hide()
            if not self._tray_hint_shown:
                self._tray_hint_shown = True
                self.tray.showMessage(
                    "OllaDesk",
                    _("Resta attivo nella tray: clic sull'icona per mostrare o "
                    "nascondere la finestra, «Esci» dal menu per chiudere."),
                    QSystemTrayIcon.MessageIcon.Information,
                    4000,
                )
            return
        self._closing = True
        if self.tray is not None:
            self.tray.hide()   # via l'icona subito: niente residui nel pannello
        self._companion.stop()
        self.task_runner.stop()
        self._reporter.stop()
        self._notifier.close()
        # ferma e attende (con limite) TUTTI i worker: un QThread distrutto
        # mentre è in esecuzione fa abortire il processo. Gli "zombie" bloccati
        # su un socket muoiono al loro timeout di rete.
        # un'unica scadenza per tutti: prima 1,5 s per OGNI worker in fila
        shutdown_workers(self._workers.all() + self.engine.shutdown())
        # una risposta che ha già cambiato dei file si salva con «Annulla»
        self.engine.save_on_exit()
        super().closeEvent(ev)
        # UNICO punto di uscita dell'app (quitOnLastWindowClosed è sempre
        # False, vedi app.py): «Esci» dalla tray, SIGTERM/SIGINT, logout di
        # sessione e X senza tray passano tutti di qui. Il quit è differito di
        # un ciclo perché chiamato prima che il ciclo eventi parta non ha
        # effetto (il gestore SIGTERM può chiudere prima di exec())
        QTimer.singleShot(0, QApplication.quit)
