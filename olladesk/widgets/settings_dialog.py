"""Finestra impostazioni: un menu a sinistra e le pagine (Generale,
Aspetto, Ricerca web, Posta, Calendario, Parametri modelli, Aggiornamenti…).

La pagina «Aggiornamenti» contiene «Aggiornamenti OllaDesk» (solo controllo
e avviso, vedi app_update.py) e il riquadro di aggiornamento di Ollama
(ollama_update.py). «Salva» salva tutte le pagine insieme.
"""
from __future__ import annotations

import html
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication, QIcon
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .. import __version__, app_update, autostart, config, icons, mail_account, secrets_store, theme
from .. import i18n
from ..i18n import _
from ..ollama_client import shutdown_workers
from . import about
from .calendar_settings import CalendarSettings
from .mail_account_dialog import MailAccountDialog
from .model_params import ModelParamsTab
from .ollama_update import OllamaUpdateBox
from .server_settings import ServerSettings
from .steppers import IntStepper
from .telegram_settings import TelegramSettings


class SettingsDialog(QDialog):
    """Emette `applied(settings)` quando l'utente conferma con «Salva»."""

    applied = Signal(dict)
    # esito di «Verifica ora» per OllaDesk: dict {"version", "url"} o None
    appReleaseChecked = Signal(object)

    def __init__(
        self,
        settings: dict,
        models_provider,
        theme_name: str,
        version: str = "?",
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle(_("Impostazioni — OllaDesk"))
        # la scroll area della scheda interfaccia rende sicure anche le
        # dimensioni piccole: le schermate scorrono invece di sovrapporsi
        self.setMinimumSize(820, 540)
        self._theme_name = theme_name
        self._installed_version = version
        self._app_check_worker: app_update.AppUpdateCheckWorker | None = None
        # impostazioni non modificabili qui (es. data dell'ultimo controllo
        # aggiornamenti): «Salva» deve conservarle, non riportarle ai default
        self._base_settings = dict(settings)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)

        # menu a sinistra e pagine a destra (prima: due schede, una lunghissima)
        body = QHBoxLayout()
        body.setSpacing(12)
        self.nav = QListWidget(self)
        self.nav.setObjectName("settingsNav")
        self.nav.setFixedWidth(220)
        self.nav.setFrameShape(QFrame.Shape.NoFrame)
        # una voce troppo lunga si accorcia con «…» invece di far scorrere il menu
        self.nav.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.nav.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.pages = QStackedWidget(self)
        body.addWidget(self.nav)
        body.addWidget(self.pages, 1)
        lay.addLayout(body, 1)

        self.params_tab = ModelParamsTab(models_provider, self)
        # altezza delle voci fissata a mano: con alcuni stili (es. Breeze sotto
        # KDE) la dimensione calcolata ignora il padding del foglio di stile e
        # lo sfondo della voce selezionata copre quelle vicine
        fm = self.nav.fontMetrics()
        row_h = max(fm.height(), 16) + 2 * 8 + 2 * 1 + 4
        for icon_name, title, widget in (
            ("settings", _("Generale"), self._build_general_page(settings)),
            ("palette", _("Aspetto"), self._build_look_page(settings)),
            ("globe", _("Ricerca web"), self._build_web_page(settings)),
            ("mail", _("Posta"), self._build_mail_page(settings)),
            ("calendar", _("Calendario"), self._build_calendar_page(settings)),
            ("send", _("Telegram"), self._build_telegram_page(settings)),
            ("sliders-horizontal", _("Parametri modelli"), self._titled(_("Parametri modelli"), self.params_tab)),
            ("circle-arrow-up", _("Aggiornamenti"), self._build_updates_page(settings)),
            ("circle-question-mark", _("Aiuto"), self._build_help_page()),
            ("info", _("Info"), self._build_info_page()),
        ):
            item = QListWidgetItem(title)
            ic = icons.icon(icon_name, theme.palette_for(theme_name)["text"], 16)
            if ic is not None:
                item.setIcon(ic)
            item.setSizeHint(QSize(0, row_h))
            self.nav.addItem(item)
            self.pages.addWidget(widget)
        self.nav.currentRowChanged.connect(self.pages.setCurrentIndex)
        self.nav.setCurrentRow(0)

        btns = QHBoxLayout()
        btns.addStretch(1)
        cancel = QPushButton(_("Annulla"), self)
        cancel.clicked.connect(self.reject)
        btns.addWidget(cancel)
        save = QPushButton(_("Salva"), self)
        save.setObjectName("primaryBtn")
        save.clicked.connect(self._on_save)
        btns.addWidget(save)
        lay.addLayout(btns)

    # ---------------------------------------------------- scheda interfaccia

    def show_page(self, widget: QWidget) -> None:
        """Apre la pagina che contiene `widget` (una pagina o un suo figlio)."""
        for i in range(self.pages.count()):
            page = self.pages.widget(i)
            if page is widget or page.isAncestorOf(widget):
                self.nav.setCurrentRow(i)
                return

    # ----------------------------------------------------------- pagine

    def _page(self, title: str, description: str) -> tuple[QWidget, QVBoxLayout]:
        """Pagina con titolo e descrizione, in una scroll area: con la finestra
        più piccola dei contenuti compare la barra invece delle sovrapposizioni."""
        page = QScrollArea()
        page.setWidgetResizable(True)
        page.setFrameShape(QFrame.Shape.NoFrame)
        w = QWidget()
        page.setWidget(w)
        lay = QVBoxLayout(w)
        lay.setContentsMargins(20, 14, 20, 14)
        lay.setSpacing(12)
        head = QLabel(title, w)
        head.setObjectName("pageTitle")
        lay.addWidget(head)
        desc = QLabel(description, w)
        desc.setObjectName("metaLabel")
        desc.setWordWrap(True)
        lay.addWidget(desc)
        lay.addSpacing(4)
        return page, lay

    @staticmethod
    def _titled(title: str, content: QWidget) -> QWidget:
        """Titolo di pagina sopra un widget che scorre già da solo (i parametri)."""
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(20, 14, 20, 0)
        lay.setSpacing(8)
        head = QLabel(title, page)
        head.setObjectName("pageTitle")
        lay.addWidget(head)
        lay.addWidget(content, 1)
        return page

    @staticmethod
    def _form() -> QFormLayout:
        form = QFormLayout()
        form.setSpacing(10)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        # con le etichette lunghe (inglese, tedesco) e la finestra stretta
        # l'etichetta va sopra il campo invece di far scorrere la pagina di lato
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        return form

    @staticmethod
    def _compact(stepper: IntStepper) -> IntStepper:
        # i campi numerici non si allargano a tutta la finestra
        stepper.setMaximumWidth(240)
        return stepper

    def _build_general_page(self, s: dict) -> QWidget:
        page, lay = self._page(_("Generale"), _("Server dei modelli, lingua, invio dei messaggi e "
                                                 "comportamento della finestra."))
        w = lay.parentWidget()
        form = self._form()
        self.servers = ServerSettings(s, w)
        form.addRow(_("Server:"), self.servers)

        self.lang_combo = QComboBox(w)
        self.lang_combo.addItem(_("Automatica (lingua del sistema)"), "auto")
        for code, name in i18n.LANGUAGES.items():
            self.lang_combo.addItem(name, code)
        self._initial_language = s.get("language", "auto")
        idx = self.lang_combo.findData(self._initial_language)
        self.lang_combo.setCurrentIndex(max(0, idx))
        self.lang_combo.setToolTip(_("La nuova lingua vale dal prossimo avvio di OllaDesk"))
        form.addRow(_("Lingua:"), self.lang_combo)

        self.enter_chk = QCheckBox(_("Invia il messaggio con il tasto Invio"), w)
        self.enter_chk.setChecked(bool(s.get("send_on_enter", True)))
        form.addRow(_("Invio rapido:"), self.enter_chk)

        self.stream_chk = QCheckBox(_("Mostra la risposta token per token"), w)
        self.stream_chk.setChecked(bool(s.get("stream", True)))
        form.addRow(_("Streaming:"), self.stream_chk)

        self.hist_spin = IntStepper(w)
        self.hist_spin.setRange(0, 200)
        self.hist_spin.setValue(int(s.get("history_limit", 20)))
        self.hist_spin.setSuffix(_(" messaggi"))
        self.hist_spin.setToolTip(_("Quanti messaggi precedenti vengono inviati al modello come contesto"))
        form.addRow(_("Contesto inviato al modello:"), self.hist_spin)

        self._compact(self.hist_spin)
        self.archive_spin = IntStepper(w)
        self.archive_spin.setRange(0, 3650)
        try:
            self.archive_spin.setValue(int(s.get("archive_after_days") or 0))
        except (TypeError, ValueError):
            self.archive_spin.setValue(0)
        self.archive_spin.setSuffix(_(" giorni"))
        self.archive_spin.setSpecialValueText(_("mai"))
        self.archive_spin.setToolTip(
            _("Le conversazioni senza messaggi da questo numero di giorni vanno\n"
            "nell'archivio (in fondo alla colonna di sinistra), all'avvio.\n"
            "Non vengono eliminate. «mai»: si archivia solo a mano (tasto destro).")
        )
        form.addRow(_("Archivia le chat inattive dopo:"), self.archive_spin)

        self._compact(self.archive_spin)
        self.sys_prompt = QPlainTextEdit(s.get("system_prompt", ""), w)
        self.sys_prompt.setPlaceholderText(_("(vuoto = nessun prompt di sistema)"))
        self.sys_prompt.setFixedHeight(64)
        self.sys_prompt.setToolTip(
            _("Prompt di sistema inviato a Ollama con ogni richiesta (vale per tutte le conversazioni)")
        )
        form.addRow(_("Prompt di sistema:"), self.sys_prompt)

        self.tray_chk = QCheckBox(
            _("Mostra l'icona di OllaDesk nell'area di notifica (tray)"), w
        )
        self.tray_chk.setChecked(bool(s.get("tray_icon", True)))
        self.tray_chk.setToolTip(
            _("L'icona nella tray permette di mostrare/nascondere la finestra con un clic.")
        )
        form.addRow(_("Tray:"), self.tray_chk)

        self.close_tray_chk = QCheckBox(
            _("La chiusura (X) riduce nella tray invece di uscire"), w
        )
        self.close_tray_chk.setChecked(bool(s.get("close_to_tray", True)))
        self.close_tray_chk.setToolTip(
            _("Per uscire davvero: icona nella tray → tasto destro → «Esci».\n"
            "Con la finestra nascosta la companion web resta attiva.")
        )
        form.addRow("", self.close_tray_chk)
        # ha senso solo con l'icona in tray: il collegamento va fatto DOPO la
        # creazione di entrambe le caselle
        self.tray_chk.toggled.connect(self.close_tray_chk.setEnabled)
        self.close_tray_chk.setEnabled(self.tray_chk.isChecked())

        self._autostart = autostart.state()
        self._autostart_clicked = False
        self._tray_choice: bool | None = None
        self.autostart_chk = QCheckBox(_("Avvia OllaDesk quando accedi al PC"), w)
        self.autostart_chk.setChecked(self._autostart[0])
        self.autostart_chk.setToolTip(
            _("Le attività programmate partono solo con OllaDesk aperta.\nComando: {command}").format(
                command=" ".join(autostart.command())))
        form.addRow(_("Avvio:"), self.autostart_chk)
        self.autostart_tray_chk = QCheckBox(_("Parte ridotta nella tray, senza finestra"), w)
        self.autostart_tray_chk.setChecked(self._autostart[1] or not self._autostart[0])
        self.autostart_tray_chk.setToolTip(
            _("Se il desktop non ha una tray, la finestra compare lo stesso."))
        form.addRow("", self.autostart_tray_chk)
        for chk in (self.autostart_chk, self.tray_chk):
            chk.toggled.connect(self._sync_autostart)
        for chk in (self.autostart_chk, self.autostart_tray_chk):
            chk.clicked.connect(self._on_autostart_clicked)
        self._sync_autostart()

        lay.addLayout(form)
        lay.addStretch(1)
        return page

    def _sync_autostart(self) -> None:
        chk, tray = self.autostart_tray_chk, self.tray_chk.isChecked()
        if not tray and self._tray_choice is None:
            self._tray_choice = chk.isChecked()        # torna se la tray si riaccende
            chk.setChecked(False)
        elif tray and self._tray_choice is not None:
            chk.setChecked(self._tray_choice)
            self._tray_choice = None
        chk.setEnabled(self.autostart_chk.isChecked() and tray)

    def _on_autostart_clicked(self) -> None:
        self._autostart_clicked = True

    def _save_autostart(self) -> bool:
        """Il file si riscrive solo se l'utente ha toccato le caselle: può averlo
        modificato dalle impostazioni del desktop, e chi salva altro dai sorgenti
        non deve ritrovarseli all'accesso. Tolta e rimessa la spunta, la scelta
        è quella di prima ma il programma indicato può essere un altro."""
        on = self.autostart_chk.isChecked()
        # senza l'icona nella tray partirebbe senza niente da cui aprirla
        new = (on, on and self.tray_chk.isChecked() and self.autostart_tray_chk.isChecked())
        if new == self._autostart and not self._autostart_clicked:
            return True
        return autostart.set_state(*new)

    def _build_look_page(self, s: dict) -> QWidget:
        page, lay = self._page(_("Aspetto"), _("Tema, dimensione del carattere e orario dei messaggi."))
        w = lay.parentWidget()
        form = self._form()
        self.theme_combo = QComboBox(w)
        self.theme_combo.addItem(_("Sistema (come KDE Plasma)"), "system")
        self.theme_combo.addItem(_("Scuro"), "dark")
        self.theme_combo.addItem(_("Chiaro"), "light")
        idx = self.theme_combo.findData(s.get("theme", "dark"))
        self.theme_combo.setCurrentIndex(max(0, idx))
        form.addRow(_("Tema:"), self.theme_combo)

        self.font_spin = IntStepper(w)
        self.font_spin.setRange(8, 16)
        self.font_spin.setValue(int(s.get("font_size", 10)))
        self.font_spin.setSuffix(" pt")
        form.addRow(_("Dimensione carattere:"), self.font_spin)

        self._compact(self.font_spin)
        self.ts_chk = QCheckBox(_("Mostra l'orario accanto ai messaggi"), w)
        self.ts_chk.setChecked(bool(s.get("show_timestamps", False)))
        form.addRow(_("Orario:"), self.ts_chk)
        self.sugg_chk = QCheckBox(_("Mostra gli esempi di domanda nella pagina iniziale"), w)
        self.sugg_chk.setChecked(bool(s.get("show_suggestions", True)))
        form.addRow(_("Esempi:"), self.sugg_chk)

        lay.addLayout(form)
        lay.addStretch(1)
        return page

    def _build_web_page(self, s: dict) -> QWidget:
        page, lay = self._page(_("Ricerca web"), _("Servizio usato quando la ricerca web è attiva "
                                                    "nell'input, riserva e numero di risultati."))
        w = lay.parentWidget()
        form = self._form()
        self._web_form = form
        self.web_spin = IntStepper(w)
        self.web_spin.setRange(3, 10)
        self.web_spin.setValue(int(s.get("web_results", 5)))
        self.web_spin.setSuffix(_(" risultati"))
        self.web_spin.setToolTip(_("Numero di risultati web allegati quando la ricerca web è attiva (🌐)"))
        form.addRow(_("Risultati ricerca web:"), self.web_spin)

        self.web_provider_combo = QComboBox(w)
        self.web_provider_combo.addItem(_("DuckDuckGo (senza chiave API)"), "duckduckgo")
        self.web_provider_combo.addItem(_("Ollama Cloud — ollama.com (chiave API)"), "ollama")
        self.web_provider_combo.addItem(_("SearXNG (istanza personale)"), "searxng")
        idx = self.web_provider_combo.findData(s.get("web_provider", "duckduckgo"))
        self.web_provider_combo.setCurrentIndex(max(0, idx))
        self.web_provider_combo.currentIndexChanged.connect(
            lambda _i: (self._sync_fallback_choices(), self._update_provider_fields())
        )
        form.addRow(_("Provider ricerca web:"), self.web_provider_combo)

        self.web_fallback_combo = QComboBox(w)
        self.web_fallback_combo.addItem(_("Nessuno"), "")
        self.web_fallback_combo.addItem("DuckDuckGo", "duckduckgo")
        self.web_fallback_combo.addItem(_("Ollama Cloud — ollama.com"), "ollama")
        self.web_fallback_combo.addItem("SearXNG", "searxng")
        idx = self.web_fallback_combo.findData(s.get("web_fallback", ""))
        self.web_fallback_combo.setCurrentIndex(max(0, idx))
        self.web_fallback_combo.setToolTip(
            _("Provider da provare se il principale fallisce (blocco anti-bot, nessun\n"
            "risultato, rete): una nota in chat dice quale ha risposto. «Nessuno»\n"
            "non manda mai la domanda a un servizio diverso da quello scelto.")
        )
        self.web_fallback_combo.currentIndexChanged.connect(
            lambda _i: self._update_provider_fields()
        )
        self._sync_fallback_choices()
        form.addRow(_("Provider di riserva:"), self.web_fallback_combo)

        self.web_key_edit = QLineEdit("", w)
        self.web_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self._keyring_ok = secrets_store.available()
        self._file_key = s.get("web_api_key", "")
        if self._keyring_ok:
            # migrazione: una chiave salvata nel file passa al portachiavi
            if self._file_key and not secrets_store.load_api_key():
                secrets_store.save_api_key(self._file_key)
            stored = bool(secrets_store.load_api_key())
            self.web_key_edit.setPlaceholderText(
                _("lascia vuoto per mantenere quella nel portachiavi di KDE")
                + (_(" (una chiave è già salvata)") if stored else _(" (nessuna chiave salvata)"))
            )
            self.web_key_edit.setToolTip(
                _("Chiave creabile su ollama.com → Impostazioni → API Keys.\n"
                "Viene salvata nel portachiavi di sistema (KWallet), mai nei file di configurazione.")
            )
        else:
            self.web_key_edit.setText(self._file_key)
            self.web_key_edit.setPlaceholderText(_("chiave API dell'account ollama.com"))
            self.web_key_edit.setToolTip(
                _("Chiave creabile su ollama.com → Impostazioni → API Keys.\n"
                "Portachiavi non disponibile: la chiave resta in settings.json "
                "(file protetto con permessi 600). Installa `keyring` per salvarla in KWallet.")
            )
        key_row = QHBoxLayout()
        key_row.setContentsMargins(0, 0, 0, 0)
        key_row.addWidget(self.web_key_edit, 1)
        self.clear_key_btn = QPushButton(_("Rimuovi"), w)
        self.clear_key_btn.setToolTip(_("Elimina la chiave API salvata"))
        self.clear_key_btn.clicked.connect(self._clear_api_key)
        key_row.addWidget(self.clear_key_btn)
        self._key_row = QWidget(w)
        self._key_row.setLayout(key_row)
        self._clear_key = False
        form.addRow(_("Chiave API:"), self._key_row)

        self.searxng_edit = QLineEdit(s.get("web_searxng_url", ""), w)
        self.searxng_edit.setPlaceholderText("http://localhost:8888")
        self.searxng_edit.setToolTip(
            _("URL base della tua istanza SearXNG (deve accettare format=json)\n"
            "es. `searxng-run` in Docker: docker run -p 8888:8080 searxng/searxng")
        )
        form.addRow(_("SearXNG — URL:"), self.searxng_edit)

        self._compact(self.web_spin)
        lay.addLayout(form)
        lay.addStretch(1)
        self._update_provider_fields()
        return page

    def _build_mail_page(self, s: dict) -> QWidget:
        page, lay = self._page(_("Posta"), _(
            "Con ✉ attivo in una chat il modello può cercare e leggere le tue mail. "
            "OllaDesk non invia, non sposta e non cancella le mail; segna come letta "
            "una mail o salva una bozza solo dopo la tua conferma."))
        w = lay.parentWidget()
        self._mail_keyring_ok = secrets_store.available()
        # 0.8 (A2): elenco degli account; le modifiche restano qui finché non
        # si preme «Salva» (password comprese, vedi _save_mail_passwords)
        self._mail_accounts = mail_account.entries(s)
        default = mail_account.default_entry(s)
        self._mail_default = default["id"] if default else ""
        self._mail_orig = {e["id"]: e["address"] for e in self._mail_accounts}
        self._mail_typed: dict[str, tuple[str, str]] = {}   # id → (indirizzo, password scritta)

        self.mail_list = QListWidget(w)
        self.mail_list.setMinimumHeight(110)
        self.mail_list.itemDoubleClicked.connect(lambda _i: self._edit_mail())
        self.mail_list.currentRowChanged.connect(lambda _r: self._mail_buttons())
        lay.addWidget(self.mail_list)
        row = QHBoxLayout()
        self.mail_add_btn = QPushButton(_("Aggiungi"), w)
        self.mail_add_btn.clicked.connect(self._add_mail)
        self.mail_edit_btn = QPushButton(_("Modifica"), w)
        self.mail_edit_btn.clicked.connect(self._edit_mail)
        self.mail_remove_btn = QPushButton(_("Rimuovi"), w)
        self.mail_remove_btn.clicked.connect(self._remove_mail)
        self.mail_default_btn = QPushButton(_("Predefinito"), w)
        self.mail_default_btn.setToolTip(_("Casella usata dalle chat con ✉ acceso"))
        self.mail_default_btn.clicked.connect(self._set_default_mail)
        for b in (self.mail_add_btn, self.mail_edit_btn, self.mail_remove_btn,
                  self.mail_default_btn):
            row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)
        self.mail_status = QLabel("", w)
        self.mail_status.setObjectName("metaLabel")
        self.mail_status.setWordWrap(True)
        lay.addWidget(self.mail_status)
        # M6: con Ollama su un altro computer le mail lette escono da qui
        self.mail_remote = QLabel("", w)
        self.mail_remote.setWordWrap(True)
        lay.addWidget(self.mail_remote)
        self.servers.changed.connect(self._update_mail_remote)
        self._update_mail_remote()

        if not self._mail_keyring_ok:
            note = QLabel(_(
                "⚠ Portachiavi di sistema non disponibile: la password della posta si "
                "salva solo lì, quindi la posta non si può attivare. Installa il modulo "
                "Python `keyring` con un portachiavi (KWallet, GNOME Keyring)."), w)
            note.setWordWrap(True)
            lay.insertWidget(2, note)
        self._fill_mail_list()
        lay.addStretch(1)
        return page

    def _build_calendar_page(self, s: dict) -> QWidget:
        page, lay = self._page(_("Calendario"), _(
            "Con 📅 attivo in una chat il modello può leggere i tuoi appuntamenti e, solo "
            "dopo la tua conferma, crearne di nuovi o cancellarne uno. OllaDesk non "
            "modifica gli eventi che ci sono già."))
        self.calendar = CalendarSettings(s, lay.parentWidget())
        self.servers.changed.connect(
            lambda: self.calendar.set_ollama_host(self.servers.host()))
        self.calendar.set_ollama_host(self.servers.host())
        lay.addWidget(self.calendar)
        lay.addStretch(1)
        return page

    def _build_telegram_page(self, s: dict) -> QWidget:
        page, lay = self._page(_("Telegram"), _(
            "Un'attività programmata può avvisarti su Telegram quando finisce, se lo scegli "
            "nella sua finestra. OllaDesk manda soltanto: non legge messaggi e non riceve comandi."))
        self.telegram = TelegramSettings(s, lay.parentWidget())
        lay.addWidget(self.telegram)
        lay.addStretch(1)
        return page

    def _fill_mail_list(self, select: str = "") -> None:
        self.mail_list.clear()
        for e in self._mail_accounts:
            text = e["name"] if e["name"] == e["address"] else f"{e['name']} — {e['address']}"
            if e["id"] == self._mail_default:
                text += "  · " + _("predefinito")
            if not self._mail_password_for(e):
                text += "  · " + _("senza password")
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, e["id"])
            # altezza esplicita come nel menu a sinistra: quella calcolata
            # ignora il padding e la voce scelta copriva quella sotto
            item.setSizeHint(QSize(0, max(self.mail_list.fontMetrics().height(), 16) + 2 * 8 + 6))
            self.mail_list.addItem(item)
            if e["id"] == select:
                self.mail_list.setCurrentItem(item)
        if self.mail_list.currentRow() < 0 and self.mail_list.count():
            self.mail_list.setCurrentRow(0)
        self.mail_status.setText(
            "" if self._mail_accounts else _("Nessun account: aggiungine uno per usare ✉."))
        self._mail_buttons()

    def _mail_buttons(self) -> None:
        sel = self._selected_mail()
        ok = self._mail_keyring_ok
        self.mail_add_btn.setEnabled(ok)
        self.mail_edit_btn.setEnabled(ok and sel is not None)
        self.mail_remove_btn.setEnabled(ok and sel is not None)
        self.mail_default_btn.setEnabled(ok and sel is not None
                                         and sel["id"] != self._mail_default)

    def _selected_mail(self) -> dict | None:
        item = self.mail_list.currentItem()
        aid = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        return next((e for e in self._mail_accounts if e["id"] == aid), None)

    def _typed_password(self, e: dict) -> str:
        """La password scritta in questa finestra per l'account. Se intanto
        l'indirizzo è tornato quello salvato, vale di nuovo la sua: quella
        scritta era per un altro indirizzo."""
        address, password = self._mail_typed.get(e["id"], ("", ""))
        back = self._mail_orig.get(e["id"], "").lower() == e["address"].lower()
        return "" if back and address.lower() != e["address"].lower() else password

    def _mail_password_for(self, e: dict) -> str:
        """La password di un account: quella scritta in questa finestra o
        quella nel portachiavi (per l'indirizzo, o per quello di prima se è
        cambiato e non è ancora salvato)."""
        typed = self._typed_password(e)
        if typed:
            return typed
        if not self._mail_keyring_ok:
            return ""
        saved = {a.lower() for a in self._mail_orig.values()}
        pw = secrets_store.load_mail_password(e["address"]) if e["address"].lower() in saved else ""
        old = self._mail_orig.get(e["id"], "")
        return pw or (secrets_store.load_mail_password(old) if old else "")

    def _open_mail_dialog(self, e: dict | None) -> MailAccountDialog:
        others = [o for o in self._mail_accounts if e is None or o["id"] != e["id"]]
        return MailAccountDialog(e, others, self._mail_password_for(e) if e else "", self)

    def _apply_mail_dialog(self, dlg: MailAccountDialog) -> None:
        e = dlg.entry()
        if dlg.password():
            self._mail_typed[e["id"]] = (e["address"], dlg.password())
        out = {"mail_accounts": self._mail_accounts, "mail_default": self._mail_default}
        mail_account.put_entry(out, e)
        self._mail_accounts, self._mail_default = out["mail_accounts"], out["mail_default"]
        self._fill_mail_list(e["id"])

    def _add_mail(self) -> None:
        dlg = self._open_mail_dialog(None)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self._apply_mail_dialog(dlg)
        dlg.deleteLater()

    def _edit_mail(self) -> None:
        e = self._selected_mail()
        if e is None or not self._mail_keyring_ok:
            return
        dlg = self._open_mail_dialog(e)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self._apply_mail_dialog(dlg)
        dlg.deleteLater()

    def _remove_mail(self) -> None:
        """Toglie l'account dall'elenco (e la sua password con «Salva»)."""
        e = self._selected_mail()
        if e is None:
            return
        out = {"mail_accounts": self._mail_accounts, "mail_default": self._mail_default}
        mail_account.remove_entry(out, e["id"])
        self._mail_accounts, self._mail_default = out["mail_accounts"], out["mail_default"]
        self._mail_typed.pop(e["id"], None)
        self._fill_mail_list()

    def _set_default_mail(self) -> None:
        e = self._selected_mail()
        if e is not None:
            self._mail_default = e["id"]
            self._fill_mail_list(e["id"])

    def _update_mail_remote(self) -> None:
        note = mail_account.remote_ollama_note(self.servers.host())
        self.mail_remote.setText(note)
        self.mail_remote.setVisible(bool(note))

    def _mail_settings(self) -> dict:
        return {"mail_accounts": list(self._mail_accounts), "mail_default": self._mail_default}

    def _save_mail_passwords(self) -> bool:
        """Con «Salva»: password scritte nel portachiavi; quella di un account
        che cambia indirizzo lo segue; quelle degli indirizzi non più usati
        (account rimossi o cambiati) si tolgono. False se il portachiavi
        rifiuta (la password non va mai nel file)."""
        if not self._mail_keyring_ok:
            return True
        ok = True
        now = {e["address"].lower() for e in self._mail_accounts}
        # tutte lette prima di scrivere: con due indirizzi scambiati tra due
        # account la prima scrittura coprirebbe la password dell'altro
        saved = {old.lower(): secrets_store.load_mail_password(old)
                 for e in self._mail_accounts
                 if (old := self._mail_orig.get(e["id"], ""))
                 and old.lower() != e["address"].lower()}
        for e in self._mail_accounts:
            typed = self._typed_password(e)
            old = self._mail_orig.get(e["id"], "")
            if typed:
                ok = secrets_store.save_mail_password(e["address"], typed) and ok
            elif old and old.lower() != e["address"].lower():
                pw = saved.get(old.lower(), "")
                if pw:
                    ok = secrets_store.save_mail_password(e["address"], pw) and ok
        if ok:
            left = [old for old in self._mail_orig.values() if old.lower() not in now
                    and not secrets_store.save_mail_password(old, "")]
            if left:
                QMessageBox.warning(
                    self, _("Portachiavi"),
                    _("La password di questi account è rimasta nel portachiavi: {addresses}. "
                      "Puoi toglierla dal programma del portachiavi.").format(
                          addresses=", ".join(left)))
        return ok

    def _build_info_page(self) -> QWidget:
        page, lay = self._page(_("Info"), _("Versioni, licenza, collegamenti e informazioni "
                                            "da allegare a una segnalazione."))
        w = lay.parentWidget()
        self.info_page = page
        method = app_update.install_method()

        head = QHBoxLayout()
        head.setSpacing(14)
        logo = QLabel(w)
        app_icon = QIcon(str(Path(__file__).resolve().parent.parent / "assets" / "olladesk.svg"))
        if not app_icon.isNull():
            logo.setPixmap(app_icon.pixmap(56, 56))
        head.addWidget(logo, 0, Qt.AlignmentFlag.AlignTop)
        name = QLabel(
            f"<b style='font-size: 16px'>OllaDesk {html.escape(__version__)}</b><br>"
            + html.escape(_("Client desktop per Ollama, i modelli di linguaggio in locale")), w)
        name.setWordWrap(True)
        head.addWidget(name, 1)
        lay.addLayout(head)

        form = self._form()
        form.addRow(_("Installata come:"), QLabel(about.install_label(method), w))
        form.addRow(_("Server Ollama:"), QLabel(
            self._installed_version if self._installed_version not in ("", "?") else _("non raggiungibile"), w))
        form.addRow(_("Componenti:"), QLabel(about.component_versions(), w))
        form.addRow(_("Maintainer:"), QLabel(html.escape(about.MAINTAINER), w))
        form.addRow(_("Licenza:"), QLabel(about.LICENSE_NAME, w))
        key = QLabel(about.RELEASE_KEY, w)
        key.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        key.setToolTip(_("Impronta della chiave che firma tag e allegati delle release "
                         "(README, «Verifica delle firme»)"))
        form.addRow(_("Chiave di firma:"), key)
        form.addRow(_("Icone:"), QLabel("Lucide (ISC)", w))
        cfg = QLabel(str(config.config_dir()), w)
        cfg.setWordWrap(True)
        cfg.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        cfg.setToolTip(_("Impostazioni, parametri e conversazioni sono salvati qui"))
        form.addRow(_("Configurazione:"), cfg)
        lay.addLayout(form)

        links = QLabel(w)
        links.setTextFormat(Qt.TextFormat.RichText)
        links.setOpenExternalLinks(True)
        links.setWordWrap(True)
        links.setText("<br>".join(
            f'<a href="{html.escape(url, quote=True)}">{html.escape(_(label))}</a>'
            for label, url in about.LINKS))
        lay.addWidget(links)

        self.copy_info_btn = QPushButton(_("Copia informazioni di sistema"), w)
        self.copy_info_btn.setToolTip(_("Versioni di OllaDesk, Qt, Python e Ollama, sistema e desktop: "
                                        "da incollare in una segnalazione. Niente dati personali."))
        self.copy_info_btn.clicked.connect(self._copy_system_info)
        row = QHBoxLayout()
        row.addWidget(self.copy_info_btn)
        row.addStretch(1)
        lay.addLayout(row)
        lay.addStretch(1)
        return page

    def _copy_system_info(self) -> None:
        QGuiApplication.clipboard().setText(about.system_info(
            self._installed_version if self._installed_version not in ("", "?") else ""))
        self.copy_info_btn.setText(_("Copiato ✓"))
        QTimer.singleShot(1500, lambda: self.copy_info_btn.setText(_("Copia informazioni di sistema")))

    def _build_help_page(self) -> QWidget:
        page, lay = self._page(_("Aiuto"), _("Le funzioni principali di OllaDesk. La guida completa "
                                             "è nel README su GitHub."))
        w = lay.parentWidget()
        self.help_page = page
        for title, text in about.HELP_SECTIONS:
            head = QLabel(_(title), w)
            head.setObjectName("helpTitle")
            lay.addWidget(head)
            body = QLabel(_(text), w)
            body.setWordWrap(True)
            body.setTextFormat(Qt.TextFormat.PlainText)
            body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            lay.addWidget(body)
        head = QLabel(_("Scorciatoie da tastiera"), w)
        head.setObjectName("helpTitle")
        lay.addWidget(head)
        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(4)
        for i, (keys, desc) in enumerate(about.SHORTCUTS):
            k = QLabel(f"<b>{html.escape(_(keys))}</b>", w)
            grid.addWidget(k, i, 0)
            grid.addWidget(QLabel(_(desc), w), i, 1)
        grid.setColumnStretch(1, 1)
        lay.addLayout(grid)
        readme = QLabel(f'<a href="{about.REPO_URL}#readme">{html.escape(_("Guida completa (README)"))}</a>', w)
        readme.setOpenExternalLinks(True)
        lay.addWidget(readme)
        lay.addStretch(1)
        return page

    def _build_updates_page(self, s: dict) -> QWidget:
        page, lay = self._page(_("Aggiornamenti"), _("Nuove versioni di OllaDesk e di Ollama."))
        w = lay.parentWidget()
        lay.addWidget(self._build_app_update_group(w, s))
        self.ollama_update = OllamaUpdateBox(self.servers.host,
                                             self._installed_version, w)
        self.ollama_update_chk = QCheckBox(
            _("Controlla automaticamente all'avvio (al massimo una volta al giorno)"), self.ollama_update
        )
        self.ollama_update_chk.setChecked(bool(s.get("ollama_update_check", True)))
        self.ollama_update_chk.setToolTip(
            _("Contatta solo api.github.com per leggere l'ultima versione di Ollama: se è più "
              "recente, l'indicatore in alto a destra lo segnala. Nessuna installazione automatica.")
        )
        self.ollama_update.layout().insertWidget(0, self.ollama_update_chk)
        lay.addWidget(self.ollama_update)
        lay.addStretch(1)
        return page

    def _sync_fallback_choices(self) -> None:
        """Il principale non può fare da riserva: la ricerca lo ignorerebbe
        e si resterebbe senza riserva senza saperlo (es. SearXNG con riserva
        SearXNG). La sua voce si disattiva e, se era scelta, torna «Nessuno»."""
        combo = getattr(self, "web_fallback_combo", None)
        if combo is None:
            return
        provider = self.web_provider_combo.currentData()
        model = combo.model()
        for i in range(combo.count()):
            item = model.item(i)
            if item is not None:
                item.setEnabled(combo.itemData(i) != provider)
        if combo.currentData() == provider:
            # a segnali bloccati: chi chiama aggiorna poi i campi visibili
            # (durante la costruzione del dialogo non esistono ancora)
            combo.blockSignals(True)
            combo.setCurrentIndex(combo.findData(""))
            combo.blockSignals(False)

    def _update_provider_fields(self) -> None:
        """Mostra i campi del provider selezionato (chiave per Ollama, URL per SearXNG)."""
        used = {self.web_provider_combo.currentData()}
        fallback = getattr(self, "web_fallback_combo", None)
        if fallback is not None:
            used.add(fallback.currentData())
        form = getattr(self, "_web_form", None)
        if form is None:
            return
        # campi del principale E della riserva (es. SearXNG con riserva Ollama)
        form.setRowVisible(self._key_row, "ollama" in used)
        form.setRowVisible(self.searxng_edit, "searxng" in used)


    def _fallback_value(self) -> str:
        fallback = self.web_fallback_combo.currentData() or ""
        return "" if fallback == self.web_provider_combo.currentData() else fallback

    def _clear_api_key(self) -> None:
        """Segna la chiave per la rimozione (effettiva con «Salva»)."""
        self._clear_key = True
        self.web_key_edit.clear()
        self.web_key_edit.setPlaceholderText(_("la chiave verrà rimossa al salvataggio"))

    # ---------------------------------------------- aggiornamenti OllaDesk

    def _build_app_update_group(self, parent: QWidget, s: dict) -> QGroupBox:
        box = QGroupBox(_("Aggiornamenti OllaDesk"), parent)
        lay = QVBoxLayout(box)
        lay.setSpacing(8)

        self._install_method = app_update.install_method()
        method_label = about.install_label(self._install_method)
        row = QHBoxLayout()
        row.addWidget(QLabel(_('Versione in uso: <b>{version}</b> ({method_label})').format(version=__version__, method_label=method_label), box))
        row.addStretch(1)
        self.app_check_btn = QPushButton(_("Verifica ora"), box)
        self.app_check_btn.clicked.connect(self._check_app_update)
        row.addWidget(self.app_check_btn)
        lay.addLayout(row)

        self.app_update_chk = QCheckBox(
            _("Controlla automaticamente all'avvio (al massimo una volta al giorno)"), box
        )
        self.app_update_chk.setChecked(bool(s.get("app_update_check", True)))
        self.app_update_chk.setToolTip(
            _("Contatta solo api.github.com per leggere il numero dell'ultima release.\n"
            "Nessun download né installazione automatica: solo un avviso.")
        )
        lay.addWidget(self.app_update_chk)

        self.app_update_status = QLabel("", box)
        self.app_update_status.setObjectName("metaLabel")
        self.app_update_status.setWordWrap(True)
        self.app_update_status.setTextFormat(Qt.TextFormat.RichText)
        self.app_update_status.setOpenExternalLinks(True)
        lay.addWidget(self.app_update_status)
        return box

    def _check_app_update(self) -> None:
        if self._app_check_worker is not None:
            return
        self.app_check_btn.setEnabled(False)
        self.app_update_status.setText(_("Controllo l'ultima release su GitHub…"))
        w = app_update.AppUpdateCheckWorker(self)
        w.ready.connect(self._on_app_release)
        w.failed.connect(self._on_app_release_failed)
        w.finished.connect(w.deleteLater)
        w.finished.connect(self._clear_ref("_app_check_worker", w))
        self._app_check_worker = w
        w.start()

    def _on_app_release(self, release: object) -> None:
        self.app_check_btn.setEnabled(True)
        release = release if isinstance(release, dict) else None
        self._base_settings["app_update_last_check"] = config.now()
        self.appReleaseChecked.emit(release)
        newer = app_update.newer_release(release)
        if release is None:
            # GitHub risponde 404 sia senza release sia con repository privato
            self.app_update_status.setText(
                _("Nessuna release pubblica trovata su GitHub "
                "(repository privato o senza release).")
            )
        elif newer is None:
            self.app_update_status.setText(_('✓ OllaDesk è aggiornato (ultima release: {version}).').format(version=release['version']))
        else:
            url = html.escape(app_update.download_page(self._install_method)
                              if self._install_method == "arch" else newer["url"], quote=True)
            hint = html.escape(app_update.update_hint(self._install_method, newer["version"]))
            self.app_update_status.setText(
                _('✦ Disponibile OllaDesk <b>{version}</b>. {hint}<br><a '
                  'href="{url}">Apri la pagina di download</a>').format(version=html.escape(newer['version']), hint=hint, url=url)
            )

    def _on_app_release_failed(self, err: str) -> None:
        self.app_check_btn.setEnabled(True)
        self.app_update_status.setText(_('⚠ Verifica non riuscita: {err}').format(err=html.escape(err)))

    # ------------------------------------------------ aggiornamenti Ollama

    # ------------------------------------------------------------------ azioni

    def collect_settings(self) -> dict:
        return {
            **self._base_settings,
            # scelti fuori da qui, anche dal telefono mentre la finestra è
            # aperta: valgono quelli salvati, non la copia presa all'apertura
            "think_levels": config.load_settings()["think_levels"],
            "app_update_check": self.app_update_chk.isChecked(),
            "ollama_update_check": self.ollama_update_chk.isChecked(),
            **self.servers.settings(),
            "theme": self.theme_combo.currentData() or "dark",
            "language": self.lang_combo.currentData() or "auto",
            "font_size": self.font_spin.value(),
            "stream": self.stream_chk.isChecked(),
            "send_on_enter": self.enter_chk.isChecked(),
            "show_timestamps": self.ts_chk.isChecked(),
            "show_suggestions": self.sugg_chk.isChecked(),
            "tray_icon": self.tray_chk.isChecked(),
            "close_to_tray": self.close_tray_chk.isChecked(),
            "history_limit": self.hist_spin.value(),
            "archive_after_days": self.archive_spin.value(),
            "web_results": self.web_spin.value(),
            "web_provider": self.web_provider_combo.currentData() or "duckduckgo",
            "web_fallback": self._fallback_value(),
            # con il portachiavi la chiave NON finisce mai nel file di config
            "web_api_key": self._file_api_key(),
            "web_searxng_url": self.searxng_edit.text().strip() or "http://localhost:8888",
            "system_prompt": self.sys_prompt.toPlainText().strip(),
            **self._mail_settings(),
            **self.calendar.settings(),
            **self.telegram.settings(),
        }

    def _file_api_key(self) -> str:
        if self._keyring_ok:
            # _file_key resta solo se il portachiavi ha rifiutato il salvataggio
            return self._file_key
        return "" if self._clear_key else self.web_key_edit.text().strip()

    def _clear_ref(self, attr: str, w):
        """Slot per `finished`: azzera `attr` solo se punta ancora a `w`."""
        def clear() -> None:
            if getattr(self, attr, None) is w:
                setattr(self, attr, None)
        return clear

    def _update_running(self) -> bool:
        return self.ollama_update.is_running()

    def _on_save(self) -> None:
        # come reject(): chiudere il dialogo ora distruggerebbe il QProcess
        # dell'aggiornamento di Ollama ancora in corsa
        if self._update_running():
            QMessageBox.warning(self, _("Aggiornamento in corso"), _("Attendi la fine dell'aggiornamento."))
            return
        # «Salva» salva TUTTO: anche i parametri modificati nella seconda scheda
        if self.params_tab.is_dirty():
            self.params_tab.save_profile()
        if self._keyring_ok:
            new_key = self.web_key_edit.text().strip()
            if new_key or self._clear_key:
                if secrets_store.save_api_key(new_key):
                    self._file_key = ""
                else:
                    # portachiavi non disponibile (es. KWallet chiuso): la
                    # chiave resta nel file protetto invece di andare persa
                    self._file_key = new_key
                    QMessageBox.warning(
                        self, _("Portachiavi non disponibile"),
                        _("Non è stato possibile aggiornare la chiave nel portachiavi di KDE.\n")
                        + (_("La chiave è stata salvata in settings.json (permessi 600).")
                           if new_key else _("La chiave precedente potrebbe essere ancora salvata.")),
                    )
            elif self._file_key and secrets_store.load_api_key():
                self._file_key = ""   # migrazione nel portachiavi già avvenuta
        if not self._save_mail_passwords():
            QMessageBox.warning(
                self, _("Portachiavi non disponibile"),
                _("Non è stato possibile salvare la password della posta nel portachiavi: "
                  "la posta resta spenta finché non la salvi."),
            )
        if not self.calendar.save_passwords():
            QMessageBox.warning(
                self, _("Portachiavi non disponibile"),
                _("Non è stato possibile salvare la password del calendario nel portachiavi: "
                  "il calendario resta spento finché non la salvi."),
            )
        if not self.telegram.save_token():
            QMessageBox.warning(
                self, _("Portachiavi non disponibile"),
                _("Non è stato possibile aggiornare il token di Telegram nel portachiavi."),
            )
        if not self._save_autostart():
            QMessageBox.warning(
                self, _("Impostazioni"),
                _("Non è stato possibile cambiare l'avvio con la sessione in {path}.").format(
                    path=autostart.path()))
        settings = self.collect_settings()
        if not config.save_settings(settings):
            QMessageBox.warning(
                self, _("Impostazioni"),
                _('Impossibile scrivere le impostazioni in {path}.\nLe modifiche '
                  "valgono solo fino alla chiusura dell'app.").format(path=config.config_dir()),
            )
        if settings["language"] != self._initial_language:
            QMessageBox.information(
                self, _("Lingua"),
                _("La nuova lingua sarà usata al prossimo avvio di OllaDesk."),
            )
        self.applied.emit(settings)
        self.accept()

    def done(self, r: int) -> None:
        # il dialogo viene distrutto dal chiamante: nessun worker deve restarvi
        # legato (un QThread distrutto in esecuzione fa abortire il processo)
        shutdown_workers([*self.ollama_update.workers(), *self.telegram.workers(), self._app_check_worker])
        super().done(r)

    # chiusura gestita: parametri non salvati o aggiornamento in corso
    def reject(self) -> None:
        if self._update_running():
            QMessageBox.warning(self, _("Aggiornamento in corso"), _("Attendi la fine dell'aggiornamento."))
            return
        if not self.params_tab.is_dirty() or self.params_tab.maybe_discard():
            super().reject()

    def closeEvent(self, ev) -> None:  # noqa: N802 (API Qt)
        if self._update_running():
            ev.ignore()
            return
        if not self.params_tab.is_dirty() or self.params_tab.maybe_discard():
            super().closeEvent(ev)
        else:
            ev.ignore()
