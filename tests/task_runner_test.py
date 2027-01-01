"""Test delle attività programmate: finto Ollama e orologio a mano.

Sola lettura, contesto separato dalla chat, coda, orari saltati, nuovo
tentativo, motivi per cui un'attività non parte, arresto a metà.

Uso:  python3 tests/task_runner_test.py   (nessuna rete, nessun Ollama)
"""
import datetime
import json
import os
import sys
import tempfile
import time

os.environ["OLLADESK_LANG"] = "it"
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="olladesk_tasks_config_")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtCore import QCoreApplication, QEventLoop, QTimer  # noqa: E402

from fake_ollama import FakeOllama  # noqa: E402
from olladesk import (calendar_account, companion, config, mail_account, schedule,  # noqa: E402
                      task_runner, tools, web_search)
from olladesk.engine import ChatEngine  # noqa: E402
from olladesk import secrets_store, task_text, tools  # noqa: E402
from olladesk.ollama_client import shutdown_workers  # noqa: E402
from olladesk.task_runner import TaskRunner  # noqa: E402

slot_errors = []


def _hook(*exc):
    slot_errors.append(exc)
    sys.__excepthook__(*exc)       # anche gli assert del test passano di qui


sys.excepthook = _hook
app = QCoreApplication([])
fake = FakeOllama()
fake.capabilities = ["completion", "tools"]


def wait_until(pred, ms=5000):
    deadline = time.monotonic() + ms / 1000
    while not pred() and time.monotonic() < deadline:
        loop = QEventLoop()
        QTimer.singleShot(10, loop.quit)
        loop.exec()
    return pred()


settings = config.load_settings()
settings.update(host=fake.host, stream=True, system_prompt="", history_limit=20)
engine = ChatEngine(settings)
engine.check_server()
assert wait_until(lambda: engine.model_caps("finto") is not None)

clock = [datetime.datetime(2027, 1, 10, 7, 0).timestamp()]
START = clock[0]
HOUR, DAY = 3600, 86400
runner = TaskRunner(engine, clock=lambda: clock[0])
done: list[tuple[str, dict]] = []
runner.finished.connect(lambda tid, r: done.append((tid, r)))
notes: list[str] = []
engine.notice.connect(lambda _c, t: notes.append(t))
DAILY = {"kind": "daily", "time": "08:00"}


def idle():
    return wait_until(lambda: not engine.busy())


def add(prompt="ciao", when=None, **more):
    tid = runner.add("Mattino", prompt, when or DAILY, model=more.pop("model", "finto"), **more)
    assert tid
    return tid


def clear():
    for t in runner.tasks():
        runner.remove(t["id"])
    done.clear()
    notes.clear()
    fake.payloads.clear()


def last_result(tid):
    # memoria e disco devono dire la stessa cosa
    saved = next(t for t in schedule.load() if t["id"] == tid)
    assert saved == runner.task(tid), (saved, runner.task(tid))
    return saved["result"]


# ------------------------------------------------- 1. parte all'ora giusta

tid = add()
runner.tick()
assert not engine.busy() and runner.next_run(tid) == START + HOUR
clock[0] = START + HOUR + 20
runner.tick()
assert engine.busy() and engine.running_task() == "Mattino" and runner.running_id() == tid
# segnata prima della fine: un arresto adesso non la ripete
saved = json.loads((config.config_dir() / "schedules.json").read_text())[0]
assert saved["last"] == START + HOUR and saved["result"]["outcome"] == "running"
assert idle() and engine.running_task() == ""
r = last_result(tid)
assert (r["outcome"], r["planned"], r["manual"]) == ("done", START + HOUR, False), r
assert [d[0] for d in done] == [tid]
chat = config.load_chat(runner.task(tid)["chat"])
assert chat["title"] == "Mattino" and chat["task"] == tid
assert [m["role"] for m in chat["messages"]] == ["user", "assistant"]
assert "notice" not in chat["messages"][-1]
assert "SCHEDULED TASK" in fake.payloads[-1]["messages"][0]["content"]
runner.tick()
assert not engine.busy()
print("1. orario ed esito OK")

# --------------------- 2. orari saltati: una volta, nella stessa chat, da sola

n = len(fake.payloads)
clock[0] = START + 4 * DAY
runner.tick()
assert idle()
runner.tick()
assert not engine.busy() and len(fake.payloads) == n + 1
again = config.load_chat(runner.task(tid)["chat"])
assert again["id"] == chat["id"] and len(again["messages"]) == 4
assert "2027-01-13 08:00" in again["messages"][-1]["notice"], again["messages"][-1]
# le risposte di prima non tornano al modello
assert [m["role"] for m in fake.payloads[-1]["messages"]] == ["system", "user"]
# scrivendo in quella chat la cronologia vale come sempre, senza la nota
engine.send(chat["id"], "e adesso?", "finto")
assert idle()
sent = fake.payloads[-1]["messages"]
assert len([m for m in sent if m["role"] == "user"]) == 3
assert not any("SCHEDULED TASK" in m["content"] for m in sent)
print("2. orari saltati e cronologia OK")

# ------------------------------------------------------- 3. sola lettura vera

clear()
base = tempfile.mkdtemp(prefix="olladesk_tasks_")
docs, other = os.path.join(base, "Documenti"), os.path.join(base, "Altro")
for d in (docs, other):
    os.makedirs(d)
open(os.path.join(docs, "a.txt"), "w").write("contenuto riservato della cartella che non deve mai uscire dal computer")
box = {"id": "mb1", "name": "Casa", "address": "a@example.org", "host": "imap.example.org"}
account = mail_account.account_from_entry(box, password="x")
assert account is not None
real = (mail_account.account_from_entry, mail_account.configured,
        calendar_account.configured, calendar_account.usable)
settings["mail_accounts"] = [box]
mail_account.account_from_entry = lambda e, password=None: account if e else None
mail_account.configured = calendar_account.configured = lambda _s: True
calendar_account.usable = lambda _s: ([("Casa", calendar_account.Account(
    url="https://dav.example.org/", username="a", password="x"))], [])
tid = add("riassumi", paths=[docs], mail=True, calendar=True, web=True)
assert runner.run_now(tid)
assert idle() and last_result(tid)["outcome"] == "done", last_result(tid)
offered = {t["function"]["name"] for t in fake.payloads[-1]["tools"]}
assert {"read_file", "search_mail", "list_events", "web_search"} <= offered, offered
forbidden = {"mark_mail_read", "save_mail_draft", "add_event", "delete_event", "run_command",
             "save_mail_attachment"} | tools.WRITE_TOOL_NAMES | tools.ACTION_TOOL_NAMES
assert not offered & (forbidden - {"start_mail_job"}), offered & forbidden
# l'utente alza il livello della chat e ci condivide altro: l'esecuzione dopo
# resta in sola lettura e non vede la cartella aggiunta
cid = runner.task(tid)["chat"]
engine.send(cid, "ciao", "finto", tools="full", web=False,
            attachments=[{"path": other, "name": "Altro/", "kind": "folder"}])
assert idle() and "run_command" in {t["function"]["name"] for t in fake.payloads[-1]["tools"]}
assert runner.run_now(tid) and idle()
assert {t["function"]["name"] for t in fake.payloads[-1]["tools"]} == offered
assert "Altro" not in json.dumps(fake.payloads[-1]["messages"], ensure_ascii=False)
kept = config.load_chat(cid)
assert kept["tools"] == "full" and len(kept["messages"]) == 6, (kept["tools"], len(kept["messages"]))
# una chiamata a uno strumento che scrive non fa niente, neanche se inventata
fake.script = [[{"name": "write_file", "arguments": {"path": "Documenti/b.txt", "content": "x"}},
                {"name": "add_event", "arguments": {"title": "x", "start": "2027-01-20"}}]]
assert runner.run_now(tid) and idle()
assert os.listdir(docs) == ["a.txt"] and last_result(tid)["errors"] == 2, last_result(tid)
# il periodo: date calcolate dall'orario previsto, limite vero della ricerca
from olladesk import mail  # noqa: E402

windows, real_search = [], mail.Mailbox.search
mail.Mailbox.search = lambda self, **_k: windows.append(self.window) or ("INBOX", [])
D = datetime.date
SEARCH = [[{"name": "search_mail", "arguments": {"query": "", "since": "2020-01-01"}}]]
assert runner.update(tid, period={"kind": "month"})
fake.script = [list(r) for r in SEARCH]
assert runner.run_now(tid) and idle()
assert windows == [(D(2026, 12, 1), D(2027, 1, 1))], windows
assert last_result(tid)["period"] == {"since": "2026-12-01", "before": "2027-01-01", "from": 0.0}
sent = fake.payloads[-1]["messages"]
assert "from 2026-12-01 to 2026-12-31, both included" in sent[0]["content"]
assert "searched only the period of this task, from 2026-12-01 to 2026-12-31" in sent[-1]["content"]
# dall'ultima riuscita: conta l'inizio di quella, non delle fallite
ok = runner.task(tid)["last_ok"]
assert ok == last_result(tid)["started"]
assert runner.update(tid, period={"kind": "last"})
clock[0] += 2 * DAY
runner.update(tid, model="tolto")
assert runner.run_now(tid) and idle()
wait_until(lambda: last_result(tid)["outcome"] == "failed")
assert last_result(tid)["reason"] == "model" and runner.task(tid)["last_ok"] == ok
# mai riuscita: il giorno del primo tentativo resta il primo del periodo (revisione, B2)
first = add("riassumi", mail=True, period={"kind": "last"}, model="tolto")
assert runner.run_now(first)
assert wait_until(lambda: last_result(first).get("outcome") == "failed")
since = runner.task(first)["open_since"]
clock[0] += 3 * DAY
runner.update(first, model="finto")
assert runner.run_now(first) and idle()
assert since and last_result(first)["period"]["since"] == since, runner.task(first)
clock[0] -= 3 * DAY
runner.remove(first)
windows.clear()
runner.update(tid, model="finto")
fake.script = [list(r) for r in SEARCH]
assert runner.run_now(tid) and idle()
assert windows[-1] == (datetime.datetime.fromtimestamp(ok).date(), None), windows
assert "The last successful run was on" in fake.payloads[-1]["messages"][0]["content"]
assert runner.task(tid)["last_ok"] == clock[0]
# più ricerche che in chat (prova dell'utente del 2026-12-31: 12 non bastavano)
seen, n, ctx = len(windows), tools.MAX_TASK_CALLS + 2, dict(engine._ctx_seen)
engine._ctx_seen["finto"] = 10 ** 6
found = [{"name": "search_mail", "arguments": {"query": f"parola{i}"}} for i in range(n)]
fake.script = [found[i:i + 6] for i in range(0, n, 6)]
assert runner.run_now(tid) and idle()
assert len(windows) - seen == tools.MAX_TASK_CALLS and last_result(tid)["errors"] == 2, last_result(tid)
assert "go on with the parts of the request" in fake.payloads[-1]["messages"][-1]["content"]
engine._ctx_seen.clear()
engine._ctx_seen.update(ctx)
# se poi scrive l'utente nella stessa chat, il limite non c'è
fake.script = [list(r) for r in SEARCH]
engine.send(cid, "cerca ancora", "finto", mail=True)
assert idle() and windows[-1] == (None, None), windows
mail.Mailbox.search = real_search
clock[0] -= 2 * DAY
runner.update(tid, period=None)
# spenti nell'attività: restano spenti anche se la chat li ha accesi
runner.update(tid, paths=[], mail=False, calendar=False, web=False)
assert runner.run_now(tid) and idle() and "tools" not in fake.payloads[-1]
print("3. sola lettura e accessi dell'attività OK")

# ------------------------------------------- 4. ricerche con testi letti

clear()
searched = []


class NoSearch:
    stopped = False

    def __init__(self, *_a):
        pass

    def find(self, query):
        searched.append(query)
        return [], ""


web_search.Searcher = NoSearch
leak = [[{"name": "read_file", "arguments": {"path": "Documenti/a.txt"}}],
        [{"name": "web_search", "arguments": {"query": "contenuto riservato della cartella che non deve mai uscire dal computer"}}]]
tid = add("cerca", paths=[docs], web=True)
fake.script = [list(r) for r in leak]
assert runner.run_now(tid) and idle()
assert not searched and last_result(tid)["blocked"] == 1, (searched, last_result(tid))
runner.update(tid, check_queries=False)
fake.script = [list(r) for r in leak]
assert runner.run_now(tid) and idle()
assert searched and "blocked" not in last_result(tid), last_result(tid)
print("4. controllo delle ricerche OK")

# ------------------------------------------------------------- 5. occupato

clear()
clock[0] = START + 10 * DAY
hourly = {"kind": "hours", "hours": 1, "date": "2027-01-20", "time": "07:30"}
tid = add(when=hourly, catch_up=False)
fake.release.clear()
engine.send(None, "lento", "finto")
assert wait_until(lambda: len(fake.payloads) == 1)
clock[0] += 30 * 60
runner.tick()
assert runner.waiting(tid) and runner.running_id() == ""
clock[0] += 2 * HOUR           # passano altri due orari: resta una volta in coda
runner.tick()
n = len(fake.payloads)
fake.release.set()
assert idle() and not runner.running_id()      # non scatta appena l'utente ha finito
clock[0] += 5 * 60             # in coda da prima: il recupero spento non la perde
runner.tick()
assert runner.running_id() == tid and idle()
runner.tick()
assert not engine.busy() and len(fake.payloads) == n + 1 and len(done) == 1
# dal telefono, mentre gira: il messaggio dice quale
fake.release.clear()
runner.update(tid, prompt="lento")
assert runner.run_now(tid) and not runner.run_now(tid)
status, text, _seq = companion.web_send(engine, companion.EventHub(engine), None, "ciao", "finto", True)
assert status == 409 and "«Mattino»" in text, text
# fermata dall'utente: è fermata, non fallita, e non si riprova
wait_until(lambda: engine.partial()[0] != "")
engine.stop()
fake.release.set()
assert last_result(tid)["outcome"] == "stopped" and not runner.waiting(tid)
# sospesa mentre aspetta: esce dalla coda
engine.send(None, "ciao", "finto")
clock[0] += 55 * 60       # 10:30: con il recupero spento conta il minuto
runner.tick()
assert runner.waiting(tid) and runner.update(tid, enabled=False) and not runner.waiting(tid)
assert idle()
print("5. coda, stop e telefono OK")

# ---------------------------------------------- 6. perché non parte

clear()
for reason, more in (("model", {"model": "sparito:1b"}), ("model", {"model": ""}),
                     ("paths", {"paths": [os.path.join(base, "sparita")]}),
                     ("mail", {"mail": True, "mail_account": "tolta"})):
    tid = add(**more)
    runner.run_now(tid)
    assert wait_until(lambda: engine._models_worker is None)
    runner.tick()
    r = last_result(tid)
    assert (r["outcome"], r.get("reason")) == ("failed", reason), (reason, r)
    assert not engine.busy() and not fake.payloads and runner.task(tid)["chat"] == ""
    clear()
calendar_account.configured = lambda _s: False
tid = add(calendar=True)
runner.run_now(tid)
assert last_result(tid)["reason"] == "calendar"
# portachiavi chiuso: a mano lo dice, all'orario riprova una volta
clear()
secrets_store._refused, real_rescan = True, secrets_store.rescan
secrets_store.rescan = lambda: None
tid = add(calendar=True)
runner.run_now(tid)
assert last_result(tid)["reason"] == "locked" and not last_result(tid)["retry"]
assert "portachiavi" in task_text.reason(last_result(tid))
runner._queue[tid] = {"planned": clock[0], "manual": False, "since": clock[0], "not_before": 0,
                      "attempt": 1, "refreshed": False}
runner.tick()
assert last_result(tid)["retry"] and runner.waiting(tid) and not engine.busy()
clock[0] = last_result(tid)["retry"] + 1
runner.tick()
assert last_result(tid)["reason"] == "locked" and not last_result(tid)["retry"]
secrets_store._refused, secrets_store.rescan = False, real_rescan
clear()
fake.model_caps["finto-due"] = ["completion"]
engine._caps.clear()
engine.refresh_models()
assert wait_until(lambda: engine.model_caps("finto-due") is not None)
tid = add(mail=True, model="finto-due")
runner.run_now(tid)
assert last_result(tid)["reason"] == "tools"
# una cartella manca ma l'altra c'è: parte e lo dice
tid = add(paths=[docs, os.path.join(base, "sparita")])
assert runner.run_now(tid) and idle() and last_result(tid)["missing"] == ["sparita"]
# modello scaricato fuori da OllaDesk: l'elenco si rilegge prima di arrendersi
fake.models.append("nuovo")
tid = add(model="nuovo")
runner.run_now(tid)
assert not engine.busy() and wait_until(lambda: engine.model_caps("nuovo") is not None)
runner.tick()
assert idle() and last_result(tid)["outcome"] == "done"
# risposta vuota, errore del server
tid = add("pieno")
fake.capabilities = ["completion", "tools"]
fake.only_think = 2        # anche la richiesta ripetuta
assert runner.run_now(tid) and idle() and not fake.only_think
assert last_result(tid)["reason"] == "empty" and last_result(tid)["notice"]
runner.update(tid, prompt="errore")
assert runner.run_now(tid) and idle()
r = last_result(tid)
assert r["reason"] == "error" and "modello esploso" in r["error"] and not r["retry"], r
# richiesta che non si prepara: il perché resta nell'esito
real_build = engine._build_messages
engine._build_messages = lambda _c: 1 / 0
assert runner.run_now(tid)
engine._build_messages = real_build
assert not engine.busy() and "ZeroDivisionError" in last_result(tid)["error"], last_result(tid)
print("6. motivi OK")

# ------------------------------------ 7. server spento: una volta dopo 10 minuti

clear()
clock[0] = START + 20 * DAY
tid = add()
due = START + 20 * DAY + HOUR
engine._online = False
clock[0] = due
runner.tick()
r = last_result(tid)
assert (r["reason"], r["retry"]) == ("offline", due + 600) and runner.waiting(tid), r
clock[0] = due + 590
runner.tick()
assert len(done) == 1
clock[0] = due + 610
runner.tick()
assert last_result(tid)["retry"] == 0 and not runner.waiting(tid) and len(done) == 2
clock[0] = due + 2 * HOUR
runner.tick()
assert len(done) == 2                       # poi l'orario successivo
engine._online = True
clock[0] = due + DAY
runner.tick()
assert idle() and last_result(tid)["outcome"] == "done"
# muore a risposta iniziata: stesso nuovo tentativo, e stavolta riesce
real_host, dead = settings["host"], "http://127.0.0.1:9"
clock[0] = due + 2 * DAY
settings["host"] = dead
runner.tick()
assert idle() and last_result(tid)["reason"] == "offline" and runner.waiting(tid)
settings["host"] = real_host
engine._online = True
clock[0] += 601
runner.tick()
assert idle() and last_result(tid)["outcome"] == "done" and not runner.waiting(tid)
print("7. server spento e nuovo tentativo OK")

# -------------------------------- 7b. scrittura nelle cartelle scelte (F2, F4b)

clear()
clock[0] = START + 30 * DAY
log = os.path.join(docs, "diario.md")
open(log, "w").write("prima riga del diario\nseconda riga del diario\n")


def write(path, content):
    return [{"name": "write_file", "arguments": {"path": path, "content": content}}]


mail_account.account_from_entry = lambda e, password=None: account if e else None
mail_account.configured = calendar_account.configured = lambda _s: True
calendar_account.usable = lambda _s: ([("Casa", calendar_account.Account(
    url="https://dav.example.org/", username="a", password="x"))], [])
settings["mail_accounts"] = [box]
tid = add("aggiorna", paths=[docs], write=True, mail=True, calendar=True)
FULL = "prima riga del diario\nseconda riga del diario\nterza\n"
fake.script = [write("Documenti/diario.md", "tutto nuovo di zecca\n"), write("Documenti/diario.md", FULL),
               write("Altro/x.md", "x")]
assert runner.run_now(tid) and idle()
r = last_result(tid)
assert r["outcome"] == "done" and r["wrote"] == {"changed": 1, "copies": 1}, r
# fermata una volta e poi riuscita; fuori dalle cartelle scelte è un errore
assert "held" not in r and r["errors"] == 1 and not os.path.exists(os.path.join(other, "x.md")), r
assert open(log).read() == FULL
names = {t["function"]["name"] for t in fake.payloads[-1]["tools"]}
assert {"write_file", "edit_spreadsheet", "save_mail_attachment"} <= names, names
assert not names & {"mark_mail_read", "save_mail_draft", "add_event", "delete_event", "run_command",
                    "move_file", "delete_file"}, names
system = fake.payloads[-1]["messages"][0]["content"]
assert "nobody approves" in system and "can only READ" not in system
assert "approves every change" not in system, system
cid = runner.task(tid)["chat"]
msgs = config.load_chat(cid)["messages"]
assert "File cambiati: Documenti/diario.md" in msgs[-1]["notice"], msgs[-1]
assert "undo" in msgs[-2]
# i permessi (F9): solo i loro strumenti, anche senza poter scrivere file
for more, want in (({"allow": ["move"]}, {"move_file"}), ({"allow": ["draft", "event"]},
                                                          {"save_mail_draft", "add_event"}),
                   ({"allow": ["draft"], "write": False}, {"save_mail_draft"})):
    t2 = add("permessi", paths=[docs], **{"write": True, "mail": True, "calendar": True, **more})
    assert runner.run_now(t2) and idle() and last_result(t2)["outcome"] == "done", last_result(t2)
    got = {t["function"]["name"] for t in fake.payloads[-1]["tools"]}
    assert got & {"mark_mail_read", "save_mail_draft", "add_event", "delete_event", "run_command",
                  "move_file", "delete_file"} == want, got
    text = fake.payloads[-1]["messages"][0]["content"]
    assert "can only READ" not in text and (", save drafts" in text) is ("save_mail_draft" not in want), text
    runner.remove(t2)
# si annulla dalla chat come una modifica confermata a mano, e le mail di
# quell'esecuzione tornano da trattare
from olladesk import task_mails  # noqa: E402

planned = next(m for m in reversed(msgs) if m["role"] == "user")["task"]["planned"]
task_mails._save(tid, {
    "sua": {"state": "done", "run": planned, "sheets": ["Documenti/diario.md"]},
    "altra": {"state": "done", "run": planned - 1, "sheets": ["Documenti/diario.md"]}})
assert runner.handled(tid) == (2, 0)
assert engine.undo_answer(cid, len(msgs) - 2)["failed"] == []
assert list(task_mails._load(tid)) == ["altra"]
assert runner.restart(tid) and runner.handled(tid) == (0, 0)
assert open(log).read() == "prima riga del diario\nseconda riga del diario\n"
# tolto il permesso: sola lettura, anche se la chat è nata con la scrittura
runner.update(tid, write=False)
assert runner.run_now(tid) and idle()
assert "write_file" not in {t["function"]["name"] for t in fake.payloads[-1]["tools"]}
assert "can only READ" in fake.payloads[-1]["messages"][0]["content"]
# il server muore dopo una scrittura: il nuovo tentativo sa che cosa c'è già
from olladesk import task_writes  # noqa: E402

runner.update(tid, write=True)
real_done = task_writes.TaskWrites.done


def done_and_dead(self, *a):
    real_done(self, *a)
    engine._turn_host = dead


task_writes.TaskWrites.done = done_and_dead
fake.script = [write("Documenti/nuovo.md", "fatto\n")]
clock[0] += DAY + HOUR
runner.tick()
assert idle()
task_writes.TaskWrites.done = real_done
r = last_result(tid)
assert r["reason"] == "offline" and r["wrote"]["created"] == 1 and runner.waiting(tid), r
settings["host"] = real_host
engine._turn_host = ""
assert wait_until(lambda: engine.model_caps("finto") is not None and engine._status_worker is None)
engine._online = True
clock[0] += 601
# l'elenco dei modelli può essere ancora in arrivo: allora parte al controllo dopo
assert wait_until(lambda: runner.tick() or not runner.waiting(tid))
assert idle() and last_result(tid)["outcome"] == "done", last_result(tid)
system = fake.payloads[-1]["messages"][0]["content"]
assert "SECOND ATTEMPT" in system and "Documenti/nuovo.md" in system
assert "wrote" not in last_result(tid)
# contesto finito prima del lavoro: non vale come riuscita, il periodo si riprende
ok, ctx = runner.task(tid)["last_ok"], dict(engine._ctx_seen)
clock[0] += HOUR
engine._ctx_seen["finto"] = 2048
fake.script = [write("Documenti/meta.md", "x\n")]
assert runner.run_now(tid) and idle()
r = last_result(tid)
assert r["outcome"] == "done" and r["cut"] and runner.task(tid)["last_ok"] == ok, r
engine._ctx_seen.clear()
engine._ctx_seen.update(ctx)
assert runner.run_now(tid) and idle()
assert "cut" not in last_result(tid) and runner.task(tid)["last_ok"] == clock[0], last_result(tid)
# un lavoro sulle mail lasciato a metà non vale come riuscita (revisione della 0.12)
from olladesk import mail_jobs  # noqa: E402

ok = runner.task(tid)["last_ok"]
clock[0] += HOUR
unfinished, mail_jobs.MailJob.unfinished = mail_jobs.MailJob.unfinished, property(lambda _s: True)
assert runner.run_now(tid) and idle()
mail_jobs.MailJob.unfinished = unfinished
r = last_result(tid)
assert r["cut"] == "mails" and runner.task(tid)["last_ok"] == ok and "restano delle mail" in task_text.outcome(r), r
# il disco non accetta l'esito finale: si dice (C1)
saves, real_save = [], schedule.save
schedule.save = lambda t: (saves.append(1), len(saves) == 1 and real_save(t))[1]
assert runner.run_now(tid) and idle()
schedule.save = real_save
assert done[-1][1]["unsaved"] and "spazio libero" in task_text.details(done[-1][1], clock[0])
assert runner.run_now(tid) and idle() and "unsaved" not in last_result(tid)
# giri finiti: più che in chat, e l'esito non dice «riuscita»
ok = runner.task(tid)["last_ok"]
clock[0] += HOUR
start = len(fake.payloads)
engine._ctx_seen["finto"] = 10 ** 6
fake.script = [write(f"Documenti/giro{i}.md", "x\n") for i in range(tools.MAX_TASK_ROUNDS + 3)]
assert runner.run_now(tid) and idle()
fake.script = []
r = last_result(tid)
assert r["cut"] == "rounds" and r["wrote"]["created"] == tools.MAX_TASK_ROUNDS > tools.MAX_WRITE_ROUNDS, r
assert runner.task(tid)["last_ok"] == ok and "limite di strumenti" in task_text.outcome(r)
assert "spazio" not in task_text.details(r, clock[0]) and "giri di strumenti" in task_text.details(r, clock[0])
notes = [p["messages"][-1]["content"] for p in fake.payloads[start + 1:]]
assert "Stop searching" not in notes[10] and "only 6 left. Stop searching" in notes[tools.MAX_TASK_ROUNDS - 7]
(mail_account.account_from_entry, mail_account.configured,
 calendar_account.configured, calendar_account.usable) = real
print("7b. scrittura nelle cartelle scelte OK")

# ----------------------------------- 8. arresto a metà, disco pieno, chat eliminata

clear()
clock[0] = START + 40 * DAY
tid = add()
clock[0] += HOUR
real_save = schedule.save
schedule.save = lambda _t: False
runner.tick()
schedule.save = real_save
assert not engine.busy() and not fake.payloads and done[-1][1]["reason"] == "save"
clock[0] += task_runner.RETRY_SECONDS + 1
runner.tick()
assert engine.busy()
copy = (config.config_dir() / "schedules.json").read_text()      # come dopo un kill
assert idle()
(config.config_dir() / "schedules.json").write_text(copy)
reborn = TaskRunner(engine, clock=lambda: clock[0])
assert reborn.task(tid)["result"]["outcome"] == "interrupted"
reborn.tick()
assert not engine.busy()
reborn.stop()
engine.delete_chat(runner.task(tid)["chat"])
old = runner.task(tid)["chat"]
assert runner.run_now(tid) and idle()
assert runner.task(tid)["chat"] != old and len(config.load_chat(runner.task(tid)["chat"])["messages"]) == 2
# eliminata mentre gira: finisce senza tornare nell'elenco
assert runner.run_now(tid) and runner.remove(tid) and idle()
assert runner.tasks() == [] == schedule.load()
print("8. arresto, disco pieno e chat eliminata OK")

# --------------------- 9. la posta rifiuta, il modello scrive male una chiamata

import imaplib  # noqa: E402
from email.message import EmailMessage  # noqa: E402

from fake_imap import FakeImap  # noqa: E402
from olladesk import engine as engine_mod, mail, mail_tools  # noqa: E402

srv = FakeImap(gmail=False)
m = EmailMessage()
m["From"], m["To"], m["Subject"] = "Delta <a@delta.example>", srv.USER, "Fattura 7"
m["Date"] = datetime.datetime.fromtimestamp(START + 49 * DAY).astimezone().strftime("%a, %d %b %Y %H:%M:%S %z")
m.set_content("Fattura, totale 25,00 EUR")
srv.add(bytes(m))
box = {"id": "mb1", "name": "Casa", "address": srv.USER, "host": "mail.example.com"}
settings["mail_accounts"] = [box]
local = mail.Account(srv.USER, "mail.example.com", password=srv.PASSWORD)
mail_account.account_from_entry = lambda e, password=None: local if e else None
mail_account.configured = lambda _s: True
make_tools = mail_tools.make_tools
mail_tools.make_tools = lambda *a, **k: make_tools(*a, **{**k, "connect": lambda: imaplib.IMAP4(
    "127.0.0.1", srv.port, timeout=5)})
FIND = [{"name": "search_mail", "arguments": {"query": "Fattura"}}]
READ = [{"name": "read_mail", "arguments": {"uid": "1", "folder": "INBOX"}}]
real_call = tools.run_call


def refuse(first, last, name):
    """Il server rifiuta dalla chiamata `first` alla `last` allo strumento `name`."""
    seen = [0]

    def call(reg, c):
        if c.get("name") == name:
            seen[0] += 1
            srv.refuse_fetch = first <= seen[0] <= last
        try:
            return real_call(reg, c)
        finally:
            srv.refuse_fetch = False
    tools.run_call = call


try:
    AGAIN = [{"name": "search_mail", "arguments": {"query": "Fattura", "limit": 5}}]
    for script, broken, half in (([FIND], (1, 9, "search_mail"), True), ([FIND, AGAIN], (1, 1, "search_mail"), False),
                                 ([AGAIN, FIND], (2, 2, "search_mail"), True),
                                 ([FIND, READ], (1, 9, "read_mail"), True), ([FIND, READ], (9, 9, "read_mail"), False)):
        clear()
        clock[0] = START + 50 * DAY
        tid = add("registra le fatture", mail=True, period={"kind": "last"})
        fake.script = [list(s) for s in script]
        refuse(*broken)
        clock[0] += HOUR + 20
        runner.tick()
        assert idle()
        r = last_result(tid)
        assert r["outcome"] == "done" and (r.get("cut") == "server") == half, (script, broken, r)
        assert bool(runner.task(tid)["last_ok"]) != half
        assert ("la posta non ha risposto" in task_text.outcome(r)) == half, task_text.outcome(r)
        if half:        # il giorno dopo la fattura si trova ancora
            tools.run_call = real_call
            clock[0] += DAY
            fake.script = [FIND]
            runner.tick()
            assert idle() and last_result(tid)["outcome"] == "done"
            found = engine.chat(runner.task(tid)["chat"])["messages"][-1]["tool_rounds"][0]["calls"][0]["result"]
            assert "Fattura 7" in found and runner.task(tid)["last_ok"], found
finally:
    tools.run_call, mail_tools.make_tools = real_call, make_tools

# una chiamata scritta male si ripete, senza perdere i giri già fatti (Inkling, 2026-12-31)
clear()
tid = add("leggi", paths=[docs])
LIST = [{"name": "list_files", "arguments": {}}]
fake.script = [LIST, "", "Salvo il file.", LIST]
assert runner.run_now(tid) and idle()
answer = engine.chat(runner.task(tid)["chat"])["messages"][-1]
assert last_result(tid)["outcome"] == "done" and len(answer["tool_rounds"]) == 2, last_result(tid)
assert answer["content"].startswith("Salvo il file.\n\n"), answer["content"]
asked = [m["content"] for m in fake.payloads[-1]["messages"]]
assert asked.count(engine_mod.BAD_CALL_REQUEST) == 2 and "Inkling2" not in json.dumps(asked)
# sempre: si ferma con l'errore e il suggerimento, non gira all'infinito
fake.script, before = ["x"] * 9, len(fake.payloads)
assert runner.run_now(tid) and idle()
r = last_result(tid)
assert r["outcome"] == "failed" and "tool call" in r["error"], r
assert len(fake.payloads) - before == engine_mod.MAX_BAD_CALLS + 1 and engine_mod.failure_hint(r["error"])
assert not engine_mod.failure_hint("Errore dal server: modello esploso")
fake.script = []
# finita solo con il ragionamento: la risposta si chiede una volta, senza (0.12.1)
clear()
tid = add("leggi", paths=[docs])
fake.capabilities = ["completion", "tools", "thinking"]
fake.script, fake.only_think, before = [LIST], 0, len(fake.payloads)


def think_after(_cid, state):       # il giro di strumenti è riuscito, poi solo ragionamento
    if state.get("state") == "done" and state["round"] == 1:
        fake.only_think = thinks


engine.tool_activity.connect(think_after)
for thinks, refuse_off, sent, outcome in ((1, False, 3, "done"), (2, False, 3, "failed"), (1, True, 3, "failed")):
    fake.script, before, fake.refuse_think_off = [LIST], len(fake.payloads), refuse_off
    assert runner.run_now(tid) and idle()
    r, last = last_result(tid), engine.chat(runner.task(tid)["chat"])["messages"][-1]
    new = fake.payloads[before:]
    assert r["outcome"] == outcome and len(new) == sent, (thinks, r, len(new))
    assert "think" not in new[1] and new[2]["think"] is False and new[2]["tools"]
    assert new[2]["messages"][-1]["content"] == engine_mod.ANSWER_REQUEST
    assert len(last["tool_rounds"]) == 1                  # il lavoro fatto resta nella chat
    assert (r.get("reason") == "empty") == (outcome == "failed"), r
    assert ("ragionamento spento" in last["notice"]) == (outcome == "done"), last["notice"]
# se dopo serve ancora uno strumento lo usa, e il ragionamento resta spento
fake.refuse_think_off, thinks = False, 1
fake.script, before = [LIST], len(fake.payloads)


def one_more(_cid, _text):
    if engine.think_off_sent() and not fake.script and len(fake.payloads) - before < 4:
        fake.script = [[{"name": "search_text", "arguments": {"query": "x"}}]]


engine.notice.connect(one_more)
assert runner.run_now(tid) and idle() and last_result(tid)["outcome"] == "done", last_result(tid)
new = fake.payloads[before:]
assert len(new) == 4 and [p.get("think") for p in new] == [None, None, False, False], len(new)
engine.notice.disconnect(one_more)
engine.tool_activity.disconnect(think_after)
# fermata senza scrivere nulla, nemmeno il ragionamento: lo stesso, una volta
runner.update(tid, prompt="vuota")
before = len(fake.payloads)
assert runner.run_now(tid) and idle() and last_result(tid)["outcome"] == "done", last_result(tid)
assert len(fake.payloads) == before + 2 and fake.payloads[-1]["think"] is False
# in una chat non si ripete niente: decide l'utente
fake.only_think, before = 1, len(fake.payloads)
chat = engine.send(None, "ciao", "finto")
assert idle() and len(fake.payloads) == before + 1, len(fake.payloads) - before
fake.script, fake.only_think = [], 0
print("9. posta che rifiuta e chiamate scritte male OK")

(mail_account.account_from_entry, mail_account.configured,
 calendar_account.configured, calendar_account.usable) = real
runner.stop()
shutdown_workers(engine.shutdown())
wait_until(lambda: False, 100)
fake.close()
assert not slot_errors, f"eccezioni negli slot: {slot_errors}"
print("TASKS OK")
