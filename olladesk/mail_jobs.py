"""Lavori su molte mail (0.11, voci L2 e L3): la lista la tiene OllaDesk.

Il modello avvia il lavoro con `start_mail_job`: OllaDesk cerca le mail, ne tiene
lo stato e gliene mostra un gruppo alla volta. Un salvataggio riuscito aggiorna
lo stato da solo, il resto lo dichiara il modello con `mark_mails`. Finito un
gruppo, il motore toglie dalla richiesta ciò che è servito e al suo posto resta
la lista aggiornata (`board`), così il contesto non cresce con le mail.

Nella misura del 2026-12-29, senza lista, Nanbeige aveva salvato 50 fatture e ne
dichiarava 31, divise tra due cartelle inventate da lui.
"""

from __future__ import annotations

import re

from .i18n import _, language

START = "start_mail_job"
MARK = "mark_mails"
RESUME = "continue_mail_job"
JOB_TOOLS = frozenset({START, MARK, RESUME})

GROUP = 8                # come tools.MAX_CALLS_PER_ROUND: un gruppo da salvare sta in un giro
MIN_GROUP = 3            # se il contesto non basta il gruppo si dimezza fin qui
MAX_MAILS = 100          # mail di un lavoro
MAX_TRIES = 2            # gruppi in cui una mail può restare a metà
MAX_ERRORS = 3           # salvataggi falliti della stessa mail
MAX_PLACES = 20       # cartelle nominate nel resoconto
MAX_IDLE = 2             # gruppi di fila senza nessuna mail finita, poi ci si ferma
MAX_TEXT = 60_000        # testo tenuto per controllare importi e date

TODO, DONE, SKIPPED, FAILED = "todo", "done", "skipped", "failed"
FIELDS = ("supplier", "date", "amount", "number")
REFUSED = "the user refused to save it"
UNFINISHED = "not finished after two attempts"

_NUMBER = re.compile(r"\d+(?:[.,' \u00a0\u202f]\d{3})*(?:[.,]\d{1,2})?(?!\d)")
_DAY = re.compile(r"(?<!\d)(\d{1,4})[-/.](\d{1,2})[-/.](\d{2,4})(?!\d)")
_DAY_WORD = re.compile(r"(?<!\d)(\d{1,2})\.?(?:º|°)?\s+(?:de\s+)?([^\W\d_]{3,})\.?,?\s+(?:de\s+)?(\d{4})")
_WORD_DAY = re.compile(r"([^\W\d_]{3,})\.?\s+(\d{1,2}),?\s+(\d{4})")
# le prime lettere dei mesi in it, en, fr, de, es
_MONTHS = (("gen", "jan", "ene"), ("feb", "fév", "fev"), ("mar", "mär"), ("apr", "avr", "abr"),
           ("mag", "may", "mai"), ("giu", "jun", "juin"), ("lug", "jul", "juil"),
           ("ago", "aug", "aoû", "aou"), ("set", "sep"), ("ott", "oct", "okt"), ("nov",),
           ("dic", "dec", "déc", "dez"))


def cents(value: object) -> int | None:
    """Un importo in centesimi: «1.284,00», «1,284.00», «10.4», 10.4."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return round(value * 100)
    text = re.sub(r"[^\d.,]", "", str(value)).strip(".,")
    if not text:
        return None
    m = re.fullmatch(r"([\d.,]*?)(?:[.,](\d{1,2}))?", text)
    whole = re.sub(r"\D", "", m[1]) or "0"
    return int(whole) * 100 + int((m[2] or "0").ljust(2, "0"))


def _currency(text: str) -> str:
    found = next((c for c, names in (("EUR", ("€", "eur")), ("USD", ("$", "usd")),
                                     ("GBP", ("£", "gbp")), ("CHF", ("chf",)))
                  if any(n in text.lower() for n in names)), "")
    return found or "without currency"


def has_amount(value: object, text: str) -> bool:
    wanted = cents(value)
    return wanted is not None and any(cents(m[0]) == wanted for m in _NUMBER.finditer(text))


def _month(word: str) -> int:
    word = word.lower()
    return next((n for n, names in enumerate(_MONTHS, 1)
                 if any(word.startswith(x) for x in names)), 0)


def has_date(value: object, text: str) -> bool:
    """La data (AAAA-MM-GG) c'è nel testo, in uno dei modi di scriverla."""
    m = re.fullmatch(r"\s*(\d{4})-(\d{1,2})-(\d{1,2})\s*", str(value))
    if not m:
        return False
    y, mo, d = map(int, m.groups())
    for a, b, c in ((int(x), int(z), int(w)) for x, z, w in _DAY.findall(text)):
        if (a, b, c) == (y, mo, d) or (c in (y, y % 100) and (a, b) in ((d, mo), (mo, d))):
            return True
    return (any((int(a), _month(w), int(c)) == (d, mo, y) for a, w, c in _DAY_WORD.findall(text))
            or any((_month(w), int(a), int(c)) == (mo, d, y)
                   for w, a, c in _WORD_DAY.findall(text)))


class MailJob:
    """Le mail di un lavoro e il loro stato, nell'ordine in cui si trattano."""

    def __init__(self):
        self.items: dict[tuple[str, str], dict] = {}
        self.group: list[dict] = []
        self.size = GROUP
        self.tasks: list[str] = []
        self.save_labels: tuple[str, ...] = ()   # cartelle condivise in cui si può salvare
        self.left_out = 0                        # mail trovate oltre MAX_MAILS
        self.over = False
        self.number = 0                          # gruppi già dati al modello
        self._idle = 0

    @property
    def active(self) -> bool:
        return bool(self.items) and not self.over

    def add(self, folder: str, results: list[dict], *, task: str = "", save_to: str = "",
            subfolders: bool = False, extract: bool = False) -> int:
        """Aggiunge le mail nuove; restituisce quante."""
        new = 0
        for r in results:
            key = (folder, str(r["uid"]))
            if key in self.items:
                continue
            if len(self.items) >= MAX_MAILS:
                self.left_out += 1
                continue
            self.items[key] = self._item(folder, r, save_to, subfolders, extract)
            new += 1
        if task and task not in self.tasks:
            self.tasks.append(task)
        if new:
            self.over = False
            if not self.group:
                self._pick()
        return new

    @staticmethod
    def _item(folder: str, r: dict, save_to: str, subfolders: bool, extract: bool) -> dict:
        return {"mail": r, "folder": folder, "uid": str(r["uid"]), "state": TODO, "why": "",
                "saved": [], "data": {}, "check": [], "marked": False, "tries": 0, "errors": 0,
                "asked": False, "save_to": save_to, "subfolders": subfolders, "extract": extract,
                # arrivata senza intestazioni: dall'elenco non si capisce cos'è
                "blank": not str(r.get("from") or "").strip() and r.get("date") in ("?", None),
                "text": "\n".join((str(r.get("date", "")), str(r.get("subject", "")),
                                   str(r.get("snippet", ""))))}

    # ------------------------------------------------------- ripresa (L5)

    def dump(self) -> dict | None:
        """La lista da tenere nella chat finché restano mail da fare o non
        riuscite; None quando non c'è nulla da riprendere."""
        items = list(self.items.values())
        if all(i["state"] in (DONE, SKIPPED) for i in items):
            return None
        out = []
        for i in items:
            r, open_ = i["mail"], i["state"] in (TODO, FAILED)
            mail = {"uid": i["uid"], "date": str(r.get("date") or "")[:16],
                    "from": str(r.get("from") or "")[:200],
                    "subject": str(r.get("subject") or "")[:200]}
            if open_:        # delle altre non serve più
                mail["snippet"] = str(r.get("snippet") or "")[:300]
                mail["attachments"] = [str(a) for a in r.get("attachments") or []][:20]
            out.append({"mail": mail, **{k: i[k] for k in (
                "folder", "state", "why", "check", "marked", "save_to", "subfolders", "extract")},
                "saved": list(i["saved"]), "data": dict(i["data"])})
        return {"tasks": list(self.tasks), "left_out": self.left_out, "items": out}

    @classmethod
    def load(cls, saved: object) -> MailJob | None:
        """Il lavoro da `dump`. None se manca o è malformato (chat modificata
        a mano): si ricomincia con una ricerca."""
        job = cls()
        try:
            for s in saved["items"][:MAX_MAILS]:
                r = s["mail"]
                mail = {"uid": str(r["uid"]), "date": str(r["date"]), "from": str(r["from"]),
                        "subject": str(r["subject"]), "snippet": str(r.get("snippet") or ""),
                        "attachments": [str(a) for a in r.get("attachments") or []]}
                i = cls._item(str(s["folder"]), mail, str(s["save_to"]), s["subfolders"] is True,
                              s["extract"] is True)
                if s["state"] not in (TODO, DONE, SKIPPED, FAILED):
                    return None
                # una non riuscita si ritenta: chi scrive «continua» se l'aspetta
                i["state"] = TODO if s["state"] == FAILED else s["state"]
                i["why"] = "" if i["state"] == TODO else str(s["why"])
                i["check"] = [c for c in s["check"] if c in FIELDS]
                i["marked"] = s["marked"] is True
                i["saved"] = [str(x) for x in s["saved"]]
                i["data"] = {k: str(v) for k, v in s["data"].items() if k in FIELDS}
                job.items[(i["folder"], i["uid"])] = i
            job.tasks = [str(t) for t in saved["tasks"]]
            job.left_out = int(saved["left_out"])
        except (KeyError, TypeError, ValueError, AttributeError):
            return None
        return job if any(i["state"] == TODO for i in job.items.values()) else None

    def take(self, other: MailJob) -> None:
        """Riprende il lavoro `other` (da `load`)."""
        self.items, self.tasks, self.left_out = other.items, other.tasks, other.left_out
        self.group, self.over = [], False
        self._pick()

    def _pick(self) -> None:
        def kind(i):
            return i["save_to"], i["subfolders"], i["extract"]
        todo = [i for i in self.items.values() if i["state"] == TODO]
        self.group = [i for i in todo if kind(i) == kind(todo[0])][:self.size]
        self.number += bool(self.group)
        self.over = not self.group

    def get(self, folder: str, uid: str) -> dict | None:
        return self.items.get((folder, str(uid)))

    def add_text(self, folder: str, uid: str, text: str) -> None:
        item = self.get(folder, uid)
        if item is not None:
            item["text"] = (item["text"] + "\n" + text)[-MAX_TEXT:]
            item["blank"] = False

    # -------------------------------------------------- cosa è successo

    def target(self, item: dict, path: str) -> str:
        """Il percorso in cui salvare: la cartella è quella del lavoro, non una
        che il modello riscrive ogni volta. ValueError se è fuori."""
        base = item["save_to"]
        path = str(path or "").strip()
        if not base:
            return path
        if not item["subfolders"]:
            name = "" if path.endswith("/") or path.strip("/") in (base, "") else \
                path.rsplit("/", 1)[-1]
            return f"{base}/{name}"
        if path.strip("/") != base and not path.startswith(base + "/"):
            raise ValueError(f"this job saves in {base}/: start the path with it.")
        return path

    def _settle(self, item: dict) -> None:
        """Finita quando c'è tutto ciò che il lavoro chiede."""
        if item["state"] in (SKIPPED, FAILED) and not item["saved"]:
            return
        saved = bool(item["saved"]) or not item["save_to"]
        marked = item["marked"] or (item["save_to"] and not item["extract"])
        item["state"] = DONE if saved and marked else TODO

    def saved(self, item: dict, label: str, already: bool = False) -> None:
        item["saved"].append(label + (" (already there)" if already else ""))
        self._settle(item)

    def refused(self, item: dict) -> None:
        if not item["saved"]:
            item["state"], item["why"] = SKIPPED, REFUSED

    def save_failed(self, item: dict, why: str) -> None:
        item["errors"] += 1
        if item["errors"] >= MAX_ERRORS and not item["saved"]:
            item["state"], item["why"] = FAILED, why

    def mark(self, item: dict, entry: dict) -> str:
        """Ciò che il modello dichiara di una mail; la riga di risposta."""
        uid = item["uid"]
        status = str(entry.get("status") or "done").strip().lower()
        why = " ".join(str(entry.get("reason") or "").split())[:200]
        if status == SKIPPED:
            if item["saved"]:
                return f"uid {uid}: already saved, it stays done."
            if not why:
                return f"uid {uid}: NOT recorded, give the reason for skipping it."
            if item["blank"]:
                return (f"uid {uid}: NOT recorded, its sender and subject could not be read in the "
                        "list: open it with read_mail before deciding.")
            item["state"], item["why"] = SKIPPED, why
            return f"uid {uid}: skipped."
        if status != DONE:
            return f"uid {uid}: NOT recorded, status must be done or skipped."
        data = {k: " ".join(str(entry[k]).split())[:120] for k in FIELDS
                if entry.get(k) not in (None, "")}
        bad = []
        if "amount" in data and not has_amount(data["amount"], item["text"]):
            bad.append("amount")
        if "date" in data and not has_date(data["date"], item["text"]):
            bad.append("date")
        if bad and not item["asked"]:
            item["asked"] = True
            return (f"uid {uid}: NOT recorded. The {' and '.join(bad)} you gave cannot be found in "
                    "the text you read of this message: read the message or its attachment, then "
                    "mark it again. If it is not there, leave the field out.")
        # Nanbeige segnava fatte 50 mail senza un importo (prova del 2026-12-29)
        if (item["extract"] or not item["save_to"]) and "amount" not in data and not why:
            return (f"uid {uid}: NOT recorded. Give supplier, date and amount of the document; if "
                    "there is no amount, or the user did not ask for it, write in reason what you "
                    "found.")
        item["data"], item["check"], item["marked"] = data, bad, True
        item["why"] = why
        item["state"] = TODO
        self._settle(item)
        if item["state"] != DONE:
            return (f"uid {uid}: data recorded, but no attachment was saved yet: call "
                    "save_mail_attachment, or mark it skipped with the reason.")
        return f"uid {uid}: done" + (f", {' and '.join(bad)} to be checked by the user." if bad
                                     else ".")

    # ----------------------------------------------------------- gruppi

    def group_done(self) -> bool:
        return all(i["state"] != TODO for i in self.group)

    def advance(self) -> None:
        """Il gruppo è finito: il prossimo, o la fine del lavoro."""
        self._idle = 0
        self._pick()

    def stall(self, room: bool = False) -> None:
        """Il gruppo si è fermato a metà (giri finiti, contesto pieno, risposta
        scritta troppo presto): si riprende da ciò che manca, mai all'infinito."""
        left = [i for i in self.group if i["state"] == TODO]
        self._idle = 0 if len(left) < len(self.group) else self._idle + 1
        for i in left:
            i["tries"] += 1
            if i["tries"] >= MAX_TRIES:
                i["state"], i["why"] = FAILED, UNFINISHED
        if room:
            self.size = max(MIN_GROUP, self.size // 2)
        if self._idle >= MAX_IDLE:
            self.group, self.over = [], True
        else:
            self._pick()

    def count(self, state: str) -> int:
        return sum(i["state"] == state for i in list(self.items.values()))

    def amounts(self) -> dict[str, list[int]]:
        """Importi registrati in centesimi, per valuta: a sommarli Inkling e
        Nanbeige sbagliavano. Fuori quelli da controllare e i lavori che salvano soltanto:
        due importi scritti di passaggio sembravano il totale."""
        out: dict[str, list[int]] = {}
        for i in list(self.items.values()):
            amount = i["data"].get("amount")
            asked = i["extract"] or not i["save_to"]
            value = (cents(amount) if asked and i["state"] == DONE
                     and "amount" not in i["check"] else None)
            if value is not None:
                sign = -1 if re.match(r"\W*-", amount) else 1
                out.setdefault(_currency(amount), []).append(sign * value)
        return out

    def sums(self) -> str:
        return "; ".join(f"{sum(v) / 100:.2f} {cur} ({len(v)} messages)"
                         for cur, v in self.amounts().items())

    def file_counts(self) -> tuple[int, int]:
        """I file scritti ora e quelli che c'erano già: con il solo «32 done» il
        modello diceva «32 salvati» e quelli nuovi erano 6 (2026-12-29)."""
        saved = [s for i in list(self.items.values()) for s in list(i["saved"])]
        old = sum(s.endswith(" (already there)") for s in saved)
        return len(saved) - old, old

    def old_folders(self) -> list[list]:
        """[cartella, file] per i file già presenti, dalla cartella con più file:
        il modello dice quanti sono ma non dove (prova del 2026-12-29)."""
        count: dict[str, int] = {}
        for i in self.items.values():
            for s in i["saved"]:
                if s.endswith(" (already there)"):
                    folder = s.removesuffix(" (already there)").rpartition("/")[0]
                    count[folder] = count.get(folder, 0) + 1
        return [[f, n] for f, n in sorted(count.items(), key=lambda x: (-x[1], x[0].lower()))]

    def files(self) -> str:
        new, old = self.file_counts()
        return f"{new} new files saved, {old} files were already there" if new or old else ""

    def totals(self) -> str:
        return (f"{len(self.items)} messages in all: {self.count(DONE)} done, "
                f"{self.count(SKIPPED)} skipped, {self.count(FAILED)} failed, "
                f"{self.count(TODO)} left")

    # ----------------------------------------------------- per l'utente (L4)
    # Li legge l'interfaccia mentre il thread dei tool lavora: sempre su copie.

    def progress(self) -> dict | None:
        """A che punto è il lavoro in corso, None se non c'è."""
        if not self.active:
            return None
        items, group = list(self.items.values()), list(self.group)
        ids = {id(i) for i in group}
        after = sum(i["state"] == TODO and id(i) not in ids for i in items)
        return {"group": self.number, "groups": self.number + -(-after // self.size),
                "handled": sum(i["state"] != TODO for i in items), "total": len(items)}

    def report(self) -> dict | None:
        """Il resoconto da salvare con la risposta: numeri e mail da
        ricontrollare. Non dipende da ciò che scrive il modello."""
        items = list(self.items.values())
        if not items:
            return None
        new, old = self.file_counts()
        rows = []
        for i in items:
            if i["state"] == DONE and not i["check"]:
                continue
            r = i["mail"]
            rows.append({"date": str(r.get("date") or "")[:10], "from": str(r.get("from") or "")[:80],
                         "subject": str(r.get("subject") or "")[:120], "state": i["state"],
                         "why": i["why"], "check": list(i["check"])})
        return {"total": len(items), "done": self.count(DONE), "skipped": self.count(SKIPPED),
                "failed": self.count(FAILED), "left": self.count(TODO), "new_files": new,
                "old_files": old, "old_folders": self.old_folders(), "left_out": self.left_out,
                "sums": [[cur, sum(v), len(v)] for cur, v in self.amounts().items()],
                "rows": rows, "resume": self.dump()}


def pending(messages: list[dict], address: str) -> MailJob | None:
    """L'ultimo lavoro interrotto della conversazione, se è di questa casella:
    in un'altra gli stessi uid sono mail diverse."""
    for m in reversed(messages):
        saved = _resume_of(m)
        if saved is not None:
            return MailJob.load(saved) if saved.get("mailbox") == address else None
    return None


def forget(messages: list[dict], job: MailJob) -> None:
    """Il lavoro nuovo comprende mail di uno interrotto prima: la lista
    vecchia non serve più e «continua» non deve riprenderla."""
    for m in messages:
        saved = _resume_of(m)
        if saved is None:
            continue
        old = MailJob.load(saved)
        if old is None or old.items.keys() & job.items.keys():
            m["mail_job"]["resume"] = None


def _resume_of(m: dict) -> dict | None:
    report = m.get("mail_job")
    saved = report.get("resume") if isinstance(report, dict) else None
    return saved if isinstance(saved, dict) else None


def progress_view(progress: dict | None) -> dict | None:
    """{"text", "rows"} per la bolla e il telefono durante il lavoro."""
    if not progress:
        return None
    return {"text": "📬 " + _("Gruppo {group} di {groups} · mail trattate: {handled} su {total}").format(
        **progress), "rows": []}


def _money(amount: int, currency: str) -> str:
    text = f"{amount / 100:.2f}"
    if language() != "en":
        text = text.replace(".", ",")
    return text if currency == _currency("") else f"{text} {currency}"


def _places(folders: list) -> str:
    """«LDLC (2), Sunday.it (1)»: senza la cartella condivisa se è una sola."""
    pairs = [(str(f), int(n)) for f, n in folders]
    one_root = len({f.partition("/")[0] for f, _n in pairs}) == 1
    names = [f"{(f.partition('/')[2] if one_root else '') or f} ({n})"
             for f, n in pairs[:MAX_PLACES]]
    if len(pairs) > MAX_PLACES:
        names.append("…")
    return ", ".join(names)


def report_view(report: object) -> dict | None:
    """Il resoconto salvato, nella lingua dell'interfaccia: {"text", "rows"}.
    None se manca o è malformato (chat modificata a mano)."""
    try:
        if not report or not report["total"]:
            return None
        parts = [_("Mail trovate: {n}").format(n=report["total"]),
                 _("fatte: {n}").format(n=report["done"])]
        for key, label in (("skipped", _("saltate: {n}")), ("failed", _("non riuscite: {n}")),
                           ("left", _("non trattate: {n}")), ("new_files", _("file nuovi: {n}")),
                           ("old_files", _("file già presenti: {n}"))):
            if report[key]:
                parts.append(label.format(n=report[key]))
        text = "📬 " + " · ".join(parts)
        if report.get("old_folders"):       # manca nei resoconti salvati prima
            text += "\n" + _("Dove sono i file già presenti: {folders}").format(
                folders=_places(report["old_folders"]))
        if report["sums"]:
            text += "\n" + _("Somma degli importi letti: {sums}").format(sums="; ".join(
                _("{amount} (mail: {n})").format(amount=_money(int(a), str(cur)), n=n)
                for cur, a, n in report["sums"]))
        if report["left_out"]:
            text += "\n" + _("Altre mail corrispondono alla ricerca ma sono rimaste fuori dal "
                             "lavoro (massimo {max}): {n}").format(max=MAX_MAILS, n=report["left_out"])
        if report.get("resume"):
            text += "\n" + _("Scrivi «continua» per riprendere dalle mail rimaste.")
        states = {SKIPPED: _("saltata"), FAILED: _("non riuscita"), TODO: _("non trattata"),
                  DONE: _("da controllare")}
        known = {REFUSED: _("hai rifiutato il salvataggio"), UNFINISHED: ""}
        fields = {"amount": _("importo"), "date": _("data")}
        rows = []
        for r in report["rows"]:
            why = known.get(r["why"], r["why"])
            if r["state"] == FAILED:
                why = ""        # il motivo tecnico è nel blocco degli strumenti
            if r["state"] == DONE:
                why = _("non presente nel testo: {fields}").format(
                    fields=", ".join(fields.get(c, c) for c in r["check"]))
            what = states[r["state"]] + (f": {why}" if why else "")
            rows.append(" · ".join(x for x in (r["date"], r["from"], r["subject"]) if x)
                        + f" — {what}")
        return {"text": text, "rows": rows}
    except (KeyError, TypeError, ValueError, AttributeError):
        return None
