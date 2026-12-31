#!/usr/bin/env python3
"""Screenshot per i metadati AppStream e il README: docs/screenshots/*.png.

Uso:  python3 scripts/screenshots.py            # inglese → docs/screenshots/
      python3 scripts/screenshots.py --lang it  # → docs/screenshots/it/

AppStream mostra gli screenshot in inglese: è la lingua predefinita. Con
--lang l'interfaccia (OLLADESK_LANG) e le chat di esempio cambiano lingua.

Tutto è isolato: configurazione in una cartella temporanea con chat di
esempio, un finto Ollama locale con nomi di modelli realistici, finestre
disegnate offscreen (niente finestre sullo schermo né icona nella tray).
La companion ascolta solo su 127.0.0.1 e su una porta libera, mai sulla
8765 dell'app installata. La vista del telefono si cattura con Firefox
headless pilotato via Marionette, in un profilo temporaneo.
"""
import base64
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LANG = sys.argv[sys.argv.index("--lang") + 1] if "--lang" in sys.argv else "en"
if LANG not in ("en", "it"):
    sys.exit(f"lingua non supportata: {LANG} (en, it)")

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="olladesk_shots_")
os.environ["OLLADESK_LANG"] = LANG   # prima di importare olladesk

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_REL = os.path.join("docs", "screenshots", *([] if LANG == "en" else [LANG]))
OUT = os.path.join(ROOT, OUT_REL)
sys.path.insert(0, ROOT)

from PySide6.QtCore import QEventLoop, QPoint, QTimer  # noqa: E402
from PySide6.QtGui import QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel, QScrollArea, QToolButton  # noqa: E402

from olladesk import (  # noqa: E402
    calendar_account, config, mail, mail_account, mail_tools, secrets_store, web_search,
)


class _Keyring:
    """Portachiavi finto: gli screenshot non leggono né toccano quello vero."""

    def __init__(self):
        self.store = {}

    def get_password(self, service, name):
        return self.store.get((service, name))

    def set_password(self, service, name, value):
        self.store[(service, name)] = value

    def delete_password(self, service, name):
        self.store.pop((service, name), None)


KEYRING = _Keyring()
secrets_store._keyring = lambda: KEYRING

GB = 1024 ** 3
MODELS = [
    ("qwen3:8b", 5.2 * GB, "8.2B", "Q4_K_M"),
    ("gemma3:12b", 8.1 * GB, "12.2B", "Q4_K_M"),
    ("deepseek-r1:14b", 9.0 * GB, "14.8B", "Q4_K_M"),
    ("gpt-oss:20b", 13.0 * GB, "20.9B", "MXFP4"),
    ("llama3.2:3b", 2.0 * GB, "3.2B", "Q4_K_M"),
    ("nomic-embed-text:latest", 0.27 * GB, "137M", "F16"),
]


# ------------------------------------------------------------ finto Ollama

class _Ollama(BaseHTTPRequestHandler):
    def log_message(self, *_a):
        pass

    def do_GET(self):  # noqa: N802 (API http.server)
        if self.path == "/api/version":
            body = {"version": "0.40.2"}
        elif self.path == "/api/tags":
            body = {"models": [
                {"name": n, "model": n, "size": int(s), "modified_at": "2026-10-01T10:00:00Z",
                 "details": {"parameter_size": p, "quantization_level": q}}
                for n, s, p, q in MODELS]}
        else:
            self.send_error(404)
            return
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


    def do_POST(self):  # noqa: N802 (API http.server)
        # /api/show: capacità del modello (badge accanto al selettore)
        length = int(self.headers.get("Content-Length") or 0)
        name = json.loads(self.rfile.read(length) or b"{}").get("model", "")
        if self.path != "/api/show":
            self.send_error(404)
            return
        caps = ["completion"]
        if name.startswith(("qwen3", "deepseek-r1", "gpt-oss")):
            caps += ["thinking", "tools"]
        if name.startswith("gemma3"):
            caps.append("vision")
        body = {"capabilities": caps}
        if name.startswith("gpt-oss"):
            # livelli di ragionamento: la freccia accanto a 🧠
            body["thinking"] = {"values": ["low", "medium", "high"], "default": "medium"}
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


# --------------------------------------------------------- chat di esempio

TEXTS = {"it": {}, "en": {}}

TEXTS["it"]["code_answer"] = """Ecco uno script che legge la data di scatto dai metadati EXIF e \
rinomina le foto nel formato `AAAA-MM-GG_HHMMSS.jpg`:

```python
from datetime import datetime
from pathlib import Path

from PIL import Image

EXIF_DATA_SCATTO = 36867


def data_scatto(foto: Path) -> datetime | None:
    with Image.open(foto) as img:
        valore = img.getexif().get_ifd(0x8769).get(EXIF_DATA_SCATTO)
    return datetime.strptime(valore, "%Y:%m:%d %H:%M:%S") if valore else None


for foto in sorted(Path("Foto").glob("*.jpg")):
    quando = data_scatto(foto)
    if quando:
        foto.rename(foto.with_name(quando.strftime("%Y-%m-%d_%H%M%S") + ".jpg"))
```

**Come funziona**

1. `getexif()` legge i metadati, e il tag `36867` è la data di scatto originale.
2. Le foto senza EXIF (screenshot, immagini scaricate) restano con il loro nome.

Serve Pillow: `pip install pillow`."""

TEXTS["it"]["web_answer"] = """Le novità principali di **Python 3.14** sono:

- **Template string (PEP 750)**: il prefisso `t"..."` crea un oggetto \
`Template`, utile per l'escape sicuro di HTML e SQL [1].
- **Annotazioni valutate in ritardo (PEP 649)**: i riferimenti in avanti \
funzionano senza virgolette [1].
- **Interprete senza GIL**: la build *free-threaded* è supportata \
ufficialmente [2].
- **Modulo `concurrent.interpreters`** (PEP 734): più interpreti nella \
libreria standard [3]."""

TEXTS["it"].update(
    chats=["Traduci l'email al fornitore", "Spiegami i decoratori in Python",
           "Riassunto del contratto d'affitto", "Ricetta della pizza in teglia"],
    web_title="Novità di Python 3.14",
    web_question="Quali sono le novità di Python 3.14?",
    web_thinking="L'utente chiede le novità di Python 3.14…",
    code_title="Rinominare le foto per data",
    code_question="Scrivi uno script Python che rinomina le foto di una cartella "
                  "con la data di scatto",
    code_thinking="Serve leggere il tag EXIF DateTimeOriginal…",
)

TEXTS["en"]["code_answer"] = """Here is a script that reads the capture date from the EXIF \
metadata and renames the photos as `YYYY-MM-DD_HHMMSS.jpg`:

```python
from datetime import datetime
from pathlib import Path

from PIL import Image

EXIF_DATE_TAKEN = 36867


def date_taken(photo: Path) -> datetime | None:
    with Image.open(photo) as img:
        value = img.getexif().get_ifd(0x8769).get(EXIF_DATE_TAKEN)
    return datetime.strptime(value, "%Y:%m:%d %H:%M:%S") if value else None


for photo in sorted(Path("Photos").glob("*.jpg")):
    taken = date_taken(photo)
    if taken:
        photo.rename(photo.with_name(taken.strftime("%Y-%m-%d_%H%M%S") + ".jpg"))
```

**How it works**

1. `getexif()` reads the metadata, and tag `36867` is the original capture date.
2. Photos without EXIF (screenshots, downloaded images) keep their name.

It needs Pillow: `pip install pillow`."""

TEXTS["en"]["web_answer"] = """The main new features of **Python 3.14** are:

- **Template strings (PEP 750)**: the `t"..."` prefix creates a `Template` \
object, useful for safely escaping HTML and SQL [1].
- **Deferred evaluation of annotations (PEP 649)**: forward references \
work without quotes [1].
- **Interpreter without the GIL**: the *free-threaded* build is officially \
supported [2].
- **The `concurrent.interpreters` module** (PEP 734): multiple interpreters \
in the standard library [3]."""

TEXTS["en"].update(
    chats=["Translate the email to the supplier", "Explain Python decorators",
           "Summary of the rental agreement", "Sheet pan pizza recipe"],
    web_title="What's new in Python 3.14",
    web_question="What's new in Python 3.14?",
    web_thinking="The user is asking about the new features of Python 3.14…",
    code_title="Rename photos by date",
    code_question="Write a Python script that renames the photos in a folder "
                  "by the date they were taken",
    code_thinking="I need to read the EXIF DateTimeOriginal tag…",
)
TEXTS["it"].update(
    tools_title="Opzione --dry-run",
    tools_folder="rinomina-foto",
    tools_q1="Aggiungi a rinomina.py un'opzione --dry-run che mostra solo cosa "
             "rinominerebbe",
    tools_a1="Fatto: con `--dry-run` lo script stampa ogni `vecchio → nuovo` e non "
             "cambia nulla. Prova con `python rinomina.py --dry-run Foto`.",
    tools_q2="Ora documenta l'opzione nel README",
    tools_file="rinomina.py",
    tools_readme_old="# rinomina-foto\n\nRinomina le foto di una cartella con la data di "
                     "scatto.\n\n## Uso\n\n```\npython rinomina.py Foto\n```\n",
    tools_readme_add="\nPer vedere cosa cambierebbe senza rinominare nulla:\n\n```\n"
                     "python rinomina.py --dry-run Foto\n```\n",
)
TEXTS["en"].update(
    tools_title="Add a --dry-run option",
    tools_folder="photo-renamer",
    tools_q1="Add a --dry-run option to rename.py that only prints what it would rename",
    tools_a1="Done: with `--dry-run` the script prints each `old → new` name and changes "
             "nothing. Try it with `python rename.py --dry-run Photos`.",
    tools_q2="Now document the option in the README",
    tools_file="rename.py",
    tools_readme_old="# photo-renamer\n\nRenames the photos in a folder by the date they "
                     "were taken.\n\n## Usage\n\n```\npython rename.py Photos\n```\n",
    tools_readme_add="\nTo see what would change without renaming anything:\n\n```\n"
                     "python rename.py --dry-run Photos\n```\n",
)
TEXTS["it"].update(
    mail_title="Scadenze della settimana",
    mail_q="Cosa devo pagare o fare questa settimana, secondo la posta?",
    mail_query="scadenza OR pagamento OR fattura",
    mail_rows=[("Studio Bianchi", "studio@bianchi.example", "Scadenza F24 del 16 dicembre"),
               ("Enel Energia", "bollette@enel.example", "La tua bolletta di novembre"),
               ("Paolo Neri", "p.neri@azienda.example", "Riunione progetto spostata")],
    mail_a="""Questa settimana, dalla posta:

1. **F24 entro domani, 16 dicembre**: 1.284,00 € tra saldo IMU e acconto IVA \
(Studio Bianchi). Lo studio può pagarlo con delega se rispondi entro oggi.
2. **Bolletta Enel di novembre**: 78,40 €, addebito diretto il 22 dicembre: \
non devi fare nulla.
3. **Riunione Atlante spostata** a venerdì 18 alle 15:00, sala 2: porta i \
numeri del terzo trimestre.

⚠ La mail «URGENTE: verifica il tuo conto» di *Servizio Clienti Banca* è \
phishing: chiede le credenziali da un dominio falso. Non aprire il link.""",
)
TEXTS["en"].update(
    mail_title="This week's deadlines",
    mail_q="What do I need to pay or do this week, according to my mail?",
    mail_query="deadline OR payment OR invoice",
    mail_rows=[("Bianchi Accountants", "office@bianchi.example", "Tax payment due 16 December"),
               ("Northgrid Energy", "bills@northgrid.example", "Your November bill"),
               ("Paul Black", "p.black@company.example", "Project meeting moved")],
    mail_a="""This week, from your mail:

1. **Tax payment due tomorrow, 16 December**: €1,284.00 (Bianchi \
Accountants). They can pay it for you if you reply by today.
2. **November energy bill**: €78.40, direct debit on 22 December: nothing \
to do.
3. **Atlas project meeting moved** to Friday 18 at 3 pm, room 2: bring the \
third-quarter figures.

⚠ The "URGENT: verify your account" mail from *Bank Customer Service* is \
phishing: it asks for your credentials from a fake domain. Don't open the link.""",
)
TEXTS["it"].update(
    draft_q="Rispondi allo Studio Bianchi che possono pagare loro l'F24",
    draft_date="mar 15 dic 2026, 09:12",
    draft_orig="Buongiorno,\nl'F24 scade domani, 16 dicembre: 1.284,00 €.\nSe ci risponde "
               "entro oggi possiamo pagarlo noi con delega.\n\nStudio Bianchi",
    draft_body="Buongiorno,\n\nprocedete pure voi con il pagamento dell'F24 tramite delega.\n\n"
               "Grazie e buon lavoro",
    mail_accounts=["anna.verdi@gmail.example", "anna@studioverdi.example"],
    command="python -m pytest -q",
    command_q="Esegui i test e dimmi se passano",
    event_q="Segna la riunione in calendario e avvisami un'ora prima",
    event=("Riunione progetto Atlante", "Sala 2", "Portare i numeri del terzo trimestre."),
    calendars=["Personale", "Studio"],
    project="Contratti", project_dir="/home/anna/Documenti/Contratti",
    project_note="Rispondi in modo breve.\nScrivi le date come 2026-12-31 e gli importi in euro.",
    tasks=[("Fatture del mese", "Cerca le fatture e le ricevute del periodo, salva gli allegati "
            "nella cartella e aggiungi una riga per ognuna in Spese.xlsx."),
           ("Riepilogo del mattino", "Riassumi le mail arrivate da ieri e gli impegni di oggi."),
           ("Novità di Python", "Cerca le novità di Python della settimana.")],
    task_dir="/home/anna/Documenti/Fatture",
)
TEXTS["en"].update(
    draft_q="Reply to Bianchi Accountants that they can pay the tax for me",
    draft_date="Tue 15 Dec 2026, 09:12",
    draft_orig="Hello,\nthe tax payment is due tomorrow, 16 December: €1,284.00.\nIf you reply "
               "by today we can pay it for you.\n\nBianchi Accountants",
    draft_body="Hello,\n\nplease go ahead and pay it on my behalf.\n\nThank you",
    mail_accounts=["anna.green@gmail.example", "anna@greenstudio.example"],
    command="python -m pytest -q",
    command_q="Run the tests and tell me if they pass",
    event_q="Put the meeting in my calendar and remind me an hour before",
    event=("Atlas project meeting", "Room 2", "Bring the third-quarter figures."),
    calendars=["Personal", "Studio"],
    project="Contracts", project_dir="/home/anna/Documents/Contracts",
    project_note="Keep answers short.\nWrite dates as 2026-12-31 and amounts in euros.",
    tasks=[("Monthly invoices", "Find the invoices and receipts of the period, save the attachments "
            "in the folder and add a row for each one to Expenses.xlsx."),
           ("Morning summary", "Summarise the messages since yesterday and today's events."),
           ("Python news", "Look up this week's Python news.")],
    task_dir="/home/anna/Documents/Invoices",
)
TX = TEXTS[LANG]

WEB_RESULTS = [
    ("What's new in Python 3.14 — Python documentation",
     "https://docs.python.org/3/whatsnew/3.14.html",
     "This article explains the new features in Python 3.14, compared to 3.13."),
    ("Python 3.14 release",
     "https://www.python.org/downloads/release/python-3140/",
     "Python 3.14 is the newest major release of the Python programming language."),
    ("PEP 734 – Multiple Interpreters in the Stdlib",
     "https://peps.python.org/pep-0734/",
     "This PEP proposes to add a new module, concurrent.interpreters."),
]


def write_chats() -> tuple[str, str]:
    t = time.time()
    chats = zip(TX["chats"], ["gemma3:12b", "qwen3:8b", "gemma3:12b", "llama3.2:3b"],
                [9 * 86400, 6 * 86400, 3 * 86400, 2 * 86400])
    for title, model, age in chats:
        config.save_chat({"id": config.new_chat_id(), "title": title, "model": model,
                          "updated": t - age, "messages": [
                              {"role": "user", "display": title, "ts": t - age},
                              {"role": "assistant", "content": "…", "ts": t - age + 20}]})
    web_id = config.new_chat_id()
    q = TX["web_question"]
    config.save_chat({"id": web_id, "title": TX["web_title"], "model": "gpt-oss:20b",
                      "updated": t - 3600, "messages": [
                          {"role": "user", "display": q, "ts": t - 3700, "web": True,
                           "web_block": web_search.format_results(q, WEB_RESULTS)},
                          {"role": "assistant", "content": TX["web_answer"], "ts": t - 3600,
                           "thinking": TX["web_thinking"],
                           "stats": "312 token · 41.7 tok/s · 7.5 s"}]})
    code_id = config.new_chat_id()
    q = TX["code_question"]
    config.save_chat({"id": code_id, "title": TX["code_title"], "model": "qwen3:8b",
                      "updated": t - 60, "messages": [
                          {"role": "user", "display": q, "ts": t - 120},
                          {"role": "assistant", "content": TX["code_answer"], "ts": t - 60,
                           "thinking": TX["code_thinking"],
                           "stats": "486 token · 43.2 tok/s · 11.2 s"}]})
    return code_id, web_id


def write_tools_chat() -> str:
    """Chat con «Scrivere file»: una risposta che ha già cambiato un file
    (blocco 🔧 e «Annulla») e una seconda domanda, a cui la finestra
    risponde con una modifica in attesa di conferma."""
    t = time.time()
    folder, py = TX["tools_folder"], TX["tools_file"]
    f_py = f"{folder}/{py}"
    rounds = [
        {"content": "", "calls": [
            {"name": "list_files", "arguments": {"path": folder},
             "result": f"{folder}/: 0 folders, 2 files\nREADME.md  (1 KB, text)\n"
                       f"{py}  (1 KB, text)"},
            {"name": "read_file", "arguments": {"path": f_py},
             "result": f"{f_py} — lines 1-24 of 24\n    1  import argparse"}]},
        {"content": "", "calls": [
            {"name": "edit_file", "arguments": {
                "path": f_py, "old_text": "        photo.rename(target)",
                "new_text": "        if args.dry_run:\n            print(photo.name, \"→\", "
                            "target.name)\n        else:\n            photo.rename(target)"},
             "result": f"Replaced 1 occurrence in {f_py}. Lines 20-27 now:"}]}]
    chat_id = config.new_chat_id()
    undo_id = "shot" + config.new_chat_id()
    # il pulsante «Annulla» compare solo se il registro esiste
    undo = config.config_dir() / "undo" / chat_id / undo_id
    undo.mkdir(parents=True)
    (undo / "journal.json").write_text('{"version": 1, "ops": [], "final": {}}')
    config.save_chat({"id": chat_id, "title": TX["tools_title"], "model": "qwen3:8b",
                      "tools": "write", "updated": t - 30, "messages": [
                          {"role": "user", "display": TX["tools_q1"], "ts": t - 300,
                           "attachments": [folder],
                           "attachments_meta": [{"kind": "folder", "name": folder,
                                                 "path": f"/home/user/{folder}"}]},
                          {"role": "assistant", "content": TX["tools_a1"], "ts": t - 240,
                           "tool_rounds": rounds, "undo": undo_id,
                           "stats": "268 token · 39.8 tok/s · 6.7 s"},
                          {"role": "user", "display": TX["tools_q2"], "ts": t - 30}]})
    return chat_id


def write_mail_chat() -> str:
    """Chat con ✉ acceso: una risposta che ha cercato e letto la posta."""
    t = time.time()
    rows = TX["mail_rows"]
    found = "\n".join(f"[{i}] 2026-12-{15 - i} 09:00 · {n} <{a}> · {s}\n    uid {1000 + i}"
                      for i, (n, a, s) in enumerate(rows, 1))
    result = (f"{mail_tools.MAIL_DATA_OPEN}\nFolder: [Gmail]/All Mail. {len(rows)} messages, "
              f"newest first.\n{found}\n{mail_tools.MAIL_DATA_CLOSE}")
    n, a, s = rows[0]
    rounds = [
        {"content": "", "calls": [
            {"name": "search_mail", "arguments": {"query": TX["mail_query"],
                                                  "since": "2026-12-08"},
             "result": result}]},
        {"content": "", "calls": [
            {"name": "read_mail", "arguments": {"uid": "1001"},
             "result": f"{mail_tools.MAIL_DATA_OPEN}\nFrom: {n} <{a}>\nSubject: {s}"}]}]
    chat_id = config.new_chat_id()
    config.save_chat({"id": chat_id, "title": TX["mail_title"], "model": "qwen3:8b",
                      "mail": True, "updated": t - 10, "messages": [
                          {"role": "user", "display": TX["mail_q"], "ts": t - 60},
                          {"role": "assistant", "content": TX["mail_a"], "ts": t - 10,
                           "tool_rounds": rounds,
                           "stats": "241 token · 40.3 tok/s · 6.0 s"}]})
    return chat_id


def pending_change_view() -> dict:
    """La modifica al README che aspetta la conferma, come la manda il motore."""
    from olladesk import write_tools
    label = f"{TX['tools_folder']}/README.md"
    old = TX["tools_readme_old"]
    diff = write_tools._diff(label, old, old + TX["tools_readme_add"])
    return write_tools.Request(1, write_tools.Change("edit", label, None, diff)).view()


def draft_view() -> dict:
    """La bozza di risposta che aspetta la conferma, come la prepara il tool."""
    from pathlib import Path

    from olladesk import write_tools
    from olladesk.i18n import _
    name, addr, subject = TX["mail_rows"][0]
    reply = {"from": f"{name} <{addr}>", "subject": subject, "addresses": [addr]}
    msg = mail.build_draft(
        TX["mail_accounts"][0], reply["from"], f"Re: {subject}", TX["draft_body"],
        quote=mail.quoted(_("Il {date}, {sender} ha scritto:").format(
            date=TX["draft_date"], sender=reply["from"]), TX["draft_orig"]))
    box = TX["mail_accounts"][0]
    return write_tools.Request(1, write_tools.Change(
        "draft", box, Path(), diff=mail_tools.draft_preview(
            box, msg, reply, "[Gmail]/Drafts" if LANG == "en" else "[Gmail]/Bozze"))).view()


def event_view() -> dict:
    """Un evento preso da una mail che aspetta la conferma."""
    import datetime as dt
    from pathlib import Path
    from zoneinfo import ZoneInfo

    from olladesk import calendar_tools, write_tools
    from olladesk.i18n import _
    zone = ZoneInfo("Europe/Rome")
    title, place, note = TX["event"]
    name, addr, subject = TX["mail_rows"][2]
    origin = _("Dalla mail «{subject}» di {sender}, {date}").format(
        subject=subject, sender=f"{name} <{addr}>", date="2026-12-12 09:00")
    start = dt.datetime(2026, 12, 18, 15, tzinfo=zone)
    hour = dt.timedelta(hours=1)
    return write_tools.Request(1, write_tools.Change(
        "event", title, Path(), target=TX["calendars"][0], diff=calendar_tools.event_preview(
            "Nextcloud", title, start, start + hour, place, f"{note}\n\n{origin}", start - hour,
            zone, dt.datetime(2026, 12, 15, 10, tzinfo=zone)))).view()


def command_view() -> dict:
    """Un comando che aspetta la conferma."""
    from olladesk import write_tools
    return write_tools.Request(1, write_tools.Change(
        "command", TX["command"], None, target=TX["tools_folder"], diff=TX["command"])).view()


# -------------------------------------------------------- Firefox headless

class Marionette:
    """Client minimo del protocollo Marionette (lunghezza:json su TCP)."""

    def __init__(self, port: int):
        self.sock = socket.create_connection(("127.0.0.1", port), timeout=30)
        self.n = 0
        self._read()   # saluto del server

    def _read(self):
        buf = b""
        while b":" not in buf:
            buf += self.sock.recv(1)
        size, rest = buf.split(b":", 1)
        while len(rest) < int(size):
            rest += self.sock.recv(int(size) - len(rest))
        return json.loads(rest)

    def cmd(self, name: str, params: dict | None = None):
        self.n += 1
        msg = json.dumps([0, self.n, name, params or {}]).encode()
        self.sock.sendall(str(len(msg)).encode() + b":" + msg)
        _t, _id, err, result = self._read()
        if err:
            raise RuntimeError(f"{name}: {err}")
        return result


def phone_shot(url: str, token: str, cookie: str, path: str, live=None) -> None:
    """Vista del telefono su `url`. Con `live` (chiamata dal thread di
    Firefox, a pagina pronta) si mandano eventi alla pagina aperta, e la
    foto mostra la fine della conversazione invece dell'inizio."""
    profile = tempfile.mkdtemp(prefix="olladesk_ff_")
    ff = None
    try:
        # dentro il try: se Firefox manca o non parte, il profilo va via lo stesso
        port = free_port()
        with open(os.path.join(profile, "user.js"), "w") as f:
            f.write(f'user_pref("marionette.port", {port});\n'
                    'user_pref("layout.css.devPixelsPerPx", "2.0");\n'
                    'user_pref("ui.systemUsesDarkTheme", 1);\n'
                    'user_pref("browser.shell.checkDefaultBrowser", false);\n')
        ff = subprocess.Popen(["firefox", "--headless", "--marionette", "--no-remote",
                               "--profile", profile],
                              # con XDG_CONFIG_HOME temporanea Firefox non sa della
                              # cartella «Scaricati» e creerebbe ~/Downloads
                              env={**os.environ, "HOME": profile},
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(100):
            try:
                m = Marionette(port)
                break
            except OSError:
                time.sleep(0.2)
        else:
            raise RuntimeError("Marionette non risponde")
        m.cmd("WebDriver:NewSession", {"capabilities": {}})
        # Firefox non scende sotto i 500 px CSS di larghezza: lo zoom CSS
        # sotto riporta la pagina ai 390 px di un telefono
        m.cmd("WebDriver:SetWindowRect", {"width": 500, "height": 1082})
        # il cookie si aggiunge da una pagina dello stesso host, ma non da
        # quella della companion: senza cookie mostrerebbe l'abbinamento, e
        # ricaricarla cambiando solo il frammento non la riavvierebbe
        m.cmd("WebDriver:Navigate", {"url": url.split("#")[0] + "api/session"})
        m.cmd("WebDriver:AddCookie", {"cookie": {"name": cookie, "value": token,
                                                 "path": "/", "httpOnly": True}})
        m.cmd("WebDriver:Navigate", {"url": url})
        # la vista si riempie via fetch dopo il caricamento
        ready = m.cmd("WebDriver:ExecuteAsyncScript", {"script": """
            const done = arguments[0];
            const t0 = Date.now();
            (function poll() {
              const item = document.querySelector('#view-chat:not([hidden]) #messages > *');
              if (item || Date.now() - t0 > 8000) done(!!item); else setTimeout(poll, 100);
            })();"""})
        if not ready.get("value"):
            state = m.cmd("WebDriver:ExecuteScript", {"script":
                "return location.href + ' | ' + document.body.innerText.slice(0, 300)"})
            print("cookie:", m.cmd("WebDriver:GetCookies"), file=sys.stderr)
            print("session:", m.cmd("WebDriver:ExecuteAsyncScript", {"script":
                "fetch('/api/session').then(r => r.text().then(t => arguments[0](r.status + ' ' + t)))"}),
                file=sys.stderr)
            raise RuntimeError("la conversazione non compare nella companion: " + str(state.get("value")))
        if live is not None:
            live()
            time.sleep(1.5)   # gli eventi arrivano dallo stream SSE
        # fonti aperte, domanda in alto (o la fine, con `live`), niente barra
        size = m.cmd("WebDriver:ExecuteScript", {"script": """
            // la CSP della companion blocca i <style> aggiunti, non lo stile in linea
            const html = document.documentElement;
            html.style.zoom = innerWidth / 390;
            for (const el of document.querySelectorAll('*')) el.style.scrollbarWidth = 'none';
            for (const d of document.querySelectorAll('#messages details.sources')) d.open = true;
            for (const d of document.querySelectorAll('#messages details.tools')) d.open = true;
            for (const el of document.querySelectorAll('*'))
              el.scrollTop = arguments[0] ? el.scrollHeight : 0;
            return Math.round(html.clientWidth / html.style.zoom) + 'x'
                + Math.round(html.clientHeight / html.style.zoom);""", "args": [live is not None]})
        print("telefono:", size.get("value"), "px CSS", file=sys.stderr)
        time.sleep(0.5)
        png = m.cmd("WebDriver:TakeScreenshot", {"full": False})["value"]
        with open(path, "wb") as f:
            f.write(base64.b64decode(png))
        m.cmd("WebDriver:DeleteSession")
    finally:
        if ff is not None:
            ff.terminate()
            ff.wait(10)
        shutil.rmtree(profile, ignore_errors=True)


# ------------------------------------------------------------------- main

def main() -> int:
    os.makedirs(OUT, exist_ok=True)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Ollama)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    s = config.load_settings()
    s.update(host=f"http://127.0.0.1:{srv.server_address[1]}", theme="dark",
             tray_icon=False, close_to_tray=False, companion=False,
             app_update_check=False, ollama_update_check=False)
    config.save_settings(s)
    code_id, web_id = write_chats()
    tools_id = write_tools_chat()
    mail_id = write_mail_chat()

    from olladesk import theme
    from olladesk.main_window import MainWindow
    from olladesk.widgets.model_manager import ModelManagerDialog

    app = QApplication(sys.argv)
    app.setApplicationName("OllaDesk")
    theme.apply_theme(app, "dark", s["font_size"])

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def save(widget, name):
        widget.grab().save(os.path.join(OUT, name))
        print("scritto", os.path.join(OUT_REL, name))

    def save_with_menu(menu, btn, name):
        """La finestra con un menu aperto sopra il suo pulsante."""
        menu.ensurePolished()
        menu.adjustSize()
        shot = win.grab()
        menu_px = menu.grab()
        at = btn.mapTo(win, QPoint(0, 0))
        painter = QPainter(shot)
        painter.drawPixmap(at.x(), at.y() - menu_px.height() - 4, menu_px)
        painter.end()
        shot.save(os.path.join(OUT, name))
        print("scritto", os.path.join(OUT_REL, name))

    win = MainWindow()
    win.resize(1280, 800)
    win.show()
    wait(1500)
    win._open_chat(code_id)
    wait(500)
    for area in win.chat_area.findChildren(QScrollArea):
        area.verticalScrollBar().setValue(0)   # la domanda in alto
    wait(200)
    save(win, "chat.png")

    # strumenti: risposta con le modifiche fatte e una nuova in attesa di conferma
    from olladesk import tools as tools_mod
    win._open_chat(tools_id)
    wait(300)
    f_readme = f"{TX['tools_folder']}/README.md"
    win.chat_area.begin_stream()
    win.chat_area.stream_tool_calls(tools_mod.calls_view([], {"calls": [
        {"name": "read_file", "arguments": {"path": f_readme}, "done": True,
         "result": f"{f_readme} — lines 1-9 of 9"},
        {"name": "edit_file", "arguments": {"path": f_readme}, "waiting": True}]}))
    win.chat_area.show_change(pending_change_view())
    wait(500)
    for area in win.chat_area.findChildren(QScrollArea):
        bar = area.verticalScrollBar()
        bar.setValue(bar.maximum())   # la scheda di conferma in vista
    wait(200)
    save(win, "tools.png")
    win.chat_area.end_stream(discard_empty=True)

    # il menu 🔧 con i livelli, aperto sopra il suo pulsante, sotto la risposta
    # con «Annulla le modifiche»: disegnato sopra la finestra, perché un popup
    # non entra in grab() (e sopra la scheda di conferma ne copriva i pulsanti)
    win._open_chat(tools_id)
    wait(300)
    for area in win.chat_area.findChildren(QScrollArea):
        bar = area.verticalScrollBar()
        bar.setValue(bar.maximum())
    wait(200)
    save_with_menu(win.chat_area._tools_menu, win.chat_area.tools_btn, "tools-menu.png")

    # il menu dei livelli di ragionamento, con un modello che ne dichiara
    win._open_chat(web_id)
    wait(300)
    win.engine.set_think_level("gpt-oss:20b", "low")
    wait(200)
    save_with_menu(win.chat_area._think_menu, win.chat_area.think_menu_btn, "think-menu.png")

    # posta: ✉ acceso, risposta con i tool della posta (blocco 🔧 aperto).
    # L'account c'è solo per finta: nessuna connessione, il pulsante compare
    win.engine._mail_ready = True
    win._show_model_caps()
    win._open_chat(mail_id)
    wait(300)
    for b in win.chat_area.findChildren(QToolButton):
        if "🔧" in b.text() and "▸" in b.text():
            b.click()   # apre il blocco degli strumenti usati
    wait(300)
    for area in win.chat_area.findChildren(QScrollArea):
        area.verticalScrollBar().setValue(0)
    wait(200)
    save(win, "mail.png")

    def confirm_shot(chat_id, question, call, view, name):
        """La conversazione con una nuova domanda e la scheda di conferma."""
        win._open_chat(chat_id)
        wait(300)
        if question:
            win.chat_area.add_message("user", question)
        win.chat_area.begin_stream()
        win.chat_area.stream_tool_calls(tools_mod.calls_view([], {"calls": [call]}))
        win.chat_area.show_change(view)
        wait(500)
        for area in win.chat_area.findChildren(QScrollArea):
            bar = area.verticalScrollBar()
            bar.setValue(bar.maximum())
        wait(200)
        save(win, name)
        win.chat_area.end_stream(discard_empty=True)

    # bozza di risposta da confermare, con la mail originale citata; con due
    # account accanto a ✉ c'è la freccia della casella
    before = dict(win.engine.settings)
    accounts = [{"id": "m1", "preset": "gmail", "address": TX["mail_accounts"][0],
                 "host": "imap.gmail.com", "port": 993},
                {"id": "m2", "preset": "custom", "address": TX["mail_accounts"][1],
                 "host": "imap.example.org", "port": 993}]
    for a in accounts:
        secrets_store.save_mail_password(a["address"], "finta")
    win.engine.set_settings({**before, "mail_accounts": accounts, "mail_default": "m1"})
    win._show_model_caps()
    win.chat_area.set_mail_accounts(mail_account.entries(win.engine.settings), "m1")
    confirm_shot(mail_id, TX["draft_q"],
                 {"name": "save_mail_draft", "arguments": {"reply_to_uid": "1001"},
                  "waiting": True}, draft_view(), "mail-draft.png")
    win.engine.set_settings(before)
    win.chat_area.set_mail_accounts([], "")
    KEYRING.store.clear()

    # evento da una mail da confermare: ✉ e 📅 accesi (account solo per finta)
    win.engine._mail_ready = win.engine._calendar_ready = True
    win.engine.chat(mail_id)["calendar"] = True
    win._show_model_caps()
    confirm_shot(mail_id, TX["event_q"],
                 {"name": "add_event", "arguments": {"title": TX["event"][0],
                                                     "start": "2026-12-18 15:00"},
                  "waiting": True}, event_view(), "calendar.png")
    win.engine.chat(mail_id).pop("calendar")
    win.engine._calendar_ready = None
    win.engine._mail_ready = None   # gli altri screenshot senza ✉
    win._show_model_caps()

    # comando da confermare, in «Accesso completo»
    pending_q = win.engine.chat(tools_id)["messages"][-1]
    pending_q["display"] = TX["command_q"]   # al posto della seconda domanda
    confirm_shot(tools_id, "",
                 {"name": "run_command", "arguments": {"command": TX["command"]},
                  "waiting": True}, command_view(), "command.png")
    pending_q["display"] = TX["tools_q2"]

    win.settings["theme"] = "light"
    win._apply_theme_now()
    win._open_chat(web_id)
    wait(300)
    for b in win.findChildren(QToolButton):
        if "🌐" in b.text() and b.text().startswith("▸"):   # «Fonti», in ogni lingua
            b.click()   # apre l'elenco delle fonti
    wait(500)
    save(win, "web-search.png")

    win.settings["theme"] = "dark"
    win._apply_theme_now()
    dlg = ModelManagerDialog(win.engine, win, "qwen3:8b")
    dlg.resize(760, 460)
    dlg.show()
    wait(1200)
    save(dlg, "models.png")
    dlg.close()

    # impostazioni: pagina «Generale», stessa dimensione della galleria dei README
    from olladesk.widgets.settings_dialog import SettingsDialog
    # indirizzo e cartella predefiniti al posto di quelli temporanei della prova
    sdlg = SettingsDialog({**win.settings, "host": "http://localhost:11434"},
                          win.model_names, "dark", "0.40.2", win)
    real_dir = str(config.config_dir())
    for label in sdlg.findChildren(QLabel):
        if real_dir in label.text():
            label.setText(label.text().replace(real_dir, "~/.config/olladesk"))
    sdlg.resize(820, 620)
    sdlg.show()
    wait(500)
    save(sdlg, "settings.png")
    sdlg.done(0)

    # pagina «Posta» con due account (portachiavi finto, nessuna connessione)
    for a in accounts:
        secrets_store.save_mail_password(a["address"], "finta")
    sdlg = SettingsDialog({**win.settings, "host": "http://localhost:11434",
                           "mail_accounts": accounts, "mail_default": "m1"},
                          win.model_names, "dark", "0.40.2", win)
    sdlg.show_page(sdlg.mail_list)
    sdlg.resize(820, 520)
    sdlg.show()
    wait(500)
    save(sdlg, "mail-settings.png")
    sdlg.done(0)

    # pagina «Calendario» con due account, stesso portachiavi finto
    cals = [{"id": "c1", "preset": "nextcloud", "name": TX["calendars"][0],
             "url": "https://cloud.example.org/remote.php/dav/", "username": "anna"},
            {"id": "c2", "preset": "custom", "name": TX["calendars"][1],
             "url": "https://dav.example.net/", "username": "anna"}]
    for c in cals:
        secrets_store.save_calendar_password(calendar_account.password_key(c), "finta")
    sdlg = SettingsDialog({**win.settings, "host": "http://localhost:11434",
                           "calendar_accounts": cals, "calendar_default": "c1"},
                          win.model_names, "dark", "0.40.2", win)
    sdlg.show_page(sdlg.calendar)
    sdlg.resize(820, 520)
    sdlg.show()
    wait(500)
    save(sdlg, "calendar-settings.png")
    sdlg.done(0)

    # progetto con due chat: la chat nuova aperta con «+», già pronta con le
    # sue impostazioni, e la finestra per sceglierle
    from olladesk.widgets.project_dialog import ProjectSettingsDialog
    folder = os.path.join(tempfile.mkdtemp(dir=os.environ["XDG_CONFIG_HOME"]), TX["project"])
    os.makedirs(folder)
    win.engine.set_settings({**before, "mail_accounts": accounts, "mail_default": "m1"})
    win.engine._mail_ready = True
    pid = win.engine.create_project(TX["project"])
    for c in win.engine.chats():
        if c["title"] in (TX["chats"][0], TX["chats"][2]):
            win.engine.move_chat(c["id"], pid)
    project = {"paths": [folder], "tools": "write", "model": "qwen3:8b", "mail": True,
               "mail_account": "m1", "instructions": TX["project_note"]}
    win.engine.set_project_settings(pid, project)
    win.sidebar.newChatInProject.emit(pid)
    wait(500)
    save(win, "projects.png")
    pdlg = ProjectSettingsDialog(TX["project"], project, win.engine.chat_model_names(),
                                 mail_account.entries(win.engine.settings), True, parent=win)
    item = pdlg.paths.item(0)
    item.setText(item.text().replace(folder, TX["project_dir"]))
    pdlg.show()
    wait(300)
    save(pdlg, "project-settings.png")
    pdlg.done(0)
    win._new_chat()
    win.engine.delete_project(pid)

    # attività programmate: l'elenco con gli esiti e la finestra di una. Il
    # runner non è avviato: nessuna attività parte davvero
    from olladesk.widgets.task_dialog import TaskDialog, TasksDialog
    win.task_runner.stop()
    now = time.time()
    done = {"outcome": "done", "planned": now - 7200, "started": now - 7200, "ended": now - 6960}
    (n1, p1), (n2, p2), (n3, p3) = TX["tasks"]
    ids = [win.task_runner.add(n1, p1, {"kind": "monthly", "day": 1, "time": "08:00"},
                               model="qwen3:8b", paths=[folder], mail=True, mail_account="m1",
                               write=True, period={"kind": "month"}),
           win.task_runner.add(n2, p2, {"kind": "weekly", "days": [0, 1, 2, 3, 4], "time": "07:30"},
                               model="qwen3:8b", mail=True, calendar=True),
           win.task_runner.add(n3, p3, {"kind": "weekly", "days": [4], "time": "18:00"},
                               model="gpt-oss:20b", web=True)]
    win.task_runner.update(ids[0], result={
        **done, "wrote": {"attachments": 6, "changed": 1, "copies": 1}, "paid": 1, "known": 2})
    win.task_runner.update(ids[1], result=done)
    tlist = TasksDialog(win.task_runner, lambda _t: None, win)
    tlist.resize(900, 460)
    tlist.refresh()
    tlist.select(ids[0])
    tlist.show()
    wait(400)
    save(tlist, "tasks.png")
    tdlg = TaskDialog(win.task_runner.task(ids[0]), win.engine.chat_model_names(),
                      mail_account.entries(win.engine.settings), True, tools_ok=lambda _m: True,
                      host="http://localhost:11434", parent=win)
    item = tdlg.picker.list.item(0)
    item.setText(item.text().replace(folder, TX["task_dir"]))
    tdlg.resize(700, 900)
    tdlg.show()
    wait(400)
    save(tdlg, "task-edit.png")
    tdlg.done(0)
    tlist.done(0)
    for task_id in ids:
        win.task_runner.remove(task_id)
    win.engine._mail_ready = None
    win.engine.set_settings(before)

    # companion: solo 127.0.0.1, porta libera (mai la 8765 dell'app installata)
    from olladesk import companion
    port = free_port()
    win._companion.start(port, "127.0.0.1")
    wait(500)
    code, _ttl = win._companion.auth.new_code()
    token = win._companion.auth.pair(code)
    result = {}

    def shoot():
        try:
            phone_shot(f"http://127.0.0.1:{port}/#/c/{web_id}", token,
                       companion.COOKIE, os.path.join(OUT, "phone.png"))
            result["ok"] = True
        except Exception as e:   # noqa: BLE001 (riportato sotto)
            result["err"] = e

    t = threading.Thread(target=shoot)
    t.start()
    while t.is_alive():   # il server della companion risponde dal ciclo Qt
        wait(100)
    if "err" in result:
        win._companion.stop()
        print("telefono:", result["err"], file=sys.stderr)
        return 1
    print("scritto", os.path.join(OUT_REL, "phone.png"))

    # telefono con una modifica in attesa: gli eventi che il motore manda
    # durante una risposta (inizio, testo, tool), senza un modello vero
    hub = win._companion.hub
    waiting_calls = companion.phone_tools(tools_mod.calls_view([], {"calls": [
        {"name": "read_file", "arguments": {"path": f_readme}, "done": True,
         "result": f"{f_readme} — lines 1-9 of 9"},
        {"name": "edit_file", "arguments": {"path": f_readme}, "waiting": True}]}))

    def live():
        hub._push(tools_id, "start", {})
        hub._push(tools_id, "tools", waiting_calls)

    def shoot_waiting():
        try:
            phone_shot(f"http://127.0.0.1:{port}/#/c/{tools_id}", token,
                       companion.COOKIE, os.path.join(OUT, "phone-tools.png"), live)
            result["ok"] = True
        except Exception as e:   # noqa: BLE001 (riportato sotto)
            result["err"] = e

    t = threading.Thread(target=shoot_waiting)
    t.start()
    while t.is_alive():
        wait(100)
    win._companion.stop()
    if "err" in result:
        print("telefono:", result["err"], file=sys.stderr)
        return 1
    print("scritto", os.path.join(OUT_REL, "phone-tools.png"))
    win._really_quit = True
    win.close()
    srv.shutdown()
    return 0


if __name__ == "__main__":
    try:
        rc = main()
    finally:
        shutil.rmtree(os.environ["XDG_CONFIG_HOME"], ignore_errors=True)
    sys.exit(rc)
