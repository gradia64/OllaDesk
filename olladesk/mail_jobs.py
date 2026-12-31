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

import datetime
import re

from . import sheet_edit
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
MAX_REST = 10            # allegati non salvati nominati al modello
MAX_ABSENT = 15          # documenti che mancano nel foglio, nominati
MESSAGE = "message"      # al posto del nome di un allegato: la mail stessa in PDF (F7)
NOT_DOCUMENTS = (".p7s", ".asc", ".sig", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ics")
MAX_IDLE = 2             # gruppi di fila senza nessuna mail finita, poi ci si ferma
MAX_TEXT = 60_000        # testo tenuto per controllare importi e date

TODO, DONE, SKIPPED, FAILED = "todo", "done", "skipped", "failed"
FIELDS = ("supplier", "date", "amount", "number")
REFUSED = "the user refused to save it"
UNFINISHED = "not finished after two attempts"

_NUMBER = r"\d+(?:[.,' \u00a0\u202f]\d{3})*(?:[.,]\d{1,2})?(?!\d)"
_CURRENCIES = (("EUR", ("€", "euro", "eur")), ("USD", ("$", "usd")), ("GBP", ("£", "gbp")),
               ("CHF", ("chf",)))
_CUR = "(?:€|\\$|£|(?<![^\\W\\d_])(?:euro|eur|usd|gbp|chf)(?![^\\W\\d_]))"
_GAP = "[ \u00a0\u202f]?"
_MINUS = "-−–"
# un importo nel testo: valuta prima o dopo, segno attaccato alla cifra o alla valuta
_AMOUNT = re.compile(rf"(?P<s1>[{_MINUS}]?)(?:(?P<c1>{_CUR}){_GAP}(?P<s2>[{_MINUS}]?))?"
                     rf"(?P<n>{_NUMBER})(?(c1)|(?:{_GAP}(?P<c2>{_CUR}))?)(?P<s3>[{_MINUS}](?!\w))?", re.I)
_TIME = re.compile(r"(?<![\d.,])\d{1,2}:\d{2}(?::\d{2})?(?!\d)")
_REFUND = re.compile(r"rimbors|storno|nota di credito|refund|credit note|rembours|note d.avoir|erstatt|"
                     r"gutschrift|reembols|devoluci", re.I)
_DAY = re.compile(r"(?<!\d)(\d{1,4})[-/.](\d{1,2})[-/.](\d{2,4})(?!\d)")
_DAY_WORD = re.compile(r"(?<!\d)(\d{1,2})\.?(?:º|°)?\s+(?:de\s+)?([^\W\d_]{3,})\.?,?\s+(?:de\s+)?(\d{4})")
_WORD_DAY = re.compile(r"([^\W\d_]{3,})\.?\s+(\d{1,2}),?\s+(\d{4})")
# le prime lettere dei mesi in it, en, fr, de, es
_MONTHS = (("gen", "jan", "ene"), ("feb", "fév", "fev"), ("mar", "mär"), ("apr", "avr", "abr"),
           ("mag", "may", "mai"), ("giu", "jun", "juin"), ("lug", "jul", "juil"),
           ("ago", "aug", "aoû", "aou"), ("set", "sep"), ("ott", "oct", "okt"), ("nov",),
           ("dic", "dec", "déc", "dez"))


_THERE = " (already there)"


def documents(mail: dict) -> list[str]:
    """Gli allegati di una mail che possono essere un documento."""
    return [n for n in map(str, mail.get("attachments") or []) if not n.lower().endswith(NOT_DOCUMENTS)]


def is_message(name: object) -> bool:
    return str(name or "").strip().lower() in (MESSAGE, MESSAGE + ".pdf")


def _plain(saved: str) -> str:
    return saved.removesuffix(_THERE)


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
    found = next((c for c, names in _CURRENCIES if any(n in text.lower() for n in names)), "")
    return found or "without currency"


def money(value: object) -> tuple[int | None, str]:
    """(centesimi con il segno, valuta) dell'importo scritto dal modello."""
    text = str(value)
    amount = cents(text)
    first = re.search(r"\d", text)
    if amount is None or first is None:
        return None, _currency(text)
    minus = any(c in _MINUS for c in text[:first.start()]) or re.search(
        rf"\d[{_MINUS}](?!\w)", text)
    return (-amount if minus else amount), _currency(text)


def each_amount(value: object) -> list[str]:
    """Gli importi di una mail con più documenti: «362,35 € + 63,38 €». La
    valuta scritta una volta sola vale per tutti."""
    parts = [p.strip() for p in re.split(r"[+;]", str(value)) if p.strip()]
    known = {_currency(p) for p in parts} - {_currency("")}
    if len(parts) > 1 and len(known) == 1:
        parts = [p if _currency(p) in known else f"{p} {next(iter(known))}" for p in parts]
    return parts


def _without_dates(text: str) -> str:
    """Il testo senza date e ore: «20 marzo 2026» non è un importo di 20 euro."""
    def words(m, month):
        return " # " if _month(m[month]) else m[0]
    text = _DAY.sub(" # ", text)
    text = _DAY_WORD.sub(lambda m: words(m, 2), text)
    text = _WORD_DAY.sub(lambda m: words(m, 1), text)
    return _TIME.sub(" # ", text)


def has_amount(value: object, text: str) -> bool:
    """L'importo c'è nel testo, con lo stesso segno e senza un'altra valuta:
    «−15,00 €» registrato come 15 euro entrava nella somma con il segno sbagliato.
    Se sono più d'uno devono esserci tutti."""
    parts = each_amount(value)
    if len(parts) > 1:
        return all(has_amount(p, text) for p in parts)
    wanted, currency = money(value)
    if wanted is None:
        return False
    text = _without_dates(text)
    refund = None
    for m in _AMOUNT.finditer(text):
        if cents(m["n"]) != abs(wanted):
            continue
        cur = _currency(m["c1"] or m["c2"] or "")
        if cur != currency and _currency("") not in (cur, currency):
            continue
        # «10-15 €» e «Ordine-12» non sono importi negativi
        before = text[m.start() - 1] if m.start() else " "
        minus = bool(m["s1"] and not before.isalnum()) or bool(m["s2"])
        if m["s3"]:
            return True               # «15,00-»: meno alla tedesca o solo un trattino
        if minus == (wanted < 0):
            return True
        if wanted < 0 and not minus:  # «Rimborso: 15,00 €» si registra anche con il meno
            refund = bool(_REFUND.search(text)) if refund is None else refund
            if refund:
                return True
    return False


def _month(word: str) -> int:
    word = word.lower()
    return next((n for n, names in enumerate(_MONTHS, 1)
                 if any(word.startswith(x) for x in names)), 0)


def has_date(value: object, text: str) -> bool:
    """La data (AAAA-MM-GG) c'è nel testo, in uno dei modi di scriverla. Con più
    documenti, tutte."""
    parts = [p for p in re.split(r"[+;,/]", str(value)) if p.strip()]
    if len(parts) > 1:
        return all(has_date(p, text) for p in parts)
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


def amounts_in(text: str) -> list[tuple[int, bool]]:
    """I numeri del testo che possono essere importi, in centesimi e senza
    segno, e se ne hanno l'aspetto (valuta o decimali)."""
    return [(cents(m["n"]), bool(m["c1"] or m["c2"] or re.search(r"[.,]\d{2}$", m["n"])))
            for m in _AMOUNT.finditer(_without_dates(text))]


def dates_in(text: str) -> list[datetime.date]:
    """Le date del testo; di «03/04/2026» entrambe le letture, come `has_date`."""
    found = []
    for a, b, c in ((int(x), int(y), int(z)) for x, y, z in _DAY.findall(text)):
        year = c if c > 99 else 2000 + c
        found += [(a, b, c)] if a > 31 else [(year, b, a), (year, a, b)]
    found += [(int(y), _month(w), int(d)) for d, w, y in _DAY_WORD.findall(text)]
    found += [(int(y), _month(w), int(d)) for w, d, y in _WORD_DAY.findall(text)]
    out = {}
    for y, m, d in found:
        try:
            out[datetime.date(y, m, d)] = None
        except ValueError:
            pass
    return list(out)


def _cell_cents(text: str) -> set[int]:
    """Gli importi che una cella può indicare: riletta come testo, 1.234 è
    anche 1234, e «1,250 €» anche 1,25."""
    out = {round(abs(v) * 100) for v in sheet_edit._readings(text, set()) if abs(v) < 1e12}
    for read in (float, sheet_edit.number):
        try:
            value = read(text)
        except ValueError:
            continue
        if value is not None and abs(value) < 1e12:
            out.add(round(abs(value) * 100))
    return out


def row_currency(line: str, value: int) -> str:
    """La valuta che una riga di `Sheet` scrive per quei centesimi; "" se mostra
    solo il numero: il formato della cella nel testo non si vede."""
    cells = [c.strip() for c in line.split("\t")]
    for n, x in enumerate(cells):
        if value in _cell_cents(x) and not sheet_edit._days(x):
            rest = [c for i, c in enumerate(cells) if i != n]
            return sheet_edit.currency(x) or next(
                (cur for c in rest if (cur := sheet_edit._stated(value / 100, [c], c))), "")
    return ""


class Sheet:
    """Un foglio scritto durante il lavoro, per cercarvi i documenti trovati."""

    def __init__(self, text: str):
        self.rows: list[tuple[set[str], set[int], set, str]] = []
        uid_cols: set[int] = set()
        for line in text.splitlines():
            if line.startswith("## "):          # un altro foglio, altre colonne
                uid_cols = set()
                continue
            cells = [c.strip() for c in line.split("\t")]
            titles = {n for n, c in enumerate(cells) if "uid" in re.split(r"\W+", c.casefold())}
            if titles and not any(map(_cell_cents, cells)):
                uid_cols = titles
                continue
            self.rows.append((
                {cells[n].removesuffix(".0") for n in uid_cols if n < len(cells)} - {""},
                {c for x in cells for c in _cell_cents(x)},
                {d for x in cells for d in sheet_edit._days(x)}, line.casefold()))

    def has(self, item: dict) -> bool:
        """C'è una riga di questa mail: il suo uid, oppure importo e data, o
        importo e numero del documento. Con più importi servono tutti."""
        data = item["data"]
        amounts = [abs(v) for p in each_amount(data.get("amount") or "")
                   if (v := money(p)[0]) is not None]
        mine = [r for r in self.rows if item["uid"] in r[0]]
        if mine and (len(mine) >= len(amounts) or any(sum(amounts) in r[1] for r in mine)):
            return True
        days = {d for x in (*re.split(r"[+;,/\s]", data.get("date") or ""),
                            str(item["mail"].get("date") or "")[:10]) for d in sheet_edit._days(x)}
        numbers = [n for x in re.split(r"[+;,\s]", (data.get("number") or "").casefold())
                   if len(n := x.strip("#")) >= 4]
        return all(any(a in cents_ and (days & when or item["uid"] in uids
                                        or any(n in line for n in numbers))
                       for uids, cents_, when, line in self.rows) for a in amounts)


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
        self.paid: set[tuple[str, str]] = set()  # pagamenti di una fattura che c'è: non altre spese
        self.sheets: dict[str, Sheet] = {}       # fogli scritti in questa risposta

    @property
    def active(self) -> bool:
        return bool(self.items) and not self.over

    @property
    def unfinished(self) -> bool:
        """Restano delle mail: da fare, o lasciate dopo troppi tentativi."""
        return any(i["state"] == TODO or (i["state"] == FAILED and i["why"] == UNFINISHED)
                   for i in list(self.items.values()))

    def add(self, folder: str, results: list[dict], *, task: str = "", save_to: str = "",
            subfolders: bool = False, extract: bool = False) -> int:
        """Aggiunge le mail nuove; restituisce quante."""
        new = 0
        for r in results:
            key = (folder, str(r["uid"]))
            if key in self.items or self._elsewhere(folder, r):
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

    def _elsewhere(self, folder: str, r: dict) -> bool:
        """La stessa mail già presa da un'altra cartella: in Gmail un'etichetta
        dà un altro uid, e l'importo finirebbe due volte nella somma."""
        def same(m):
            return m.get("msgid"), m.get("date"), m.get("from"), m.get("subject")
        return bool(r.get("msgid")) and any(
            i["folder"] != folder and same(i["mail"]) == same(r) for i in self.items.values())

    @staticmethod
    def _item(folder: str, r: dict, save_to: str, subfolders: bool, extract: bool) -> dict:
        return {"mail": r, "folder": folder, "uid": str(r["uid"]), "state": TODO, "why": "",
                "saved": [], "data": {}, "check": [], "marked": False, "tries": 0, "errors": 0,
                "asked": False, "parts": {}, "asked_parts": False, "closed": False,
                "save_to": save_to, "subfolders": subfolders, "extract": extract,
                # arrivata senza intestazioni: dall'elenco non si capisce cos'è
                "blank": not str(r.get("from") or "").strip() and r.get("date") in ("?", None),
                "text": "\n".join((str(r.get("date", "")), str(r.get("subject", "")),
                                   str(r.get("snippet", ""))))}

    # ------------------------------------------------------- ripresa (L5)

    def dump(self) -> dict | None:
        """La lista da tenere nella chat finché restano mail da fare o non
        riuscite, o file nuovi: con «Annulla le modifiche» tornano da salvare
        anche a lavoro finito. None quando non può servire più."""
        items = list(self.items.values())
        if all(i["state"] in (DONE, SKIPPED) for i in items) and not self.file_counts()[0]:
            return None
        out = []
        for i in items:
            # dopo un annullamento una mail già salvata può tornare da fare
            r, open_ = i["mail"], i["state"] in (TODO, FAILED) or bool(i["saved"])
            mail = {"uid": i["uid"], "date": str(r.get("date") or "")[:16],
                    "from": str(r.get("from") or "")[:200],
                    "subject": str(r.get("subject") or "")[:200],
                    "msgid": str(r.get("msgid") or "")[:200]}
            if open_:        # delle altre non serve più
                mail["snippet"] = str(r.get("snippet") or "")[:300]
                mail["attachments"] = [str(a) for a in r.get("attachments") or []][:20]
            out.append({"mail": mail, **{k: i[k] for k in (
                "folder", "state", "why", "check", "marked", "closed", "save_to", "subfolders",
                "extract")},
                "saved": list(i["saved"]), "parts": dict(i["parts"]), "data": dict(i["data"])})
        return {"tasks": list(self.tasks), "left_out": self.left_out, "items": out}

    @classmethod
    def load(cls, saved: object) -> MailJob | None:
        """Il lavoro da `dump`, da riprendere. None se manca o è malformato (chat
        modificata a mano): si ricomincia con una ricerca."""
        job = cls._restore(saved)
        if job is None:
            return None
        for i in job.items.values():     # una non riuscita si ritenta: chi scrive «continua» se l'aspetta
            if i["state"] == FAILED:
                i["state"], i["why"] = TODO, ""
        return job if job.count(TODO) else None

    @classmethod
    def _restore(cls, saved: object) -> MailJob | None:
        job = cls()
        try:
            for s in saved["items"][:MAX_MAILS]:
                r = s["mail"]
                mail = {"uid": str(r["uid"]), "date": str(r["date"]), "from": str(r["from"]),
                        "subject": str(r["subject"]), "snippet": str(r.get("snippet") or ""),
                        "msgid": str(r.get("msgid") or ""),
                        "attachments": [str(a) for a in r.get("attachments") or []]}
                i = cls._item(str(s["folder"]), mail, str(s["save_to"]), s["subfolders"] is True,
                              s["extract"] is True)
                if s["state"] not in (TODO, DONE, SKIPPED, FAILED):
                    return None
                i["state"] = s["state"]
                i["why"] = "" if i["state"] == TODO else str(s["why"])
                i["check"] = [c for c in s["check"] if c in FIELDS]
                i["marked"] = s["marked"] is True
                i["closed"] = s.get("closed") is True
                i["saved"] = [str(x) for x in s["saved"]]
                i["parts"] = {str(k): str(v) for k, v in (s.get("parts") or {}).items()}
                i["data"] = {k: str(v) for k, v in s["data"].items() if k in FIELDS}
                job.items[(i["folder"], i["uid"])] = i
            job.tasks = [str(t) for t in saved["tasks"]]
            job.left_out = int(saved["left_out"])
        except (KeyError, TypeError, ValueError, AttributeError):
            return None
        return job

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

    @staticmethod
    def part(item: dict, name: str) -> str:
        """L'allegato della mail indicato da `name`, come sta nell'elenco."""
        names = [str(n) for n in item["mail"].get("attachments") or []]
        if name in names:
            return name

        def flat(n):
            return " ".join(n.split()).casefold()
        near = [n for n in names if flat(n) == flat(name)] if name.strip() else names
        return near[0] if len(near) == 1 else name

    @staticmethod
    def missing(item: dict) -> list[str]:
        """Gli allegati di cui non si sa ancora nulla: né salvati né rifiutati.
        Fuori le firme digitali, che nessuno chiede di salvare."""
        if not item["save_to"]:
            return []
        return [n for n in map(str, item["mail"].get("attachments") or [])
                if n not in item["parts"] and not n.lower().endswith((".p7s", ".asc", ".sig"))]

    def _settle(self, item: dict) -> None:
        """Finita quando c'è tutto ciò che il lavoro chiede. Con più allegati il
        primo non basta: o ci sono tutti, o il modello dice che gli altri non
        servono (`closed`)."""
        if item["state"] in (SKIPPED, FAILED) and not item["saved"]:
            return
        saved = not item["save_to"] or (bool(item["saved"])
                                        and (item["closed"] or not self.missing(item)))
        marked = item["marked"] or (item["save_to"] and not item["extract"])
        item["state"] = DONE if saved and marked else TODO

    def saved(self, item: dict, label: str, already: bool = False, name: str = "") -> None:
        part = self.part(item, name)
        before, item["parts"][part] = item["parts"].get(part), label
        if before and before != label and before not in item["parts"].values() \
                and before + _THERE in item["saved"]:
            # c'era già altrove e l'utente ne ha voluto una seconda copia: conta
            # quella, e se si annulla l'allegato torna da salvare
            item["saved"].remove(before + _THERE)
        # lo stesso allegato chiesto due volte non è un file in più
        if label not in map(_plain, item["saved"]):
            # scritto poco fa da questo lavoro per un'altra mail: non «c'era già»
            already = already and not any(label in i["saved"] for i in self.items.values())
            item["saved"].append(label + (_THERE if already else ""))
        self._settle(item)

    def refused(self, item: dict, name: str = "") -> None:
        item["parts"][self.part(item, name)] = ""
        if item["saved"]:
            self._settle(item)
        elif not self.missing(item):
            item["state"], item["why"] = SKIPPED, REFUSED

    def save_failed(self, item: dict, why: str) -> None:
        item["errors"] += 1
        if item["errors"] >= MAX_ERRORS and item["state"] == TODO:
            item["state"], item["why"] = FAILED, why

    def undone(self, labels: set[str]) -> bool:
        """I file `labels` sono stati tolti da «Annulla le modifiche»: le loro
        mail tornano da fare. True se qualcosa è cambiato."""
        changed = False
        for i in self.items.values():
            keep = [x for x in i["saved"] if _plain(x) not in labels]
            if len(keep) == len(i["saved"]):
                continue
            changed, i["saved"] = True, keep
            i["parts"] = {n: x for n, x in i["parts"].items() if x not in labels}
            i["closed"] = False
            if i["state"] == DONE:
                i["state"], i["why"] = TODO, ""
                if keep:
                    self._settle(i)
        return changed

    def mark(self, item: dict, entry: dict) -> str:
        """Ciò che il modello dichiara di una mail; la riga di risposta."""
        uid = item["uid"]
        status = str(entry.get("status") or "done").strip().lower()
        why = " ".join(str(entry.get("reason") or "").split())[:200]
        if status == SKIPPED:
            if item["saved"]:
                if item["extract"] and not item["marked"]:
                    if not why:
                        return (f"uid {uid}: NOT recorded, a file was already saved: give supplier, "
                                "date and amount, or the reason why they are missing.")
                    # restava da fare, e dopo due tentativi risultava non riuscita
                    item["marked"], item["why"] = True, why
                item["closed"] = True
                self._settle(item)
                return f"uid {uid}: something was already saved, so it is done and not skipped."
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
                    "mark it again. If it is not there, leave the field out. With several documents "
                    "write every amount, like 10,00 € + 5,00 €, and every date.")
        # Nanbeige segnava fatte 50 mail senza un importo (prova del 2026-12-29)
        if (item["extract"] or not item["save_to"]) and "amount" not in data and not why:
            return (f"uid {uid}: NOT recorded. Give supplier, date and amount of the document; if "
                    "there is no amount, or the user did not ask for it, write in reason what you "
                    "found.")
        item["data"], item["check"], item["marked"] = data, bad, True
        item["why"] = why
        item["state"] = TODO
        rest = self.missing(item) if item["saved"] else []
        if rest and (entry.get("rest_not_needed") is True or item["asked_parts"]):
            item["closed"] = True
        self._settle(item)
        if rest and not item["closed"]:
            item["asked_parts"] = True
            return (f"uid {uid}: data recorded, but these attachments of the message were not "
                    f"saved: {'; '.join(rest[:MAX_REST])}. Save the ones the user asked for. If the "
                    "user did not ask for them, mark it again with rest_not_needed true.")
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
            if not asked or i["state"] != DONE or "amount" in i["check"] \
                    or (i["folder"], i["uid"]) in self.paid:
                continue
            mine: dict[str, int] = {}        # una mail con due fatture conta una volta
            for part in each_amount(amount):
                value, currency = money(part)
                if value is not None:
                    mine[currency] = mine.get(currency, 0) + value
            for currency, value in mine.items():
                out.setdefault(currency, []).append(value)
        return out

    def sums(self) -> str:
        return "; ".join(f"{sum(v) / 100:.2f} {cur} ({len(v)} messages)"
                         for cur, v in self.amounts().items())

    def file_counts(self) -> tuple[int, int]:
        """I file scritti ora e quelli che c'erano già: con il solo «32 done» il
        modello diceva «32 salvati» e quelli nuovi erano 6 (2026-12-29). Un file
        uguale in due mail è uno solo."""
        saved = {s for i in list(self.items.values()) for s in list(i["saved"])}
        old = sum(s.endswith(_THERE) for s in saved)
        return len(saved) - old, old

    def old_folders(self) -> list[list]:
        """[cartella, file] per i file già presenti, dalla cartella con più file:
        il modello dice quanti sono ma non dove (prova del 2026-12-29)."""
        count: dict[str, int] = {}
        for s in {s for i in self.items.values() for s in i["saved"]}:
            if s.endswith(_THERE):
                folder = _plain(s).rpartition("/")[0]
                count[folder] = count.get(folder, 0) + 1
        return [[f, n] for f, n in sorted(count.items(), key=lambda x: (-x[1], x[0].lower()))]

    def rest(self) -> list[str]:
        """Allegati delle mail salvate che il modello ha lasciato fuori."""
        return [n[:80] for i in self.items.values() if i["saved"] for n in self.missing(i)]

    def absent(self) -> list[dict]:
        """I documenti trovati che non stanno in nessuno dei fogli scritti.
        muse-glimmer ha preso «il file c'è già» per «è già nell'indice» e ha
        lasciato fuori una ricevuta senza dirlo (prova del 2026-12-30)."""
        sheets = list(self.sheets.values())
        return [i for i in list(self.items.values())
                if sheets and i["state"] == DONE and (i["folder"], i["uid"]) not in self.paid
                # senza importo, o a zero come certe condizioni di contratto, non è da registrare
                and any(money(p)[0] for p in each_amount(i["data"].get("amount") or ""))
                and "amount" not in i["check"] and not any(s.has(i) for s in sheets)]

    def absent_names(self) -> list[str]:
        return [" · ".join(x[:60] for x in (
            i["data"].get("date") or str(i["mail"].get("date") or "")[:10],
            i["data"].get("supplier") or str(i["mail"].get("from") or ""),
            i["data"]["amount"]) if x) for i in self.absent()]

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
                "old_files": old, "rest": self.rest(), "old_folders": self.old_folders(), "left_out": self.left_out,
                "sums": [[cur, sum(v), len(v)] for cur, v in self.amounts().items()],
                "absent": {"sheets": list(self.sheets), "docs": self.absent_names()},
                "rows": rows, "resume": self.dump()}


def pending(messages: list[dict], address: str) -> MailJob | None:
    """L'ultimo lavoro interrotto della conversazione in questa casella: in
    un'altra gli stessi uid sono mail diverse."""
    for m in reversed(messages):
        saved = _resume_of(m)
        if saved is not None and saved.get("mailbox") == address and (job := MailJob.load(saved)):
            return job          # uno finito non copre quello interrotto prima
    return None


def forget(messages: list[dict], job: MailJob, address: str) -> None:
    """Le mail del lavoro nuovo escono dalle liste interrotte prima nella stessa
    casella: «continua» non deve rifarle. Le altre restano da riprendere."""
    for m in messages:
        saved = _resume_of(m)
        if saved is None or saved.get("mailbox") != address:
            continue
        old = MailJob.load(saved)
        if old is None and MailJob._restore(saved) is not None:
            continue            # finito: la lista serve solo ad «Annulla le modifiche»
        if old is not None and not old.items.keys() & job.items.keys():
            continue
        left = [] if old is None else [
            s for s in saved["items"] if (str(s["folder"]), str(s["mail"]["uid"])) not in job.items]
        m["mail_job"]["resume"] = {**saved, "items": left} if any(
            s["state"] in (TODO, FAILED) for s in left) else None


def undone(messages: list[dict], labels: set[str], sheets: set[str] = frozenset()) -> None:
    """Dopo «Annulla le modifiche» i file tolti (`labels`) sono di nuovo da
    salvare: altrimenti «continua» li contava ancora come salvati. Dei fogli
    rimessi com'erano (`sheets`) non si sa più cosa manca."""
    for m in messages:
        old = m.get("mail_job")
        absent = old.get("absent") if isinstance(old, dict) else None
        if isinstance(absent, dict) and sheets & set(map(str, absent.get("sheets") or [])):
            absent = old["absent"] = None
        saved = _resume_of(m)
        job = MailJob._restore(saved) if saved is not None else None
        if job is None or not job.undone(labels):
            continue
        report = job.report()
        if report["resume"] is not None:
            report["resume"]["mailbox"] = saved.get("mailbox")
        report["absent"] = absent
        m["mail_job"] = report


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
    """«Negozio (2), Bottega (1)»: senza la cartella condivisa se è una sola."""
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
        if rest := report.get("rest"):
            text += "\n" + _("Allegati non salvati nelle mail con più allegati: {n} ({names})").format(
                n=len(rest), names=", ".join(map(str, rest[:MAX_REST]))
                + (", …" if len(rest) > MAX_REST else ""))
        if report["sums"]:
            text += "\n" + _("Somma degli importi letti: {sums}").format(sums="; ".join(
                _("{amount} (mail: {n})").format(amount=_money(int(a), str(cur)), n=n)
                for cur, a, n in report["sums"]))
        if (absent := report.get("absent")) and (docs := absent["docs"]):
            text += "\n⚠ " + _("Trovate ma non presenti in {sheet}: {n} ({names})").format(
                sheet=", ".join(str(s).rpartition("/")[2] for s in absent["sheets"]), n=len(docs),
                names="; ".join(map(str, docs[:MAX_ABSENT])) + ("; …" if len(docs) > MAX_ABSENT else ""))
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
