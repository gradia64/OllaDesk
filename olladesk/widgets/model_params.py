"""Scheda parametri dei modelli Ollama: definizioni, editor e persistenza.

Ogni parametro ha una casella di "personalizzazione": solo i parametri attivati
vengono inviati a Ollama nell'opzione ``options`` della richiesta; gli altri
restano ai valori predefiniti del modello/server.
"""
from __future__ import annotations

from typing import Any, Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .. import config
from ..i18n import N_, _
from .steppers import FloatStepper, IntStepper

# ------------------------------------------------------------ definizioni

# type: "int" | "float" | "strlist" | "combo"
PARAM_DEFS: list[dict[str, Any]] = [
    dict(key="temperature", label=N_("Temperatura"), type="float",
         lo=0.0, hi=2.0, step=0.05, default=0.8,
         desc=N_("Controlla la creatività: valori bassi → risposte più deterministiche, alti → più creative.")),
    dict(key="top_k", label="Top K", type="int",
         lo=1, hi=200, step=1, default=40,
         desc=N_("Campiona solo tra i K token più probabili.")),
    dict(key="top_p", label="Top P", type="float",
         lo=0.0, hi=1.0, step=0.01, default=0.9,
         desc=N_("Campionamento nucleo: considera i token finché la probabilità cumulata raggiunge P.")),
    dict(key="min_p", label="Min P", type="float",
         lo=0.0, hi=1.0, step=0.01, default=0.0,
         desc=N_("Scarta i token con probabilità inferiore a min_p × probabilità del token migliore.")),
    dict(key="num_ctx", label=N_("Finestra di contesto (num_ctx)"), type="int",
         lo=128, hi=262144, step=128, default=2048,
         default_display=N_("dal modello o dal server"),
         desc=N_("Numero massimo di token di contesto (prompt + risposta) tenuti in memoria.")),
    dict(key="num_predict", label=N_("Token massimi (num_predict)"), type="int",
         lo=-2, hi=32768, step=1, default=-1, default_display=N_("-1 (illimitato)"),
         desc=N_("Numero massimo di token generati. -1 = illimitato, -2 = riempi il contesto.")),
    dict(key="repeat_penalty", label=N_("Penalità di ripetizione"), type="float",
         lo=0.0, hi=2.0, step=0.05, default=1.1,
         desc=N_(">1 scoraggia le ripetizioni, <1 le incoraggia.")),
    dict(key="repeat_last_n", label=N_("Finestra penalità (repeat_last_n)"), type="int",
         lo=-1, hi=4096, step=1, default=64,
         desc=N_("Token recenti considerati per la penalità (0 = disattivata, -1 = tutto il contesto).")),
    dict(key="seed", label="Seed", type="int",
         lo=0, hi=2147483647, step=1, default=0,
         desc=N_("0 = casuale a ogni richiesta; un valore fisso rende l'output riproducibile.")),
    dict(key="stop", label=N_("Sequenze di stop"), type="strlist", default=[],
         desc=N_("Una sequenza per riga: la generazione si interrompe quando ne compare una.")),
    dict(key="mirostat", label="Mirostat", type="combo",
         choices=[(0, N_("Disattivato")), (1, N_("Mirostat")), (2, N_("Mirostat 2.0"))], default=0,
         desc=N_("Campionamento adattivo che mantiene stabile la sorpresa (perplessità).")),
    dict(key="mirostat_tau", label="Mirostat Tau", type="float",
         lo=0.0, hi=10.0, step=0.1, default=5.0,
         desc=N_("Livello di coerenza target: più alto = più coerente e meno vario.")),
    dict(key="mirostat_eta", label="Mirostat Eta", type="float",
         lo=0.0, hi=1.0, step=0.01, default=0.1,
         desc=N_("Velocità con cui l'algoritmo si adatta alle statistiche del testo generato.")),
    dict(key="num_gpu", label=N_("Layer su GPU (num_gpu)"), type="int",
         lo=0, hi=999, step=1, default=0, default_display=N_("auto"),
         desc=N_("Layer del modello scaricati sulla GPU (0 = nessuno; non attivato = automatico).")),
    dict(key="num_thread", label=N_("Thread CPU (num_thread)"), type="int",
         lo=1, hi=256, step=1, default=4, default_display=N_("auto"),
         desc=N_("Numero di thread di calcolo (non attivato = automatico).")),
    dict(key="presence_penalty", label=N_("Penalità di presenza"), type="float",
         lo=-2.0, hi=2.0, step=0.05, default=0.0,
         desc=N_("Penalizza i token già comparsi, spingendo verso nuovi argomenti.")),
    dict(key="frequency_penalty", label=N_("Penalità di frequenza"), type="float",
         lo=-2.0, hi=2.0, step=0.05, default=0.0,
         desc=N_("Penalizza i token in base a quante volte sono già comparsi.")),
]


def options_for_model(model: str) -> dict:
    """Opzioni attive salvate per il modello (da passare a /api/chat)."""
    profile = config.load_model_params().get(model, {})
    opts: dict[str, Any] = {}
    for d in PARAM_DEFS:
        state = profile.get(d["key"])
        if isinstance(state, dict) and state.get("enabled"):
            val = state.get("value", d["default"])
            # model_params.json può essere corrotto o importato: un valore
            # del tipo sbagliato si salta invece di bloccare l'invio
            try:
                if d["type"] == "strlist":
                    val = [str(s) for s in (val if isinstance(val, list) else []) if str(s).strip()]
                    if not val:
                        continue
                elif d["type"] == "int":
                    if isinstance(val, bool):
                        continue
                    val = int(val)
                elif d["type"] == "float":
                    if isinstance(val, bool):
                        continue
                    val = float(val)
                elif d["type"] == "combo" and isinstance(val, bool):
                    continue
            except (TypeError, ValueError, OverflowError):
                continue
            opts[d["key"]] = val
    return opts


def _default_text(definition: dict) -> str:
    """Valore predefinito da mostrare, tradotto se è un testo («auto»…)."""
    shown = definition.get("default_display", definition["default"])
    return _(shown) if isinstance(shown, str) else str(shown)


# ------------------------------------------------------------------ riga

class ParamRow(QFrame):
    """Riga di un parametro: casella di personalizzazione + valore."""

    changed = Signal()

    def __init__(self, definition: dict, parent=None):
        super().__init__(parent)
        self.defn = definition
        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 4, 8, 4)
        lay.setSpacing(10)

        self.enable = QCheckBox(self)
        self.enable.setToolTip(_("Attiva per inviare questo parametro a Ollama al posto del predefinito"))
        self.enable.toggled.connect(self._on_toggle)
        lay.addWidget(self.enable)

        label = QLabel(_(definition["label"]), self)
        label.setToolTip(_("{desc}\n\nPredefinito: {default}").format(
            desc=_(definition["desc"]), default=_default_text(definition)))
        lay.addWidget(label, 1)

        self.value_widget = self._build_value()
        lay.addWidget(self.value_widget, 0)

        default = _default_text(definition)
        self.default_label = QLabel(_('predefinito: {default}').format(default=default), self)
        self.default_label.setObjectName("metaLabel")
        # anche da attivo (nota nascosta) lo spazio resta riservato: la
        # colonna del campo non trasla quando si spunta la casella
        sp = self.default_label.sizePolicy()
        sp.setRetainSizeWhenHidden(True)
        self.default_label.setSizePolicy(sp)
        lay.addWidget(self.default_label, 0)

        self.set_enabled(False)

    # costruzione del controllo di valore in base al tipo
    def _build_value(self) -> QWidget:
        d = self.defn
        if d["type"] == "int":
            w = IntStepper(self)
            w.setRange(d["lo"], d["hi"])
            w.setSingleStep(d["step"])
            w.setValue(int(d["default"]))
            w.valueChanged.connect(self.changed)
        elif d["type"] == "float":
            w = FloatStepper(self)
            w.setRange(d["lo"], d["hi"])
            w.setSingleStep(d["step"])
            w.setDecimals(2)
            w.setValue(float(d["default"]))
            w.valueChanged.connect(self.changed)
        elif d["type"] == "combo":
            w = QComboBox(self)
            for value, text in d["choices"]:
                w.addItem(_(text), value)
            w.setCurrentIndex(0)
            w.currentIndexChanged.connect(lambda _i: self.changed.emit())
        else:  # strlist
            w = QPlainTextEdit(self)
            w.setPlaceholderText(_("una sequenza per riga…"))
            w.setFixedHeight(56)
            w.textChanged.connect(self.changed.emit)
        w.setEnabled(False)
        w.setFocusPolicy(Qt.FocusPolicy.StrongFocus if d["type"] != "strlist"
                         else Qt.FocusPolicy.ClickFocus)
        return w

    # ------------------------------------------------------------------ API

    def set_enabled(self, on: bool) -> None:
        self.enable.blockSignals(True)
        self.enable.setChecked(on)
        self.enable.blockSignals(False)
        self.value_widget.setEnabled(on)
        self.default_label.setVisible(not on)

    def set_value(self, value: Any) -> None:
        d = self.defn
        w = self.value_widget
        if d["type"] == "int":
            w.setValue(int(value))
        elif d["type"] == "float":
            w.setValue(float(value))
        elif d["type"] == "combo":
            idx = w.findData(value)
            if idx >= 0:
                w.setCurrentIndex(idx)
        else:
            w.setPlainText("\n".join(str(s) for s in (value or [])))

    def state(self) -> dict:
        d = self.defn
        w = self.value_widget
        if d["type"] == "int":
            value = w.value()
        elif d["type"] == "float":
            value = round(w.value(), 4)
        elif d["type"] == "combo":
            value = w.currentData()
        else:
            value = [ln.strip() for ln in w.toPlainText().splitlines() if ln.strip()]
        return {"enabled": self.enable.isChecked(), "value": value}

    def load_state(self, state: dict) -> None:
        value = state.get("value", self.defn["default"])
        self.set_value(value)
        self.set_enabled(bool(state.get("enabled")))

    def reset(self) -> None:
        self.set_value(self.defn["default"])
        self.set_enabled(False)

    def _on_toggle(self, on: bool) -> None:
        self.value_widget.setEnabled(on)
        self.default_label.setVisible(not on)
        self.changed.emit()


# ------------------------------------------------------------------- tab

class ModelParamsTab(QWidget):
    """Editor dei parametri per modello, con salvataggio e ripristino."""

    paramsSaved = Signal(str)   # nome modello

    def __init__(self, models_provider: Callable[[], list[str]], parent=None):
        super().__init__(parent)
        self._models_provider = models_provider
        self._dirty = False
        self._last_model: str | None = None

        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 8, 4, 4)
        lay.setSpacing(8)

        info = QLabel(
            _("Solo i parametri spuntati vengono inviati al modello; gli altri restano "
            "ai valori predefiniti di Ollama. Ogni modello ha un profilo separato."),
            self,
        )
        info.setObjectName("metaLabel")
        info.setWordWrap(True)
        lay.addWidget(info)

        head = QHBoxLayout()
        head.addWidget(QLabel(_("Modello:"), self))
        self.model_combo = QComboBox(self)
        self.model_combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.model_combo.currentIndexChanged.connect(self._on_model_changed)
        head.addWidget(self.model_combo, 1)
        self.reload_btn = QPushButton(_("Aggiorna"), self)
        self.reload_btn.setToolTip(_("Rilegge l'elenco dei modelli installati"))
        self.reload_btn.clicked.connect(self.reload_models)
        head.addWidget(self.reload_btn)
        lay.addLayout(head)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        host = QWidget()
        host_lay = QVBoxLayout(host)
        host_lay.setContentsMargins(0, 4, 8, 4)
        host_lay.setSpacing(2)

        self.rows: list[ParamRow] = []
        for d in PARAM_DEFS:
            row = ParamRow(d, host)
            row.changed.connect(self._mark_dirty)
            self.rows.append(row)
            host_lay.addWidget(row)
        self._align_columns()
        host_lay.addStretch(1)
        scroll.setWidget(host)
        lay.addWidget(scroll, 1)

        btns = QHBoxLayout()
        self.reset_btn = QPushButton(_("Ripristina predefiniti"), self)
        self.reset_btn.setToolTip(_("Annulla tutte le personalizzazioni del modello corrente"))
        self.reset_btn.clicked.connect(self.reset_defaults)
        btns.addWidget(self.reset_btn)
        btns.addStretch(1)
        self.status_label = QLabel("", self)
        self.status_label.setObjectName("metaLabel")
        btns.addWidget(self.status_label)
        self.save_btn = QPushButton(_("Salva parametri"), self)
        self.save_btn.setObjectName("primaryBtn")
        self.save_btn.clicked.connect(self.save_profile)
        btns.addWidget(self.save_btn)
        lay.addLayout(btns)

        self._dirty = False
        self.reload_models()

    # ------------------------------------------------------------------ API

    def _align_columns(self) -> None:
        """Stessa larghezza di campo e nota su tutte le righe: le colonne
        (checkbox / etichetta / campo / «predefinito») restano allineate
        anche se il testo delle note ha lunghezze diverse."""
        note_w = max(r.default_label.sizeHint().width() for r in self.rows)
        field_w = max(
            r.value_widget.sizeHint().width()
            for r in self.rows if r.defn["type"] != "strlist"
        )
        for r in self.rows:
            # l'editor multiriga resta più largo (serve per le sequenze)
            r.value_widget.setFixedWidth(
                260 if r.defn["type"] == "strlist" else field_w
            )
            r.default_label.setFixedWidth(note_w)

    def reload_models(self) -> None:
        # ricaricare il profilo scarterebbe le modifiche in corso: chiedi prima
        if self._dirty and not self.maybe_discard():
            return
        names = list(self._models_provider())
        current = self.current_model()
        self.model_combo.blockSignals(True)
        self.model_combo.clear()
        if not names:
            self.model_combo.addItem(_("— nessun modello disponibile —"))
            self.model_combo.model().item(0).setEnabled(False)
        for n in names:
            self.model_combo.addItem(n, n)
        if current:
            idx = self.model_combo.findData(current)
            if idx >= 0:
                self.model_combo.setCurrentIndex(idx)
        self.model_combo.blockSignals(False)
        if names:
            self._load_current()
            self._last_model = self.current_model()

    def current_model(self) -> str | None:
        return self.model_combo.currentData() if self.model_combo.count() else None

    def is_dirty(self) -> bool:
        return self._dirty

    def save_profile(self, model: str | None = None) -> None:
        # il modello va specificato esplicitamente quando si salva durante un
        # cambio di modello: il combo mostra già quello NUOVO
        model = model or self.current_model()
        if not model:
            return
        params = config.load_model_params()
        params[model] = {d["key"]: row.state() for d, row in zip(PARAM_DEFS, self.rows)}
        config.save_model_params(params)
        self._dirty = False
        self.status_label.setText(_('✓ Parametri salvati per {model}').format(model=model))
        self.paramsSaved.emit(model)

    def reset_defaults(self) -> None:
        for row in self.rows:
            row.reset()
        self._dirty = True
        self.status_label.setText(_("Predefiniti ripristinati — premi «Salva parametri» per confermare"))

    def maybe_discard(self) -> bool:
        """Se ci sono modifiche non salvate chiede cosa fare. True = si può chiudere."""
        if not self._dirty:
            return True
        ret = QMessageBox.question(
            self,
            _("Modifiche non salvate"),
            _("I parametri del modello corrente sono stati modificati ma non salvati.\n"
            "Salvare le modifiche?"),
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel,
        )
        if ret == QMessageBox.StandardButton.Save:
            self.save_profile()
            return True
        return ret == QMessageBox.StandardButton.Discard

    # -------------------------------------------------------------- interni

    def _load_current(self) -> None:
        model = self.current_model()
        profile = config.load_model_params().get(model, {}) if model else {}
        for d, row in zip(PARAM_DEFS, self.rows):
            state = profile.get(d["key"])
            if isinstance(state, dict):
                row.load_state(state)
            else:
                row.reset()
        self._dirty = False
        self.status_label.setText(
            _('Profilo salvato caricato per {model}').format(model=model) if profile and model else ""
        )

    def _on_model_changed(self, _idx: int) -> None:
        if self._dirty:
            ret = QMessageBox.question(
                self,
                _("Modifiche non salvate"),
                _('Salvare le modifiche di «{last_model}» prima di cambiare modello?').format(last_model=self._last_model),
                QMessageBox.StandardButton.Save
                | QMessageBox.StandardButton.Discard
                | QMessageBox.StandardButton.Cancel,
            )
            if ret == QMessageBox.StandardButton.Save:
                # salva sul modello DA CUI si esce, non su quello appena selezionato
                self.save_profile(self._last_model)
            elif ret == QMessageBox.StandardButton.Cancel:
                idx = self.model_combo.findData(self._last_model)
                if idx >= 0:
                    self.model_combo.blockSignals(True)
                    self.model_combo.setCurrentIndex(idx)
                    self.model_combo.blockSignals(False)
                return
        self._last_model = self.current_model()
        self._load_current()

    def _mark_dirty(self) -> None:
        self._dirty = True
        self.status_label.setText("")
