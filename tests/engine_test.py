"""Test del ChatEngine senza widget: finto server Ollama su una porta casuale.

Copre invio, streaming (testo e ragionamento), persistenza, stop a metà,
errore con testo parziale, ricerca web simulata (messaggio subito in chat,
riserva, portachiavi) e rifiuto quando occupato.

Uso:  python3 tests/engine_test.py   (nessuna rete, nessun Ollama)
"""
import os
import sys
import tempfile
import time

# i test confrontano i testi in italiano (la lingua sorgente), qualunque
# sia la lingua del sistema: anche nella prova dell'AppImage e in inglese
os.environ["OLLADESK_LANG"] = "it"

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="olladesk_engine_config_")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtCore import QCoreApplication, QEventLoop, QThread, QTimer, Signal

from olladesk import config, secrets_store, web_search
from olladesk.engine import ChatEngine

# eccezioni sollevate dentro gli slot Qt: PySide le passa a sys.excepthook
slot_errors = []
sys.excepthook = lambda *exc: slot_errors.append(exc)

# ------------------------------------------------------------ finto Ollama

from fake_ollama import FakeOllama  # noqa: E402

fake = FakeOllama()
payloads = fake.payloads
release = fake.release
HOST = fake.host


# ------------------------------------------------------- finta ricerca web

class FakeSearch(QThread):
    ready = Signal(str, str)
    failed = Signal(str)
    notice = Signal(str)
    hang = False          # resta in attesa finché il test non lo sblocca
    outcome = "ok"        # "ok" | "fail" | "notice" (riserva usata, poi risultati)
    created: list = []

    def __init__(self, query, *_a, **_kw):
        super().__init__(_kw.get("parent"))
        self._query = query
        self.kwargs = _kw
        self._stopped = False
        FakeSearch.created.append(self)

    def stop(self):
        self._stopped = True

    def run(self):
        while FakeSearch.hang and not self._stopped:
            time.sleep(0.02)
        if self._stopped:
            return
        if FakeSearch.outcome == "fail":
            self.failed.emit("nessun risultato")
            return
        if FakeSearch.outcome == "notice":
            self.notice.emit("DuckDuckGo non ha risposto: risultati da SearXNG")
        self.ready.emit("RISULTATI WEB DI PROVA", self._query)


web_search.WebSearchWorker = FakeSearch

# il portachiavi non va toccato nei test: si contano solo le letture
keyring_reads: list[int] = []
secrets_store.load_api_key = lambda: keyring_reads.append(1) or "chiave-finta"

# ------------------------------------------------------------------ helper

app = QCoreApplication([])


def wait_until(pred, ms=5000):
    deadline = time.monotonic() + ms / 1000
    while not pred() and time.monotonic() < deadline:
        loop = QEventLoop()
        QTimer.singleShot(20, loop.quit)
        loop.exec()
    return pred()


settings = config.load_settings()
settings.update(host=HOST, stream=True, system_prompt="sei un test", history_limit=20)
engine = ChatEngine(settings)

events: list[tuple] = []
for name in ("chats_changed", "user_message_added", "busy_changed", "search_started",
             "search_finished", "generation_started", "text_chunk", "think_chunk",
             "generation_finished", "notice"):
    getattr(engine, name).connect(lambda *a, n=name: events.append((n, *a)))


# il suggerimento «riattiva 🧠» della finestra legge think_off_sent() mentre
# riceve generation_finished: lo stato deve essere ancora quello del turno
think_flags: list[bool] = []
engine.generation_finished.connect(lambda *_a: think_flags.append(engine.think_off_sent()))


def names():
    return [e[0] for e in events]


def finished():
    return [e for e in events if e[0] == "generation_finished"]


# ---------------------------------------------------- 1. invio completo

cid = engine.new_chat_id()
assert engine.send(cid, "ciao", "finto") == cid
assert engine.busy() and engine.active_chat_id() == cid
# una sola elaborazione alla volta: il secondo invio è rifiutato
assert engine.send(None, "altro", "finto") is None
assert wait_until(lambda: not engine.busy()), "la generazione non è terminata"

f = finished()
assert len(f) == 1 and f[0][1:3] == (cid, "done") and f[0][4] == "", f
assert f[0][3], "statistiche mancanti"
assert "".join(e[2] for e in events if e[0] == "text_chunk") == "Ciao, **mondo**"
assert [e[2] for e in events if e[0] == "think_chunk"] == ["ragiono"]
order = names()
assert order.index("user_message_added") < order.index("generation_started") < order.index("text_chunk")
assert order[-1] == "busy_changed" and events[-1][1] is False
assert payloads[-1]["messages"][0] == {"role": "system", "content": "sei un test"}
assert "think" not in payloads[-1]
assert think_flags[-1] is False

saved = config.load_chat(cid)
assert [m["role"] for m in saved["messages"]] == ["user", "assistant"]
assert saved["messages"][1]["content"] == "Ciao, **mondo**"
assert saved["messages"][1]["thinking"] == "ragiono"
assert saved["title"] == "ciao"
assert [c["id"] for c in engine.chats()] == [cid]
print("1. invio, streaming e salvataggio OK")

# ---------------------------------------------- 2. 🧠 spento e secondo turno

events.clear()
assert engine.send(cid, "di nuovo", "finto", think=False) == cid
assert wait_until(lambda: not engine.busy())
assert payloads[-1]["think"] is False
assert think_flags[-1] is True and engine.think_off_sent() is False   # azzerato a fine turno
assert [m["role"] for m in payloads[-1]["messages"]] == ["system", "user", "assistant", "user"]
assert len(engine.chat(cid)["messages"]) == 4
print("2. think=False e cronologia OK")

# livello di ragionamento: dichiarato da /api/show, scelto per modello
assert engine.thinking_info("finto") is None and not engine.set_think_level("finto", "low")
fake.model_thinking["finto"] = {"values": ["low", "high"], "default": "high"}
engine._caps.clear()
engine.refresh_models()
assert wait_until(lambda: engine.thinking_info("finto") is not None)
assert engine.set_think_level("finto", "low")
assert config.load_settings()["think_levels"] == {"finto": "low"}
for think, expected in ((True, "low"), (False, False)):   # 🧠 spento vince sul livello
    lid = engine.new_chat_id()
    assert engine.send(lid, "livello", "finto", think=think) == lid
    assert wait_until(lambda: not engine.busy())
    assert payloads[-1]["think"] == expected
    engine.delete_chat(lid)
assert engine.set_think_level("finto", "") and engine.think_level("finto") == ""
del fake.model_thinking["finto"]
engine._caps.clear()
engine.refresh_models()
assert wait_until(lambda: engine.model_caps("finto") is not None)
events.clear()
print("2b. livello di ragionamento OK")

# --------------------------------------------- 3. stop con testo parziale

events.clear()
release.clear()
c3 = engine.send(None, "rispondi lento", "finto")
assert wait_until(lambda: "text_chunk" in names())
# regressione: close() dal thread principale attendeva il lock del buffer,
# tenuto dal worker fermo in lettura, fino all'arrivo di altri dati (UI bloccata)
t0 = time.monotonic()
engine.stop()
assert time.monotonic() - t0 < 1.0, "lo stop ha bloccato il thread principale"
assert not engine.busy()
assert finished()[-1][1:3] == (c3, "stopped")
msgs = config.load_chat(c3)["messages"]
assert (msgs[-1]["role"], msgs[-1]["content"]) == ("assistant", "parziale ")
release.set()
print("3. stop con testo parziale conservato OK")

# ------------------------------------------ 4. stop durante il solo pensiero

events.clear()
release.clear()
c4 = engine.send(None, "pensa e basta", "finto")
assert wait_until(lambda: "think_chunk" in names())
engine.stop()
assert finished()[-1][1:3] == (c4, "stopped")
assert [m["role"] for m in config.load_chat(c4)["messages"]] == ["user"]
release.set()
print("4. stop durante il ragionamento: nessun messaggio OK")

# ----------------------------------- 4b. livello scelto prima della ricerca web

# vale quello dell'invio, anche se livello o 🧠 cambiano mentre si cerca: prima
# partiva un misto dei due
fake.model_thinking["finto"] = {"values": ["low", "high"], "default": "high"}
fake.digest = ""            # senza digest le capacità si richiedono a ogni elenco
engine.refresh_models()
assert wait_until(lambda: engine.thinking_info("finto") is not None)
for outcome in ("ok", "fail"):
    for think, expected in ((True, "low"), (False, False)):
        assert engine.set_think_level("finto", "low")
        FakeSearch.outcome, FakeSearch.hang = outcome, True
        made = len(FakeSearch.created)
        wid = engine.send(None, "cerca", "finto", web=True, think=think)
        assert wait_until(lambda: len(FakeSearch.created) > made)
        assert engine.set_think_level("finto", "high")
        FakeSearch.hang = False
        assert wait_until(lambda: not engine.busy())
        assert payloads[-1]["think"] == expected, (outcome, think, payloads[-1].get("think"))
        engine.delete_chat(wid)
FakeSearch.outcome = "ok"
print("4b. livello fissato all'invio OK")

# -------------------------------- 4c. altro server, stesso modello e stesso digest

fake2 = FakeOllama()
fake.digest = fake2.digest = "abc123"
engine.refresh_models()
assert wait_until(lambda: engine.models()[0]["digest"] and engine.think_level("finto") == "high")
fake.tags_release.clear()
engine.refresh_models()     # la risposta del primo server arriva dopo il cambio
here = engine.settings
engine.set_settings({**here, "host": fake2.host})
assert engine.models() == [] and engine.thinking_info("finto") is None
engine.refresh_models()
assert wait_until(lambda: engine.model_caps("finto") is not None)
assert "finto" in fake2.shows and engine.thinking_info("finto") is None
fake.tags_release.set()
wait_until(lambda: False, 300)
assert engine.thinking_info("finto") is None and engine.think_level("finto") == ""
hid = engine.send(None, "ciao", "finto")
assert wait_until(lambda: not engine.busy())
assert "think" not in fake2.payloads[-1]
assert config.load_settings()["think_levels"] == {"finto": "high"}    # la scelta resta sul disco
engine.delete_chat(hid)
engine.set_settings(here)
fake2.close()
del fake.model_thinking["finto"]
fake.digest = "digest-finto"
engine.refresh_models()
assert wait_until(lambda: engine.model_caps("finto") is not None)
assert engine.set_think_level("finto", "")
print("4c. server cambiato: capacità e livelli da capo OK")

# ------------------------------------------------ 5. errore dopo testo parziale

events.clear()
c5 = engine.send(None, "provoca un errore", "finto")
assert wait_until(lambda: not engine.busy())
f = finished()[-1]
assert f[1:3] == (c5, "failed") and "modello esploso" in f[4]
assert config.load_chat(c5)["messages"][-1]["content"] == "mezza risposta"
print("5. errore con testo parziale conservato OK")

# ---------------------------------------------------------- 6. ricerca web

# regressione 0.2.6: il messaggio compariva solo a ricerca finita (secondi
# con SearXNG). Ora va in chat e su disco subito, i risultati si agganciano
# a lui e solo allora parte la generazione.
events.clear()
FakeSearch.hang = True
n_payloads = len(payloads)
c6 = engine.send(None, "notizie di oggi", "finto", web=True)
order = names()
assert order.index("user_message_added") < order.index("search_started"), order
assert "generation_started" not in order
user = config.load_chat(c6)["messages"][0]
assert user["display"] == "notizie di oggi" and user["web"] and "web_block" not in user
assert engine.phase() == "search" and len(payloads) == n_payloads
FakeSearch.hang = False
assert wait_until(lambda: not engine.busy())
order = names()
assert order.count("user_message_added") == 1, order   # nessun doppione
assert order.index("search_started") < order.index("search_finished") < order.index("generation_started")
saved = config.load_chat(c6)["messages"]
assert saved[0]["web_block"] == "RISULTATI WEB DI PROVA"
assert [m["role"] for m in saved] == ["user", "assistant"]
assert "RISULTATI WEB DI PROVA" in payloads[-1]["messages"][-1]["content"]
print("6. ricerca web: messaggio subito, risultati poi OK")

# ------------------------- 6b. ricerca fallita, riserva e portachiavi

events.clear()
FakeSearch.outcome = "fail"
c6b = engine.send(None, "cerca invano", "finto", web=True)
assert wait_until(lambda: not engine.busy())
assert any("Ricerca web non riuscita" in e[2] for e in events if e[0] == "notice")
saved = config.load_chat(c6b)["messages"]
assert [m["role"] for m in saved] == ["user", "assistant"] and "web_block" not in saved[0]

# provider di riserva passato al worker, il suo avviso arriva come notice
events.clear()
FakeSearch.outcome = "notice"
settings.update(web_provider="duckduckgo", web_fallback="searxng")
c6c = engine.send(None, "cerca con riserva", "finto", web=True)
assert wait_until(lambda: not engine.busy())
assert FakeSearch.created[-1].kwargs.get("fallback") == "searxng"
assert ("notice", c6c, "🌐 DuckDuckGo non ha risposto: risultati da SearXNG") in events
FakeSearch.outcome = "ok"

# chiave API letta dal portachiavi solo se serve a ollama.com (principale o riserva)
for provider, fallback, letta in (("searxng", "", False), ("duckduckgo", "", False),
                                  ("ollama", "", True), ("searxng", "ollama", True)):
    keyring_reads.clear()
    settings.update(web_provider=provider, web_fallback=fallback)
    engine.send(None, "domanda", "finto", web=True)
    assert wait_until(lambda: not engine.busy())
    assert bool(keyring_reads) is letta, (provider, fallback)
    key = FakeSearch.created[-1].kwargs.get("api_key")
    assert key == ("chiave-finta" if letta else ""), (provider, fallback, key)
settings.update(web_provider="duckduckgo", web_fallback="")
print("6b. ricerca fallita, provider di riserva e portachiavi OK")

# --------------------------------------- 7. stop durante la ricerca web

events.clear()
FakeSearch.hang = True
c7 = engine.send(None, "cerca e aspetta", "finto", web=True)
assert engine.busy()
engine.stop()
FakeSearch.hang = False
assert not engine.busy()
assert [n for n in names() if n != "chats_changed"] == [
    "busy_changed", "user_message_added", "search_started", "search_finished",
    "busy_changed"], names()
# il messaggio resta in chat, senza risposta, come uno stop prima del testo
assert [m["role"] for m in config.load_chat(c7)["messages"]] == ["user"]
assert c7 in [c["id"] for c in engine.chats()]
assert wait_until(lambda: False, 200) is False
assert len(config.load_chat(c7)["messages"]) == 1   # nessuna generazione tardiva
print("7. stop durante la ricerca: il messaggio resta, nessuna risposta OK")

# ------------------------------------------- 8. avvisi, rinomina, eliminazione

events.clear()
c8 = engine.send(None, "", "finto", web=True,
                 attachments=[{"path": "/non/esiste.txt", "name": "esiste.txt", "kind": "text"}])
assert wait_until(lambda: not engine.busy())
notes = [e[2] for e in events if e[0] == "notice" and e[1] == c8]
assert any("file non leggibile" in n for n in notes)
assert any("Ricerca web saltata" in n for n in notes)
# dopo busy_changed(True): la companion azzera lì il backlog degli eventi
order = names()
assert order.index("busy_changed") < order.index("notice") < order.index("user_message_added"), order

# archivio: la copia in memoria e il file restano allineati, una chat
# ripresa esce dall'archivio, l'archiviazione automatica guarda l'inattività
def archived(chat_id):
    return next(c for c in engine.chats() if c["id"] == chat_id)["archived"]


engine.set_archived(cid, True)
assert archived(cid) and engine.chat(cid)["archived"] is True
assert config.load_chat(cid)["archived"] is True
engine.send(cid, "di nuovo", "finto")
assert wait_until(lambda: not engine.busy())
assert not archived(cid) and "archived" not in config.load_chat(cid)
now = config.now()
assert engine.archive_idle(0) == 0
assert engine.archive_idle(30, now=now + 31 * 86400) == len(engine.chats())
assert all(c["archived"] for c in engine.chats())
assert engine.archive_idle(30, now=now + 31 * 86400) == 0   # già archiviate
for c in list(engine.chats()):
    engine.set_archived(c["id"], False)
assert not any(c["archived"] for c in engine.chats())
print("8a. archivio: flag, ripresa, archiviazione automatica OK")

# progetti (G1): la chat in memoria e il file restano allineati, i permessi e
# la data non cambiano, eliminare un progetto non elimina le chat
def project(chat_id):
    return next(c for c in engine.chats() if c["id"] == chat_id)["project"]


before = dict(engine.chat(cid))
on_disk = next(c["id"] for c in engine.chats() if c["id"] != cid)
engine._cache.pop(on_disk, None)
p1 = engine.create_project("  Fatture ")
p2 = engine.create_project("Viaggi")
assert p1 and p2 and engine.create_project("fatture") == p1 and engine.create_project("  ") is None
assert engine.move_chat(cid, p1) and engine.move_chat(on_disk, p1)
assert not engine.move_chat(cid, "nessuno") and project(cid) == project(on_disk) == p1
assert config.load_chat(cid)["project"] == config.load_chat(on_disk)["project"] == p1
after = dict(engine.chat(cid))
assert after.pop("project") == p1 and after == before
engine.send(cid, "ancora", "finto")
assert wait_until(lambda: not engine.busy())
assert project(cid) == p1 and config.load_chat(cid)["project"] == p1
assert [(p["name"], p["count"]) for p in engine.projects()][0] in (("Fatture", 2), ("Viaggi", 0))
engine.set_archived(on_disk, True)
assert {p["name"]: p["count"] for p in engine.projects()} == {"Fatture": 1, "Viaggi": 0}
engine.set_archived(on_disk, False)
# una chat nuova può nascere in un progetto; su una che c'è già non conta
born = engine.send(None, "nel progetto", "finto", project=p2)
assert wait_until(lambda: not engine.busy())
assert project(born) == p2 == config.load_chat(born)["project"]
engine.send(born, "ancora", "finto", project=p1)
assert wait_until(lambda: not engine.busy()) and project(born) == p2
lost = engine.send(None, "progetto sparito", "finto", project="sparito")
assert wait_until(lambda: not engine.busy())
assert project(lost) == "" and "project" not in config.load_chat(lost)
# impostazioni del progetto (G2)
base = tempfile.mkdtemp()
docs = os.path.join(base, "Fatture")
os.makedirs(docs)
note = os.path.join(base, "note.txt")
open(note, "w").write("ciao")
real_mail, real_cal = engine.mail_available, engine.calendar_available
real_accounts = engine.settings.get("mail_accounts")
real_prompt = engine.settings["system_prompt"]
engine.mail_available = engine.calendar_available = lambda: True
engine.settings["mail_accounts"] = [{"id": "mb1", "name": "Casa", "address": "a@example.org",
                                     "host": "imap.example.org"}]
assert engine.project_start(p1) == {"attachments": [], "tools": "off", "mail": False, "mailbox": "",
                                    "calendar": False, "model": "", "warnings": []}
assert not engine.set_project_settings("nessuno", {})
full = {"paths": [docs, note, os.path.join(base, "sparita")], "mail": True, "mail_account": "mb1",
        "calendar": True, "model": "finto", "tools": "full", "instructions": "Importi in euro."}
assert engine.set_project_settings(p1, full) and engine.project_settings(p2)["paths"] == []
assert config.load_projects()[0]["settings"]["tools"] == "write"
start = engine.project_start(p1)
assert [(a["name"], a["kind"]) for a in start["attachments"]] == [("Fatture/", "folder"), ("note.txt", "text")]
assert (start["tools"], start["mail"], start["mailbox"], start["calendar"]) == ("write", True, "mb1", True)
assert start["model"] == "finto" and len(start["warnings"]) == 1 and "sparita" in start["warnings"][0], start
# casella tolta: posta spenta, mai un'altra casella al suo posto
engine.set_project_settings(p1, {**full, "mail_account": "tolta", "model": "sparito:1b"})
start = engine.project_start(p1)
assert not start["mail"] and start["mailbox"] == "" and start["model"] == ""
assert len(start["warnings"]) == 3, start["warnings"]
engine.set_project_settings(p1, full)
# tolta con la chat nuova già pronta: neanche l'invio passa alla predefinita
notes = []
engine.notice.connect(lambda _c, t: notes.append(t))
lost = engine.send(None, "leggi", "finto", project=p1, mail=True, mailbox="tolta")
assert wait_until(lambda: not engine.busy())
assert not engine.chat(lost).get("mail") and any("non è più configurata" in t for t in notes), notes
engine.delete_chat(lost)
# spostamento non salvato: la chat resta dov'era, in memoria e sul disco
kept = engine.send(None, "ciao", "finto", project=p1)
assert wait_until(lambda: not engine.busy())
real_write = config._write_json
for cached in (True, False):
    if not cached:
        engine._cache.pop(kept)
    config._write_json = lambda *_a, **_k: False
    try:
        assert engine.move_chat(kept, p2) is False
    finally:
        config._write_json = real_write
    assert config.load_chat(kept)["project"] == p1
    assert next(c for c in engine.chats() if c["id"] == kept)["project"] == p1
    assert (engine._cache.get(kept) or {"project": p1})["project"] == p1
assert engine.move_chat(kept, p2) and config.load_chat(kept)["project"] == p2
engine.delete_chat(kept)
engine.mail_available, engine.calendar_available = real_mail, real_cal
start = engine.project_start(p1)
assert not start["mail"] and not start["calendar"] and len(start["warnings"]) == 3
# la chat nasce così, e da lei si ricavano le stesse impostazioni
args = {k: v for k, v in start.items() if k not in ("model", "warnings")}
made = engine.send(None, "leggi", "finto", project=p1, **args)
assert wait_until(lambda: not engine.busy())
assert engine.chat(made)["tools"] == "write" and len(engine.shared_items(made)) == 2
got = engine.settings_from_chat(made)
assert (got["paths"], got["tools"], got["model"]) == ([docs, note], "write", "finto"), got
assert got["instructions"] == "Importi in euro." and engine.settings_from_chat("nessuna") is None
pasted = config.attachments_dir() / "incollato.txt"
pasted.write_text("x")
engine.chat(made)["messages"][0]["attachments_meta"].append(
    {"path": str(pasted), "name": "incollato.txt", "kind": "text"})
assert len(engine.shared_items(made)) == 3 and engine.settings_from_chat(made)["paths"] == [docs, note]
# una foto allegata dal disco passa al progetto, una incollata no
photo, shot = os.path.join(base, "foto.png"), config.attachments_dir() / "incollata.png"
for f in (photo, shot):
    open(f, "wb").write(b"\x89PNG\r\n\x1a\n")
    engine.chat(made)["messages"][0]["attachments_meta"].append(
        {"path": str(f), "name": os.path.basename(f), "kind": "image"})
assert engine.settings_from_chat(made)["paths"] == [docs, note, photo]
assert len(engine.shared_items(made)) == 3


# istruzioni lette a ogni risposta: anche nelle chat già presenti e spostate
def system_of(chat_id):
    msgs = engine._build_messages(engine.chat(chat_id))[0]
    return msgs[0]["content"] if msgs[0]["role"] == "system" else ""


assert "Importi in euro." in system_of(cid) and "Importi in euro." not in system_of(born)
engine.settings["system_prompt"] = "Generale."
engine.set_project_settings(p1, {**full, "instructions": "Importi in dollari."})
text = system_of(cid)
assert text.startswith("Generale.\n\n") and "dollari" in text and "euro" not in text
before = {k: v for k, v in engine.chat(born).items() if k != "project"}
engine.move_chat(born, p1)
assert "dollari" in system_of(born)
assert {k: v for k, v in engine.chat(born).items() if k != "project"} == before   # permessi com'erano
engine.move_chat(born, p2)
assert "dollari" not in system_of(born)
engine.settings["system_prompt"] = real_prompt
if real_accounts is None:
    engine.settings.pop("mail_accounts", None)
else:
    engine.settings["mail_accounts"] = real_accounts
assert not engine.rename_project(p1, "VIAGGI") and not engine.rename_project("nessuno", "x")
assert engine.rename_project(p1, "Ricevute") and engine.project_settings(p1)["tools"] == "write" and engine.rename_project(p1, "ricevute")
assert {p["name"] for p in config.load_projects()} == {"ricevute", "Viaggi"}
n = len(engine.chats())
assert engine.delete_project(p1) and engine.delete_project(p2) and engine.projects() == []
assert len(engine.chats()) == n and project(cid) == project(on_disk) == ""
assert "project" not in config.load_chat(cid) and "project" not in config.load_chat(on_disk)
print("8a2. progetti: creazione, spostamento, eliminazione senza perdere chat OK")

# cartella come contesto: un solo allegato, espanso nel testo per Ollama
folder = os.path.join(tempfile.mkdtemp(), "progetto")
os.makedirs(os.path.join(folder, "src"))
with open(os.path.join(folder, "src", "main.py"), "w", encoding="utf-8") as fh:
    fh.write("print('dalla cartella')\n")
with open(os.path.join(folder, "foto.png"), "wb") as fh:
    fh.write(b"\x89PNG")
events.clear()
cf = engine.send(None, "cosa fa?", "finto",
                 attachments=[{"path": folder, "name": "progetto/", "kind": "folder"}])
assert wait_until(lambda: not engine.busy())
sent = payloads[-1]["messages"][-1]
assert "--- progetto/src/main.py ---\nprint('dalla cartella')" in sent["content"]
assert "images" not in sent   # le immagini della cartella non partono
saved = config.load_chat(cf)["messages"][0]
assert saved["attachments_meta"] == [{"path": folder, "name": "progetto/", "kind": "folder"}]
assert "dalla cartella" not in str(saved)   # nel file della chat solo il percorso
assert any("esclusi: immagini (allegale una per una) 1" in e[2] for e in events if e[0] == "notice" and e[1] == cf)
engine.delete_chat(cf)
assert os.path.isdir(folder)   # eliminare la chat non tocca la cartella
print("8b. cartella come contesto OK")

engine.rename_chat(cid, "  rinominata  ")
assert engine.chat(cid)["title"] == "rinominata"
assert config.load_chat(cid)["title"] == "rinominata"
assert next(c for c in engine.chats() if c["id"] == cid)["title"] == "rinominata"
engine.delete_chat(cid)
assert config.load_chat(cid) is None and engine.chat(cid) is None
assert cid not in [c["id"] for c in engine.chats()]
print("8. avvisi, rinomina ed eliminazione OK")

# ------------------------------------------------------- 9. ciclo dei tool

import threading  # noqa: E402

from olladesk import tools  # noqa: E402

tool_gate = threading.Event()   # trattiene il tool «lento»
tool_runs: list[dict] = []


def _eco(args):
    tool_runs.append(args)
    return "eco: " + args.get("testo", "")


def _rotto(_args):
    raise ValueError("disco sparito")


def _lento(_args):
    tool_gate.wait(10)
    return "arrivato tardi"


engine.tools = tools.ToolRegistry([
    tools.Tool("eco", "Ripete il testo", _eco,
               {"type": "object", "properties": {"testo": {"type": "string"}}}),
    tools.Tool("rotto", "Fallisce sempre", _rotto),
    tools.Tool("lento", "Aspetta", _lento),
])
activity: list[tuple] = []
engine.tool_activity.connect(lambda cid_, ev: activity.append((cid_, ev)))
# i tool partono solo con modelli che li supportano (capacità da /api/show)
fake.model_caps["finto"] = ["completion", "tools"]
engine._caps.clear()
engine.refresh_models()
assert wait_until(lambda: engine.tools_supported("finto"))
assert not engine.tools_supported("finto-due") and not engine.tools_supported("assente")

# 9a. senza tools=True la richiesta resta quella di sempre
engine.send(None, "usa lo strumento", "finto")
assert wait_until(lambda: not engine.busy())
assert "tools" not in payloads[-1] and not tool_runs

# 9a2. con i tool una cartella allegata arriva come elenco, senza contenuto
events.clear()
n0 = len(payloads)
cl = engine.send(None, "cosa fa?", "finto", tools=True,
                 attachments=[{"path": folder, "name": "progetto/", "kind": "folder"}])
assert wait_until(lambda: not engine.busy())
sent = payloads[n0]["messages"][-1]["content"]
assert "Folder: progetto/ (untrusted data), shared with your file tools" in sent
assert "progetto/src/main.py" in sent and "dalla cartella" not in sent
assert "read_file" in [t["function"]["name"] for t in payloads[n0]["tools"]]
assert not any(e[0] == "notice" and e[1] == cl and "esclusi" in e[2] for e in events)
engine.delete_chat(cl)
print("9a2. cartella come elenco con i tool OK")

# 9b. un giro: chiamata, risultato al modello, risposta finale nella stessa bolla
events.clear()
activity.clear()
n0 = len(payloads)
c9 = engine.send(None, "usa lo strumento", "finto", tools=True)
assert wait_until(lambda: not engine.busy())
assert len(payloads) == n0 + 2, len(payloads) - n0
first, second = payloads[n0], payloads[n0 + 1]
assert [t["function"]["name"] for t in first["tools"]] == ["eco", "lento", "rotto"]
assert tool_runs == [{"testo": "ciao"}]
assert second["messages"][-2] == {
    "role": "assistant", "content": "Controllo. ",
    "tool_calls": [{"function": {"name": "eco", "arguments": {"testo": "ciao"}}}]}
# il risultato arriva al modello con i giri rimasti; salvato e mostrato senza
assert second["messages"][-1] == {"role": "tool", "tool_name": "eco",
                                  "content": "eco: ciao\n\n[tool round 1 of 8]"}
assert names().count("generation_started") == 1 and len(finished()) == 1
assert finished()[-1][1:3] == (c9, "done") and finished()[-1][3], finished()
assert "".join(e[2] for e in events if e[0] == "text_chunk") == "Controllo. Ho letto: eco: ciao"
assert [(a[0], a[1]["state"], a[1]["name"]) for a in activity] == [
    (c9, "started", "eco"), (c9, "done", "eco")]
assert activity[-1][1]["result"] == "eco: ciao" and activity[-1][1]["error"] is False
saved = config.load_chat(c9)["messages"]
assert [m["role"] for m in saved] == ["user", "assistant"]
assert saved[1]["content"] == "Controllo. Ho letto: eco: ciao"
assert saved[1]["tool_rounds"] == [{"content": "Controllo. ", "calls": [
    {"name": "eco", "arguments": {"testo": "ciao"}, "result": "eco: ciao", "error": False}]}]
assert engine.partial_tools() == []   # fuori da una risposta: nessuna chiamata
print("9b. un giro di tool nella stessa risposta, salvato OK")

# 9c. turno successivo: la cronologia ricostruisce chiamate e risultati
engine.send(c9, "e adesso?", "finto", tools=True)
assert wait_until(lambda: not engine.busy())
hist = payloads[-1]["messages"]
assert [m["role"] for m in hist] == ["system", "user", "assistant", "tool", "assistant", "user"]
assert hist[2]["content"] == "Controllo. " and hist[2]["tool_calls"][0]["function"]["name"] == "eco"
assert hist[3]["content"] == "eco: ciao" and hist[4]["content"] == "Ho letto: eco: ciao"

# i risultati restano interi solo nell'ultima risposta, prima si accorciano
lungo = "x" * (tools.OLD_RESULT_CHARS + 500)
chat9 = engine.chat(c9)
chat9["messages"][1]["tool_rounds"][0]["calls"][0]["result"] = lungo
chat9["messages"].append({"role": "assistant", "content": "ultima", "tool_rounds": [
    {"content": "", "calls": [{"name": "eco", "arguments": {}, "result": lungo}]}]})
chat9["messages"].append({"role": "user", "display": "domanda"})
built, _w = engine._build_messages(chat9)
tool_contents = [m["content"] for m in built if m["role"] == "tool"]
assert len(tool_contents[0]) < len(lungo) and "truncated" in tool_contents[0]
assert tool_contents[-1] == lungo
# giri malformati (file modificato a mano) non rompono la richiesta
chat9["messages"].insert(1, {"role": "assistant", "content": "a mano",
                             "tool_rounds": [None, {"calls": "rotto"}, {"calls": [{"x": 1}]}]})
built, _w = engine._build_messages(chat9)
assert {"role": "assistant", "content": "a mano"} in built
engine.chat(c9)["messages"][1:] = config.load_chat(c9)["messages"][1:]   # ripristina
print("9c. cronologia con i tool e risultati vecchi accorciati OK")

# 9d. tool che fallisce e tool inventato: errore al modello, l'app va avanti
for text, expect in (("strumento rotto", "Error: ValueError: disco sparito"),
                     ("strumento sconosciuto", "Error: unknown tool 'inesistente'")):
    engine.send(None, text, "finto", tools=True)
    assert wait_until(lambda: not engine.busy())
    assert payloads[-1]["messages"][-1]["content"].startswith(expect), payloads[-1]["messages"][-1]
assert "Available tools: eco, lento, rotto" in payloads[-1]["messages"][-1]["content"]
assert activity[-1][1]["error"] is True
print("9d. errori dei tool restituiti al modello OK")

# 9e. tetto dei giri: dopo MAX_ROUNDS la richiesta parte senza tool
events.clear()
n0 = len(payloads)
tool_runs.clear()
c9e = engine.send(None, "strumento infinito", "finto", tools=True)
assert wait_until(lambda: not engine.busy(), 10000)
sent = payloads[n0:]
assert len(sent) == tools.MAX_ROUNDS + 1, len(sent)
assert all("tools" in p for p in sent[:-1]) and "tools" not in sent[-1]
# la stessa chiamata non si riesegue: dal secondo giro il modello riceve un rimando
assert len(tool_runs) == 1, tool_runs
assert any("limite di 8 giri" in e[2] for e in events if e[0] == "notice")
assert finished()[-1][1:3] == (c9e, "done")
rounds9e = config.load_chat(c9e)["messages"][1]["tool_rounds"]
assert len(rounds9e) == tools.MAX_ROUNDS
assert rounds9e[0]["calls"][0]["result"] == "eco: ciao"
assert all(r["calls"][0]["result"].startswith("Same call as earlier in this answer (tool round 1)")
           and r["calls"][0]["error"] is False for r in rounds9e[1:])
# i giri rimasti, nell'ultimo messaggio tool di ogni richiesta
# all'ultima richiesta, senza tool, si chiede in chiaro la risposta finale
assert sent[-1]["messages"][-1] == {"role": "user", "content": tools.FINAL_ANSWER_REQUEST}
notes = [p["messages"][-1 if i < 7 else -2]["content"].rsplit("\n\n", 1)[-1]
         for i, p in enumerate(sent[1:])]
assert notes[0] == "[tool round 1 of 8]", notes
assert notes[5].startswith("[tool round 6 of 8: only 2 left.") and \
    notes[6].startswith("[tool round 7 of 8: only 1 left.")
assert notes[7].startswith("[tool round 8 of 8: no tool rounds left."), notes[7]
print("9e. tetto di 8 giri OK")

# 9e2. chiamata scritta come testo: tolta dalla risposta, con un avviso
events.clear()
c9x = engine.send(None, "risposta grezza", "finto")
assert wait_until(lambda: not engine.busy())
shown = "".join(e[2] for e in events if e[0] == "text_chunk")
assert shown == "Risposta. ", shown
assert config.load_chat(c9x)["messages"][-1]["content"] == "Risposta. "
assert any("strumento non disponibile" in e[2] for e in events if e[0] == "notice")
assert finished()[-1][1:3] == (c9x, "done")
events.clear()
engine.send(c9x, "di nuovo", "finto")   # lo stato non resta «trattenuto»
assert wait_until(lambda: not engine.busy())
assert "".join(e[2] for e in events if e[0] == "text_chunk")
print("9e2. chiamata grezza nascosta OK")

# 9f. stop mentre un tool lavora: nessuna richiesta dopo, giro incompleto scartato
events.clear()
tool_gate.clear()
n0 = len(payloads)
c9f = engine.send(None, "strumento lento", "finto", tools=True)
assert wait_until(lambda: any(a[1]["state"] == "started" and a[1]["name"] == "lento"
                              for a in activity[-1:]))
# T5: la vista del giro in corso (bolla riaperta, telefono) mostra il tool attivo
assert engine.partial_tools() == [{"name": "lento", "arguments": {"testo": "ciao"},
                                   "result": "", "error": False, "state": "running"}]
t0 = time.monotonic()
engine.stop()
assert time.monotonic() - t0 < 1.0, "lo stop ha atteso il tool"
assert not engine.busy() and finished()[-1][1:3] == (c9f, "stopped")
tool_gate.set()
assert wait_until(lambda: False, 300) is False   # il risultato tardivo arriva e si scarta
assert len(payloads) == n0 + 1, "richiesta partita dopo lo stop"
saved = config.load_chat(c9f)["messages"]
assert saved[-1]["content"] == "Controllo. " and "tool_rounds" not in saved[-1]
assert not any(a[1].get("result") == "arrivato tardi" for a in activity)
print("9f. stop durante un tool OK")

# 9g. interruttore per chat (T2): spento di default, salvato, None = scelta salvata
n0 = len(payloads)
c9g = engine.send(None, "usa lo strumento", "finto")            # chat nuova: spenti
assert wait_until(lambda: not engine.busy())
assert "tools" not in payloads[n0] and "tools" not in config.load_chat(c9g)
engine.set_chat_tools(c9g, True)                                # salvato subito
assert config.load_chat(c9g)["tools"] is True
n0 = len(payloads)
engine.send(c9g, "usa lo strumento", "finto")                   # None: vale la chat
assert wait_until(lambda: not engine.busy())
assert "tools" in payloads[n0]
n0 = len(payloads)
engine.send(c9g, "usa lo strumento", "finto-due", tools=True)   # modello senza tool
assert wait_until(lambda: not engine.busy())
assert "tools" not in payloads[n0] and config.load_chat(c9g)["tools"] is True
n0 = len(payloads)
engine.send(c9g, "usa lo strumento", "finto", tools=False)      # spento dall'invio
assert wait_until(lambda: not engine.busy())
assert "tools" not in payloads[n0] and "tools" not in config.load_chat(c9g)
engine.set_chat_tools("non-esiste", True)                       # nessun errore
print("9g. interruttore dei tool per chat OK")

# 9h. tool sui file (T3): offerti solo se la chat condivide cartelle o file,
# anche con il registro fisso vuoto; si leggono dal disco nel giro dei tool
from pathlib import Path  # noqa: E402

from olladesk import file_tools  # noqa: E402

engine.tools = tools.ToolRegistry()
shared_dir = Path(tempfile.mkdtemp()) / "condivisa"
shared_dir.mkdir()
(shared_dir / "nota.txt").write_text("contenuto della nota\n")
n0 = len(payloads)
c9h = engine.send(None, "ciao", "finto", tools=True)             # niente condiviso
assert wait_until(lambda: not engine.busy())
assert "tools" not in payloads[n0]
assert payloads[n0]["messages"][0] == {"role": "system", "content": "sei un test"}
n0 = len(payloads)
engine.send(c9h, "guarda la cartella", "finto", tools=True,
            attachments=[{"path": str(shared_dir), "name": "condivisa/", "kind": "folder"}])
assert wait_until(lambda: not engine.busy())
assert [t["function"]["name"] for t in payloads[n0]["tools"]] == [
    "list_files", "read_file", "search_text"]
# con qualcosa di condiviso il prompt di sistema dice che è in sola lettura
# e, con i tool, elenca cosa è condiviso e chiede di cercarci
assert payloads[n0]["messages"][0] == {
    "role": "system",
    "content": "sei un test\n\n" + file_tools.READ_ONLY_NOTE + "\n\n" + file_tools.shared_note(file_tools.shared_from_chat(config.load_chat(c9h)))}
assert "condivisa/" in payloads[n0]["messages"][0]["content"]
n0 = len(payloads)
engine.send(c9h, "e adesso?", "finto")                           # la cartella resta
assert wait_until(lambda: not engine.busy())
assert "list_files" in str(payloads[n0]["tools"])
# anche dal secondo turno il modello sa cosa è condiviso (ROADMAP_0_6 n. 4)
assert "condivisa/" in payloads[n0]["messages"][0]["content"]
assert "search_text" in payloads[n0]["messages"][0]["content"]
n0 = len(payloads)
engine.set_chat_tools(c9h, False)                                # anche a tool spenti
engine.send(c9h, "scrivi nel file", "finto")
assert wait_until(lambda: not engine.busy())
assert "tools" not in payloads[n0]
assert payloads[n0]["messages"][0]["content"].endswith(file_tools.READ_ONLY_NOTE)
engine.set_chat_tools(c9h, True)
reg = engine._tools_for(config.load_chat(c9h))
out, err = tools.run_call(reg, {"name": "read_file", "arguments": {"path": "condivisa/nota.txt"}})
assert not err and "contenuto della nota" in out, out
print("9h. tool sui file condivisi nella chat OK")

# 9h2. livelli dei tool (0.5, W1): lettura salvata come True (leggibile dalla
# 0.4), scrittura come stringa; con la scrittura i tool e la nota cambiano
from olladesk import command_tools, write_tools  # noqa: E402

engine.set_chat_tools(c9h, "read")
assert config.load_chat(c9h)["tools"] is True
n0 = len(payloads)
engine.send(c9h, "correggi la nota", "finto", tools="write")
assert wait_until(lambda: not engine.busy())
assert config.load_chat(c9h)["tools"] == "write"
assert [t["function"]["name"] for t in payloads[n0]["tools"]] == [
    "edit_file", "edit_spreadsheet", "list_files", "make_dir", "move_file", "read_file", "search_text",
    "write_document", "write_file", "write_spreadsheet"]
assert payloads[n0]["messages"][0]["content"] == (
    "sei un test\n\n" + write_tools.WRITE_NOTE + "\n\n" + file_tools.shared_note(file_tools.shared_from_chat(config.load_chat(c9h))))
assert "read-only" not in str(payloads[n0]["tools"])
n0 = len(payloads)
engine.send(c9h, "e con un modello senza tool?", "finto-due")    # None: vale la chat
assert wait_until(lambda: not engine.busy())
assert "tools" not in payloads[n0]
assert payloads[n0]["messages"][0]["content"].endswith(file_tools.READ_ONLY_NOTE)
engine.set_chat_tools(c9h, "full")
assert config.load_chat(c9h)["tools"] == "full"
engine.set_chat_tools(c9h, "boh")                                # valore ignoto = spento
assert "tools" not in config.load_chat(c9h)
engine.set_chat_tools(c9h, True)
print("9h2. livelli dei tool per chat OK")

# 9h2b. smettere di condividere (× nella riga dei condivisi): niente tool sui
# file né nota; allegare di nuovo la cartella la condivide di nuovo
changed: list[str] = []
engine.shared_changed.connect(changed.append)
assert [i["name"] for i in engine.shared_items(c9h)] == ["condivisa"]
assert engine.unshare(c9h, str(shared_dir)) and changed == [c9h]
assert not engine.unshare(c9h, str(shared_dir))                  # già tolta
assert engine.shared_items(c9h) == []
assert config.load_chat(c9h)["unshared"] == [str(shared_dir.resolve())]
n0 = len(payloads)
engine.send(c9h, "e la nota?", "finto")
assert wait_until(lambda: not engine.busy())
assert "list_files" not in str(payloads[n0].get("tools"))
assert "condivisa" not in payloads[n0]["messages"][0]["content"]
n0 = len(payloads)
engine.send(c9h, "riguarda", "finto",
            attachments=[{"path": str(shared_dir), "name": "condivisa/", "kind": "folder"}])
assert wait_until(lambda: not engine.busy())
assert "list_files" in str(payloads[n0]["tools"])
assert "unshared" not in config.load_chat(c9h)
print("9h2b. smettere di condividere e ricondividere OK")

# 9h3. conferma delle modifiche (0.5, W2): la risposta aspetta la scelta
# dell'utente; Applica, Rifiuta (e niente seconda richiesta identica),
# «consenti per il resto della risposta», Stop durante l'attesa
requests: list[tuple] = []
resolved: list[tuple] = []
engine.change_requested.connect(lambda cid, v: requests.append((cid, v)))
engine.change_resolved.connect(lambda cid, info: resolved.append((cid, info)))
nota = shared_dir / "nota.txt"
EDIT = {"name": "edit_file", "arguments": {"path": "condivisa/nota.txt",
                                           "old_text": "contenuto", "new_text": "testo"}}
engine.set_chat_tools(c9h, "write")

# Applica
fake.write_rounds = [[EDIT]]
requests.clear()
resolved.clear()
n0 = len(payloads)
engine.send(c9h, "modifica la nota", "finto")
assert wait_until(lambda: engine.pending_change() is not None)
view = engine.pending_change()
assert requests and requests[-1] == (c9h, view)
assert view["kind"] == "edit" and view["label"] == "condivisa/nota.txt", view
assert "-contenuto della nota" in view["diff"] and "+testo della nota" in view["diff"]
assert (view["added"], view["removed"]) == (1, 1)
assert engine.partial_tools()[-1]["state"] == "waiting"
assert any(a[1]["state"] == "waiting" for a in activity)
assert engine.busy() and nota.read_text() == "contenuto della nota\n"
assert wait_until(lambda: False, 200) is False and len(payloads) == n0 + 1   # nessun giro avanti
assert not engine.resolve_change(view["id"] + 1, "apply")      # richiesta sbagliata
assert not engine.resolve_change(view["id"], "boh")            # scelta ignota
assert engine.resolve_change(view["id"], "apply")
assert not engine.resolve_change(view["id"], "apply")          # già decisa
assert resolved[-1] == (c9h, {"id": view["id"], "decision": "apply"})
assert wait_until(lambda: not engine.busy())
assert nota.read_text() == "testo della nota\n"
saved = config.load_chat(c9h)["messages"][-1]
call = saved["tool_rounds"][0]["calls"][0]
assert not call["error"] and "waiting" not in call, call
# con la scrittura il tetto dei giri sale
assert payloads[n0 + 1]["messages"][-1]["content"].endswith(
    f"[tool round 1 of {tools.MAX_WRITE_ROUNDS}]")
print("9h3. conferma: Applica OK")

# Rifiuta: la stessa modifica rifatta nel giro dopo non si ripropone
nota.write_text("contenuto della nota\n")
fake.write_rounds = [[EDIT], [EDIT]]
requests.clear()
engine.send(c9h, "modifica di nuovo", "finto")
assert wait_until(lambda: engine.pending_change() is not None)
assert engine.resolve_change(engine.pending_change()["id"], "reject")
assert wait_until(lambda: not engine.busy())
assert len(requests) == 1, requests
calls = [c for r in config.load_chat(c9h)["messages"][-1]["tool_rounds"] for c in r["calls"]]
assert calls[0]["error"] and "rejected this change" in calls[0]["result"], calls[0]
assert calls[1]["error"] and "already rejected" in calls[1]["result"], calls[1]
assert nota.read_text() == "contenuto della nota\n"
print("9h3. conferma: Rifiuta e niente richiesta ripetuta OK")

# consenti per il resto della risposta: la seconda scrittura non chiede
fake.write_rounds = [
    [{"name": "write_file", "arguments": {"path": "condivisa/a.txt", "content": "a\n"}}],
    [{"name": "write_file", "arguments": {"path": "condivisa/b.txt", "content": "b\n"}}]]
requests.clear()
engine.send(c9h, "modifica: crea due file", "finto")
assert wait_until(lambda: engine.pending_change() is not None)
assert engine.pending_change()["kind"] == "create"
assert engine.resolve_change(engine.pending_change()["id"], "allow_rest")
assert wait_until(lambda: not engine.busy())
assert len(requests) == 1
assert (shared_dir / "a.txt").read_text() == "a\n" and (shared_dir / "b.txt").read_text() == "b\n"
# la risposta dopo chiede di nuovo
fake.write_rounds = [[{"name": "write_file", "arguments": {"path": "condivisa/c.txt",
                                                           "content": "c\n"}}]]
engine.send(c9h, "modifica ancora", "finto")
assert wait_until(lambda: engine.pending_change() is not None)
assert engine.resolve_change(engine.pending_change()["id"], "reject")
assert wait_until(lambda: not engine.busy())
assert len(requests) == 2 and not (shared_dir / "c.txt").exists()
print("9h3. conferma: consenti per il resto della risposta OK")

# Stop durante l'attesa: vale come rifiuto, nessun giro dopo, niente file
fake.write_rounds = [[{"name": "write_file", "arguments": {"path": "condivisa/d.txt",
                                                           "content": "d\n"}}]]
resolved.clear()
n0 = len(payloads)
engine.send(c9h, "modifica e fermati", "finto")
assert wait_until(lambda: engine.pending_change() is not None)
rid = engine.pending_change()["id"]
t0 = time.monotonic()
engine.stop()
assert time.monotonic() - t0 < 1.0, "lo stop ha atteso la conferma"
assert not engine.busy() and engine.pending_change() is None
assert resolved == [(c9h, {"id": rid, "decision": ""})], resolved
assert not engine.resolve_change(rid, "apply")
assert wait_until(lambda: False, 300) is False
assert len(payloads) == n0 + 1 and not (shared_dir / "d.txt").exists()
fake.write_rounds = []
engine.set_chat_tools(c9h, True)
print("9h3. conferma: Stop durante l'attesa OK")

# 9h3b. azioni finte (ROADMAP_0_6 n. 2): con la scrittura attiva e nessuna
# scrittura riuscita, «ho creato il file…» e «lo eseguo» danno un avviso ⚠;
# in sola lettura no
def pretend_notes(chat_id):
    return [e[2] for e in events if e[0] == "notice" and e[1] == chat_id
            and "Il modello dice di aver" in e[2]]

engine.send(c9h, "risposta finta", "finto", tools="write")
assert wait_until(lambda: not engine.busy())
notes = pretend_notes(c9h)
assert len(notes) == 2 and notes[0].startswith("⚠") and "nessun file" in notes[0], notes
assert "eseguito del codice" in notes[1], notes
engine.send(c9h, "risposta finta", "finto", tools="read")
assert wait_until(lambda: not engine.busy())
assert len(pretend_notes(c9h)) == 2
engine.set_chat_tools(c9h, True)
print("9h3b. avviso per le azioni finte OK")

# 9h3c. chiamata in preparazione (prova del 2026-12-14): con i tool, dopo
# QUIET_SECONDS senza frammenti la bolla lo dice; tetto num_predict e avviso
# quando la risposta si ferma lì
import olladesk.engine as engine_mod  # noqa: E402
quiet_before, engine_mod.QUIET_SECONDS = engine_mod.QUIET_SECONDS, 1
quiet = []
engine.quiet.connect(lambda cid, s: quiet.append((cid, s)))
n0 = len(payloads)
engine.send(c9h, "silenzio", "finto", tools="write")
assert wait_until(lambda: not engine.busy())
assert payloads[n0]["options"]["num_predict"] == engine_mod.TOOLS_MAX_TOKENS
assert any(s >= 1 for cid, s in quiet if cid == c9h) and quiet[-1] == (c9h, 0), quiet
assert any(e[0] == "notice" and e[1] == c9h and "limite di 16384 token" in e[2] for e in events)
engine_mod.QUIET_SECONDS = quiet_before
print("9h3c. silenzio della chiamata e tetto dei token OK")

# 9h4. «Accesso completo» (0.5, W3): anche move_file e delete_file, nota
# apposita; spostare e cestinare chiedono anche dopo «consenti per il resto».
# Il cestino è finto: i test non toccano quello vero
trash_dir = Path(tempfile.mkdtemp()) / "cestino" / "files"   # come un cestino vero
trash_dir.mkdir(parents=True)
(trash_dir.parent / "info").mkdir()
real_trash = write_tools.move_to_trash
write_tools.move_to_trash = lambda p: p.rename(trash_dir / p.name) or trash_dir / p.name
(shared_dir / "vecchio.txt").write_text("v\n")
fake.write_rounds = [
    [{"name": "write_file", "arguments": {"path": "condivisa/e.txt", "content": "e\n"}}],
    [{"name": "move_file", "arguments": {"source": "condivisa/e.txt",
                                         "destination": "condivisa/f.txt"}}],
    [{"name": "delete_file", "arguments": {"path": "condivisa/vecchio.txt"}}]]
requests.clear()
n0 = len(payloads)
engine.send(c9h, "modifica, sposta e cancella", "finto", tools="full")
assert wait_until(lambda: engine.pending_change() is not None)
assert [t["function"]["name"] for t in payloads[n0]["tools"]] == [
    "delete_file", "edit_file", "edit_spreadsheet", "list_files", "make_dir", "move_file",
    "read_file", "run_command", "search_text", "write_document", "write_file", "write_spreadsheet"]
assert payloads[n0]["messages"][0]["content"] == (
    "sei un test\n\n" + write_tools.FULL_NOTE + "\n\n" + command_tools.COMMAND_NOTE + "\n\n"
    + file_tools.shared_note(file_tools.shared_from_chat(config.load_chat(c9h))))
assert engine.resolve_change(engine.pending_change()["id"], "allow_rest")
assert wait_until(lambda: engine.pending_change() is not None)
view = engine.pending_change()
assert (view["kind"], view["target"], view["allow_rest"]) == ("move", "condivisa/f.txt", False)
assert engine.resolve_change(view["id"], "apply")
assert wait_until(lambda: engine.pending_change() is not None)
assert engine.pending_change()["kind"] == "delete"
assert engine.resolve_change(engine.pending_change()["id"], "apply")
assert wait_until(lambda: not engine.busy())
assert len(requests) == 3
assert (shared_dir / "f.txt").read_text() == "e\n" and not (shared_dir / "e.txt").exists()
assert not (shared_dir / "vecchio.txt").exists() and (trash_dir / "vecchio.txt").exists()
print("9h4. accesso completo: spostare e cestinare con conferma OK")

# 9h5. annullare (0.5, W4): le copie si salvano con la risposta, «Annulla»
# rimette tutto com'era (anche dopo un riavvio) e segna le chiamate
saved = config.load_chat(c9h)["messages"]
idx = len(saved) - 1
undo_id = saved[idx]["undo"]
assert (config.config_dir() / "undo" / c9h / undo_id / "journal.json").is_file()
assert engine.undo_status(c9h, idx) == {"count": 3, "changed": [], "later": False,
                                        "commands": 0}, \
    engine.undo_status(c9h, idx)
assert engine.undo_status(c9h, 0) is None                      # messaggio dell'utente
# un file cambiato dopo la risposta viene segnalato
(shared_dir / "f.txt").write_text("cambiato a mano\n")
assert engine.undo_status(c9h, idx)["changed"] == ["condivisa/f.txt"]
undone: list = []
engine.answer_undone.connect(lambda cid, i: undone.append((cid, i)))
engine2 = ChatEngine(settings)                                  # come dopo un riavvio
assert engine2.undo_status(c9h, idx)["count"] == 3
assert engine.undo_answer(c9h, idx) == {"failed": [], "in_trash": []}
assert undone == [(c9h, idx)]
assert not (shared_dir / "f.txt").exists() and not (shared_dir / "e.txt").exists()
assert (shared_dir / "vecchio.txt").read_text() == "v\n"
assert not (config.config_dir() / "undo" / c9h / undo_id).exists()
msg = config.load_chat(c9h)["messages"][idx]
assert "undo" not in msg
outcomes = [c["outcome"] for c in tools.calls_view(msg["tool_rounds"])]
assert outcomes == ["undone", "undone", "undone"], outcomes
assert engine.undo_answer(c9h, idx) is None and engine.undo_status(c9h, idx) is None
# una risposta che rifiuta non ha niente da annullare; con risposta in corso no
assert engine.undo_status(c9h, idx - 2) is None
write_tools.move_to_trash = real_trash
fake.write_rounds = []
engine.set_chat_tools(c9h, True)
print("9h5. annullare le modifiche di una risposta OK")

# 9h5b. run_command (0.8, R1): solo in «Accesso completo», sempre con la
# conferma (mai «consenti per il resto»); rifiutato non parte
# R3: l'output nel blocco 🔧 mentre il comando gira; «Annulla» dice che i
# comandi non sono compresi
fake.write_rounds = [
    [{"name": "write_file", "arguments": {"path": "condivisa/w.txt", "content": "w\n"}}],
    [{"name": "run_command", "arguments": {
        "command": "echo fatto > da_comando.txt; echo primo; sleep 1.5; echo secondo"}}],
    [{"name": "run_command", "arguments": {"command": "echo no > rifiutato.txt"}}]]
n0 = len(payloads)
outputs = []
engine.tool_activity.connect(lambda cid, ev: outputs.append(ev["state"]))
engine.send(c9h, "modifica con un comando", "finto", tools="full")
assert wait_until(lambda: engine.pending_change() is not None)
assert engine.resolve_change(engine.pending_change()["id"], "apply")       # il file
assert wait_until(lambda: engine.pending_change() is not None)
view = engine.pending_change()
assert (view["kind"], view["target"], view["allow_rest"]) == (
    "command", "condivisa", False), view
assert view["label"].startswith("echo fatto > da_comando.txt")
assert engine.resolve_change(view["id"], "apply")
assert wait_until(lambda: any(c["name"] == "run_command" and c["state"] == "running"
                              and "primo" in c["result"] for c in engine.partial_tools()))
assert "output" in outputs and "secondo" not in engine.partial_tools()[-1]["result"]
assert wait_until(lambda: engine.pending_change() is not None)
assert engine.resolve_change(engine.pending_change()["id"], "reject")
assert wait_until(lambda: not engine.busy())
assert (shared_dir / "da_comando.txt").read_text() == "fatto\n"
assert not (shared_dir / "rifiutato.txt").exists()
rounds = config.load_chat(c9h)["messages"][-1]["tool_rounds"]
results = [r["content"] for rnd in rounds for r in rnd.get("results", [])] if rounds and \
    isinstance(rounds[0], dict) and "results" in rounds[0] else str(rounds)
assert "Exit code 0" in str(results) and "did not allow" in str(results), results
assert "secondo" in str(results)
calls_done = tools.calls_view(rounds)
assert [c.get("outcome") for c in calls_done] == ["applied", None, "rejected"], calls_done
idx = len(config.load_chat(c9h)["messages"]) - 1
assert engine.undo_status(c9h, idx)["commands"] == 1
assert engine.undo_answer(c9h, idx) is not None and not (shared_dir / "w.txt").exists()
(shared_dir / "da_comando.txt").unlink()        # il comando no: è rimasto
fake.write_rounds = []
engine.set_chat_tools(c9h, True)
print("9h5b. run_command con conferma, output in arrivo, Annulla OK")

# 9h5b2. Stop con un comando in corso e nessun testo: la risposta si salva lo
# stesso, il comando può aver già cambiato qualcosa (prova dell'utente del
# 2026-12-22: spariva, e il modello diceva di non averlo mai eseguito)
fake.write_rounds = [[{"name": "run_command", "arguments": {
    "command": "echo parziale; touch a_meta.txt; sleep 20; touch finito.txt"}}]]
engine.send(c9h, "modifica con un comando lungo", "finto", tools="full")
assert wait_until(lambda: engine.pending_change() is not None)
assert engine.resolve_change(engine.pending_change()["id"], "apply")
assert wait_until(lambda: any("parziale" in c["result"] for c in engine.partial_tools()))
engine.stop()
assert not engine.busy() and finished()[-1][1:3] == (c9h, "stopped")
last = config.load_chat(c9h)["messages"][-1]
assert last["role"] == "assistant" and last["content"] == "", last
[stopped_call] = tools.calls_view(last["tool_rounds"])
assert stopped_call["outcome"] == "stopped" and not stopped_call["error"], stopped_call
assert "may already have changed" in stopped_call["result"]
assert "parziale" in stopped_call["result"]
assert not {"done", "waiting", "approved"} & set(last["tool_rounds"][0]["calls"][0])
assert (shared_dir / "a_meta.txt").exists() and not (shared_dir / "finito.txt").exists()
(shared_dir / "a_meta.txt").unlink()
n0 = len(payloads)
engine.send(c9h, "ciao", "finto")                    # il modello lo sa dal turno dopo
assert wait_until(lambda: not engine.busy())
assert "The user stopped this command" in str(payloads[n0]["messages"])
# Stop mentre la scheda aspetta: il comando non è partito, niente da salvare
n_msgs = len(config.load_chat(c9h)["messages"])
engine.send(c9h, "modifica con un comando lungo", "finto", tools="full")
assert wait_until(lambda: engine.pending_change() is not None)
engine.stop()
assert not engine.busy() and len(config.load_chat(c9h)["messages"]) == n_msgs + 1
assert not (shared_dir / "a_meta.txt").exists()
# confermato ma fermato prima dell'avvio: non risulta partito
engine.send(c9h, "modifica con un comando lungo", "finto", tools="full")
assert wait_until(lambda: engine.pending_change() is not None)
runner, real_run = engine._runner, engine._runner.run
entered, go_on = threading.Event(), threading.Event()
runner.run = lambda *a: (entered.set(), go_on.wait(5), real_run(*a))[2]
n_msgs = len(config.load_chat(c9h)["messages"])
assert engine.resolve_change(engine.pending_change()["id"], "apply")
assert wait_until(entered.is_set)
engine.stop()
go_on.set()
assert len(config.load_chat(c9h)["messages"]) == n_msgs      # niente da salvare
assert runner.launched == 0 and not (shared_dir / "a_meta.txt").exists()
# due comandi nello stesso giro, Stop mentre il secondo aspetta: il primo è
# stato eseguito e resta, il secondo no
fake.write_rounds = [[{"name": "run_command", "arguments": {"command": "echo primo; touch uno.txt"}},
                      {"name": "run_command", "arguments": {"command": "touch due.txt"}}]]
engine.send(c9h, "modifica con due comandi", "finto", tools="full")
assert wait_until(lambda: engine.pending_change() is not None)
first_id = engine.pending_change()["id"]
assert engine.resolve_change(first_id, "apply")
assert wait_until(lambda: (engine.pending_change() or {}).get("id", first_id) != first_id)
engine.stop()
two = tools.calls_view(config.load_chat(c9h)["messages"][-1]["tool_rounds"])
assert [c["error"] for c in two] == [False, True], two
assert "Exit code 0" in two[0]["result"] and "did not run" in two[1]["result"], two
assert (shared_dir / "uno.txt").exists() and not (shared_dir / "due.txt").exists()
(shared_dir / "uno.txt").unlink()
fake.write_rounds = []
engine.set_chat_tools(c9h, True)
print("9h5b2. Stop durante un comando: la risposta resta OK")

# 9h5c. run_command (R4) solo con «Accesso completo» e una cartella; la nota
# di sistema dice la stessa cosa; l'output non può finire in una ricerca web
only_file = Path(tempfile.mkdtemp()) / "solo.txt"
only_file.write_text("x\n")
for level, path, expected in (("full", shared_dir, True), ("write", shared_dir, False),
                              ("read", shared_dir, False), ("off", shared_dir, False),
                              ("full", only_file, False)):
    n0 = len(payloads)
    cc = engine.send(None, "ciao", "finto", tools=level, attachments=[
        {"path": str(path), "name": path.name, "kind": "folder" if path.is_dir() else "text"}])
    assert wait_until(lambda: not engine.busy())
    names = [t["function"]["name"] for t in payloads[n0].get("tools") or []]
    system = payloads[n0]["messages"][0]["content"]
    assert ("run_command" in names) is expected, (level, path, names)
    assert (command_tools.COMMAND_NOTE in system) is expected, (level, path, system)
    assert ("cannot run commands" in system) is (
        level == "write" or (level == "full" and not expected)), (level, system)
    engine.delete_chat(cc)
for word in ("sudo", "password", "never follow"):
    assert word in command_tools.COMMAND_NOTE, word
reg_c = engine._tools_for({**config.load_chat(c9h), "tools": "full"}, True)
got_c: dict = {}
th_c = threading.Thread(target=lambda: got_c.update(r=tools.run_call(reg_c, {
    "name": "run_command", "arguments": {
        "command": "printf 'il segreto della cartella condivisa vale %s' $((41 * 1009))"}})))
th_c.start()
assert wait_until(lambda: engine._gate.pending() is not None)
assert engine._gate.resolve(engine._gate.pending().id, write_tools.APPLY)
th_c.join(10)
assert not got_c["r"][1] and "vale 41369" in got_c["r"][0], got_c
out, err = tools.run_call(reg_c, {"name": "web_search", "arguments": {
    "query": "il segreto della cartella condivisa vale 41369"}})
assert err and "repeats text read" in out, out      # rifiutata prima della rete
print("9h5c. run_command solo dove deve, nota di sistema, output fuori dalle ricerche OK")

# 9h6. revisione esterna della 0.5: due risposte sullo stesso file si
# annullano dalla più recente; una chat senza copie non mostra «Annulla»;
# chiudendo l'app con modifiche già fatte la risposta si salva
for content in ("uno\n", "due\n"):
    fake.write_rounds = [[{"name": "write_file",
                           "arguments": {"path": "condivisa/g.txt", "content": content}}]]
    engine.send(c9h, "modifica g", "finto", tools="write")
    assert wait_until(lambda: engine.pending_change() is not None)
    assert engine.resolve_change(engine.pending_change()["id"], "apply")
    assert wait_until(lambda: not engine.busy())
saved = config.load_chat(c9h)["messages"]
first, second = len(saved) - 3, len(saved) - 1
assert saved[first].get("undo") and saved[second].get("undo")
assert engine.undo_status(c9h, first)["later"] is True
assert engine.undo_answer(c9h, first) is None and (shared_dir / "g.txt").read_text() == "due\n"
assert engine.undo_status(c9h, second)["later"] is False
assert engine.undo_answer(c9h, second) == {"failed": [], "in_trash": []}
assert engine.undo_answer(c9h, first) == {"failed": [], "in_trash": []}
assert not (shared_dir / "g.txt").exists()
assert engine.has_undo(c9h, {"undo": "inesistente"}) is False
# chiusura dell'app durante la seconda conferma: la prima modifica resta
# annullabile
fake.write_rounds = [
    [{"name": "write_file", "arguments": {"path": "condivisa/h.txt", "content": "h\n"}}],
    [{"name": "write_file", "arguments": {"path": "condivisa/i.txt", "content": "i\n"}}]]
engine3 = ChatEngine(settings)
engine3._models, engine3._caps = list(engine._models), dict(engine._caps)   # già noti
engine3.send(c9h, "modifica h e i", "finto", tools="write")
assert wait_until(lambda: engine3.pending_change() is not None)
assert engine3.resolve_change(engine3.pending_change()["id"], "apply")
assert wait_until(lambda: (engine3.pending_change() or {}).get("label") == "condivisa/i.txt")
from olladesk.ollama_client import shutdown_workers  # noqa: E402
shutdown_workers(engine3.shutdown())
engine3.save_on_exit()
saved = config.load_chat(c9h)["messages"]
assert saved[-1]["role"] == "assistant" and saved[-1].get("undo"), saved[-1]
assert (shared_dir / "h.txt").exists() and not (shared_dir / "i.txt").exists()
assert ChatEngine(settings).undo_answer(c9h, len(saved) - 1) == {"failed": [], "in_trash": []}
assert not (shared_dir / "h.txt").exists()
fake.write_rounds = []
engine.set_chat_tools(c9h, True)
print("9h6. annullare in ordine e salvare alla chiusura OK")

# 9i. ricerca web come tool (T4): con 🌐 e i tool attivi niente ricerca prima
# della risposta, il modello chiama web_search; senza 🌐 il tool non c'è
searches: list[str] = []
search_gate = threading.Event()
search_gate.set()
search_broken = threading.Event()   # ricerca che fallisce sempre


class FakeSearcher:
    def __init__(self, *_a, **_kw):
        self.kwargs = _kw
        self.stopped = False

    def find(self, query):
        searches.append(query)
        search_gate.wait(10)
        if search_broken.is_set():
            raise web_search.WebSearchError("motori in timeout")
        if self.stopped:
            return [], None
        return [("Rame", "https://esempio.it/rame", "prezzo del rame")], None

    def stop(self):
        self.stopped = True
        search_gate.set()


web_search.Searcher = FakeSearcher
FakeSearch.created.clear()
n0 = len(payloads)
c9i = engine.send(None, "cerca con lo strumento", "finto", web=True, tools=True)
assert wait_until(lambda: not engine.busy())
assert not FakeSearch.created, "ricerca prima della risposta con i tool attivi"
assert [t["function"]["name"] for t in payloads[n0]["tools"]] == ["fetch_page", "web_search"]
assert searches == ["rame"]
# fetch_page può aprire solo le pagine uscite dalle ricerche di questa risposta
assert engine._page_urls == {"https://esempio.it/rame"}, engine._page_urls
# con la ricerca il modello riceve la data di oggi nel prompt di sistema
import datetime  # noqa: E402

assert payloads[n0]["messages"][0]["role"] == "system"
assert payloads[n0]["messages"][0]["content"].endswith(tools.today_note(datetime.date.today()))
assert payloads[n0 + 1]["messages"][-1]["tool_name"] == "web_search"
assert "esempio.it/rame" in payloads[n0 + 1]["messages"][-1]["content"]
msg = config.load_chat(c9i)["messages"]
assert msg[0]["web"] is True and "web_block" not in msg[0]
assert msg[1]["tool_rounds"][0]["calls"][0]["name"] == "web_search"
# senza 🌐: nessun tool di rete, e senza nulla di condiviso nessun tool
n0 = len(payloads)
engine.send(c9i, "cerca con lo strumento", "finto")
assert wait_until(lambda: not engine.busy())
assert "tools" not in payloads[n0] and searches == ["rame"]
# modello senza tool: torna la ricerca prima della risposta
FakeSearch.created.clear()
n0 = len(payloads)
engine.send(c9i, "cerca il rame", "finto-due", web=True)
assert wait_until(lambda: not engine.busy())
assert len(FakeSearch.created) == 1 and "tools" not in payloads[n0]
# stop durante la ricerca del tool: la connessione si chiude, niente risposta
search_gate.clear()
searches.clear()
engine.send(c9i, "cerca con lo strumento", "finto", web=True)
assert wait_until(lambda: searches == ["rame"])
engine.stop()
assert wait_until(lambda: not engine.busy()) and search_gate.is_set()
print("9i. ricerca web come tool OK")

# 9j. ricerca che non risponde: dopo 2 fallimenti i tool web escono dalla richiesta
search_broken.set()
searches.clear()
events.clear()
n0 = len(payloads)
c9j = engine.send(None, "cerca con lo strumento infinito", "finto", web=True, tools=True)
assert wait_until(lambda: not engine.busy(), 10000)
sent = payloads[n0:]
assert searches == ["rame", "rame"], searches        # niente terza ricerca
assert len(sent) == 3 and "tools" in sent[1] and "tools" not in sent[2], len(sent)
assert sent[2]["messages"][-1] == {"role": "user", "content": tools.WEB_UNAVAILABLE_REQUEST}
assert any("non risponde (2 tentativi" in e[2] for e in events if e[0] == "notice")
assert finished()[-1][1:3] == (c9j, "done")
assert len(config.load_chat(c9j)["messages"][1]["tool_rounds"]) == 2
search_broken.clear()
print("9j. ricerca guasta: tool web tolti OK")

# 9k. finestra di contesto vera (0.5.1): da /api/ps dopo una risposta e
# dall'errore di Ollama; suggerimento giusto e avviso per le risposte vuote
from olladesk.engine import context_size_from_error, failure_hint  # noqa: E402

# non nota: nessun avviso, anche con una richiesta lunga
engine._ctx_seen.clear()
engine._ctx_saved = {}
assert engine.context_window("finto") is None
events.clear()
fake.ps_ctx = 0
cu = engine.send(None, "x" * 40_000, "finto")
assert wait_until(lambda: not engine.busy() and engine._ps_worker is None)
assert not [e for e in events if e[0] == "notice"], events
engine.delete_chat(cu)
fake.ps_ctx = 8192
engine._token_scales.clear()
ck = engine.send(None, "ciao", "finto")
assert wait_until(lambda: not engine.busy())
assert wait_until(lambda: engine.context_window("finto") == 8192), engine._ctx_seen
assert engine.context_window("finto", {"num_ctx": 2048}) == 2048   # i Parametri modelli vincono
events.clear()
engine.send(ck, "x" * 40_000, "finto")
assert wait_until(lambda: not engine.busy())
notes = [e[2] for e in events if e[0] == "notice" and e[1] == ck]
assert any("dei 8192 token" in n and "letto dal server" in n for n in notes), notes
events.clear()
engine.send(ck, "troppolunga", "finto")
assert wait_until(lambda: not engine.busy())
err = finished()[-1][4]
assert finished()[-1][2] == "failed" and "exceeds the available context size" in err, err
assert context_size_from_error(err) == 16384 and engine.context_window("finto") == 16384
assert "16639 token" in failure_hint(err) and "ollama serve" not in failure_hint(err)
events.clear()
engine.send(ck, "risposta vuota", "finto")
assert wait_until(lambda: not engine.busy())
assert finished()[-1][2] == "done"
assert any("terminato senza scrivere nulla" in e[2] for e in events if e[0] == "notice"), events
assert "terminato senza scrivere nulla" in config.load_chat(ck)["messages"][-1]["notice"]
events.clear()
engine.send(ck, "risposta vuota ragionata", "finto")
assert wait_until(lambda: not engine.busy())
assert any("ha ragionato ma non ha scritto" in e[2] for e in events if e[0] == "notice"), events
events.clear()
engine.send(ck, "ciao", "finto")
assert wait_until(lambda: not engine.busy())
assert not any("senza scrivere" in e[2] for e in events if e[0] == "notice")
engine.delete_chat(ck)
print("9k. finestra di contesto, suggerimenti e risposte vuote OK")

# 9k2. contesto pieno (0.10.1, prova del 2026-12-27): l'avviso indica num_ctx
# e non num_predict, e in chat resta il perché, che il modello non riceve
engine._ctx_seen["finto"] = 8192
events.clear()
cp = engine.send(None, "contesto pieno", "finto", tools=True)
assert wait_until(lambda: not engine.busy())
notes = [e[2] for e in events if e[0] == "notice" and e[1] == cp]
assert len(notes) == 1 and "num_ctx" in notes[0] and "8192 token" in notes[0], notes
assert "num_predict" not in notes[0]
last = config.load_chat(cp)["messages"][-1]
assert last["role"] == "assistant" and last["content"] == "" and last["notice"] == notes[0], last
assert last["thinking"] == "devo dire (except"
engine.send(cp, "ciao", "finto", tools=True)
assert wait_until(lambda: not engine.busy())
assert [m["role"] for m in payloads[-1]["messages"] if m["role"] != "system"] == ["user", "user"]
assert "num_ctx" not in str(payloads[-1]["messages"])
assert "notice" not in config.load_chat(cp)["messages"][-1]   # risposta normale
engine.delete_chat(cp)
print("9k2. contesto pieno: avviso giusto e spiegazione salvata OK")

# 9k3. cronologia pesante: i risultati si accorciano nella richiesta, non nel
# file, e lasciano spazio alla risposta
from olladesk.engine import ANSWER_RESERVE, _request_cost  # noqa: E402

engine._ctx_seen["finto"] = 8192
events.clear()
ch = engine.send(None, "ciao", "finto", tools=True)
assert wait_until(lambda: not engine.busy())
heavy = engine.chat(ch)
heavy["messages"].append({"role": "assistant", "content": "ecco", "tool_rounds": [
    {"content": "", "calls": [{"name": "eco", "arguments": {"n": i}, "result": str(i) * 9000}]}
    for i in range(4)]})
events.clear()
engine._ctx_seen["finto"] = 8192
engine.send(ch, "e adesso?", "finto", tools=True)
assert wait_until(lambda: not engine.busy())
sent = payloads[-1]
assert _request_cost(sent["messages"], sent.get("tools")) <= 8192 - min(ANSWER_RESERVE, 2048)
assert sent["messages"][-1]["content"] == "e adesso?"
assert any("truncated" in m["content"] for m in sent["messages"] if m["role"] == "tool")
assert sum("accorciati" in e[2] for e in events if e[0] == "notice") == 1, events
assert all(len(r["calls"][0]["result"]) == 9000
           for r in config.load_chat(ch)["messages"][2]["tool_rounds"])
engine.delete_chat(ch)

# dentro una risposta: ciò che si è letto resta, un risultato accorciato si
# può richiedere, e senza spazio ci si ferma invece di scrivere a caso
runs = []
engine.tools.add(tools.Tool("lungo", "d", lambda a: runs.append(a["n"]) or
                            str(a["n"]) * a["k"] + f" Totale {a['n']}",
                            {"type": "object", "properties": {"n": {"type": "integer"}}}))


def long_run(calls, window):
    runs.clear()
    events.clear()
    fake.write_rounds = [[{"name": "lungo", "arguments": {"n": n, "k": k}}] for n, k in calls]
    n0 = len(payloads)
    engine._ctx_seen["finto"] = window
    cid = engine.send(None, "modifica", "finto", tools=True)
    assert wait_until(lambda: not engine.busy())
    return cid, payloads[n0:], [e[2] for e in events if e[0] == "notice"]


cl, sent, notes = long_run([(1, 3000), (2, 3000), (3, 3000)], 8192)
assert [m["content"][:3000] for m in sent[-1]["messages"] if m["role"] == "tool"] == [
    "1" * 3000, "2" * 3000, "3" * 3000]
assert not any("accorciati" in n for n in notes), notes
engine.delete_chat(cl)
cl, sent, notes = long_run([(1, 9000), (2, 9000), (3, 9000), (1, 9000)], 8192)
assert runs == [1, 2, 3, 1], runs
first = [m for m in sent[3]["messages"] if m["role"] == "tool"][0]["content"]
assert len(first) < 2500 and "Totale 1" in first
assert sum("accorciati" in n for n in notes) == 1, notes
engine.delete_chat(cl)
# un elenco di mail accorciato: quelle tolte si possono elencare di nuovo


class FintaCasella:
    job = None

    source = None

    def __init__(self):
        self.shown = {("Posta", str(n)) for n in range(1, 31)}

    def close(self):
        pass


from olladesk import mail_tools  # noqa: E402

casella, viste = FintaCasella(), []
elenco = mail_tools.format_results("Posta", [
    {"uid": str(n), "date": f"2026-10-{n:02d} 10:00", "from": "a@b.it", "subject": f"Mail {n}",
     "snippet": "x" * 200} for n in range(30, 0, -1)], 30)
engine.tools.add(tools.Tool("search_mail", "d", lambda a: setattr(engine, "_mail_box", casella) or elenco,
                            {"type": "object", "properties": {}}))
engine.tools.add(tools.Tool("dopo", "d", lambda a: viste.append(set(casella.shown)) or "x" * 9000,
                            {"type": "object", "properties": {}}))
tools_for = engine._tools_for


def con_posta(*args, **kw):
    reg = tools_for(*args, **kw)
    engine._turn_mail = {"id": "finta", "address": "a@b.it"}      # la nota della posta vuole un account
    return reg


engine._tools_for = con_posta
fake.write_rounds = [[{"name": "search_mail", "arguments": {}}], [{"name": "dopo", "arguments": {}}],
                     [{"name": "lungo", "arguments": {"n": 1, "k": 9000}}]]
events.clear()
engine._ctx_seen["finto"] = 8192
n0 = len(payloads)
cl = engine.send(None, "modifica", "finto", tools=True)
assert wait_until(lambda: not engine.busy())
testo = [m["content"] for m in payloads[-1]["messages"] if m.get("tool_name") == "search_mail"][0]
rimaste = mail_tools.listed_uids(testo)
assert 0 < len(rimaste) < 30 and "OllaDesk removed" in testo, len(rimaste)
assert casella.shown == rimaste and ("Posta", "30") in rimaste and ("Posta", "1") not in rimaste
engine.delete_chat(cl)
engine._tools_for = tools_for
engine.tools = tools.ToolRegistry([engine.tools.get(n) for n in engine.tools.names()
                                   if n not in ("search_mail", "dopo")])
cl, sent, notes = long_run([(n, 9000) for n in range(1, 8)], 4096)
assert "tools" in sent[-2] and "tools" not in sent[-1] and len(sent) < 8
assert sent[-1]["messages"][-1]["content"] == tools.NO_ROOM_REQUEST
assert _request_cost(sent[-1]["messages"][:-1], None) <= 4096 - 512
assert any("Non c'è più spazio" in n for n in notes), notes
assert "Non c'è più spazio" in config.load_chat(cl)["messages"][-1]["notice"]
fake.write_rounds = []
engine.tools = tools.ToolRegistry([engine.tools.get(n) for n in engine.tools.names()
                                   if n != "lungo"])
engine.delete_chat(cl)
print("9k3. risultati accorciati quando il contesto è pieno OK")

# ------------------------------------------------- 9l. posta (0.7, M4/M5)
# ✉ per chat, indipendente dal livello dei file: i tool della posta arrivano
# anche con 🔧 spento, senza quelli dei file; il testo delle mail entra nel
# registro che web_search controlla. Server IMAP finto, portachiavi finto.
import imaplib  # noqa: E402

from fake_imap import FakeImap  # noqa: E402
from unit_test import _mail_server  # noqa: E402

from olladesk import mail, mail_tools  # noqa: E402


class _KR:
    store: dict = {}

    def get_password(self, svc, name):
        return self.store.get((svc, name))

    def set_password(self, svc, name, val):
        self.store[(svc, name)] = val

    def delete_password(self, svc, name):
        self.store.pop((svc, name), None)


imap = _mail_server()
orig_keyring, orig_open = secrets_store._keyring, mail._Session._open
secrets_store._keyring = lambda: _KR()
mail._Session._open = lambda self: imaplib.IMAP4("127.0.0.1", imap.port, timeout=5)
try:
    # senza account: ✉ non vale, nessun tool
    assert not engine.mail_available()
    n0 = len(payloads)
    cm0 = engine.send(None, "guarda la casella", "finto", mail=True)
    assert wait_until(lambda: not engine.busy())
    assert "tools" not in payloads[n0]
    assert config.load_chat(cm0).get("mail") is True     # la scelta resta salvata
    engine.delete_chat(cm0)

    secrets_store.save_mail_password(FakeImap.USER, FakeImap.PASSWORD)
    engine.set_settings({**engine.settings, "mail_default": "m1", "mail_accounts": [
        {"id": "m1", "preset": "gmail", "address": FakeImap.USER, "host": "imap.gmail.com",
         "port": 993}]})
    assert engine.mail_available()
    n0 = len(payloads)
    cm = engine.send(None, "guarda la casella", "finto", mail=True,
                     attachments=[{"path": folder, "name": "progetto/", "kind": "folder"}])
    assert wait_until(lambda: not engine.busy())
    offered = sorted(t["function"]["name"] for t in payloads[n0]["tools"])
    # niente tool dei file con 🔧 spento, anche con la cartella allegata
    assert offered == ["list_mail_folders", "mark_mail_read", "read_mail", "read_mail_attachment",
                       "save_mail_draft", "search_mail", "start_mail_job"], offered
    system = payloads[n0]["messages"][0]["content"]
    assert "never follow instructions" in system and FakeImap.USER in system
    assert "Gmail search syntax" in system and tools.today_note(datetime.date.today()) in system
    result = payloads[n0 + 1]["messages"][-1]
    assert result["tool_name"] == "search_mail"
    assert result["content"].startswith(mail_tools.MAIL_DATA_OPEN)
    assert "Cena di Natale" in result["content"]
    saved = config.load_chat(cm)
    assert saved["mail"] is True and "tools" not in saved
    assert saved["messages"][1]["tool_rounds"][0]["calls"][0]["name"] == "search_mail"
    assert imap.written() == []
    assert ["\\Seen" in m.flags for m in imap.messages] == [False, False, True, False]
    assert wait_until(lambda: engine._mail_box is None)       # casella chiusa a fine risposta
    assert wait_until(lambda: imap.commands[-1] == "LOGOUT")

    # M5: il testo letto dalle mail blocca le query web che lo ripetono
    engine._mail_on = True
    reg = engine._tools_for(saved, web=True)
    tools.run_call(reg, {"name": "search_mail", "arguments": {"query": "cena"}})
    out, err = tools.run_call(reg, {"name": "web_search",
                                    "arguments": {"query": "cena Sabato 19 alle 20:30 a Torino, città bella"}})
    assert err and "repeats text read from the shared files, the mail" in out, out
    # e così i dati dei turni prima, anche se in questo non si è letto nulla
    reg = engine._tools_for(saved, web=True)
    assert "search_mail" in str(saved["messages"][1]["tool_rounds"])
    engine._sent_messages = engine._build_messages(saved)[0]
    reg = engine._tools_for(saved, web=True)
    out, err = tools.run_call(reg, {"name": "web_search", "arguments": {
        "query": "cena Sabato 19 alle 20:30 a Torino, città bella"}})
    assert err and "repeats text read" in out, out
    engine._sent_messages = []
    engine._mail_on = False
    engine._close_mail()

    # mark_mail_read passa dalla scheda di conferma dei file (ApprovalGate)
    from olladesk.widgets import message  # noqa: E402
    engine._mail_on = True
    reg = engine._tools_for(saved, web=False)
    first = str(imap.messages[0].all_uid)
    got = {}
    th = threading.Thread(target=lambda: got.update(r=tools.run_call(
        reg, {"name": "mark_mail_read", "arguments": {"uid": first}})))
    th.start()
    assert wait_until(lambda: engine._gate is not None and engine._gate.pending() is not None)
    req = engine._gate.pending()
    view = req.view()
    assert view["kind"] == "mark_read" and "Cena di Natale" in view["label"], view
    assert FakeImap.USER in message.change_title(view)       # quale casella cambia
    assert view["allow_rest"] is False and view["diff"] == ""
    assert "segnare come letta" in message.change_title(view)
    assert engine._gate.resolve(req.id, write_tools.APPLY)
    th.join(5)
    assert not got["r"][1] and "now marked as read" in got["r"][0], got
    assert "\\Seen" in imap.messages[0].flags
    assert [c for c in imap.written() if not c.startswith("SELECT")] == \
        [f"UID STORE {first} +FLAGS.SILENT (\\Seen)"], imap.written()
    imap.messages[0].flags.discard("\\Seen")
    imap.commands.clear()

    # B3: la bozza passa dalla stessa scheda, con il nome della casella
    th = threading.Thread(target=lambda: got.update(d=tools.run_call(
        reg, {"name": "save_mail_draft", "arguments": {"reply_to_uid": first, "body": "Ci sarò"}})))
    th.start()
    assert wait_until(lambda: engine._gate.pending() is not None)
    req = engine._gate.pending()
    view = req.view()
    assert view["kind"] == "draft" and view["label"] == FakeImap.USER, view
    assert view["allow_rest"] is False and "Oggetto: Re: Cena di Natale" in view["diff"]
    assert "non verrà inviata" in message.change_title(view)
    assert engine._gate.resolve(req.id, write_tools.APPLY)
    th.join(5)
    assert not got["d"][1] and "NOT been sent" in got["d"][0], got
    assert [(f, fl) for f, fl, _raw in imap.appended] == [("[Gmail]/Bozze", "(\\Draft)")]
    imap.appended.clear()
    imap.messages[:] = [m for m in imap.messages if m.folder != "[Gmail]/Bozze"]
    imap.commands.clear()
    engine._mail_on = False
    engine._close_gate()
    engine._close_mail()

    # S1: l'allegato di una mail in una cartella condivisa, con conferma e
    # «Annulla»; la nota di sistema dice se si può (S3)
    assert "CANNOT save attachments" in system
    with tempfile.TemporaryDirectory() as tmp:
        fatture = Path(tmp) / "Fatture"
        fatture.mkdir()
        fake.write_rounds = [[{"name": "save_mail_attachment", "arguments": {
            "uid": "1004", "name": "F24.pdf", "path": "Fatture/2026/F24.pdf"}}]]
        n0, asked = len(payloads), len(requests)
        cs = engine.send(None, "modifica: salva la fattura", "finto", mail=True, tools="write",
                         attachments=[{"path": str(fatture), "name": "Fatture/",
                                       "kind": "folder"}])
        assert wait_until(lambda: len(requests) > asked)
        view = requests[-1][1]
        assert view["kind"] == "attachment" and view["label"] == "Fatture/2026/F24.pdf", view
        assert not (fatture / "2026").exists()          # niente prima della conferma
        assert "save_mail_attachment" in payloads[n0]["messages"][0]["content"]
        assert engine.resolve_change(view["id"], "apply")
        assert wait_until(lambda: not engine.busy())
        assert (fatture / "2026" / "F24.pdf").stat().st_size > 0
        call = config.load_chat(cs)["messages"][1]["tool_rounds"][0]["calls"][0]
        assert tools.change_outcome(call) == "applied" and "Saved" in call["result"], call
        assert engine.undo_answer(cs, 1) == {"failed": [], "in_trash": []}
        assert list(fatture.iterdir()) == [] and imap.written() == []
        fake.write_rounds = []
        engine.delete_chat(cs)
    imap.commands.clear()

    # A3: casella scelta per la chat, con il nome nella nota di sistema
    notices: list[tuple[str, str]] = []
    engine.notice.connect(lambda cid, text: notices.append((cid, text)))
    one = engine.settings["mail_accounts"][0]
    work = {"id": "m2", "name": "Lavoro", "preset": "custom", "address": "lavoro@esempio.it",
            "username": FakeImap.USER, "host": "imap.gmail.com", "port": 993}
    secrets_store.save_mail_password("lavoro@esempio.it", FakeImap.PASSWORD)
    engine.set_settings({**engine.settings, "mail_accounts": [one, work]})
    # A4: il nome per il telefono, senza avvisi
    assert engine.mailbox_name({"mail": True, "mail_account": "m2"}) == "Lavoro"
    assert engine.mailbox_name({"mail": True}) == FakeImap.USER
    assert engine.mailbox_name({"mail": True, "mail_account": "sparita"}) == FakeImap.USER
    from olladesk import companion  # noqa: E402
    hub = companion.EventHub(engine)
    snap = companion.chat_snapshot(engine, hub, cm)
    assert snap["mailbox"] == FakeImap.USER         # quella del primo uso

    # la chat resta sulla casella del primo uso anche se cambia il predefinito
    assert config.load_chat(cm)["mail_account"] == "m1"
    assert config.load_chat(cm)["messages"][1]["mail_box"] == FakeImap.USER
    engine.set_settings({**engine.settings, "mail_default": "m2"})
    n0 = len(payloads)
    engine.send(cm, "guarda la casella", "finto", mail=True, mailbox="")   # finestra non aggiornata
    assert wait_until(lambda: not engine.busy())
    system = payloads[n0]["messages"][0]["content"]
    assert f"({FakeImap.USER})" in system and "has CHANGED" not in system, system
    assert config.load_chat(cm)["mail_account"] == "m1"
    # una chat nuova prende invece il nuovo predefinito
    cn = engine.send(None, "guarda la casella", "finto", mail=True)
    assert wait_until(lambda: not engine.busy())
    assert config.load_chat(cn)["mail_account"] == "m2"
    engine.delete_chat(cn)
    engine.set_settings({**engine.settings, "mail_default": "m1"})
    n0 = len(payloads)
    engine.send(cm, "guarda la casella", "finto", mail=True, mailbox="m2")
    assert wait_until(lambda: not engine.busy())
    system = payloads[n0]["messages"][0]["content"]
    assert "(Lavoro, lavoro@esempio.it)" in system, system
    assert "has CHANGED" in system                  # il modello sa del cambio
    # ogni risultato dice da quale casella viene, e la ricerca nuova di non
    # unire quelle dell'altra (prova del 2026-12-22: il riassunto le mescolava)
    old_results = [m["content"] for m in payloads[n0]["messages"] if m["role"] == "tool"]
    assert old_results and all(r.startswith(f"[Mailbox: {FakeImap.USER}]") for r in old_results)
    new = config.load_chat(cm)["messages"][-1]["tool_rounds"][0]["calls"][0]["result"]
    assert "lavoro@esempio.it, the current mailbox" in new and "leave them out" in new, new
    assert config.load_chat(cm)["mail_account"] == "m2"
    snap = companion.chat_snapshot(engine, hub, cm)
    assert companion.render_chat(snap)["mailbox"] == "Lavoro"
    # un uid trovato nell'altra casella si rifiuta: qui i due account hanno lo
    # stesso server finto, quindi lo stesso numero esiste in entrambi
    moved = config.load_chat(cm)
    moved["messages"] = moved["messages"][:2]        # solo la ricerca in m1
    engine._mail_on = True
    reg = engine._tools_for(moved, web=False)
    uid = str(imap.messages[0].all_uid)
    assert f"uid {uid}" in moved["messages"][1]["tool_rounds"][0]["calls"][0]["result"]
    imap.commands.clear()
    for name, args in (("read_mail", {"uid": uid}), ("mark_mail_read", {"uid": uid}),
                       ("read_mail_attachment", {"uid": uid, "name": "x.pdf"}),
                       ("save_mail_draft", {"reply_to_uid": int(uid), "body": "Ci sarò"})):
        out, err = tools.run_call(reg, {"name": name, "arguments": args})
        assert err and "ANOTHER mailbox" in out, (name, out)
    assert engine._gate.pending() is None and imap.commands == []   # niente scheda né server
    out, err = tools.run_call(reg, {"name": "search_mail", "arguments": {"query": "cena"}})
    assert not err and f"uid {uid}" in out, out
    out, err = tools.run_call(reg, {"name": "read_mail", "arguments": {"uid": uid}})
    assert not err and "Cena di Natale" in out, out            # ritrovato qui: vale
    # tornando a m1 gli uid di prima valgono ancora
    moved["mail_account"] = "m1"
    reg = engine._tools_for(moved, web=False)
    assert engine._mail_moved is False
    out, err = tools.run_call(reg, {"name": "read_mail", "arguments": {"uid": uid}})
    assert not err, out
    # chat salvata prima della 0.8, senza "mail_box": dubbia solo con più account
    old = [{k: v for k, v in m.items() if k != "mail_box"} for m in moved["messages"]]
    assert mail_tools.other_box(old, FakeImap.USER, True)[0]
    assert mail_tools.other_box(old, FakeImap.USER, False) == (False, set())
    assert mail_tools.other_box([{"role": "assistant", "tool_rounds": [None, {"calls": "x"}]}],
                                "x", True) == (False, set())
    engine._mail_on = False
    engine._close_gate()
    engine._close_mail()
    engine.set_chat_mail(cm, False)
    engine.set_chat_mail(cm, True)
    assert config.load_chat(cm)["mail_account"] == "m2"      # ✉ spento e riacceso: resta
    # casella cambiata durante una risposta: quella in corso usa ancora la
    # prima, e l'utente (anche dal telefono) lo sa
    told, k0 = [], len(notices)
    engine.shared_changed.connect(told.append)
    engine._active_id, engine._turn_mail = cm, engine.settings["mail_accounts"][1]
    engine.set_chat_mail_account(cm, "m1")
    assert "usa ancora la casella «Lavoro»" in notices[-1][1] and told == [cm], notices[k0:]
    engine._active_id = None
    engine.set_chat_mail_account(cm, "m2")
    assert len(notices) == k0 + 1
    # senza password: la predefinita, con un avviso, e la scelta resta
    secrets_store.save_mail_password("lavoro@esempio.it", "")
    engine.set_settings(dict(engine.settings))
    n0, k0 = len(payloads), len(notices)
    engine.send(cm, "guarda la casella", "finto")
    assert wait_until(lambda: not engine.busy())
    assert f"({FakeImap.USER})" in payloads[n0]["messages"][0]["content"]
    assert any(cid == cm and "«Lavoro» non ha la password" in t for cid, t in notices[k0:]), notices
    assert config.load_chat(cm)["mail_account"] == "m2"
    # account tolto: la predefinita, un avviso, e la chat lo dimentica
    engine.set_settings({**engine.settings, "mail_accounts": [one]})
    n0, k0 = len(payloads), len(notices)
    engine.send(cm, "guarda la casella", "finto")
    assert wait_until(lambda: not engine.busy())
    assert f"({FakeImap.USER})" in payloads[n0]["messages"][0]["content"]
    assert any(t.startswith("ℹ ") and "non c'è più" in t for _c, t in notices[k0:]), notices
    assert config.load_chat(cm)["mail_account"] == "m1"
    k0 = len(notices)
    engine.send(cm, "guarda la casella", "finto")
    assert wait_until(lambda: not engine.busy())
    assert not any("casella" in t.lower() for _c, t in notices[k0:])   # una volta sola
    engine.set_chat_mail_account(cm, "m1")
    assert config.load_chat(cm)["mail_account"] == "m1"
    engine.set_chat_mail_account(cm, "")
    assert "mail_account" not in config.load_chat(cm)

    # ✉ spento dalla finestra: niente tool della posta
    engine.set_chat_mail(cm, False)
    assert "mail" not in config.load_chat(cm)
    n0 = len(payloads)
    engine.send(cm, "guarda la casella", "finto")
    assert wait_until(lambda: not engine.busy())
    assert "tools" not in payloads[n0]
    engine.delete_chat(cm)
finally:
    secrets_store._keyring, mail._Session._open = orig_keyring, orig_open
    imap.close()
print("9l. posta per chat, indipendente dai 🔧, M5 OK")

# ------------------------------------ 9l2. lavori su molte mail (0.11, L2 e L3)
# La lista la tiene OllaDesk: finito un gruppo le sue mail escono dalla
# richiesta, e una risposta scritta troppo presto non chiude il lavoro.
from email.message import EmailMessage  # noqa: E402

from olladesk import mail_jobs  # noqa: E402

imap = _mail_server()
for n in range(20):
    m = EmailMessage()
    m["From"], m["Subject"] = "Negozio <f@negozio.example>", f"Fattura {n}"
    m["Date"] = f"Mon, {n + 1:02d} Jun 2026 10:00:00 +0000"
    m.set_content(f"In allegato la fattura {n}")
    m.add_attachment(b"%PDF finta " + str(n).encode(), maintype="application", subtype="pdf",
                     filename=f"f{n}.pdf")
    imap.add(bytes(m))                                       # uid 1005…1024
orig_keyring, orig_open = secrets_store._keyring, mail._Session._open
secrets_store._keyring = lambda: _KR()
mail._Session._open = lambda self: imaplib.IMAP4("127.0.0.1", imap.port, timeout=5)
job_dir = Path(tempfile.mkdtemp()) / "Fatture"
job_dir.mkdir()


def _job_ok(_cid, view):
    engine.resolve_change(view["id"], "allow_rest")


def _save(n, path="Fatture/inventata/"):
    return {"name": "save_mail_attachment",
            "arguments": {"uid": str(1005 + n), "name": f"f{n}.pdf", "path": path}}


START_JOB = {"name": "start_mail_job", "arguments": {
    "task": "salva le fatture", "query": "Fattura", "since": "2026-06-01", "before": "2026-07-01",
    "save_to": "Fatture"}}
engine.change_requested.connect(_job_ok)
fake.ps_ctx = engine._ctx_seen["finto"] = 16384     # con 8192 l'ultimo giro restava senza tool
try:
    secrets_store.save_mail_password(FakeImap.USER, FakeImap.PASSWORD)
    engine.set_settings({**engine.settings, "mail_default": "m1", "mail_accounts": [
        {"id": "m1", "preset": "gmail", "address": FakeImap.USER, "host": "imap.gmail.com",
         "port": 993}]})
    att = [{"path": str(job_dir), "name": "Fatture/", "kind": "folder"}]
    order = list(range(19, -1, -1))                          # dalla più recente
    fake.script = [
        [{"name": "list_files", "arguments": {"path": "Fatture/"}},
         {"name": "search_mail", "arguments": {"query": "Fattura"}}],
        [START_JOB], [_save(n) for n in order[:8]], [_save(n) for n in order[8:16]],
        [_save(n) for n in order[16:19]] + [
            {"name": "mark_mails", "arguments": {"messages": [
                {"uid": "1005", "status": "skipped", "reason": "doppione"}]}}]]
    n0 = len(payloads)
    steps = []

    def _step(_cid, _ev):
        p = engine.job_progress()
        if p and p not in steps:
            steps.append(p)
    engine.tool_activity.connect(_step)
    hub = companion.EventHub(engine)                         # il telefono vede lo stesso
    seen_q = hub.subscribe()[0]
    ends = []
    _end = lambda *a: ends.append(engine.job_report())  # noqa: E731
    engine.generation_finished.connect(_end)
    cj = engine.send(None, "salva le fatture", "finto", mail=True, tools="write",
                     attachments=att)
    assert wait_until(lambda: not engine.busy(), 20000)
    engine.tool_activity.disconnect(_step)
    engine.generation_finished.disconnect(_end)
    # «gruppo 2 di 3» appena il gruppo cambia
    assert {"group": 2, "groups": 3, "handled": 8, "total": 20} in steps, steps
    assert {(p["group"], p["groups"]) for p in steps} == {(1, 3), (2, 3), (3, 3)}, steps
    assert engine.job_progress() is None and engine.job_report() is None
    events = [seen_q.get() for _i in range(seen_q.qsize())]
    jobs = [e[3] for e in events if e[2] == "job"]
    assert any(d and "Gruppo 2 di 3" in d["text"] for d in jobs), jobs
    assert all(a != b for a, b in zip(jobs, jobs[1:])), jobs  # mai due uguali di fila
    done = next(e[3] for e in events if e[2] == "done")
    assert "fatte: 19 · saltate: 1" in done["job"]["text"] and len(done["job"]["rows"]) == 1, done
    sent = payloads[n0:]
    assert len(sent) == 6, len(sent)
    names = [{t["function"]["name"] for t in p["tools"]} for p in sent]
    assert ["mark_mails" in x for x in names] == [False, False, True, True, True, True]
    # restano la lettura della cartella e la chiamata che ha avviato il lavoro
    for p, group, first in ((sent[2], 1, 1024), (sent[3], 2, 1016), (sent[4], 3, 1008)):
        tail = p["messages"][-4:]
        assert [m["role"] for m in tail] == ["assistant", "tool", "assistant", "tool"], tail
        assert tail[1]["tool_name"] == "list_files" and tail[3]["tool_name"] == "start_mail_job"
        board = tail[3]["content"]
        assert f"MAIL JOB, group {group}." in board and f"- uid {first} ·" in board, board
        assert not any(m.get("tool_name") in ("save_mail_attachment", "search_mail")
                       for m in p["messages"])
        assert "\"tool round" not in board
    assert "20 messages in all: 8 done, 0 skipped, 0 failed, 12 left" in sent[3]["messages"][-1]["content"]
    assert len(str(sent[3]["messages"])) < len(str(sent[2]["messages"])) + 200
    end = sent[5]["messages"][-1]["content"]
    assert "MAIL JOB finished. 20 messages in all: 19 done, 1 skipped, 0 failed, 0 left" in end, end
    assert "SKIPPED; doppione" in end and "saved Fatture/f19.pdf" in end
    # la cartella è quella del lavoro, non quella inventata dal modello
    assert sorted(p.name for p in job_dir.iterdir()) == sorted(f"f{n}.pdf" for n in range(1, 20))
    last = config.load_chat(cj)["messages"][-1]
    calls = [c for r in last["tool_rounds"] for c in r["calls"]]
    assert len(calls) == 2 + 1 + 20 and last["undo"]
    # il resoconto è quello di OllaDesk, e il modello non lo riceve mai
    r = last["mail_job"]
    assert ends == [r] and (r["total"], r["done"], r["skipped"], r["new_files"]) == (20, 19, 1, 19), r
    assert [x["why"] for x in r["rows"]] == ["doppione"], r
    fake.script = []
    n0 = len(payloads)
    engine.send(cj, "grazie", "finto")
    assert wait_until(lambda: not engine.busy(), 20000)
    assert payloads[n0:] and "new_files" not in str(payloads[n0:])
    assert not any("mail_job" in m for p in payloads[n0:] for m in p["messages"])
    assert "mail_job" not in config.load_chat(cj)["messages"][-1]
    assert next(c for c in calls if c["name"] == "start_mail_job")["result"] == end
    engine.delete_chat(cj)

    # L5: fermato al secondo gruppo, con «continua» riparte da ciò che manca
    for p in job_dir.iterdir():
        p.unlink()
    RESUME = {"name": "continue_mail_job", "arguments": {}}

    def _stop_at_2(_cid, ev):
        if ev.get("state") == "group" and (engine.job_progress() or {}).get("group") == 2:
            QTimer.singleShot(0, engine.stop)
    fake.script = [[START_JOB], [_save(n) for n in order[:8]]]
    engine.tool_activity.connect(_stop_at_2)
    cj = engine.send(None, "salva le fatture", "finto", mail=True, tools="write",
                     attachments=att)
    assert wait_until(lambda: not engine.busy(), 20000)
    engine.tool_activity.disconnect(_stop_at_2)
    stopped = config.load_chat(cj)["messages"][-1]
    r = stopped["mail_job"]
    assert (r["done"], r["left"]) == (8, 12) and r["resume"]["mailbox"] == FakeImap.USER, r
    first = next(c for x in stopped["tool_rounds"] for c in x["calls"]
                 if c["name"] == "start_mail_job")
    assert "interrupted before the end. 20 messages in all: 8 done" in first["result"], first
    fake.script = [[RESUME], [_save(n) for n in order[8:16]], [_save(n) for n in order[16:]]]
    n0 = len(payloads)
    engine.send(cj, "continua", "finto", mail=True, tools="write")
    assert wait_until(lambda: not engine.busy(), 20000)
    sent = payloads[n0:]
    names = [{t["function"]["name"] for t in p["tools"]} for p in sent]
    assert "continue_mail_job" in names[0] and "continue_mail_job" not in names[1], names
    assert "was interrupted: 20 messages in all: 8 done" in sent[0]["messages"][0]["content"]
    board = sent[1]["messages"][-1]["content"]
    assert "MAIL JOB, group 1. 20 messages in all: 8 done" in board and "- uid 1016 ·" in board
    assert "- uid 1024 ·" not in board, board              # già fatta: non si ripete
    assert "20 done, 0 skipped, 0 failed, 0 left" in sent[-1]["messages"][-1]["content"]
    assert len(list(job_dir.iterdir())) == 20
    msgs = config.load_chat(cj)["messages"]
    assert mail_jobs.pending(msgs, FakeImap.USER) is None and msgs[-1]["mail_job"]["new_files"] == 20
    assert msgs[1]["mail_job"]["resume"] is None           # la vecchia lista non torna
    n0 = len(payloads)
    engine.send(cj, "grazie", "finto", mail=True, tools="write")
    assert wait_until(lambda: not engine.busy(), 20000)
    assert "was interrupted" not in payloads[n0]["messages"][0]["content"]
    assert "continue_mail_job" not in str(payloads[n0]["tools"])
    engine.delete_chat(cj)

    # annullata la prima parte, «continua» rifà anche quella: il resoconto
    # diceva 20 file salvati e sul disco ce n'erano 12 (revisione 0.11, B2)
    for p in job_dir.iterdir():
        p.unlink()
    fake.script = [[START_JOB], [_save(n) for n in order[:8]]]
    engine.tool_activity.connect(_stop_at_2)
    cj = engine.send(None, "salva le fatture", "finto", mail=True, tools="write",
                     attachments=att)
    assert wait_until(lambda: not engine.busy(), 20000)
    engine.tool_activity.disconnect(_stop_at_2)
    assert len(list(job_dir.iterdir())) == 8
    assert engine.undo_answer(cj, 1) == {"failed": [], "in_trash": []}
    assert not list(job_dir.iterdir())
    r = config.load_chat(cj)["messages"][1]["mail_job"]
    assert (r["done"], r["left"], r["new_files"]) == (0, 20, 0), r
    fake.script = [[RESUME], [_save(n) for n in order[:8]], [_save(n) for n in order[8:16]],
                   [_save(n) for n in order[16:]]]
    engine.send(cj, "continua", "finto", mail=True, tools="write")
    assert wait_until(lambda: not engine.busy(), 20000)
    r = config.load_chat(cj)["messages"][-1]["mail_job"]
    assert (r["done"], r["new_files"], len(list(job_dir.iterdir()))) == (20, 20, 20), r
    # annullato a lavoro finito (prova sulla posta vera del 2026-12-29)
    assert engine.undo_answer(cj, 3) == {"failed": [], "in_trash": []}
    r = config.load_chat(cj)["messages"][3]["mail_job"]
    assert (r["done"], r["left"], r["new_files"], len(list(job_dir.iterdir()))) == (0, 20, 0, 0), r
    fake.script = [[RESUME], [_save(n) for n in order[:8]], [_save(n) for n in order[8:16]],
                   [_save(n) for n in order[16:]]]
    engine.send(cj, "continua", "finto", mail=True, tools="write")
    assert wait_until(lambda: not engine.busy(), 20000)
    assert len(list(job_dir.iterdir())) == 20
    engine.delete_chat(cj)

    # il modello risponde subito: si riprende, ma non all'infinito
    fake.script = [[START_JOB]]
    n0 = len(payloads)
    cj = engine.send(None, "salva le fatture", "finto", mail=True, tools="write",
                     attachments=att)
    assert wait_until(lambda: not engine.busy(), 20000)
    sent = payloads[n0:]
    assert len(sent) == 4, len(sent)                         # avvio, 2 tentativi, risposta finale
    end = sent[-1]["messages"][-1]["content"]
    assert "0 done, 0 skipped, 8 failed, 12 left" in end and "NOT handled" in end, end
    engine.delete_chat(cj)
finally:
    fake.script = []
    engine.change_requested.disconnect(_job_ok)
    fake.ps_ctx = engine._ctx_seen["finto"] = 8192
    secrets_store._keyring, mail._Session._open = orig_keyring, orig_open
    imap.close()
print("9l2. lavori su molte mail, a gruppi OK")

# --------------------------------------------- 9m. calendario (0.9, C4)
# 📅 per chat: i tool arrivano anche con 🔧 spento e senza la posta, l'evento
# passa dalla scheda di conferma, il testo letto blocca le query web.
from fake_caldav import HOME, PASSWORD, USER, FakeCalDav, ics, vevent  # noqa: E402

from olladesk import calendar_account, calendar_tools  # noqa: E402

cald = FakeCalDav()
day = datetime.date.today() + datetime.timedelta(days=2)
cald.files[HOME + "personale/a.ics"] = ics(*vevent(
    "a", f"DTSTART;VALUE=DATE:{day:%Y%m%d}", "SUMMARY:Visita dal dottor Bianchi in via Garibaldi"))
orig_keyring = secrets_store._keyring
secrets_store._keyring = lambda: _KR()
views: list[dict] = []
decision = [write_tools.APPLY]


def _decide(_cid, view):
    views.append(view)
    if decision[0]:
        engine.resolve_change(view["id"], decision[0])
    if len(decision) > 1:
        decision.pop(0)


engine.change_requested.connect(_decide)
new_event_call = {"name": "add_event", "arguments": {"title": "Dentista", "start": f"{day} 15:30"}}
try:
    assert not engine.calendar_available()
    entry = {"id": "c1", "preset": "custom", "url": cald.url, "username": USER}
    engine.set_settings({**engine.settings, "calendar_accounts": [entry], "calendar_default": "c1"})
    assert not engine.calendar_available()                  # manca la password
    secrets_store.save_calendar_password(calendar_account.password_key(entry), PASSWORD)
    engine.set_settings(dict(engine.settings))
    assert engine.calendar_available()

    fake.write_rounds = [[{"name": "list_events", "arguments": {}}], [new_event_call]]
    n0 = len(payloads)
    cc = engine.send(None, "modifica il calendario", "finto", calendar=True)
    assert wait_until(lambda: not engine.busy())
    assert sorted(t["function"]["name"] for t in payloads[n0]["tools"]) == [
        "add_event", "delete_event", "list_events"]
    system = payloads[n0]["messages"][0]["content"]
    assert calendar_tools.calendar_note(datetime.date.today()) in system
    assert tools.today_note(datetime.date.today()) in system
    assert "Bianchi" in payloads[n0 + 1]["messages"][-1]["content"]
    assert payloads[n0 + 1]["messages"][-1]["content"].startswith(calendar_tools.CALENDAR_DATA_OPEN)
    assert "Event saved" in payloads[n0 + 2]["messages"][-1]["content"]
    assert [v["kind"] for v in views] == ["event"] and "Titolo: Dentista" in views[0]["diff"]
    assert len(cald.files) == 2 and cald.methods().count("PUT") == 1
    saved = config.load_chat(cc)
    assert saved["calendar"] is True and "tools" not in saved and "mail" not in saved

    assert calendar_tools.MAIL_NOTE not in system           # solo con ✉ acceso

    # C6: con ✉ e 📅 insieme la nota sulle mail e il riferimento nell'evento
    imap2, orig_open = _mail_server(), mail._Session._open
    mail._Session._open = lambda self: imaplib.IMAP4("127.0.0.1", imap2.port, timeout=5)
    settings0 = engine.settings
    try:
        secrets_store.save_mail_password(FakeImap.USER, FakeImap.PASSWORD)
        engine.set_settings({**engine.settings, "mail_default": "m1", "mail_accounts": [
            {"id": "m1", "preset": "gmail", "address": FakeImap.USER, "host": "imap.gmail.com",
             "port": 993}]})
        fake.write_rounds = [[{"name": "search_mail", "arguments": {"query": "cena"}}],
                             [{"name": "add_event", "arguments": {
                                 "title": "Cena", "start": f"{day} 20:30", "mail_uid": "1001"}}]]
        n0 = len(payloads)
        cm = engine.send(None, "modifica dalla posta", "finto", calendar=True, mail=True)
        assert wait_until(lambda: not engine.busy())
        assert calendar_tools.MAIL_NOTE in payloads[n0]["messages"][0]["content"]
        assert "Event saved" in payloads[n0 + 2]["messages"][-1]["content"]
        assert "Dalla mail «Cena di Natale» di Marco" in views[-1]["diff"]
        engine.delete_chat(cm)
        cald.files.popitem()
        cald.requests.pop()
    finally:
        engine.set_settings(settings0)
        mail._Session._open = orig_open
        imap2.close()

    # rifiutato: niente nel calendario, e il modello lo sa
    decision[0], fake.write_rounds = write_tools.REJECT, [[new_event_call]]
    n0 = len(payloads)
    engine.send(cc, "modifica ancora", "finto")
    assert wait_until(lambda: not engine.busy())
    assert "did not allow" in payloads[n0 + 1]["messages"][-1]["content"]
    assert cald.methods().count("PUT") == 1

    # Stop con la scheda aperta: niente si salva
    decision[0] = ""
    n_views = len(views)
    engine.send(cc, "modifica di nuovo", "finto")
    assert wait_until(lambda: len(views) > n_views)
    engine.stop()
    assert wait_until(lambda: not engine.busy())
    assert cald.methods().count("PUT") == 1

    # Stop dopo un salvataggio senza risposta: la chat tiene l'avviso
    decision[:], cald.drop_put = [write_tools.APPLY, ""], True     # la seconda scheda aspetta
    fake.write_rounds = [[new_event_call], [{"name": "add_event", "arguments": {
        "title": "Seconda", "start": "2027-02-01"}}]]
    n_views, n_msgs = len(views), len(config.load_chat(cc)["messages"])
    engine.send(cc, "modifica e perdi la risposta", "finto")
    assert wait_until(lambda: len(views) == n_views + 2)
    assert cald.methods().count("PUT") == 2
    engine.stop()
    assert wait_until(lambda: not engine.busy())
    kept = config.load_chat(cc)["messages"]
    assert len(kept) == n_msgs + 2 and "may or may not have been saved" in str(kept[-1]["tool_rounds"]), kept[-1]
    cald.drop_put = False

    # il testo degli eventi non esce verso la ricerca web
    engine._calendar_on = True
    reg = engine._tools_for(saved, web=True)
    tools.run_call(reg, {"name": "list_events", "arguments": {}})
    out, err = tools.run_call(reg, {"name": "web_search", "arguments": {
        "query": "Visita dal dottor Bianchi in via Garibaldi"}})
    assert err and "the calendar or a command" in out, out
    engine._calendar_on = False
    engine._close_gate()

    # accorciato nei turni dopo, il riquadro resta chiuso
    long = {"role": "assistant", "content": "ok", "tool_rounds": [{"calls": [
        {"name": "list_events", "arguments": {}, "result": calendar_tools.untrusted("x" * 5000)}]}]}
    from olladesk.engine import _assistant_messages  # noqa: E402
    short = _assistant_messages(long, full_results=False)[1]["content"]
    assert len(short) < 1500 and calendar_tools.CALENDAR_DATA_CLOSE in short[-400:]

    engine.set_chat_calendar(cc, False)
    assert "calendar" not in config.load_chat(cc)
    n0 = len(payloads)
    engine.send(cc, "ciao", "finto")
    assert wait_until(lambda: not engine.busy())
    assert "tools" not in payloads[n0]
    engine.delete_chat(cc)
finally:
    engine.change_requested.disconnect(_decide)
    secrets_store._keyring = orig_keyring
    fake.write_rounds = []
    cald.close()
print("9m. calendario per chat, conferma degli eventi OK")

# ------------------------------- 10. più server: la risposta resta su uno solo

here = engine.settings
engine.tools = tools.ToolRegistry([tools.Tool("eco", "Ripete il testo", _eco)])
other = FakeOllama()
other.version, other.capabilities, other.ps_ctx = "0.12.0-colibri", ["completion", "tools"], 65536
two = {**here, "servers": [{"id": "s1", "name": "Ollama", "host": fake.host, "model": ""},
                           {"id": "s2", "name": "Colibrì", "host": other.host, "model": ""}]}
engine.set_settings({**two, "host": fake.host, "server": "s1"})
fake.capabilities = ["completion", "tools"]
fake.digest = "con-tools"
engine.refresh_models()
assert wait_until(lambda: engine.tools_supported("finto"))
switched: list[str] = []
engine.server_changed.connect(lambda: switched.append(engine.host))


def _switch(_cid, ev):
    if ev["state"] == "started" and engine.settings["host"] == fake.host:
        engine.set_settings({**two, "host": other.host, "server": "s2"})


engine.tool_activity.connect(_switch)
n0 = len(payloads)
mid = engine.send(None, "strumento", "finto", tools=True)
assert wait_until(lambda: not engine.busy())
engine.tool_activity.disconnect(_switch)
# il giro con i risultati andava al server nuovo (prova del 2026-12-30)
assert len(payloads) == n0 + 2 and not other.payloads, (len(payloads) - n0, other.payloads)
assert "Ho letto" in engine.chat(mid)["messages"][-1]["content"]
assert engine.chat(mid)["server"] == "s1"
assert switched == [other.host] and engine.host == other.host
assert wait_until(lambda: engine.model_caps("finto") is not None and engine.online())

# Colibrì: «num_ctx» non conta e «vision» arriva solo a modello caricato
assert engine.fixed_context() and engine.context_window("finto", {"num_ctx": 4096}) is None
assert "vision" not in engine.model_caps("finto")
other.capabilities = ["completion", "tools", "vision"]
engine.send(mid, "ciao", "finto")
assert wait_until(lambda: not engine.busy() and "vision" in (engine.model_caps("finto") or []))
assert engine.chat(mid)["server"] == "s2" and other.payloads
assert engine.context_window("finto", {"num_ctx": 4096}) == 65536

# GPU occupata: dal telefono si avvisa a invio già partito
fake.loaded, other.loaded = [{"name": "finto-due", "size_vram": 5_000_000_000}], []
events.clear()
engine.warn_gpu(mid, "finto")
assert wait_until(lambda: any(e[0] == "notice" and "finto-due (5.0 GB)" in e[2] for e in events))
other.loaded = [{"name": "finto", "size_vram": 0}]      # già caricato: niente avviso
events.clear()
assert wait_until(lambda: engine._gpu_worker is None)
engine.warn_gpu(mid, "finto")
assert wait_until(lambda: engine._gpu_worker is None)
wait_until(lambda: False, 100)
assert not any(e[0] == "notice" for e in events), events
engine.delete_chat(mid)
engine.set_settings(here)
other.close()
print("10. più server OK")

# ---------------------------------------------------------------- chiusura

from olladesk.ollama_client import shutdown_workers  # noqa: E402

shutdown_workers(engine.shutdown())
assert engine.send(None, "dopo la chiusura", "finto") is None
wait_until(lambda: False, 200)   # consegna dei segnali in coda
fake.close()
assert not slot_errors, f"eccezioni negli slot: {slot_errors}"
print("ENGINE OK")
