"""Client HTTP per l'API di Ollama (solo libreria standard) + worker Qt.

Tutte le richieste di lunga durata (streaming, elenco modelli) girano in
QThread separati e comunicano con la UI tramite segnali.
"""
from __future__ import annotations

import json
import re
import socket
import time
import urllib.error
import urllib.request

from PySide6.QtCore import QThread, Signal

from . import net
from .i18n import _
from .servers import is_colibri

# worker ancora bloccati su un socket quando il loro dialogo si chiude:
# tenuti in vita qui (senza genitore) finché escono al timeout di rete
_parked: set = set()

_RESULT_SIGNALS = ("ready", "failed", "chunk", "done", "progress")


def abort_response(resp) -> None:
    """Interrompe, da un altro thread, una risposta che un worker sta leggendo.

    `close()` dal thread principale attenderebbe il lock interno del buffer,
    tenuto dal worker fermo in lettura finché non arrivano altri dati: la UI
    resterebbe bloccata (uno stop durante una pausa dello stream). Lo
    shutdown del socket sblocca subito la lettura; la chiusura resta al
    worker, nel suo `finally`.
    """
    raw = getattr(getattr(resp, "fp", None), "raw", None)
    sock = getattr(raw, "_sock", None)
    if sock is None:
        return
    try:
        sock.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass


def park_worker(w: QThread) -> None:
    """Sgancia un worker ancora in esecuzione dal suo proprietario.

    Il proprietario (un dialogo) può così essere distrutto: un QThread
    distrutto mentre gira fa abortire il processo. Il worker perde tutti i
    collegamenti (i segnali non raggiungono slot di oggetti già distrutti),
    resta referenziato in `_parked` e viene liberato quando termina.
    """
    for name in _RESULT_SIGNALS + ("finished",):
        sig = getattr(w, name, None)
        if sig is None:
            continue
        try:
            sig.disconnect()
        except (RuntimeError, TypeError):
            pass   # nessun collegamento
    w.setParent(None)
    _parked.add(w)
    # deleteLater gira nel thread principale (affinità del QThread); il
    # riferimento Python cade solo a oggetto distrutto
    w.finished.connect(w.deleteLater)
    w.destroyed.connect(lambda *_a: _parked.discard(w))


def shutdown_workers(workers, timeout_ms: int = 1500) -> None:
    """Ferma i worker, li attende con UNA scadenza complessiva e parcheggia
    quelli ancora bloccati (vedi park_worker)."""
    workers = [w for w in workers if w is not None]
    alive = []
    for w in workers:
        try:
            running = w.isRunning()
        except RuntimeError:   # oggetto C++ già distrutto
            continue
        if running:
            alive.append(w)
            stop = getattr(w, "stop", None)
            if callable(stop):
                try:
                    stop()
                except Exception:
                    pass
    deadline = time.monotonic() + timeout_ms / 1000
    for w in alive:
        remaining = max(0, int((deadline - time.monotonic()) * 1000))
        w.wait(remaining)
    for w in alive:
        if w.isRunning():
            park_worker(w)


def friendly_error(e: Exception, host: str = "") -> str:
    if isinstance(e, urllib.error.HTTPError):
        try:
            body = e.read().decode("utf-8", "replace")[:300]
        except Exception:
            body = ""
        if "model" in body.lower() and "not found" in body.lower():
            return _("Modello non trovato sul server: scaricalo da «Modelli» (Ctrl+M) o scegline un altro.")
        return _('Errore HTTP {code} dal server: {detail}').format(code=e.code, detail=body or e.reason)
    if isinstance(e, urllib.error.URLError):
        reason = getattr(e, "reason", e)
        if isinstance(reason, ConnectionRefusedError):
            return _('Connessione rifiutata: nessun server risponde su {host}.').format(
                host=host or 'localhost')
        if isinstance(reason, TimeoutError):
            return _("Timeout di connessione con il server.")
        return _('Impossibile raggiungere il server ({host}): {reason}').format(host=host, reason=reason)
    return str(e)


def reply_error(detail: object) -> str:
    """Errore mandato dal server dentro la risposta: il server c'è."""
    return _("Errore dal server: {detail}").format(detail=detail)


def server_replied(err: str) -> bool:
    """L'errore è una risposta di Ollama (HTTP, modello mancante, errore a
    generazione iniziata), non un problema di connessione: i testi sono quelli
    di friendly_error e reply_error."""
    http = _('Errore HTTP {code} dal server: {detail}').split("{code}")[0]
    missing = _("Modello non trovato sul server: scaricalo da «Modelli» (Ctrl+M) o scegline un altro.")
    return bool(err) and err.startswith((http, missing, reply_error("")))


def _open(host: str, path: str, payload: dict | None = None, timeout: float = 10):
    url = host.rstrip("/") + path
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        url, data=data, headers={"Content-Type": "application/json"}
    )
    return net.urlopen(req, timeout=timeout)


# --------------------------------------------------------------------- worker

class ApiWorker(QThread):
    """Richiesta generica in background: GET (/api/tags, /api/version) o,
    con `payload`, POST JSON (/api/show)."""

    ready = Signal(object)   # dict JSON
    failed = Signal(str)

    def __init__(self, host: str, path: str, parent=None, payload: dict | None = None):
        super().__init__(parent)
        self._host = host
        self._path = path
        self._payload = payload
        self._resp = None
        self._stopped = False

    def stop(self) -> None:
        self._stopped = True
        abort_response(self._resp)   # la chiusura la fa il worker

    def run(self) -> None:
        try:
            self._resp = _open(self._host, self._path, self._payload, timeout=8)
            if self._stopped:
                return
            data = json.loads(self._resp.read().decode("utf-8"))
            if not self._stopped:
                self.ready.emit(data)
        except Exception as e:
            if not self._stopped:
                self.failed.emit(friendly_error(e, self._host))
        finally:
            self._close_resp()

    def _close_resp(self) -> None:
        resp, self._resp = self._resp, None
        if resp is not None:
            try:
                resp.close()
            except Exception:
                pass


class ChatWorker(QThread):
    """POST /api/chat con streaming NDJSON (o risposta singola)."""

    chunk = Signal(str)      # frammento di testo dell'assistente
    think_chunk = Signal(str)   # frammento di ragionamento (message.thinking)
    done = Signal(dict)      # payload finale (statistiche)
    failed = Signal(str)

    def __init__(self, host: str, payload: dict, parent=None):
        super().__init__(parent)
        self._host = host
        self._payload = payload
        self._resp = None
        self._stopped = False
        # chiamate ai tool ricevute nella risposta (message.tool_calls):
        # arrivano in `done` come "tool_calls", il motore le esegue
        self._tool_calls: list = []

    def _done_payload(self, data: dict) -> dict:
        if not self._tool_calls:
            return data
        return {**data, "tool_calls": list(self._tool_calls)}

    def _collect_tool_calls(self, msg: dict) -> None:
        calls = msg.get("tool_calls")
        if isinstance(calls, list):
            self._tool_calls.extend(calls)

    def stop(self) -> None:
        """Interrompe la generazione e chiude la connessione."""
        self._stopped = True
        abort_response(self._resp)   # la chiusura la fa il worker

    @property
    def stopped(self) -> bool:
        return self._stopped

    def run(self) -> None:
        try:
            self._resp = _open(self._host, "/api/chat", self._payload, timeout=600)
            if self._stopped:
                # chiudere subito: altrimenti Ollama continua a generare per
                # una richiesta già annullata e accoda quella successiva
                self._close_resp()
                return
        except Exception as e:
            if not self._stopped:
                self.failed.emit(friendly_error(e, self._host))
            return

        try:
            if not self._payload.get("stream", True):
                data = json.loads(self._resp.read().decode("utf-8"))
                if data.get("error"):
                    self.failed.emit(reply_error(data["error"]))
                    return
                msg = data.get("message") or {}
                thinking = msg.get("thinking", "")
                if thinking:
                    self.think_chunk.emit(thinking)
                content = msg.get("content", "")
                if content:
                    self.chunk.emit(content)
                self._collect_tool_calls(msg)
                self.done.emit(self._done_payload(data if data.get("done") else {"done": True}))
                return

            for raw in self._resp:
                if self._stopped:
                    return
                raw = raw.strip()
                if not raw:
                    continue
                try:
                    data = json.loads(raw.decode("utf-8"))
                except ValueError:
                    continue
                if data.get("error"):
                    self.failed.emit(reply_error(data["error"]))
                    return
                # i modelli «thinking» (qwen3, deepseek-r1…) mandano il
                # ragionamento in message.thinking, distinto dal contenuto.
                # Si legge anche nella riga finale: le chiamate ai tool
                # possono arrivare insieme a "done"
                msg = data.get("message") or {}
                thinking = msg.get("thinking", "")
                if thinking:
                    self.think_chunk.emit(thinking)
                content = msg.get("content", "")
                if content:
                    self.chunk.emit(content)
                self._collect_tool_calls(msg)
                if data.get("done"):
                    self.done.emit(self._done_payload(data))
                    return
            # stream chiuso senza "done": consideriamo comunque concluso
            if not self._stopped:
                self.done.emit(self._done_payload({"done": True}))
        except Exception as e:
            if not self._stopped:
                self.failed.emit(friendly_error(e, self._host))
        finally:
            self._close_resp()

    def _close_resp(self) -> None:
        resp, self._resp = self._resp, None
        if resp is not None:
            try:
                resp.close()
            except Exception:
                pass


class PostWorker(QThread):
    """Richiesta JSON generica (POST per /api/pull, DELETE per /api/delete…)."""

    ready = Signal(object)
    failed = Signal(str)

    def __init__(self, host: str, path: str, payload: dict | None = None, parent=None,
                 method: str = "POST"):
        super().__init__(parent)
        self._host = host
        self._path = path
        self._payload = payload
        self._method = method
        self._resp = None
        self._stopped = False

    def stop(self) -> None:
        self._stopped = True
        abort_response(self._resp)   # la chiusura la fa il worker

    def run(self) -> None:
        try:
            url = self._host.rstrip("/") + self._path
            data = json.dumps(self._payload).encode("utf-8") if self._payload is not None else None
            req = urllib.request.Request(
                url, data=data,
                headers={"Content-Type": "application/json"},
                method=self._method,
            )
            self._resp = net.urlopen(req, timeout=60)
            if self._stopped:
                return
            body = self._resp.read().decode("utf-8", "replace").strip()
            if self._stopped:
                return
            self.ready.emit(json.loads(body) if body else None)
        except Exception as e:
            if not self._stopped:
                self.failed.emit(friendly_error(e, self._host))
        finally:
            self._close_resp()

    def _close_resp(self) -> None:
        resp, self._resp = self._resp, None
        if resp is not None:
            try:
                resp.close()
            except Exception:
                pass


class PullWorker(QThread):
    """Scarica un modello con POST /api/pull (NDJSON di avanzamento)."""

    progress = Signal(dict)
    done = Signal()
    failed = Signal(str)

    def __init__(self, host: str, model: str, parent=None):
        super().__init__(parent)
        self._host = host
        self._model = model
        self._resp = None
        self._stopped = False

    def stop(self) -> None:
        self._stopped = True
        abort_response(self._resp)   # la chiusura la fa il worker

    @property
    def stopped(self) -> bool:
        return self._stopped

    def run(self) -> None:
        try:
            self._resp = _open(
                self._host, "/api/pull",
                {"model": self._model, "stream": True}, timeout=600,
            )
            if self._stopped:
                self._close_resp()   # interrompe il pull anche lato server
                return
        except Exception as e:
            if not self._stopped:
                self.failed.emit(friendly_error(e, self._host))
            return
        try:
            for raw in self._resp:
                if self._stopped:
                    return
                raw = raw.strip()
                if not raw:
                    continue
                try:
                    data = json.loads(raw.decode("utf-8"))
                except ValueError:
                    continue
                if data.get("error"):
                    self.failed.emit(str(data["error"]))
                    return
                if data.get("status") == "success":
                    self.done.emit()
                    return
                self.progress.emit(data)
            # stream chiuso senza "success": scaricamento non concluso
            if not self._stopped:
                self.failed.emit(_("scaricamento interrotto: il server ha chiuso la connessione"))
        except Exception as e:
            if not self._stopped:
                self.failed.emit(friendly_error(e, self._host))
        finally:
            self._close_resp()

    def _close_resp(self) -> None:
        resp, self._resp = self._resp, None
        if resp is not None:
            try:
                resp.close()
            except Exception:
                pass


# voce interna creata da Ollama 0.40.0 con la «local compat GGUF migration»
_INTERNAL_TAG_RE = re.compile(r"llamacpp:[0-9a-f]{64}")


def visible_models(models: object) -> list[dict]:
    """Modelli di /api/tags da mostrare: senza voci interne né doppioni.

    Dopo la migrazione dei modelli al nuovo motore, Ollama 0.40.0 elenca lo
    stesso nome due volte più una voce `llamacpp:<sha256>`
    (ollama/ollama#18830): si nasconde la voce interna e ogni nome compare
    una volta sola, la prima. Su disco non cambia nulla.
    """
    out: list[dict] = []
    seen: set[str] = set()
    for m in models if isinstance(models, list) else []:
        if not isinstance(m, dict):
            continue
        name = m.get("name") or m.get("model") or ""
        if not name or _INTERNAL_TAG_RE.fullmatch(name) or name in seen:
            continue
        seen.add(name)
        out.append(m)
    return out


_THINK_OFF = ("none", "off")
# un nome di livello finisce nei menu, nelle impostazioni e nelle richieste
_MAX_LEVEL_NAME = 40


def chat_capable(caps: list[str] | None) -> bool:
    """False solo se le capacità sono note e il modello non sa chattare.

    Modelli di embedding, decisionali (`decision`), vocali (`speech`) o di
    generazione di immagini non hanno `completion`: /api/chat risponde
    «does not support chat». Capacità ignote (non ancora chieste, richiesta
    fallita, Ollama senza il campo) non escludono il modello.
    """
    return not caps or "completion" in caps


def context_info(data: object) -> dict:
    """Finestra di contesto dichiarata da /api/show: {"num_ctx": quella del
    Modelfile, "max": quella massima del modello}, None dove non c'è.

    `parameters` è testo, un parametro per riga («num_ctx    65536»); il
    massimo sta in `model_info` sotto il nome dell'architettura.
    """
    out: dict[str, int | None] = {"num_ctx": None, "max": None}
    if not isinstance(data, dict):
        return out
    params = data.get("parameters")
    for line in params.splitlines() if isinstance(params, str) else ():
        key, _sep, value = line.strip().partition(" ")
        value = value.strip().strip('"')
        if key == "num_ctx" and value.isascii() and value.isdigit() and int(value) > 0:
            out["num_ctx"] = int(value)
    info = data.get("model_info")
    if isinstance(info, dict):
        n = info.get(f"{info.get('general.architecture')}.context_length")
        if type(n) is int and n > 0:
            out["max"] = n
    return out


def thinking_info(data: object) -> dict | None:
    """Livelli di ragionamento dichiarati da /api/show nel campo `thinking`.

    {"levels": [nomi, nell'ordine di Ollama], "default": nome o "",
    "can_stop": il modello accetta di non ragionare}. None se il campo manca
    (Ollama o modelli che non lo dichiarano) o non ha valori validi. «none» e
    «off» sono un altro nome di `false`, non un livello da scegliere. I nomi
    lunghissimi o con caratteri di controllo si ignorano: vengono dal server.
    """
    info = data.get("thinking") if isinstance(data, dict) else None
    values = info.get("values") if isinstance(info, dict) else None
    if not isinstance(values, list):
        return None
    names = [v for v in values if isinstance(v, str) and v.strip()
             and v.isprintable() and len(v) <= _MAX_LEVEL_NAME]
    if not names and not any(isinstance(v, bool) for v in values):
        return None
    levels = list(dict.fromkeys(v for v in names if v not in _THINK_OFF))
    default = info.get("default")
    return {
        "levels": levels,
        "default": default if isinstance(default, str) and default in levels else "",
        "can_stop": any(v is False for v in values) or any(v in _THINK_OFF for v in names),
    }


class CapsWorker(QThread):
    """POST /api/show per ogni modello, uno dopo l'altro: le loro capacità.

    `ready` porta {nome: [capacità]}, {nome: thinking_info} e {nome: context_info} con le sole
    risposte riuscite; un modello che fallisce si richiede al prossimo
    ricaricamento dell'elenco.
    """

    ready = Signal(object, object, object)

    def __init__(self, host: str, names: list[str], parent=None):
        super().__init__(parent)
        self._host = host
        self._names = list(names)
        self._resp = None
        self._stopped = False

    def stop(self) -> None:
        self._stopped = True
        abort_response(self._resp)

    def run(self) -> None:
        out: dict[str, list[str]] = {}
        thinking: dict[str, dict | None] = {}
        contexts: dict[str, dict] = {}
        for name in self._names:
            if self._stopped:
                return
            try:
                self._resp = _open(self._host, "/api/show", {"model": name}, timeout=8)
                data = json.loads(self._resp.read().decode("utf-8"))
            except Exception:
                continue
            finally:
                resp, self._resp = self._resp, None
                if resp is not None:
                    try:
                        resp.close()
                    except Exception:
                        pass
            caps = data.get("capabilities") if isinstance(data, dict) else None
            out[name] = [c for c in caps if isinstance(c, str)] if isinstance(caps, list) else []
            thinking[name] = thinking_info(data)
            contexts[name] = context_info(data)
        if not self._stopped:
            self.ready.emit(out, thinking, contexts)


def _loaded(host: str) -> list[dict]:
    """Modelli caricati su un server (/api/ps): [{"name", "size"}] con la
    memoria della GPU in byte, 0 se il server non la dice.

    Ollama mette `size_vram` a 0 quando il modello sta tutto nella RAM: non
    occupa la GPU e non conta. Il gateway di Colibrì scrive sempre 0.
    """
    with _open(host, "/api/version", timeout=2) as r:
        colibri = is_colibri(str(json.loads(r.read()).get("version") or ""))
    with _open(host, "/api/ps", timeout=2) as r:
        models = json.loads(r.read()).get("models")
    out = []
    for m in models if isinstance(models, list) else []:
        name = (m.get("name") or m.get("model")) if isinstance(m, dict) else None
        if not isinstance(name, str) or not name:
            continue
        size = m.get("size_vram")
        size = size if isinstance(size, int) and not isinstance(size, bool) else None
        if size == 0 and not colibri:
            continue
        out.append({"name": name, "size": size or 0})
    return out


class GpuCheckWorker(QThread):
    """Altri server di questo computer con un modello caricato.

    `ready` porta [{"name", "host", "models"}] dei soli `rivals` che ne hanno;
    vuoto se `model` è già caricato sul server in uso (il posto ce l'ha) o se
    non risponde nessuno: un controllo fallito non deve fermare l'invio.
    """

    ready = Signal(object)

    def __init__(self, host: str, model: str, rivals: list[dict], parent=None):
        super().__init__(parent)
        self._host, self._model, self._rivals = host, model, list(rivals)
        self._stopped = False

    def stop(self) -> None:
        self._stopped = True      # le richieste durano al più pochi secondi

    def run(self) -> None:
        out: list[dict] = []
        try:
            names = {m["name"] for m in _loaded(self._host)}
        except Exception:
            names = set()
        if not names & {self._model, self._model + ":latest"}:
            for e in self._rivals:
                if self._stopped:
                    return
                try:
                    models = _loaded(e["host"])
                except Exception:
                    continue      # spento, o non risponde
                if models:
                    out.append({"name": e["name"], "host": e["host"], "models": models})
        if not self._stopped:
            self.ready.emit(out)


class GpuFreeWorker(QThread):
    """Scarica dalla GPU i modelli indicati (`GpuCheckWorker.ready`) con
    `keep_alive: 0`, e aspetta che siano usciti. `ready(False)` se qualcuno è
    ancora lì: di solito sta rispondendo a un altro programma."""

    ready = Signal(bool)
    WAIT = 20.0

    def __init__(self, busy: list[dict], parent=None):
        super().__init__(parent)
        self._busy = busy
        self._stopped = False

    def stop(self) -> None:
        self._stopped = True

    def run(self) -> None:
        ok = True
        for s in self._busy:
            for m in s["models"]:
                try:
                    with _open(s["host"], "/api/generate",
                               {"model": m["name"], "keep_alive": 0, "stream": False},
                               timeout=self.WAIT) as r:
                        r.read()
                except Exception:
                    pass      # decide /api/ps qui sotto
        deadline = time.monotonic() + self.WAIT
        for s in self._busy:
            gone = {m["name"] for m in s["models"]}
            while not self._stopped:
                try:
                    left = {m["name"] for m in _loaded(s["host"])} & gone
                except Exception:
                    left = set()      # spento nel frattempo: la GPU è libera
                if not left:
                    break
                if time.monotonic() > deadline:
                    ok = False
                    break
                time.sleep(0.3)
        if not self._stopped:
            self.ready.emit(ok)


def format_stats(done: dict) -> str | None:
    """Riepilogo leggibile dal payload finale di /api/chat."""
    if not isinstance(done, dict):
        return None
    ev = done.get("eval_count")
    if not ev:
        return None
    parts = [f"{ev} token"]
    ed = done.get("eval_duration")
    if ed:
        parts.append(f"{ev / (ed / 1e9):.1f} tok/s")
    td = done.get("total_duration")
    if td:
        parts.append(f"{td / 1e9:.1f} s")
    return " · ".join(parts)
