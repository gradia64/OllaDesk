"""Esecuzione delle attività programmate (P2), in scrittura solo se scelto (F2).

Ogni 30 secondi guarda quali attività sono da eseguire (`schedule.due`) e ne
avvia una per volta con `ChatEngine.send(run=…)`. Con il motore occupato
l'attività aspetta: al massimo una volta in coda, anche se intanto passa un
altro orario. Ogni attività ha la sua chat.

Prima di partire si controlla che ci sia tutto: niente altro modello, altra
casella o cartella mancante al posto di quelli scelti. L'esecuzione si segna
sul disco **prima** dell'invio, così un arresto a metà non la ripete a ogni
avvio. Se il server non risponde si riprova una volta dopo 10 minuti, poi
all'orario successivo.

L'esito sta nell'attività (`result`), con dei codici: il testo lo fa chi lo
mostra.

    outcome   "running", "done", "failed", "stopped" (fermata dall'utente),
              "interrupted" (OllaDesk chiusa a metà)
    reason    perché è fallita: REASONS; per "error" il testo è in "error"
    planned, started, ended, manual, retry (quando si riprova, 0 = no)
    missing   cartelle e file scelti che non ci sono più
    blocked   ricerche web fermate perché ripetevano testi letti
    errors    altre chiamate agli strumenti non riuscite
    cut             True se il contesto è finito prima del lavoro
    wrote, held, doubles, unsure   scritture fatte e fermate (task_writes.TaskWrites.result)
    known, known_skipped   mail non riprese perché già trattate, di cui saltate (task_mails)
    period    date del periodo scelto (schedule.period_range)
    telegram  avviso su Telegram: "sent" o un codice di telegram.explain
    notice    avviso di OllaDesk sulla risposta, come il contesto pieno
"""

from __future__ import annotations

import time

from PySide6.QtCore import QObject, QTimer, Signal

from . import mail_account, schedule, secrets_store, task_mails, web_search
from .engine import attachments_for
from .i18n import _
from .ollama_client import server_replied

CHECK_MS = 30_000
RETRY_SECONDS = 600.0
READY_SECONDS = 300.0       # attesa di elenco e capacità dei modelli
REASONS = ("offline", "model", "tools", "mail", "calendar", "locked", "paths", "empty",
           "save", "error")

_WAIT = "wait"              # non si sa ancora: si riguarda al prossimo controllo


class TaskRunner(QObject):
    changed = Signal()                   # elenco o esito cambiati
    finished = Signal(str, dict)         # id dell'attività, esito

    def __init__(self, engine, parent=None, clock=time.time):
        super().__init__(parent)
        self.engine = engine
        self._clock = clock
        self._tasks = schedule.load()
        # in coda: id → {"planned", "manual", "since", "not_before", "attempt", "refreshed"}
        self._queue: dict[str, dict] = {}
        self._current: dict | None = None
        # l'attività e il server dell'ultima esecuzione, com'erano alla partenza
        self.ran: dict = {}
        self.host = ""
        stale = [t for t in self._tasks if t["result"].get("outcome") == "running"]
        for t in stale:
            t["result"] = {**t["result"], "outcome": "interrupted"}
        if stale:
            schedule.save(self._tasks)
        engine.generation_finished.connect(self._on_generation_finished)
        engine.busy_changed.connect(self._on_busy_changed)
        # «Esegui ora» che aspettava l'elenco dei modelli non attende il timer
        engine.models_changed.connect(self._on_models)
        engine.caps_changed.connect(self._on_models)
        self._timer = QTimer(self)
        self._timer.setInterval(CHECK_MS)
        self._timer.timeout.connect(self.tick)

    def start(self) -> None:
        self._timer.start()

    def stop(self) -> None:
        """Chiusura dell'app: l'attività in corso risulterà interrotta."""
        self._timer.stop()
        self._queue.clear()
        self._current = None

    # ------------------------------------------------------------- elenco

    def tasks(self) -> list[dict]:
        return [dict(t) for t in self._tasks]

    def task(self, task_id: str) -> dict | None:
        return next((t for t in self._tasks if t["id"] == task_id), None)

    def running_id(self) -> str:
        return self._current["id"] if self._current is not None else ""

    def waiting(self, task_id: str) -> bool:
        return task_id in self._queue

    def next_run(self, task_id: str) -> float | None:
        t = self.task(task_id)
        return schedule.next_run(t["when"], self._clock()) if t and t["enabled"] else None

    def add(self, name: str, prompt: str, when: dict, **more) -> str | None:
        """Id dell'attività nuova, None se non si salva. ValueError se manca qualcosa."""
        t = schedule.new_task(name, prompt, when, self._clock(), **more)
        return t["id"] if self._store([*self._tasks, t]) else None

    def update(self, task_id: str, **fields) -> bool:
        old = self.task(task_id)
        if old is None:
            return False
        new = schedule.changed(old, self._clock(), **fields)
        if not self._store([new if t is old else t for t in self._tasks]):
            return False
        waiting = self._queue.get(task_id)
        if waiting and not waiting["manual"] and (not new["enabled"] or new["when"] != old["when"]):
            del self._queue[task_id]
        return True

    def remove(self, task_id: str) -> bool:
        """La chat con le risposte resta. Se è in corso, finisce."""
        if not self._store([t for t in self._tasks if t["id"] != task_id]):
            return False
        self._queue.pop(task_id, None)
        task_mails.clear(task_id)
        return True

    def handled(self, task_id: str) -> tuple[int, int]:
        """(mail già trattate, di cui saltate) che le prossime esecuzioni non riprendono."""
        t = self.task(task_id)
        return task_mails.counts(task_id) if t and t["mail"] and t["skip_done"] \
            and (t["write"] or {"draft", "event"} & {*t["allow"]}) \
            else (0, 0)

    def restart(self, task_id: str) -> bool:
        """«Ricomincia da capo»: le mail già trattate tornano da trattare."""
        if self.running_id() == task_id or not task_mails.clear(task_id):
            return False
        self.changed.emit()
        return True

    def run_now(self, task_id: str) -> bool:
        """«Esegui ora», anche per un'attività sospesa. Parte appena il motore è libero."""
        if self.task(task_id) is None or self.running_id() == task_id:
            return False
        self._enqueue(task_id, self._clock(), manual=True)
        self._start_next()
        self.changed.emit()
        return True

    def _store(self, tasks: list[dict]) -> bool:
        if not schedule.save(tasks):
            return False
        self._tasks = tasks
        self.changed.emit()
        return True

    # --------------------------------------------------------------- coda

    def tick(self) -> None:
        now, before = self._clock(), set(self._queue)
        for t in self._tasks:
            planned = schedule.due(t, now)
            if planned is not None:
                self._enqueue(t["id"], planned)
        self._start_next()
        if set(self._queue) != before:
            self.changed.emit()

    def _on_models(self, *_a) -> None:
        if any(e["manual"] for e in self._queue.values()):
            QTimer.singleShot(0, self, self._start_next)

    def _enqueue(self, task_id: str, planned: float, manual: bool = False) -> None:
        old = self._queue.get(task_id)
        if old is not None and planned <= old["planned"] and not manual:
            return
        self._queue[task_id] = {
            "planned": planned, "manual": manual or bool(old and old["manual"]),
            "since": self._clock(), "not_before": 0.0, "attempt": 1, "refreshed": False}

    def _start_next(self) -> None:
        now = self._clock()
        for task_id, entry in sorted(self._queue.items(), key=lambda e: e[1]["planned"]):
            if self.engine.busy() or self._current is not None:
                return
            if entry["not_before"] > now:
                continue
            t = self.task(task_id)
            reason = self._obstacle(t, entry, now)
            if reason == _WAIT:
                continue
            if reason:
                self._refuse(t, entry, reason)
            else:
                self._run(t, entry)

    def _obstacle(self, t: dict, entry: dict, now: float) -> str:
        """Perché non può partire: "", un motivo di `REASONS` o `_WAIT`."""
        e = self.engine
        waited = now - entry["since"] > READY_SECONDS
        if not e.online():
            # None: il primo controllo del server non è ancora finito
            return _WAIT if e.online() is None and not waited else "offline"
        model = t["model"]
        installed = model in e.model_names()
        if not installed and not entry["refreshed"]:
            # l'elenco può essere vecchio: un modello scaricato fuori da OllaDesk
            entry["refreshed"] = True
            e.refresh_models()
            return _WAIT
        if (not e.models() or (installed and e.model_caps(model) is None)
                or e.send_refusal(model)) and not waited:
            return _WAIT
        if model not in e.chat_model_names() or e.model_caps(model) is None:
            return "model"
        if (t["mail"] or t["calendar"] or t["write"]) and not e.tools_supported(model):
            return "tools"      # risponderebbe senza aver letto o scritto niente
        if t["mail"] or t["calendar"]:
            e.recheck_accounts()
        if t["mail"]:
            box = (mail_account.entry(e.settings, t["mail_account"]) if t["mail_account"]
                   else mail_account.default_entry(e.settings))
            if not e.mail_available() or mail_account.account_from_entry(box) is None:
                return "locked" if secrets_store.refused() else "mail"
        if t["calendar"] and not e.calendar_available():
            return "locked" if secrets_store.refused() else "calendar"
        if t["paths"] and not attachments_for(t["paths"])[0]:
            return "paths"
        return ""

    # ---------------------------------------------------------- esecuzione

    def _result(self, entry: dict, **fields) -> dict:
        return {"planned": entry["planned"], "manual": entry["manual"], "retry": 0.0, **fields}

    @staticmethod
    def _mark(t: dict, planned: float, now: float) -> dict:
        """Eseguita, o tentata. Finché non riesce una volta si ricorda da che
        giorno partiva il primo tentativo."""
        period = schedule.period_range(t, planned)
        new = schedule.started(t, planned, now)
        if period and not t["last_ok"] and not t["open_since"]:
            new["open_since"] = period["since"]
        return new

    def _refuse(self, t: dict, entry: dict, reason: str) -> None:
        """Non è partita: si riprova se il server non risponde o se il
        portachiavi è chiuso, come può succedere subito dopo l'accesso."""
        now = self._clock()
        result = self._result(entry, outcome="failed", reason=reason, started=now, ended=now)
        if reason in ("offline", "locked") and self._retry(t["id"], entry):
            result["retry"] = self._queue[t["id"]]["not_before"]
            new = {**t, "result": result}       # non segnata: non ha fatto niente
        else:
            del self._queue[t["id"]]
            new = {**self._mark(t, entry["planned"], now), "result": result}
        if not self._replace(new):
            result["unsaved"] = True
        self.finished.emit(t["id"], result)

    def _retry(self, task_id: str, entry: dict) -> bool:
        if entry["attempt"] > 1 or entry["manual"]:
            return False
        now = self._clock()
        self._queue[task_id] = {**entry, "attempt": 2, "since": now + RETRY_SECONDS,
                                "not_before": now + RETRY_SECONDS, "refreshed": False}
        return True

    def _run(self, t: dict, entry: dict) -> None:
        now, e = self._clock(), self.engine
        atts, missing = attachments_for(t["paths"])
        # una chat eliminata non rinasce con il vecchio id
        chat_id = t["chat"] if t["chat"] and e.chat(t["chat"]) is not None else e.new_chat_id()
        result = self._result(entry, outcome="running", started=now)
        if missing:
            result["missing"] = missing
        period = schedule.period_range(t, entry["planned"])
        new = {**self._mark(t, entry["planned"], now), "chat": chat_id, "result": result}
        if period:
            result["period"] = period
            if gap := schedule.missed(t, entry["planned"], period):
                result["gap"] = gap
        if not self._store([new if x is t else x for x in self._tasks]):
            # senza il segno sul disco si ripeterebbe a ogni avvio
            first = not entry.get("unsaved")
            entry.update(unsaved=True, not_before=now + RETRY_SECONDS)
            if first:
                self.finished.emit(t["id"], {**result, "outcome": "failed", "reason": "save",
                                             "ended": now})
            return
        del self._queue[t["id"]]
        self._current = {"id": t["id"], "entry": entry, "chat": chat_id, "result": result,
                         "outcome": "", "error": ""}
        late = not entry["manual"] and now - entry["planned"] > schedule.GRACE
        note = "⏰ " + _("Attività prevista per {when}, eseguita in ritardo.").format(
            when=time.strftime("%Y-%m-%d %H:%M", time.localtime(entry["planned"]))) if late else ""
        run = {"id": t["id"], "name": t["name"], "planned": entry["planned"], "now": now,
               "check_queries": t["check_queries"], "note": note, "period": period, "prompt": t["prompt"]}
        if t["write"]:
            run["write"] = {"keep_rows": t["keep_rows"], "doubles": t["doubles"],
                            "unsure": t["unsure"] if t["mail"] else "off",
                            "payments": t["payments"]}
            if entry.get("wrote"):
                run["again"] = entry["wrote"]       # il primo tentativo aveva già scritto
        run["allow"] = t["allow"]
        # con bozze ed eventi il registro c'è sempre: una mail non deve riceverne due
        acts = bool({"draft", "event"} & {*t["allow"]})
        if t["mail"] and (acts or (t["write"] and t["skip_done"])):
            run["ledger"] = task_mails.Ledger(t["id"], entry["planned"], t["prompt"],
                                              writes=t["write"], hide=t["skip_done"])
        self._current["run"] = run
        # l'utente può cambiarli mentre lavora
        self.ran, self.host = {**t, "paths": list(t["paths"])}, e.host
        sent = e.send(chat_id, t["prompt"], t["model"], attachments=atts, web=t["web"],
                      think=t["think"],
                      tools=("write" if t["write"] else "read") if atts else "off", mail=t["mail"],
                      mailbox=t["mail_account"], calendar=t["calendar"], run=run)
        if sent is None:
            if self._current is not None:
                self._settle()
            return
        if e.busy():
            e.warn_gpu(chat_id, t["model"])     # nessuno a cui chiederlo prima

    def _on_generation_finished(self, chat_id: str, outcome: str, _stats: str, err: str) -> None:
        if self._current is not None and chat_id == self._current["chat"]:
            self._current.update(outcome=outcome, error=err)

    def _on_busy_changed(self, busy: bool) -> None:
        # la risposta è già salvata. L'attività dopo aspetta il prossimo
        # controllo: chi sta scrivendo ha il tempo di inviare
        if not busy and self._current is not None:
            self._settle()

    def _settle(self) -> None:
        cur, self._current = self._current, None
        # fermata durante la ricerca prima della risposta: non c'è `generation_finished`
        outcome = cur["outcome"] or ("stopped" if cur["run"].get("stopped") else "failed")
        result = {**cur["result"], "ended": self._clock(), "outcome": outcome}
        if result["outcome"] == "failed":
            result["reason"] = "error"
            text = cur["error"] or cur["run"].get("error", "")
            if text:
                result["error"] = text[:500]
        chat = self.engine.chat(cur["chat"])
        last = chat["messages"][-1] if chat and chat["messages"] else {}
        if last.get("role") != "assistant":
            last = {}
        if result["outcome"] == "done" and not str(last.get("content") or "").strip():
            result.update(outcome="failed", reason="empty")
        if result["outcome"] == "done" and cur["run"].get("cut"):
            # finita, ma senza spazio (True) o senza giri ("rounds") per fare tutto
            result["cut"] = cur["run"]["cut"]
        if last.get("notice"):
            result["notice"] = last["notice"]
        failed = [c for r in last.get("tool_rounds") or [] for c in r["calls"] if c.get("error")]
        blocked = sum(web_search.ECHO_REFUSAL in str(c.get("result")) for c in failed
                      if c.get("name") == "web_search")
        if blocked:
            result["blocked"] = blocked
        rules = cur["run"].get("rules")
        errors = len(failed) - blocked
        if rules is not None:
            result.update(rules.result())
            errors -= rules.refusals
        if errors > 0:
            result["errors"] = errors
        t = self.task(cur["id"])
        ledger = cur["run"].get("ledger")
        if ledger is not None and rules is not None and t is not None:
            ledger.refused = list(rules.refused)
            result.update(ledger.commit(result["outcome"] == "done" and not result.get("cut")))
            if result.get("known"):
                rules.extra.append(_("Mail già trattate in un'altra esecuzione, non riprese: {n}. Per "
                                     "rifarle usa «Ricomincia da capo» in Attività.").format(
                                         n=result["known"]))
        note = rules.note() if rules is not None else ""
        if t is None:       # eliminata mentre girava: ciò che ha scritto si vede lo stesso
            if note:
                self.engine.add_note(cur["chat"], note)
            return
        if result["outcome"] == "failed" and cur["error"] and not server_replied(cur["error"]):
            result["reason"] = "offline"
            if rules is not None:
                cur["entry"]["wrote"] = rules.labels()
            if t["enabled"] and self._retry(t["id"], cur["entry"]):
                result["retry"] = self._queue[t["id"]]["not_before"]
        new = {**t, "result": result}
        # a metà non conta come riuscita: la prossima deve riprendere lo stesso periodo
        if result["outcome"] == "done" and not result.get("cut"):
            new["last_ok"] = result["started"]     # ciò che arriva mentre gira tocca alla prossima
        if not self._replace(new):
            result["unsaved"] = True
        self.finished.emit(t["id"], result)
        if note:        # dopo: chi ascolta l'esito legge l'ultima risposta della chat
            self.engine.add_note(cur["chat"], note)

    def note_report(self, task_id: str, result: dict, code: str) -> None:
        """Com'è andato l'avviso su Telegram, se intanto non è ripartita."""
        t = self.task(task_id)
        if t is not None and t["result"] == result:
            self._replace({**t, "result": {**result, "telegram": code}})

    def _replace(self, new: dict) -> bool:
        """Esito nuovo: in memoria vale anche se il disco non lo accetta (False)."""
        self._tasks = [new if t["id"] == new["id"] else t for t in self._tasks]
        saved = schedule.save(self._tasks)
        self.changed.emit()
        return saved
