"""Test dell'avviso su Telegram delle attività: finto Ollama e finto Telegram.

Uso:  python3 tests/task_report_test.py   (nessuna rete, nessun Ollama)
"""
import json
import os
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

os.environ["OLLADESK_LANG"] = "it"
os.environ["OLLADESK_TEST"] = "1"
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="olladesk_report_config_")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtCore import QCoreApplication, QEventLoop, QTimer  # noqa: E402

from fake_ollama import FakeOllama  # noqa: E402
from olladesk import config, secrets_store, task_report, task_text, telegram  # noqa: E402
from olladesk.engine import ChatEngine  # noqa: E402
from olladesk.ollama_client import shutdown_workers  # noqa: E402
from olladesk.task_report import TaskReporter  # noqa: E402
from olladesk.task_runner import TaskRunner  # noqa: E402
from olladesk.workers import WorkerRegistry  # noqa: E402

slot_errors = []


def _hook(*exc):
    slot_errors.append(exc)
    sys.__excepthook__(*exc)


sys.excepthook = _hook
app = QCoreApplication([])
TOKEN = "123456789:" + "Segreto_" * 4


def wait_until(pred, ms=5000):
    deadline = time.monotonic() + ms / 1000
    while not pred() and time.monotonic() < deadline:
        loop = QEventLoop()
        QTimer.singleShot(10, loop.quit)
        loop.exec()
    return pred()


# --------------------------------------------------------- 1. che cosa si copre

for secret in ("1.234,56 €", "€ 45", "1200 euro", "EUR 30", "12,50", "15k euro", "$1,200.50",
               "IT60 X054 2811 1010 0000 0123 456", "it60x0542811101000000123456",
               "mario.rossi@example.com", "/home/tizio/Documenti/x.pdf", "~/a/b", "C:\\Dati\\a",
               "bolletta_enel.pdf", "+39 333 1234567", "4111 1111 1111 1111",
               "https://banca.it/c?t=1", "RSSMRA80A01H501U",
               # revisione della 0.12 (P10): minuscolo con spazi, percorsi con spazi, niente https
               "it60 x054 2811 1010 0000 0123 456", "/home/tizio/Fatture 2026/Rossi Mario/f.pdf",
               "Fatture/Rossi Mario 2026.pdf", "Fattura Rossi Mario.pdf", "«bolletta di mario rossi.pdf»",
               "C:\\Users\\Mario Rossi\\a.txt", "banca.example.com/login?x=1", "banca.it", "bit.ly/abc123"):
    out = telegram.mask(f"vedi {secret} subito")
    assert out == "vedi […] subito", (secret, out)
for fine in ("5 mail lette, 2 da controllare", "il 31/12/2026 alle 08:00", "2026-12-31 08:30",
             "riunione alle 10:30", "entro il 15 e/o il 20", "12 mail e 3 file nel 2027"):
    assert telegram.mask(fine) == fine, telegram.mask(fine)
assert telegram.mask("in Fatture Rossi 2026.", ["Fatture Rossi 2026"]) == "in […]."
assert task_report.clean("<think>boh</think>\n\n**Fatto**\n\n- `ok`", []) == "Fatto\n- ok"
assert len(task_report.clean("parola " * 900, [])) <= task_report.MAX_REPORT


# --------------------------------------------------------------- 2. l'invio

class Handler(BaseHTTPRequestHandler):
    seen: list = []
    status, extra = 200, {}

    def log_message(self, *_a):
        pass

    def do_GET(self):  # noqa: N802
        Handler.seen.append(("GET", self.path, None))
        self.send_error(404)

    def do_POST(self):  # noqa: N802
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        Handler.seen.append(("POST", self.path, body))
        data = json.dumps({"ok": Handler.status == 200}).encode()
        self.send_response(Handler.status)
        for k, v in Handler.extra.items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


assert telegram.send(TOKEN, "42", "x") == "network"      # nei test mai al Telegram vero
server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
ROOT = f"http://127.0.0.1:{server.server_port}"
telegram.API_ROOT = ROOT

assert telegram.send(TOKEN, "42", "ciao") == ""
method, path, body = Handler.seen.pop()
assert (method, path) == ("POST", f"/bot{TOKEN}/sendMessage")
assert body["chat_id"] == "42" and body["text"] == "ciao" and "parse_mode" not in body
for status, code in ((401, "token"), (404, "token"), (400, "chat"), (403, "chat"), (429, "limit"),
                     (500, "server")):
    Handler.status = status
    assert telegram.send(TOKEN, "42", "x") == code, status
    assert telegram.explain(code) and TOKEN not in telegram.explain(code)
# un reindirizzamento non si segue: il testo va solo a Telegram
Handler.status, Handler.extra = 302, {"Location": ROOT + "/altrove"}
Handler.seen.clear()
assert telegram.send(TOKEN, "42", "x") == "server" and len(Handler.seen) == 1
Handler.status, Handler.extra = 200, {}
Handler.seen.clear()
assert telegram.send("a/../b", "42", "x") == "token" and telegram.send(TOKEN, "a b", "x") == "chat"
assert not Handler.seen
telegram.API_ROOT = "http://127.0.0.1:9"
assert telegram.send(TOKEN, "42", "x") == "network"
telegram.API_ROOT = ROOT

# ------------------------------------------------------------ 3. dall'attività

fake = FakeOllama()
fake.capabilities = ["completion", "tools"]
settings = config.load_settings()
settings.update(host=fake.host, stream=True, system_prompt="", telegram_chat="42")
engine = ChatEngine(settings)
engine.check_server()
assert wait_until(lambda: engine.model_caps("finto") is not None)
runner = TaskRunner(engine)
workers = WorkerRegistry()
reporter = TaskReporter(runner, workers)
token = [TOKEN]
secrets_store.load_telegram_token = lambda: token[0]
WHEN = {"kind": "daily", "time": "08:00"}
SECRET = "- Pagati 99,50 € a mario@example.com, file /home/tizio/segreto.pdf\n- Due cose da controllare"


class FakeChat(task_report.ChatWorker):
    """Il resoconto lo scrive questo, la risposta dell'attività il finto Ollama."""
    payloads: list = []
    text, fail, hang = SECRET, False, False

    def __init__(self, host, payload, parent=None):
        super().__init__(host, payload, parent)
        FakeChat.payloads.append(payload)

    def run(self):
        if FakeChat.hang:
            return
        if FakeChat.fail:
            self.failed.emit("timeout su /home/tizio")
            return
        self.chunk.emit(FakeChat.text)
        self.done.emit({"done": True})


task_report.ChatWorker = FakeChat


def run(prompt="ciao", **more):
    Handler.seen.clear()
    FakeChat.payloads.clear()
    tid = runner.add("Mattino", prompt, WHEN, model=more.pop("model", "finto"),
                     **{"telegram": True, **more})
    assert runner.run_now(tid)
    assert wait_until(lambda: runner.task(tid)["result"].get("outcome") not in (None, "running"))
    return tid


def reported(tid):
    assert wait_until(lambda: "telegram" in runner.task(tid)["result"]), runner.task(tid)
    return runner.task(tid)["result"]["telegram"]


tid = run()
assert reported(tid) == "sent" and len(Handler.seen) == 1
text = Handler.seen[0][2]["text"]
assert text.startswith("Mattino\n") and "✓ riuscita" in text and "Due cose da controllare" in text
for bad in ("99,50", "mario@", "/home", "segreto.pdf", "Ciao, "):
    assert bad not in text, text
p = FakeChat.payloads[0]
assert "tools" not in p and p["think"] is False and "Ciao, " in p["messages"][1]["content"]
# il testo uscito resta nella chat, ma il modello non lo riceve mai
chat = engine.chat(runner.task(tid)["chat"])
assert wait_until(lambda: chat["messages"][-1].get("notice", "").endswith(text))
assert config.load_chat(chat["id"])["messages"][-1]["notice"].endswith(text)
fake.payloads.clear()
engine.send(chat["id"], "e poi?", "finto")
assert wait_until(lambda: not engine.busy()) and fake.payloads
assert "Mandato su Telegram" not in json.dumps(fake.payloads, ensure_ascii=False)
assert "Avviso mandato su Telegram." in task_text.details(runner.task(tid)["result"], time.time())
assert "Telegram" not in task_text.notification({"outcome": "done"}, 1.0)

# il modello non risponde, o scrive niente: solo la testata
for attr, value in (("fail", True), ("text", "  ")):
    old = getattr(FakeChat, attr)
    setattr(FakeChat, attr, value)
    tid = run()
    assert reported(tid) == "sent"
    text = Handler.seen[0][2]["text"]
    assert text.endswith("La risposta è in OllaDesk.") and "/home" not in text
    setattr(FakeChat, attr, old)
# non finisce mai: vale il tempo massimo
FakeChat.hang, task_report.REPORT_MS = True, 200
tid = run()
assert reported(tid) == "sent" and Handler.seen[0][2]["text"].endswith("La risposta è in OllaDesk.")
FakeChat.hang, task_report.REPORT_MS = False, 300_000

# non partita: niente resoconto, solo il motivo; i percorsi mancanti si contano
tid = run(paths=["/home/tizio/Non C'è"])
assert reported(tid) == "sent" and not FakeChat.payloads
text = Handler.seen[0][2]["text"]
assert "✗ non riuscita" in text and "cartelle" in text and "tizio" not in text
# errore del server dei modelli: il dettaglio non esce
result = {"outcome": "failed", "reason": "error", "error": "boom /home/tizio", "started": 1.0, "ended": 2.0}
text = task_report.head(runner.task(tid), {**result, "missing": ["Fatture"], "errors": 2}, {"mail": 3}, 9.0)
assert "boom" not in text and "Fatture" not in text and "Mail aperte: 3" in text
# conteggi: le chiamate fallite e lo stesso file a pezzi non contano due volte
calls = [{"name": "read_file", "arguments": {"path": "a", "start": n}, "result": "x"} for n in (1, 2)]
calls += [{"name": "read_mail", "arguments": {"uid": "7"}, "result": "x"},
          {"name": "read_mail", "arguments": {"uid": "8"}, "result": "x", "error": True}]
assert task_report.counts({"tool_rounds": [{"calls": calls}]}) == {"mail": 1, "files": 1}
# la stessa mail con e senza la cartella è una; due cartelle sono due mail (revisione, N2)
calls = [{"name": "read_mail", "arguments": a, "result": "x"} for a in (
    {"uid": 1}, {"uid": "1", "folder": "INBOX"}, {"uid": "2", "folder": "A"}, {"uid": "2", "folder": "B"})]
assert task_report.counts({"tool_rounds": [{"calls": calls}]}) == {"mail": 3}

# B5: il server cambiato durante l'attività non riceve la risposta
other = FakeOllama()
seen_hosts = []
real_init = FakeChat.__init__
FakeChat.__init__ = lambda self, host, payload, parent=None: (
    seen_hosts.append(host), real_init(self, host, payload, parent))[1]
fake.release.clear()
tid = runner.add("Mattino", "lento", WHEN, model="finto", telegram=True)
assert runner.run_now(tid) and wait_until(lambda: runner.task(tid)["result"].get("outcome") == "running")
engine.set_settings({**settings, "host": other.host})
# né la richiesta e il modello scritti intanto (seconda revisione, 5)
FakeChat.payloads.clear()
runner.update(tid, prompt="RICHIESTA-SUCCESSIVA", model="finto-due", name="Nuovo nome")
Handler.seen.clear()
fake.release.set()
assert reported(tid) == "sent" and seen_hosts == [fake.host] and not other.payloads
asked = FakeChat.payloads[-1]
assert asked["model"] == "finto" and "lento" in asked["messages"][-1]["content"] \
    and "SUCCESSIVA" not in asked["messages"][-1]["content"], asked
assert Handler.seen[-1][2]["text"].startswith("Mattino\n"), Handler.seen[-1]
FakeChat.payloads.clear()
Handler.seen.clear()
FakeChat.__init__ = real_init
engine.set_settings(settings)
engine.check_server()
assert wait_until(lambda: engine.online() and engine.model_caps("finto") is not None)
other.close()

# non chiesto, fermata, o si riprova tra poco: niente
tid = run(telegram=False)
runner.update(tid, telegram=True)
runner.finished.emit(tid, {"outcome": "stopped"})
runner.finished.emit(tid, {"outcome": "failed", "reason": "offline", "retry": 9.0})
wait_until(lambda: False, 200)
assert not Handler.seen and not FakeChat.payloads

# invio non riuscito: l'attività resta riuscita, il motivo si legge, il token no
Handler.status = 401
tid = run()
assert reported(tid) == "token"
r = runner.task(tid)["result"]
assert r["outcome"] == "done" and "token del bot" in task_text.details(r, time.time())
assert not engine.chat(runner.task(tid)["chat"])["messages"][-1].get("notice")
Handler.status = 200
token[0] = ""
tid = run()
assert reported(tid) == "keyring" and not Handler.seen
for folder, _dirs, files in os.walk(config.config_dir()):
    for name in files:
        with open(os.path.join(folder, name), encoding="utf-8", errors="replace") as f:
            assert TOKEN not in f.read(), name

runner.stop()
reporter.stop()
shutdown_workers(workers.all() + engine.shutdown())
server.shutdown()
assert not slot_errors, slot_errors
print("OK: avvisi su Telegram")
