"""Finestre delle attività programmate (P4): l'elenco e una singola attività.

`TaskDialog` non salva niente: `fields()` restituisce le scelte. `TasksDialog`
parla con `task_runner.TaskRunner` e non blocca la finestra principale.
"""
from __future__ import annotations

import time

from PySide6.QtCore import QDate, Qt, QTime, QTimer, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTimeEdit,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .. import calendar_account, mail_account, schedule, task_text, telegram
from ..i18n import _
from ..write_tools import backup_dir
from .access_fields import PathPicker, fill_mailboxes, fill_models, select_data

BUTTON_MARGIN = 34      # bordo e spazio ai lati del testo, come da theme.py


class TaskDialog(QDialog):
    """`task`: quella da modificare, o i soli campi di partenza di una nuova.
    `tools_ok(modello)`: usa gli strumenti? None se non si sa. `host`: il
    server in uso, per dire se i testi letti escono dal PC. `telegram_ok`: il
    bot è impostato."""

    def __init__(self, task: dict, models: list[str], mail_accounts: list[dict], calendar: bool,
                 tools_ok=lambda _m: None, host: str = "", telegram_ok: bool = False,
                 parent: QWidget | None = None):
        super().__init__(parent)
        self._tools_ok, self._host, self._telegram_ok = tools_ok, host, telegram_ok
        self._last_ok = task.get("last_ok") or 0.0
        self._open_since = task.get("open_since") or ""
        self.setWindowTitle(_("Modifica attività") if task.get("id") else _("Nuova attività"))
        outer = QVBoxLayout(self)
        outer.setSpacing(10)
        intro = QLabel(_(
            "All'orario scelto OllaDesk manda la richiesta al modello e mette la risposta in una "
            "chat. L'attività può soltanto leggere, se non le dai altri permessi. "
            "OllaDesk deve essere aperta, anche solo nella tray, e non accende il PC."), self)
        intro.setWordWrap(True)
        outer.addWidget(intro)

        body = QWidget(self)
        form = QFormLayout(body)
        form.setContentsMargins(0, 0, 8, 0)
        form.setSpacing(10)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(body)
        outer.addWidget(scroll, 1)

        self.name = QLineEdit(task.get("name", ""), self)
        self.name.setMaxLength(schedule.MAX_NAME)
        self.name.setPlaceholderText(_("Per esempio: riassunto del mattino"))
        form.addRow(_("Nome:"), self.name)

        self.prompt = QPlainTextEdit(task.get("prompt", ""), self)
        self.prompt.setPlaceholderText(_(
            "Per esempio: riassumi le mail arrivate da ieri e gli impegni di oggi."))
        self.prompt.setTabChangesFocus(True)
        self.prompt.setObjectName("projectInstructions")
        self.prompt.setFixedHeight(96)
        form.addRow(_("Richiesta:"), self.prompt)

        form.addRow(_("Quando:"), self._build_when(task.get("when")))
        self.next_label = QLabel(self)
        self.next_label.setObjectName("metaLabel")
        self.next_label.setWordWrap(True)
        form.addRow("", self.next_label)
        self.catch_up = QCheckBox(_("Recupera un orario saltato, una volta sola"), self)
        self.catch_up.setChecked(task.get("catch_up", True))
        self.catch_up.setToolTip(_("Vale quando OllaDesk era chiusa o il PC spento. Più orari "
                                   "saltati contano come uno."))
        form.addRow("", self.catch_up)
        self.notify = QCheckBox(_("Notifica sul PC quando finisce"), self)
        self.notify.setChecked(task.get("notify", True))
        self.notify.setToolTip(_("Dice solo com'è andata, non che cosa ha risposto il modello."))
        form.addRow("", self.notify)
        self.telegram = QCheckBox(_("Avvisami su Telegram"), self)
        self.telegram.setChecked(task.get("telegram", False))
        self.telegram.setEnabled(self._telegram_ok or self.telegram.isChecked())
        self.telegram.setToolTip(_("Un breve resoconto scritto dal modello. Il bot si imposta in "
                                   "Impostazioni → Telegram."))
        form.addRow("", self.telegram)

        form.addRow(_("Periodo:"), self._build_period(task.get("period")))
        self.period_label = QLabel(self)
        self.period_label.setObjectName("metaLabel")
        self.period_label.setWordWrap(True)
        form.addRow("", self.period_label)

        self.model_combo = QComboBox(self)
        fill_models(self.model_combo, _("— scegli il modello —"), models, task.get("model", ""))
        form.addRow(_("Modello:"), self.model_combo)
        self.think = QCheckBox(_("Ragiona prima di rispondere, se il modello lo fa"), self)
        self.think.setChecked(task.get("think", True))
        form.addRow(_("Ragionamento 🧠:"), self.think)

        self.picker = PathPicker(task.get("paths", []), self)
        form.addRow(_("Cartelle e file:"), self.picker)
        self.write_check = QCheckBox(_("Può scrivere nelle cartelle e nei file scelti"), self)
        self.write_check.setChecked(task.get("write", False))
        self.write_check.setToolTip(_("Crea file e cartelle, cambia quelli che ci sono e salva gli "
                                      "allegati delle mail. Non sposta e non elimina."))
        form.addRow("", self.write_check)
        self.rows_check = QCheckBox(_("Non cambia un file se sparirebbero delle righe"), self)
        self.rows_check.setChecked(task.get("keep_rows", True))
        self.rows_check.setToolTip(_("Una riga corretta va bene. Vale per testi, fogli e documenti; "
                                     "un PDF che c'è già non si può confrontare e non si cambia."))
        form.addRow("", self.rows_check)
        allow = task.get("allow") or []
        self.move_check = QCheckBox(_("Può spostare e rinominare i file"), self)
        self.move_check.setChecked("move" in allow)
        self.move_check.setToolTip(_("Solo dentro le cartelle scelte, senza mai sovrascrivere. Dalla "
                                     "chat si può annullare."))
        form.addRow("", self.move_check)
        self.doubles = QComboBox(self)
        for key, label in (("report", _("Righe doppie nei fogli: segnalale soltanto")),
                           ("add", _("Righe doppie nei fogli: aggiungile con una nota"))):
            self.doubles.addItem(label, key)
        select_data(self.doubles, task.get("doubles", "report"))
        self.doubles.setToolTip(_("Doppia: stessa data e stesso importo di una riga che c'è già."))
        form.addRow("", self.doubles)
        self.unsure = QComboBox(self)
        for key, label in (("blank", _("Importi e date non trovati nelle mail: cella vuota")),
                           ("note", _("Importi e date non trovati nelle mail: scrivili con una nota")),
                           ("off", _("Importi e date: non controllarli"))):
            self.unsure.addItem(label, key)
        select_data(self.unsure, task.get("unsure", "blank"))
        self.unsure.setToolTip(_("OllaDesk cerca importi e date delle righe nuove nei testi che il "
                                 "modello ha letto. Dice che ci sono, non che l'importo sia il "
                                 "totale giusto."))
        form.addRow("", self.unsure)
        self.payments_check = QCheckBox(_("Pagamenti PayPal: segnali nelle note della fattura"), self)
        self.payments_check.setChecked(task.get("payments", True))
        self.payments_check.setToolTip(_("Il pagamento di una fattura che è nel foglio non diventa "
                                         "un'altra spesa: stesso importo, e stessa data o stesso "
                                         "fornitore entro 7 giorni. Nel dubbio la riga resta, "
                                         "segnata da controllare."))
        form.addRow("", self.payments_check)
        self.mail_combo = QComboBox(self)
        fill_mailboxes(self.mail_combo, mail_accounts,
                       task.get("mail_account", "") if task.get("mail") else None)
        form.addRow(_("Posta ✉:"), self.mail_combo)
        self.skip_check = QCheckBox(_("Non riprende le mail già trattate"), self)
        self.skip_check.setChecked(task.get("skip_done", True))
        self.skip_check.setToolTip(_("Trattata: gli allegati sono salvati e la riga è nel foglio, "
                                     "oppure il modello l'ha saltata con un motivo. Nell'elenco delle "
                                     "attività «Ricomincia da capo» le rimette tutte da fare."))
        form.addRow("", self.skip_check)
        self.draft_check = QCheckBox(_("Può preparare bozze di risposta"), self)
        self.draft_check.setChecked("draft" in allow)
        self.draft_check.setToolTip(_("Restano in Bozze: OllaDesk non invia mai. Una mail riceve una "
                                      "bozza sola. Si eliminano dal programma di posta."))
        form.addRow("", self.draft_check)
        self.calendar_check = QCheckBox(_("Il modello può leggere il calendario"), self)
        self.calendar_check.setChecked(task.get("calendar", False))
        self.calendar_check.setEnabled(calendar or task.get("calendar", False))
        form.addRow(_("Calendario 📅:"), self.calendar_check)
        self.event_check = QCheckBox(_("Può aggiungere eventi al calendario"), self)
        self.event_check.setChecked("event" in allow)
        self.event_check.setToolTip(_("Nel calendario predefinito. Un evento con lo stesso titolo e lo "
                                      "stesso inizio non si ripete. Per toglierne uno cancellalo "
                                      "dalla chat o dal calendario."))
        form.addRow("", self.event_check)
        self.web_check = QCheckBox(_("Il modello può cercare in rete"), self)
        self.web_check.setChecked(task.get("web", False))
        form.addRow(_("Ricerca web 🌐:"), self.web_check)
        self.queries_check = QCheckBox(
            _("Ferma le ricerche che ripetono testi letti da file, posta o calendario"), self)
        self.queries_check.setChecked(task.get("check_queries", True))
        form.addRow("", self.queries_check)

        self.hint = QLabel(self)
        self.hint.setWordWrap(True)
        self.hint.setTextFormat(Qt.TextFormat.PlainText)
        outer.addWidget(self.hint)
        self.buttons = QDialogButtonBox(self)
        self.save_btn = self.buttons.addButton(_("Salva"), QDialogButtonBox.ButtonRole.AcceptRole)
        self.buttons.addButton(_("Annulla"), QDialogButtonBox.ButtonRole.RejectRole)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        outer.addWidget(self.buttons)

        for signal in (self.name.textChanged, self.prompt.textChanged, self.picker.changed,
                       self.model_combo.currentIndexChanged, self.mail_combo.currentIndexChanged,
                       self.calendar_check.toggled, self.web_check.toggled,
                       self.queries_check.toggled, self.telegram.toggled,
                       self.write_check.toggled, self.draft_check.toggled,
                       self.event_check.toggled):
            signal.connect(self._sync)
        self._sync()
        body.ensurePolished()
        width = max(680, body.minimumSizeHint().width() + 60)
        self.setMinimumWidth(width)
        room = self.screen().availableGeometry().height() - 80 if self.screen() else 700
        wanted = body.heightForWidth(width - 50) if body.hasHeightForWidth() else body.sizeHint().height()
        self.resize(width, min(room, wanted + 190))

    # -- periodo

    def _build_period(self, period: dict | None) -> QWidget:
        box = QWidget(self)
        row = QHBoxLayout(box)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        self.period = QComboBox(box)
        for kind, label in (("", _("Nessuno")), ("month", _("Mese precedente")),
                            ("days", _("Ultimi giorni")),
                            ("last", _("Dall'ultima esecuzione riuscita"))):
            self.period.addItem(label, kind)
        select_data(self.period, period["kind"] if period else "")
        self.period.setToolTip(_("OllaDesk calcola le date e le dà al modello. Le ricerche nella "
                                 "posta non possono uscirne."))
        row.addWidget(self.period)
        self.period_days = QSpinBox(box)
        self.period_days.setRange(1, schedule.MAX_DAYS)
        self.period_days.setValue((period or {}).get("days", 7))
        self.period_days.setSuffix(_(" giorni"))
        row.addWidget(self.period_days)
        row.addStretch(1)
        self.period.currentIndexChanged.connect(self._sync)
        self.period_days.valueChanged.connect(self._sync)
        return box

    def _period(self) -> dict | None:
        return schedule.clean_period({"kind": self.period.currentData(),
                                      "days": self.period_days.value()})

    def _show_period(self, when: dict | None, at: float) -> None:
        self.period_days.setVisible(self.period.currentData() == "days")
        dates = schedule.period_range(
            {"when": when, "period": self._period(), "last_ok": self._last_ok,
             "open_since": self._open_since}, at)
        self.period_label.setVisible(dates is not None)
        if dates is None:
            return
        text = _("Alla prossima esecuzione: {dates}. Le ricerche nella posta restano in queste "
                 "date.").format(dates=task_text.period_text(dates))
        if self.period.currentData() == "last" and not self._last_ok and not self._open_since:
            text += " " + _("Finché non riesce una volta vale la distanza tra due orari.")
        self.period_label.setText(text)

    # -- orario

    def _build_when(self, when: dict | None) -> QWidget:
        w = when or {"kind": "daily", "time": "08:00"}
        box = QWidget(self)
        lay = QVBoxLayout(box)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.kind = QComboBox(box)
        for kind, label in (("once", _("Una volta")), ("daily", _("Ogni giorno")),
                            ("weekly", _("Giorni della settimana")),
                            ("monthly", _("Ogni mese")), ("hours", _("Ogni tot ore"))):
            self.kind.addItem(label, kind)
        select_data(self.kind, w["kind"])
        row.addWidget(self.kind)
        self.hours = QSpinBox(box)
        self.hours.setRange(1, schedule.MAX_HOURS)
        self.hours.setValue(w.get("hours", 6))
        self.hours.setPrefix(_("ogni "))
        self.hours.setSuffix(_(" ore"))
        self.day = QSpinBox(box)
        self.day.setRange(1, 31)
        self.day.setValue(w.get("day", 1))
        self.day.setPrefix(_("giorno "))
        self.from_label = QLabel(_("a partire da"), box)
        self.date = QDateEdit(box)
        self.date.setCalendarPopup(True)
        self.date.setDisplayFormat("yyyy-MM-dd")
        self.date.setDate(QDate.fromString(w["date"], "yyyy-MM-dd") if "date" in w
                          else QDate.currentDate())
        self.at_label = QLabel(_("alle"), box)
        self.time = QTimeEdit(QTime.fromString(w["time"], "HH:mm"), box)
        self.time.setDisplayFormat("HH:mm")
        for widget in (self.hours, self.day, self.from_label, self.date, self.at_label, self.time):
            row.addWidget(widget)
        row.addStretch(1)
        lay.addLayout(row)
        self.days_box = QWidget(box)
        days = QHBoxLayout(self.days_box)
        days.setContentsMargins(0, 0, 0, 0)
        days.setSpacing(8)
        self.days: list[QCheckBox] = []
        for n, day in enumerate(task_text.WEEKDAYS):
            check = QCheckBox(_(day)[:3], self.days_box)
            check.setToolTip(_(day))
            check.setAccessibleName(_(day))
            check.setChecked(n in w.get("days", [0, 1, 2, 3, 4]))
            check.toggled.connect(self._sync)
            days.addWidget(check)
            self.days.append(check)
        days.addStretch(1)
        lay.addWidget(self.days_box)
        for signal in (self.kind.currentIndexChanged, self.hours.valueChanged,
                       self.day.valueChanged, self.date.dateChanged, self.time.timeChanged):
            signal.connect(self._sync)
        return box

    def when(self) -> dict | None:
        kind = self.kind.currentData()
        return schedule.clean_when({
            "kind": kind, "time": self.time.time().toString("HH:mm"),
            "date": self.date.date().toString("yyyy-MM-dd"), "day": self.day.value(),
            "hours": self.hours.value(),
            "days": [n for n, c in enumerate(self.days) if c.isChecked()]})

    # -- controlli

    def _sync(self, *_a) -> None:
        if not hasattr(self, "save_btn"):
            return      # finestra ancora in costruzione
        kind = self.kind.currentData()
        self.hours.setVisible(kind == "hours")
        self.from_label.setVisible(kind == "hours")
        self.date.setVisible(kind in ("once", "hours"))
        self.day.setVisible(kind == "monthly")
        self.days_box.setVisible(kind == "weekly")
        when, now = self.when(), time.time()
        at = schedule.next_run(when, now)
        if when is None:
            text = _("Scegli almeno un giorno.")
        elif at is None:
            text = _("Questo orario è già passato: l'attività parte solo con «Esegui ora».")
        else:
            text = _("Prossima esecuzione: {when}.").format(when=task_text.moment(at, now))
            if kind == "monthly" and self.day.value() > 28:
                text += " " + _("Nei mesi più corti vale l'ultimo giorno.")
        self.next_label.setText(text)
        self._show_period(when, at if at is not None else now)
        self.queries_check.setEnabled(self.web_check.isChecked())
        self.write_check.setEnabled(bool(self.picker.paths()))
        write = self._writes()
        self.rows_check.setVisible(write)
        self.doubles.setVisible(write)
        self.unsure.setVisible(write and self.mail_combo.currentData() is not None)
        self.payments_check.setVisible(write and self.mail_combo.currentData() is not None)
        allow = self._allow()
        self.move_check.setVisible(write)
        self.draft_check.setVisible(self.mail_combo.currentData() is not None)
        self.event_check.setVisible(self.calendar_check.isChecked())
        self.skip_check.setVisible(self.mail_combo.currentData() is not None
                                   and (write or "draft" in allow or "event" in allow))

        model = self.model_combo.currentData()
        mail, calendar = self.mail_combo.currentData() is not None, self.calendar_check.isChecked()
        private = mail or calendar or bool(self.picker.paths())
        prompt = self.prompt.toPlainText().strip()
        notes = []
        if len(prompt) > schedule.MAX_PROMPT:
            notes.append(_("La richiesta è troppo lunga: {n} caratteri su {max}.").format(
                n=len(prompt), max=schedule.MAX_PROMPT))
        if (mail or calendar or write) and model and self._tools_ok(model) is False:
            notes.append(_("Questo modello non usa gli strumenti: non può leggere posta e "
                           "calendario né scrivere file, quindi l'attività non partirebbe."))
        if write:
            notes.append(_("Nessuno conferma mentre l'attività gira. Di ogni file cambiato resta "
                           "una copia in «{folder}», e dalla chat si può annullare.").format(
                               folder=backup_dir()))
            if mail or self.web_check.isChecked():
                notes.append(_("Le mail e le pagine web le scrivono altri: il loro testo può "
                               "influenzare il modello. Scegli solo le cartelle che servono."))
        elif allow:
            notes.append(_("Nessuno conferma mentre l'attività gira. L'elenco di ciò che ha fatto "
                           "resta in fondo alla chat."))
            if mail or self.web_check.isChecked():
                notes.append(_("Le mail e le pagine web le scrivono altri: il loro testo può "
                               "influenzare il modello."))
        if "draft" in allow:
            notes.append(_("Rileggi le bozze prima di inviarle: le scrive il modello."))
        for on, module in ((mail, mail_account), (calendar, calendar_account)):
            if on and (note := module.remote_ollama_note(self._host)):
                notes.append(note)
        if self.picker.paths() and (note := mail_account.remote_files_note(self._host)):
            notes.append(note)
        if self.web_check.isChecked():
            notes.append(_("Le ricerche escono dal PC verso il servizio scelto nelle "
                           "Impostazioni, e nessuno le vede prima."))
            if private and not self.queries_check.isChecked():
                notes.append(_("Senza il controllo, in una ricerca può finire un pezzo dei testi "
                               "letti."))
        if self.telegram.isChecked():
            notes.append(telegram.privacy_note() if self._telegram_ok else
                         _("Telegram non è impostato: l'attività parte, ma l'avviso no."))
        self.hint.setText("\n".join(n if n.startswith("⚠") else "⚠ " + n for n in notes))
        self.hint.setVisible(bool(notes))
        self.save_btn.setEnabled(bool(
            self.name.text().strip() and prompt and model and when
            and len(prompt) <= schedule.MAX_PROMPT))

    def _writes(self) -> bool:
        return self.write_check.isChecked() and bool(self.picker.paths())

    def _allow(self) -> list[str]:
        return [k for k, on in (
            ("move", self._writes() and self.move_check.isChecked()),
            ("draft", self.mail_combo.currentData() is not None and self.draft_check.isChecked()),
            ("event", self.calendar_check.isChecked() and self.event_check.isChecked())) if on]

    def fields(self) -> dict:
        mailbox = self.mail_combo.currentData()
        return {
            "name": self.name.text(), "prompt": self.prompt.toPlainText(), "when": self.when(),
            "model": self.model_combo.currentData(), "think": self.think.isChecked(),
            "catch_up": self.catch_up.isChecked(), "notify": self.notify.isChecked(),
            "telegram": self.telegram.isChecked(), "paths": self.picker.paths(),
            "mail": mailbox is not None, "mail_account": mailbox or "",
            "calendar": self.calendar_check.isChecked(), "web": self.web_check.isChecked(),
            "check_queries": self.queries_check.isChecked(), "period": self._period(),
            "allow": self._allow(), "write": self._writes(), "keep_rows": self.rows_check.isChecked(),
            "doubles": self.doubles.currentData(), "unsure": self.unsure.currentData(),
            "payments": self.payments_check.isChecked(), "skip_done": self.skip_check.isChecked(),
        }


class TasksDialog(QDialog):
    """Elenco delle attività. `edit(task | None)` apre `TaskDialog` e
    restituisce i campi scelti, o None se si annulla."""

    chatRequested = Signal(str)

    def __init__(self, runner, edit, parent: QWidget | None = None):
        super().__init__(parent)
        self.runner, self._edit_fields = runner, edit
        self.setWindowTitle(_("Attività programmate"))
        self.setMinimumSize(760, 420)
        lay = QVBoxLayout(self)
        lay.setSpacing(10)
        intro = QLabel(_("Partono all'orario scelto mentre OllaDesk è aperta, anche solo nella "
                         "tray. Leggono soltanto, se non permetti a un'attività di "
                         "scrivere file. Una per volta: se stai usando OllaDesk, aspettano."), self)
        intro.setWordWrap(True)
        lay.addWidget(intro)
        self.list = QTreeWidget(self)
        self.list.setHeaderLabels([_("Nome"), _("Quando"), _("Prossima"), _("Ultimo esito")])
        self.list.setRootIsDecorated(False)
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.list.setTextElideMode(Qt.TextElideMode.ElideRight)
        head = self.list.header()
        head.setStretchLastSection(False)
        for n, mode in enumerate((QHeaderView.ResizeMode.Stretch, QHeaderView.ResizeMode.Stretch,
                                  QHeaderView.ResizeMode.ResizeToContents,
                                  QHeaderView.ResizeMode.ResizeToContents)):
            head.setSectionResizeMode(n, mode)
        self.list.itemSelectionChanged.connect(self._sync)
        self.list.itemDoubleClicked.connect(lambda *_a: self._edit())
        lay.addWidget(self.list, 1)
        self.details = QLabel(self)
        self.details.setWordWrap(True)
        self.details.setTextFormat(Qt.TextFormat.PlainText)     # nomi di file ed errori
        self.details.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.details.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.details.setMinimumHeight(64)
        lay.addWidget(self.details)

        row = QHBoxLayout()
        row.setSpacing(6)

        def button(text: str, slot) -> QPushButton:
            b = QPushButton(text, self)
            b.setAutoDefault(False)
            b.clicked.connect(lambda _c=False: slot())
            row.addWidget(b)
            return b
        self.new_btn = button(_("Nuova…"), self._new)
        self.edit_btn = button(_("Modifica…"), self._edit)
        self.run_btn = button(_("Esegui ora"), self._run)
        self.chat_btn = button(_("Apri la chat"), self._open_chat)
        self.pause_btn = button(_("Sospendi"), self._pause)
        self.again_btn = button(_("Ricomincia da capo…"), self._restart)
        self.delete_btn = button(_("Elimina…"), self._delete)
        row.addStretch(1)
        self.close_btn = button(_("Chiudi"), self.close)
        lay.addLayout(row)

        runner.changed.connect(self.refresh)
        self._clock = QTimer(self)          # «oggi» e «domani» cambiano da soli
        self._clock.setInterval(60_000)
        self._clock.timeout.connect(self.refresh)
        self._clock.start()
        self.refresh()

    def showEvent(self, event) -> None:
        # larghezza dal carattere del tema: in francese i pulsanti non ci
        # stavano. Contano tutti i testi che un pulsante può avere
        other = {self.run_btn: (_("Ferma"), _("Esegui ora")),
                 self.pause_btn: (_("Sospendi"), _("Riattiva"))}
        total = 0
        for b in (self.new_btn, self.edit_btn, self.run_btn, self.chat_btn, self.pause_btn,
                  self.again_btn, self.delete_btn, self.close_btn):
            b.ensurePolished()
            text = max(b.fontMetrics().horizontalAdvance(x) for x in (*other.get(b, ()), b.text()))
            b.setMinimumWidth(text + BUTTON_MARGIN)
            total += b.minimumWidth() + 6
        self.setMinimumWidth(max(760, total + 30))
        super().showEvent(event)

    # -- elenco

    def _selected(self) -> dict | None:
        items = self.list.selectedItems()
        return self.runner.task(items[0].data(0, Qt.ItemDataRole.UserRole)) if items else None

    def select(self, task_id: str) -> None:
        for i in range(self.list.topLevelItemCount()):
            item = self.list.topLevelItem(i)
            if item.data(0, Qt.ItemDataRole.UserRole) == task_id:
                self.list.setCurrentItem(item)

    def refresh(self) -> None:
        now = time.time()
        current = self._selected()
        self.list.blockSignals(True)
        self.list.clear()
        for t in sorted(self.runner.tasks(), key=lambda t: t["name"].casefold()):
            at = self.runner.next_run(t["id"])
            if self.runner.waiting(t["id"]):
                following = _("in coda")
            elif at is not None:
                following = task_text.moment(at, now)
            else:
                following = "—" if t["enabled"] else _("sospesa")
            row = [t["name"], task_text.when_text(t["when"]), following,
                   task_text.outcome(t["result"]) or "—"]
            item = QTreeWidgetItem(row)
            item.setData(0, Qt.ItemDataRole.UserRole, t["id"])
            for n, text in enumerate(row):
                item.setToolTip(n, text)
            if not t["enabled"]:
                for n in range(len(row)):
                    item.setForeground(n, self.palette().placeholderText())
            self.list.addTopLevelItem(item)
        self.list.blockSignals(False)
        if current is not None:
            self.select(current["id"])
        if not self.list.selectedItems() and self.list.topLevelItemCount():
            self.list.setCurrentItem(self.list.topLevelItem(0))
        self._sync()

    def _sync(self) -> None:
        t = self._selected()
        running = t is not None and self.runner.running_id() == t["id"]
        for b in (self.edit_btn, self.run_btn, self.pause_btn, self.delete_btn):
            b.setEnabled(t is not None)
        self.run_btn.setText(_("Ferma") if running else _("Esegui ora"))
        if t is None:
            self.pause_btn.setText(_("Sospendi"))
            self.chat_btn.setEnabled(False)
            self.again_btn.setEnabled(False)
            self.details.setText(_("Nessuna attività: creane una con «Nuova…»."))
            return
        self.pause_btn.setText(_("Sospendi") if t["enabled"] else _("Riattiva"))
        self.pause_btn.setEnabled(t["when"] is not None)
        self.chat_btn.setEnabled(bool(t["chat"]) and self.runner.engine.chat(t["chat"]) is not None)
        text = task_text.details(t["result"], time.time())
        handled = self.runner.handled(t["id"])[0]
        self.again_btn.setEnabled(bool(handled) and not running)
        if handled:
            text += "\n" + _("Mail già trattate, che non riprenderà: {n}.").format(n=handled)
        if self.runner.waiting(t["id"]) and not t["result"].get("retry"):
            text = _("In coda: parte entro 30 secondi da quando OllaDesk è libera.") + "\n" + text
        if t["when"] is None:
            text = _("L'orario salvato non è valido: aprila con «Modifica…» e sceglilo di "
                     "nuovo.") + "\n" + text
        self.details.setText(text)

    # -- pulsanti

    def _failed(self) -> None:
        QMessageBox.warning(self, self.windowTitle(),
                            _("Modifica non salvata: controlla lo spazio e i permessi del disco."))

    def _new(self) -> None:
        fields = self._edit_fields(None)
        if fields is None:
            return
        task_id = self.runner.add(**fields)
        if task_id is None:
            self._failed()
        else:
            self.select(task_id)

    def _edit(self) -> None:
        t = self._selected()
        fields = self._edit_fields(t) if t is not None else None
        # può essere stata eliminata con la finestra aperta
        if fields is None or self.runner.task(t["id"]) is None:
            return
        if t["when"] is None:
            fields["enabled"] = True        # spenta solo perché l'orario non valeva
        if not self.runner.update(t["id"], **fields):
            self._failed()
            return
        # con un'altra cartella o un'altra richiesta chi prova si aspetta che rifaccia tutto
        if (fields.get("paths", t["paths"]) != t["paths"] or fields.get("prompt", t["prompt"]).strip()
                != t["prompt"]) and self.runner.handled(t["id"])[0]:
            self._restart(_("Hai cambiato la richiesta o le cartelle di «{name}».").format(
                name=fields.get("name", t["name"])))

    def _restart(self, why: str = "") -> None:
        t = self._selected()
        n = self.runner.handled(t["id"])[0] if t is not None else 0
        if not n:
            return
        text = _("Rimettere da trattare le {n} mail già fatte? I file e le righe che ci sono "
                 "restano.").format(n=n)
        box = QMessageBox(QMessageBox.Icon.Question, _("Ricomincia da capo"),
                          f"{why}\n\n{text}" if why else text, parent=self)
        box.setTextFormat(Qt.TextFormat.PlainText)
        yes = box.addButton(_("Ricomincia da capo"), QMessageBox.ButtonRole.AcceptRole)
        box.setDefaultButton(box.addButton(_("Non cambiare"), QMessageBox.ButtonRole.RejectRole))
        box.exec()
        if box.clickedButton() is yes and not self.runner.restart(t["id"]):
            self._failed()

    def _run(self) -> None:
        t = self._selected()
        if t is None:
            return
        if self.runner.running_id() == t["id"]:
            self.runner.engine.stop()
        else:
            self.runner.run_now(t["id"])

    def _open_chat(self) -> None:
        t = self._selected()
        if t is not None and t["chat"]:
            self.chatRequested.emit(t["chat"])

    def _pause(self) -> None:
        t = self._selected()
        if t is not None and not self.runner.update(t["id"], enabled=not t["enabled"]):
            self._failed()

    def _delete(self) -> None:
        t = self._selected()
        if t is None:
            return
        box = QMessageBox(QMessageBox.Icon.Question, _("Elimina attività"),
                          _("Eliminare «{name}»? La chat con le sue risposte resta.").format(
                              name=t["name"]), parent=self)
        box.setTextFormat(Qt.TextFormat.PlainText)
        yes = box.addButton(_("Elimina"), QMessageBox.ButtonRole.DestructiveRole)
        box.setDefaultButton(box.addButton(_("Annulla"), QMessageBox.ButtonRole.RejectRole))
        box.exec()
        if box.clickedButton() is yes and not self.runner.remove(t["id"]):
            self._failed()
