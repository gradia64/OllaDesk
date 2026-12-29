"""Sincronizzazione dal vivo telefono ↔ PC (fase 3): finto Ollama, nessuna rete.

Copre lo stream globale /api/events (elenco e stato occupato con la
conversazione attiva), una risposta partita dal PC vista dal telefono e,
sulla finestra, la navigazione durante una generazione partita dal
telefono: pulsante ➤ sulle altre chat, invio rifiutato con un avviso,
risposta in corso ricostruita riaprendo la sua chat, stop con ■.

Uso:  python3 tests/sync_test.py   (nessuna rete, nessun Ollama)
"""
import os
import socket
import sys
import tempfile
import time
import traceback

# i test confrontano i testi in italiano (la lingua sorgente), qualunque
# sia la lingua del sistema: anche nella prova dell'AppImage e in inglese
os.environ["OLLADESK_LANG"] = "it"

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="olladesk_sync_config_")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication

from fake_ollama import MODELS, FakeOllama
from olladesk import config

slot_errors = []


def _hook(*exc):
    slot_errors.append(exc)
    traceback.print_exception(*exc)


sys.excepthook = _hook

app = QApplication([])
fake = FakeOllama()
# solo «finto-due» sa usare i tool: serve al pulsante degli strumenti (7)
fake.model_caps["finto-due"] = ["completion", "tools"]
# il primo modello dichiara i livelli di ragionamento
fake.model_thinking["finto"] = {"values": [False, "low", "high"], "default": "high"}


def wait_until(pred, ms=5000):
    deadline = time.monotonic() + ms / 1000
    while not pred() and time.monotonic() < deadline:
        loop = QEventLoop()
        QTimer.singleShot(10, loop.quit)
        loop.exec()
    return pred()


probe = socket.socket()
probe.bind(("127.0.0.1", 0))
PORT = probe.getsockname()[1]
probe.close()
s = config.load_settings()
# niente controlli di rete (vedi companion_send_test: il worker della release
# di Ollama, ancora vivo all'uscita, faceva abortire il processo)
s.update(host=fake.host, companion=True, companion_port=PORT,
         app_update_check=False, ollama_update_check=False, tray_icon=False)
config.save_settings(s)
for cid, title in (("chat_a", "Chat A"), ("chat_b", "Chat B")):
    config.save_chat({"id": cid, "title": title, "model": "finto", "updated": 1,
                      "messages": [{"role": "user", "display": f"inizio {title}", "ts": 1},
                                   {"role": "assistant", "content": "ok", "ts": 2}]})

import companion_client as h  # noqa: E402

from olladesk.main_window import MainWindow  # noqa: E402

win = MainWindow()
win._sync_companion()
assert win._companion.state() == "running"
assert wait_until(lambda: win.engine.model_names() == MODELS)
# all'avvio nessun modello è scelto: il selettore mostra il segnaposto
assert win.model_combo.isEnabled() and win.model_combo.count() == len(MODELS)
assert win.model_combo.currentIndex() == -1 and win.current_model() is None
assert win.model_combo.placeholderText() == "Seleziona il modello"
# le capacità arrivano per tutti i modelli (servono a filtrare il
# selettore), ma senza modello scelto non c'è nessun badge
assert wait_until(lambda: sorted(fake.shows) == sorted(MODELS)), fake.shows
assert all(b.isHidden() for b in win.cap_badges.values())
# l'invio senza modello è rifiutato con un avviso, senza creare chat
n_chats = len(win.engine.chats())
notes = []
real_note = win.chat_area.add_system_note
win.chat_area.add_system_note = notes.append
win.chat_area.input.setPlainText("senza modello")
win.chat_area._emit_send()
win.chat_area.add_system_note = real_note
assert len(notes) == 1 and notes[0].startswith("Nessun modello selezionato"), notes
assert not win.engine.busy() and win._view_id is None
assert len(win.engine.chats()) == n_chats
assert win.chat_area.input.toPlainText() == "senza modello"
win.chat_area.input.clear()
# ricaricare l'elenco non sceglie un modello da solo
win._set_models(win.engine.model_names())
assert win.model_combo.currentIndex() == -1
win.model_combo.setCurrentIndex(win.model_combo.findData(MODELS[0]))
assert win.current_model() == MODELS[0]
# ricaricare l'elenco tiene il modello scelto
win._set_models(win.engine.model_names())
assert win.current_model() == MODELS[0]
# capacità del modello scelto da /api/show: badge accanto al selettore
assert wait_until(lambda: not win.cap_badges["vision"].isHidden())
assert not win.cap_badges["thinking"].isHidden() and win.cap_badges["tools"].isHidden()
assert win.model_combo.currentData() in fake.shows
# livello di ragionamento: la freccia di 🧠 c'è solo con i modelli che ne
# dichiarano, e la scelta resta al modello quando se ne prova un altro
assert not win.chat_area.think_menu_btn.isHidden()
low = win.chat_area._think_menu.actions()[-2]
assert low.text() == "Basso"
low.trigger()
assert win.engine.think_level(MODELS[0]) == "low"
assert config.load_settings()["think_levels"] == {MODELS[0]: "low"}
win.model_combo.setCurrentIndex(win.model_combo.findData("finto-due"))
assert win.chat_area.think_menu_btn.isHidden() and win.engine.think_level("finto-due") == ""
win.model_combo.setCurrentIndex(win.model_combo.findData(MODELS[0]))
assert "Livello: Basso" in win.chat_area.think_btn.toolTip()
win.chat_area._think_menu.actions()[0].trigger()
assert config.load_settings()["think_levels"] == {}
h.setup(PORT, wait_until)
TOKEN = h.pair(win._companion.auth)
engine = win.engine


def bubbles():
    return win.chat_area.msgs.count() - 1   # l'indice 0 è lo stretch


# ------------------------------------------- 1. stream globale dell'elenco

st, data = h.get_json("/api/chats", TOKEN)
assert st == 200 and data["active"] is None and isinstance(data["seq"], int)
glob = h.SSE(f"/api/events?after={data['seq']}", TOKEN)
assert wait_until(lambda: glob.of("busy"))          # stato iniziale
win._open_chat("chat_a")
win.chat_area.input.setPlainText("dal PC")
win.chat_area._emit_send()
assert wait_until(lambda: not engine.busy())
assert wait_until(lambda: glob.of("chats"))
# busy:false arriva dopo chats (prima si salva, poi si torna idle): va atteso
assert wait_until(lambda: len(glob.of("busy")) >= 3), glob.of("busy")   # iniziale, True, False
busy = glob.of("busy")[1:]
assert busy[0] == {"busy": True, "chat_id": "chat_a"} and busy[-1] == {"busy": False, "chat_id": ""}
assert not set(glob.kinds()) & {"start", "answer", "user", "done"}, glob.kinds()
glob.close()
print("1. stream globale: elenco e conversazione attiva OK")

# ------------------- 2. il telefono vede una risposta partita dal PC

st, snap = h.get_json("/api/chats/chat_a", TOKEN)
phone = h.SSE(f"/api/chats/chat_a/events?after={snap['seq']}", TOKEN)
assert wait_until(lambda: phone.of("busy"))
win.chat_area.input.setPlainText("ancora dal PC")
win.chat_area._emit_send()
assert wait_until(lambda: "done" in phone.kinds())
k = phone.kinds()
assert k.index("user") < k.index("start") < k.index("done"), k
assert "ancora dal PC" in phone.of("user")[0]["html"]
assert "<b>mondo</b>" in phone.of("answer")[-1]["html"]
phone.close()
print("2. risposta partita dal PC vista dal telefono OK")

# --------- 3. il telefono genera in B mentre il PC guarda A: navigazione

fake.release.clear()
st, res = h.post_json("/api/send", {"text": "rispondi lento", "model": "finto",
                                    "chat_id": "chat_b"}, TOKEN)
assert st == 200, res
assert wait_until(lambda: engine.partial()[0] == "parziale ")
st, data = h.get_json("/api/chats", TOKEN)
assert data["active"] == "chat_b"

# A è ancora aperta: ➤, elenco attivo, invio rifiutato con un avviso
assert win._view_id == "chat_a"
assert win.chat_area.send_btn.property("mode") == "send"
assert win.sidebar.list.isEnabled() and win.sidebar.new_btn.isEnabled()
n = bubbles()
win.chat_area.input.setPlainText("non deve partire")
win.chat_area._emit_send()
assert bubbles() == n + 1, "manca l'avviso «sta già rispondendo»"
assert win.chat_area.input.toPlainText() == "non deve partire"
assert engine.active_chat_id() == "chat_b"

# nuova chat durante la generazione: consentito
win._new_chat()
assert win._view_id is None and win.chat_area.send_btn.property("mode") == "send"
# la nuova chat non eredita il modello di quella vista prima
assert win.model_combo.currentIndex() == -1 and win.current_model() is None
assert all(b.isHidden() for b in win.cap_badges.values())
win._set_models(win.engine.model_names())   # ↻: resta sul segnaposto
assert win.current_model() is None

# riaprendo B la risposta in corso riappare con il testo già ricevuto
win._open_chat("chat_b")
assert win.chat_area.send_btn.property("mode") == "stop"
assert wait_until(lambda: win.chat_area._stream_widget is not None
                  and "parziale" in win.chat_area._stream_widget.raw)
# il cambio tema la ricostruisce (prima si saltava durante la generazione)
win._rerender_messages()
assert wait_until(lambda: win.chat_area._stream_widget is not None
                  and "parziale" in win.chat_area._stream_widget.raw)

# ■ dal PC ferma la risposta del telefono e conserva il testo
win.chat_area._on_button()
assert not engine.busy()
assert config.load_chat("chat_b")["messages"][-1]["content"] == "parziale "
assert win.chat_area.send_btn.property("mode") == "send"
fake.release.set()
print("3. PC libero di navigare durante la risposta del telefono OK")

# ------- 4. il PC lascia la sua chat durante la risposta e la ritrova

fake.release.clear()
win._open_chat("chat_a")
win.chat_area.input.setPlainText("rispondi lento")
win.chat_area._emit_send()
assert wait_until(lambda: engine.partial()[0] == "parziale ")
win._open_chat("chat_b")
assert win.chat_area.send_btn.property("mode") == "send"
fake.release.set()
assert wait_until(lambda: not engine.busy())
assert config.load_chat("chat_a")["messages"][-1]["content"] == "parziale e finale"
win._open_chat("chat_a")
assert win.current_chat["messages"][-1]["content"] == "parziale e finale"
assert win.chat_area._stream_widget is None and win.chat_area.send_btn.property("mode") == "send"
print("4. risposta del PC completata in background OK")

# ------------------------------- 5. rinomina ed elimina dal telefono

for body, status in (({"chat_id": "chat_a", "title": "   "}, 400),
                     ({"chat_id": "chat_a", "title": "x" * 201}, 400),
                     ({"chat_id": "nessuna", "title": "ok"}, 404),
                     ({"chat_id": "../x", "title": "ok"}, 400)):
    assert h.post_json("/api/rename", body, TOKEN)[0] == status, body
st, _d = h.post_json("/api/rename", {"chat_id": "chat_a", "title": "  Nuovo titolo  "}, TOKEN)
assert st == 200
assert config.load_chat("chat_a")["title"] == "Nuovo titolo"
assert wait_until(lambda: any(
    win.sidebar.list.item(i).toolTip() == "Nuovo titolo" or "Nuovo titolo" in win.sidebar.list.item(i).text()
    for i in range(win.sidebar.list.count())))

# il PC guarda B, il telefono la elimina mentre risponde: risposta
# fermata, file cancellato, finestra tornata alla pagina iniziale
fake.release.clear()
win._open_chat("chat_b")
win.chat_area.input.setPlainText("rispondi lento")
win.chat_area._emit_send()
assert wait_until(lambda: engine.partial()[0] == "parziale ")
st, _d = h.post_json("/api/delete", {"chat_id": "chat_b"}, TOKEN)
assert st == 200
assert not engine.busy() and config.load_chat("chat_b") is None
assert win._view_id is None and win.current_chat is None
assert win.chat_area.send_btn.property("mode") == "send"
assert "chat_b" not in [c["id"] for c in engine.chats()]
assert h.post_json("/api/delete", {"chat_id": "chat_b"}, TOKEN)[0] == 404
fake.release.set()
print("5. rinomina ed eliminazione dal telefono, PC aggiornato OK")

# ------------------------------- 6. archivio dal telefono

for body, status in (({"chat_id": "chat_a"}, 400),
                     ({"chat_id": "chat_a", "archived": "sì"}, 400),
                     ({"chat_id": "nessuna", "archived": True}, 404)):
    assert h.post_json("/api/archive", body, TOKEN)[0] == status, body


def sidebar_ids():
    return [d for i in range(win.sidebar.list.count()) if (d := win.sidebar.list.item(i).data(256))]


assert "chat_a" in sidebar_ids() and win.sidebar.archive_btn.isHidden()
assert h.post_json("/api/archive", {"chat_id": "chat_a", "archived": True}, TOKEN)[0] == 200
assert config.load_chat("chat_a")["archived"] is True
assert wait_until(lambda: "chat_a" not in sidebar_ids())
assert not win.sidebar.archive_btn.isHidden()
st, data = h.get_json("/api/chats", TOKEN)
assert st == 200 and next(c for c in data["chats"] if c["id"] == "chat_a")["archived"] is True
st, data = h.get_json("/api/chats/chat_a", TOKEN)
assert st == 200 and data["archived"] is True
# vista «Archivio» sul PC, poi ripristino dal telefono
win.sidebar.archive_btn.click()
assert win.sidebar.showing_archive() and sidebar_ids() == ["chat_a"]
assert h.post_json("/api/archive", {"chat_id": "chat_a", "archived": False}, TOKEN)[0] == 200
assert wait_until(lambda: not win.sidebar.showing_archive() and "chat_a" in sidebar_ids())
assert "archived" not in config.load_chat("chat_a")
print("6. archivio dal telefono, PC aggiornato OK")

# ------------------------------- 6b. progetti (G1): si vedono dal telefono

win.sidebar.projectCreated.emit("Fatture", "chat_a")
pid = engine.projects()[0]["id"]
st, data = h.get_json("/api/chats", TOKEN)
assert st == 200 and [(p["id"], p["name"], p["count"]) for p in data["projects"]] == [(pid, "Fatture", 1)]
assert next(c for c in data["chats"] if c["id"] == "chat_a")["project"] == pid
assert all(c["project"] == "" for c in data["chats"] if c["id"] != "chat_a")
assert h.get_json("/api/chats/chat_a", TOKEN)[1]["project"] == pid
win._open_chat("chat_a")
assert "chat_a" in sidebar_ids()
win.sidebar.projectDeleted.emit(pid)
st, data = h.get_json("/api/chats", TOKEN)
assert data["projects"] == [] and all(c["project"] == "" for c in data["chats"])
assert h.get_json("/api/chats/chat_a", TOKEN)[1]["project"] == "" and "chat_a" in sidebar_ids()
# «+» accanto a un progetto: la chat nuova nasce lì; se il progetto sparisce
# prima dell'invio, o si apre un'altra chat, nasce nell'elenco generale
pid = engine.create_project("Viaggi")
label = win.chat_area.project_label


def new_from_pc(text):
    win.chat_area.input.setPlainText(text)
    win.chat_area._emit_send()
    assert wait_until(lambda: win._view_id and not engine.busy())
    return config.load_chat(win._view_id).get("project", "")


model_at = max(win.model_combo.findData("finto"), 0)
win.sidebar.newChatInProject.emit(pid)
assert win._view_id is None and "Viaggi" in label.text() and not label.isHidden()
engine.rename_project(pid, "Vacanze")
assert "Vacanze" in label.text()
win.model_combo.setCurrentIndex(model_at)
assert new_from_pc("volo") == pid and win._view_id in sidebar_ids()
win._new_chat()
assert label.isHidden()
win.model_combo.setCurrentIndex(model_at)
assert new_from_pc("altro") == ""
win.sidebar.newChatInProject.emit(pid)
win._open_chat("chat_a")
assert win._new_project == "" and label.isHidden()
st, res = h.post_json("/api/send", {"text": "dal telefono", "model": "finto", "project": pid}, TOKEN)
assert st == 200 and wait_until(lambda: not engine.busy()), res
assert config.load_chat(res["chat_id"])["project"] == pid
for bad in ("../x", ["p"], 3):
    assert h.post_json("/api/send", {"text": "x", "model": "finto", "project": bad}, TOKEN)[0] == 400
win.sidebar.newChatInProject.emit(pid)
engine.delete_project(pid)
assert win._new_project == "" and label.isHidden()
win._open_chat("chat_a")
print("6b. progetti sul PC e sul telefono OK")

# ------------------------------- 6c. impostazioni del progetto (G2)

docs = os.path.join(tempfile.mkdtemp(), "Fatture")
os.makedirs(docs)
mio = os.path.join(os.path.dirname(docs), "mio.txt")
open(mio, "w").write("x")
pid = engine.create_project("Fatture")
area = win.chat_area


def paths():
    return [a["path"] for a in area.attachments()]


conf = {"paths": [docs, docs + "-sparita"], "tools": "write", "model": "finto"}
assert engine.set_project_settings(pid, conf)
win._new_chat()
area.add_attachment_paths([mio])           # messo dall'utente: non si tocca
win.sidebar.newChatInProject.emit(pid)
assert paths() == [mio, docs] and area.tools_level() == "write"
assert win.current_model() == "finto" and "Fatture-sparita" in label.text()
# cambiando chat senza inviare, cartella e livello non passano all'altra
win._open_chat("chat_a")
assert paths() == [mio] and area.tools_level() == "off" and label.isHidden()
win.sidebar.newChatInProject.emit(pid)
win.sidebar.newChatInProject.emit(pid)
assert paths() == [mio, docs]
win._new_chat()
assert paths() == [mio] and area.tools_level() == "off"
# progetto eliminato con la chat nuova aperta: torna una chat qualsiasi
gone = engine.create_project("Altro")
engine.set_project_settings(gone, conf)
win.sidebar.newChatInProject.emit(gone)
engine.delete_project(gone)
assert paths() == [mio] and area.tools_level() == "off" and win._new_project == ""
area.clear_attachments()
# ciò che l'utente cambia prima di inviare vale; poi il progetto non tocca la chat
win.sidebar.newChatInProject.emit(pid)
area.set_tools("read")
assert new_from_pc("leggi") == pid and paths() == [] and win._new_project == ""
born = win._view_id
assert config.load_chat(born)["tools"] is True and engine.shared_items(born)[0]["path"] == docs
engine.set_project_settings(pid, {**conf, "paths": [], "tools": "off"})
assert config.load_chat(born)["tools"] is True and len(engine.shared_items(born)) == 1

# finestra: «Salva» e «Annulla», da una chat e con la chat nuova già aperta
from PySide6.QtWidgets import QDialog  # noqa: E402
from olladesk import main_window as mw  # noqa: E402

shown = []


class FakeDialog(mw.ProjectSettingsDialog):
    result_code = QDialog.DialogCode.Rejected

    def exec(self):
        shown.append(self)
        return self.result_code


real_dialog, mw.ProjectSettingsDialog = mw.ProjectSettingsDialog, FakeDialog
win.sidebar.projectSettingsFromChat.emit(pid, born)
assert shown[-1].settings()["paths"] == [docs] and engine.project_settings(pid)["paths"] == []
FakeDialog.result_code = QDialog.DialogCode.Accepted
win.sidebar.newChatInProject.emit(pid)
assert paths() == []
win.sidebar.projectSettingsFromChat.emit(pid, born)
assert engine.project_settings(pid)["paths"] == [docs] and engine.project_settings(pid)["tools"] == "read"
assert paths() == [docs] and area.tools_level() == "read"      # la chat nuova aperta le prende
win.sidebar.projectSettingsRequested.emit(pid)
assert len(shown) == 3 and shown[-1].settings() == engine.project_settings(pid)
mw.ProjectSettingsDialog = real_dialog

# dal telefono: la chat nuova nasce con le scelte del progetto, lette dal PC
real_mail, engine.mail_available = engine.mail_available, lambda: True
real_boxes = engine.settings.get("mail_accounts")
engine.settings["mail_accounts"] = [
    {"id": i, "name": n, "address": f"{i}@example.org", "host": "imap.example.org"}
    for i, n in (("mb1", "Casa"), ("mb2", "Lavoro"))]
engine.set_project_settings(pid, {**conf, "mail": True, "mail_account": "mb2"})
url = f"/api/projects/{pid}/start"
st, start = h.get_json(url, TOKEN)
assert st == 200 and start["shared"] == [{"name": "Fatture", "dir": True}], start
assert (start["tools"], start["tools_on"], start["mail_on"], start["mailbox"], start["model"]) == (
    "write", True, True, "Lavoro", "finto")
assert len(start["warnings"]) == 1 and "Fatture-sparita" in start["warnings"][0]
assert os.path.dirname(docs) not in repr(start)              # solo nomi, mai percorsi del PC
assert h.get_json(url, None)[0] == 401
assert h.get_json("/api/projects/nessuno/start", TOKEN)[0] == 404


def from_phone(**k):
    st, res = h.post_json("/api/send", {"text": "dal telefono", "model": "finto", **k}, TOKEN)
    assert st == 200 and wait_until(lambda: not engine.busy()), res
    return config.load_chat(res["chat_id"])


# la pagina non può accendere altro: i campi in più non contano
c = from_phone(project=pid, tools="full", calendar=True, mail_account="mb1")
assert (c["project"], c["tools"], c["mail"], c["mail_account"]) == (pid, "write", True, "mb2"), c
assert [s["path"] for s in engine.shared_items(c["id"])] == [docs] and not c.get("calendar")
seen = h.get_json(f"/api/chats/{c['id']}", TOKEN)[1]
assert seen["shared"] == start["shared"] and seen["mailbox"] == "Lavoro" and seen["tools_on"]
# una chat che c'è già non cambia, e fuori dal progetto si nasce come sempre
engine.set_project_settings(pid, {"tools": "off"})
again = from_phone(project=pid, chat_id=c["id"])
assert again["tools"] == "write" and again["mail"] is True
engine.set_project_settings(pid, conf)
plain = from_phone()
assert not plain.get("tools") and not plain.get("mail") and engine.shared_items(plain["id"]) == []
# Ollama su un altro computer: con la posta accesa dal progetto si dice prima
engine.set_project_settings(pid, {"mail": True, "mail_account": "mb1"})
host, engine.settings["host"] = engine.settings["host"], "http://192.168.1.50:11434"
warn = h.get_json(url, TOKEN)[1]["warnings"]
engine.settings["host"] = host
assert len(warn) == 1 and "192.168.1.50" in warn[0] and not warn[0].startswith("⚠"), warn
engine.mail_available = real_mail
if real_boxes is None:
    engine.settings.pop("mail_accounts", None)
else:
    engine.settings["mail_accounts"] = real_boxes
engine.delete_project(pid)
assert from_phone(project=pid).get("project", "") == ""       # eliminato intanto: elenco generale
win._open_chat("chat_a")
print("6c. impostazioni del progetto: chat nuova pronta, finestra, nessun passaggio ad altre chat OK")

# ------------------------------- 7. livello degli strumenti (T2, 0.5 W1)

from olladesk import tools as tools_mod  # noqa: E402

btn = win.chat_area.tools_btn
level = win.chat_area.tools_level
pick = lambda lv: win.chat_area._tools_actions[lv].trigger()  # noqa: E731 — voce del menu 🔧
win._new_chat()
# il pulsante dipende solo dal modello: i tool sui file condivisi ci sono sempre
engine.tools = tools_mod.ToolRegistry([tools_mod.Tool("eco", "Ripete", lambda a: "eco")])
win.model_combo.setCurrentIndex(win.model_combo.findData("finto"))
assert btn.isHidden() and level() == "off"           # modello senza tool: niente pulsante
win.model_combo.setCurrentIndex(win.model_combo.findData("finto-due"))
assert wait_until(lambda: not btn.isHidden()) and level() == "off"   # spento di default
assert btn.menu() is not None and list(win.chat_area._tools_actions) == [
    "off", "read", "write", "full"]
pick("read")
n0 = len(fake.payloads)
win.chat_area.input.setPlainText("usa lo strumento")
win.chat_area._emit_send()
assert wait_until(lambda: not engine.busy())
cid7 = win._view_id
assert "tools" in fake.payloads[n0] and fake.payloads[n0]["model"] == "finto-due"
assert config.load_chat(cid7)["tools"] is True


def last_answer():
    row = win.chat_area.msgs.itemAt(bubbles()).widget()
    return win.chat_area._row_widget(row)


# T5: la bolla mostra le chiamate, richiuse; riaprendo la chat restano
ans = last_answer()
assert not ans.tools_btn.isHidden() and ans.tools_label.isHidden()
assert "Strumenti usati (1)" in ans.tools_btn.text(), ans.tools_btn.text()
ans.tools_btn.click()
assert not ans.tools_label.isHidden() and "✓ eco(testo=ciao)" in ans.tools_label.text()
win._open_chat("chat_a")
win._open_chat(cid7)
assert "Strumenti usati (1)" in last_answer().tools_btn.text()
# il telefono le vede nella conversazione (solo testo, già ridotte)
st, snap = h.get_json(f"/api/chats/{cid7}", TOKEN)
assert st == 200 and snap["messages"][-1]["tools"] == [
    {"name": "eco", "args": "testo=ciao", "result": "eco", "error": False, "running": False,
     "waiting": False, "outcome": ""}]
# stesso chat con un modello senza tool: pulsante nascosto, scelta salvata, niente tool
win.model_combo.setCurrentIndex(win.model_combo.findData("finto"))
assert btn.isHidden() and level() == "read"
win.chat_area.input.setPlainText("ciao senza")
win.chat_area._emit_send()
assert wait_until(lambda: not engine.busy())
assert "tools" not in fake.payloads[-1] and config.load_chat(cid7)["tools"] is True
# la scelta è della conversazione: un'altra chat ha la sua
win._open_chat("chat_a")
assert level() == "off"
win._open_chat(cid7)
assert level() == "read"
# dal telefono (senza interruttore) vale la scelta salvata nella chat
st, snap = h.get_json(f"/api/chats/{cid7}", TOKEN)
phone = h.SSE(f"/api/chats/{cid7}/events?after={snap['seq']}", TOKEN)
assert wait_until(lambda: phone.of("busy"))
n0 = len(fake.payloads)
st, res = h.post_json("/api/send", {"text": "usa lo strumento", "model": "finto-due",
                                    "chat_id": cid7}, TOKEN)
assert st == 200, res
assert wait_until(lambda: not engine.busy() and len(fake.payloads) > n0)
assert "tools" in fake.payloads[n0]
# T5 in diretta: le chiamate arrivano con la risposta e nel «done»
assert wait_until(lambda: "done" in phone.kinds())
assert any(a.get("tools") for a in phone.of("answer")), phone.of("answer")
assert phone.of("done")[-1]["tools"][0]["name"] == "eco"
phone.close()
# cambiarlo in una chat salvata vale subito, anche senza inviare
win.model_combo.setCurrentIndex(win.model_combo.findData("finto-due"))
pick("write")
assert config.load_chat(cid7)["tools"] == "write" and "Scrivere file" in btn.toolTip()
win._open_chat("chat_a")
win._open_chat(cid7)
assert level() == "write" and win.chat_area._tools_actions["write"].isChecked()
pick("off")
assert "tools" not in config.load_chat(cid7)
win._new_chat()
assert level() == "off"
print("7. livello degli strumenti per chat OK")

# ------------------------- 8. conferma delle modifiche nella bolla (0.5 W2)

from pathlib import Path  # noqa: E402

folder = Path(tempfile.mkdtemp()) / "progetto"
folder.mkdir()
(folder / "nota.txt").write_text("prima riga\n")
fake.write_rounds = [[{"name": "edit_file", "arguments": {
    "path": "progetto/nota.txt", "old_text": "prima", "new_text": "nuova"}}]]
win.model_combo.setCurrentIndex(win.model_combo.findData("finto-due"))
cid8 = engine.new_chat_id()
win._view_id = cid8
engine.send(cid8, "modifica la nota", "finto-due", tools="write",
            attachments=[{"path": str(folder), "name": "progetto/", "kind": "folder"}])
assert wait_until(lambda: engine.pending_change() is not None)
win._open_chat(cid8)                              # la chat nasce col primo messaggio


def card():
    w = win.chat_area._stream_widget
    return w.change_card if w is not None else None


assert wait_until(lambda: card() is not None)
assert "progetto/nota.txt" in card().title.text() and "+nuova riga" in card().diff.toPlainText()
assert "attende la tua conferma" in win.chat_area._stream_widget.tools_btn.text()
# il telefono vede l'attesa, ma non può approvare
st, snap = h.get_json(f"/api/chats/{cid8}", TOKEN)
phone = h.SSE(f"/api/chats/{cid8}/events?after={snap['seq']}", TOKEN)
assert wait_until(lambda: phone.of("answer")), phone.kinds()
assert phone.of("answer")[-1]["tools"][0]["waiting"] is True, phone.of("answer")
phone.close()
# cambiare conversazione non chiude la richiesta: riaprendo la chat torna
win._open_chat("chat_a")
assert card() is None and engine.pending_change() is not None
win._open_chat(cid8)
assert wait_until(lambda: card() is not None)
card().apply_btn.click()
assert wait_until(lambda: not engine.busy())
assert (folder / "nota.txt").read_text() == "nuova riga\n"
assert win.chat_area._stream_widget is None


def answers_with_undo():
    out = []
    for j in range(1, win.chat_area.msgs.count()):
        w = win.chat_area._row_widget(win.chat_area.msgs.itemAt(j).widget())
        if getattr(w, "role", "") == "assistant" and not w.undo_btn.isHidden():
            out.append(w)
    return out


# la risposta che ha cambiato il file riceve «Annulla le modifiche» (W4)
assert wait_until(lambda: len(answers_with_undo()) == 1)
# richiesta che arriva mentre si guarda un'altra chat: un avviso lo dice
notes = []
win.chat_area.add_system_note = notes.append
win._open_chat("chat_a")
fake.write_rounds = [[{"name": "edit_file", "arguments": {
    "path": "progetto/nota.txt", "old_text": "nuova", "new_text": "terza"}}]]
engine.send(cid8, "modifica ancora", "finto-due")
assert wait_until(lambda: engine.pending_change() is not None)
assert wait_until(lambda: notes) and "aspetta la tua conferma" in notes[0], notes
win.chat_area.add_system_note = real_note
# Rifiuta dalla scheda
win._open_chat(cid8)
assert wait_until(lambda: card() is not None)
card().reject_btn.click()
assert wait_until(lambda: not engine.busy())
assert (folder / "nota.txt").read_text() == "nuova riga\n"
# 9. annullare dalla bolla: conferma, file ripristinato, chiamata «annullata»
from PySide6.QtWidgets import QMessageBox  # noqa: E402

asked = []
real_exec = QMessageBox.exec
QMessageBox.exec = lambda box: asked.append(box.text()) or QMessageBox.StandardButton.Yes
assert len(answers_with_undo()) == 1
answers_with_undo()[0].undo_btn.click()
QMessageBox.exec = real_exec
assert asked and "Operazioni da annullare: 1" in asked[0], asked
assert (folder / "nota.txt").read_text() == "prima riga\n"
assert wait_until(lambda: not answers_with_undo())
undone_bubbles = [win.chat_area._row_widget(win.chat_area.msgs.itemAt(j).widget())
                  for j in range(1, win.chat_area.msgs.count())]
assert any("annullata" in w._tools_text() for w in undone_bubbles
           if getattr(w, "_tool_calls", None)), "esito «annullata» assente"
print("8b. annullare le modifiche dalla bolla OK")

# 8c. calendario (0.9, C5): 📅 nella finestra, scheda di conferma, telefono
from fake_caldav import PASSWORD, USER, FakeCalDav  # noqa: E402

from olladesk import calendar_account, secrets_store  # noqa: E402

cald, ring, real_ring = FakeCalDav(), {}, secrets_store._keyring


class _Ring:
    get_password = staticmethod(lambda svc, name: ring.get(name))
    set_password = staticmethod(lambda svc, name, val: ring.__setitem__(name, val))
    delete_password = staticmethod(lambda svc, name: ring.pop(name, None))


secrets_store._keyring = lambda: _Ring
area = win.chat_area
assert area.calendar_btn.isHidden()                       # nessun account
entry = {"id": "c1", "preset": "custom", "url": cald.url, "username": USER, "name": "Casa"}
secrets_store.save_calendar_password(calendar_account.password_key(entry), PASSWORD)
win.settings.update(calendar_accounts=[entry], calendar_default="c1")
engine.set_settings(win.settings)
win._new_chat()
win.model_combo.setCurrentIndex(win.model_combo.findData("finto-due"))
win._show_model_caps()
assert not area.calendar_btn.isHidden() and not area.calendar_active()
win.model_combo.setCurrentIndex(win.model_combo.findData("finto"))
assert area.calendar_btn.isHidden()                       # modello senza tool
win.model_combo.setCurrentIndex(win.model_combo.findData("finto-due"))
notes.clear()
area.add_system_note = notes.append
win.settings["host"], real_host = "http://192.168.1.50:11434", win.settings["host"]
area.calendar_btn.click()
assert len(notes) == 1 and "appuntamenti" in notes[0], notes      # Ollama altrove
win.settings["host"] = real_host
area.add_system_note = real_note
fake.write_rounds = [[{"name": "add_event", "arguments": {
    "title": "Dentista", "start": "2099-01-09 15:30", "note": "Portare le lastre"}}]]
area.input.setPlainText("modifica il calendario")
area._emit_send()
assert wait_until(lambda: card() is not None)
cid9 = win._view_id
assert "aggiungere un evento al calendario Città e casa" in card().title.text()
assert "Titolo: Dentista" in card().diff.toPlainText() and "PUT" not in cald.methods()
card().apply_btn.click()
assert wait_until(lambda: not engine.busy())
assert cald.methods().count("PUT") == 1 and "SUMMARY:Dentista" in "".join(cald.files.values())
assert config.load_chat(cid9)["calendar"] is True
st, data = h.get_json(f"/api/chats/{cid9}", TOKEN)
assert st == 200 and data["calendar_on"] is True and data["mail_on"] is False
win._open_chat(cid8)
assert not area.calendar_active()                         # vale per quella chat
win._open_chat(cid9)
assert area.calendar_active()
area.calendar_btn.click()
assert "calendar" not in config.load_chat(cid9)
win._open_chat(cid8)
secrets_store._keyring = real_ring
win.settings.update(calendar_accounts=[], calendar_default="")
engine.set_settings(win.settings)
engine.set_chat_calendar(cid9, True)            # la scelta resta, ma senza account non vale
assert h.get_json(f"/api/chats/{cid9}", TOKEN)[1]["calendar_on"] is False
engine.set_chat_calendar(cid9, False)
cald.close()
print("8c. calendario nella finestra OK")
# chiusura dell'app con una richiesta aperta (sotto): vale come rifiuto
fake.write_rounds = [[{"name": "edit_file", "arguments": {
    "path": "progetto/nota.txt", "old_text": "prima", "new_text": "altra"}}]]
engine.send(cid8, "modifica per l'ultima volta", "finto-due")
assert wait_until(lambda: engine.pending_change() is not None)
print("8. conferma delle modifiche nella bolla OK")

win._really_quit = True
win.close()
wait_until(lambda: False, 200)
fake.close()
assert not slot_errors, f"eccezioni negli slot: {slot_errors}"
print("SYNC OK")
