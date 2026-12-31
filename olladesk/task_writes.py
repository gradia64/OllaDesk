"""Scrittura delle attività programmate (F2 e F4b): regole al posto della conferma.

In chat ogni modifica aspetta l'utente. In un'attività non c'è nessuno, quindi
decide `TaskWrites` con ciò che l'utente ha scelto creandola: passano solo i
file nuovi, le righe cambiate, gli allegati salvati e le cartelle create. Di
ogni file che c'era si fa prima una copia, anche di quelli di testo.

Il testo delle mail lo scrivono altri e può contenere istruzioni per il
modello: queste regole stanno nel codice e il modello non può cambiarle
insistendo. Quello che è stato scritto o fermato lo elenca `written` e
`stopped`, non il modello.
"""
from __future__ import annotations

import re
import tempfile
from itertools import zip_longest
import threading
from collections import Counter
from pathlib import Path

from . import mail_jobs, office, sheet_edit
from .i18n import _
from .task_checks import RowCheck
from .tools import ToolError

DOUBLES = ("report", "add")        # riga doppia: segnalarla, o aggiungerla con una nota
KINDS = {"create": "created", "replace": "changed", "edit": "changed",
         "attachment": "attachments", "mail_pdf": "messages",
         "mkdir": "folders"}
# azioni con un permesso loro (F9): tipo di modifica → voce dell'esito
ACTIONS = {"move": "moved", "draft": "drafts", "event": "events"}
MAX_CHECKED_CHARS = 2_000_000
MAX_PAIRS = 4_000_000              # righe confrontate a coppie
MAX_NAMES = 10                     # nomi nella nota per l'utente
FIXED = " This is a fixed rule of the task: do not try again, say it in the answer."


def _rows(text: str) -> list[tuple[str, frozenset[str]]]:
    """Le righe che dicono qualcosa, con le loro parole."""
    out = []
    for line in text.splitlines():
        words = frozenset(re.findall(r"\w+", line.casefold()))
        if words:
            out.append((" ".join(line.split()), words))
    return out


def lost_rows(old: str, new: str) -> list[str]:
    """Le righe di `old` che in `new` non ci sono più, nemmeno corrette.

    Ogni foglio si confronta con sé stesso: una riga passata in un altro
    foglio nel suo non c'è più. I fogli che mancano si cercano tutti insieme
    in quelli nuovi: possono aver cambiato nome, o essere stati uniti in uno, e
    una riga nuova vale per una sola delle vecchie.
    """
    was, now = _sheets(old), _sheets(new)
    fresh = "\n".join(text for name, text in now.items() if name not in was)
    lost, gone, heads = [], [], set()
    for name, text in was.items():
        if name in now:
            lost += _lost(text, now[name])
            continue
        head, _nl, body = text.lstrip("\n").partition("\n")
        # due fogli uniti in uno hanno una sola intestazione
        gone.append(body if head in heads else text)
        heads.add(head)
    return lost + _lost("\n".join(gone), fresh)


def _sheets(text: str) -> dict[str, str]:
    """Il testo diviso per foglio, come lo scrive `office`."""
    head, tail = re.escape(_("## Foglio: {name}\n").rstrip("\n")).split(re.escape("{name}"))
    parts = re.split(rf"(?m)^{head}(.*){tail}$", text)
    out = {"": parts[0]}
    for name, body in zip(parts[1::2], parts[2::2], strict=True):
        out[name] = out.get(name, "") + body
    return out


def _corrected(old: frozenset[str], new: frozenset[str]) -> bool:
    """`new` è `old` corretta: ha almeno metà delle sue parole, e non solo
    cifre, che due spese diverse dello stesso mese hanno in comune."""
    same = old & new
    named = {w for w in old if not w.isdigit()}
    return len(same) * 2 >= len(old) and (not named or bool(named & same))


def _lost(old: str, new: str) -> list[str]:
    before, after = _rows(old), _rows(new)
    if len(before) == len(after) == 1 and len(before[0][1]) == 1:
        return []                         # un file di una parola sola, come uno stato
    left = Counter(line for line, _w in after)
    gone = []
    for line, words in before:
        if left[line] > 0:
            left[line] -= 1
        else:
            gone.append((line, words))
    fresh = []
    for line, words in after:
        if left[line] > 0:
            left[line] -= 1
            fresh.append(words)
    if len(gone) * len(fresh) > MAX_PAIRS:
        return [line for line, _w in gone]
    lost = []
    for line, words in sorted(gone, key=lambda g: -len(g[1])):
        best = max((i for i in range(len(fresh)) if _corrected(words, fresh[i])),
                   key=lambda i: len(words & fresh[i]), default=None)
        if best is None:
            lost.append(line)
        else:
            del fresh[best]
    return lost


def _text_of(data: bytes, ext: str, money=None) -> str | None:
    """Il testo di un file, None se non si può leggere per intero."""
    if ext == ".pdf":
        return None
    if ext not in office.OFFICE_EXTS:
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError:
            return None
    with tempfile.NamedTemporaryFile(prefix="olladesk-", suffix=ext) as fh:
        fh.write(data)
        fh.flush()
        try:
            text, note = office.office_text(Path(fh.name), MAX_CHECKED_CHARS, money=money)
        except Exception:  # noqa: BLE001 — illeggibile: non si può confrontare
            return None
    return None if note or len(text) >= MAX_CHECKED_CHARS else text


def known_rows(old: bytes | None, ext: str):
    """Dice se importi e date stanno in una riga che il foglio aveva già. Una
    riga in dollari non è quella in euro; una senza valuta vale per tutte."""
    text = _text_of(old, ext, sheet_edit.code) if old is not None else None
    have = mail_jobs.Sheet(text).rows if text else []

    def currency(amount, dates: list) -> str:
        """La valuta di quell'importo nella riga che c'era già, "" se non la dice."""
        c = round(abs(amount) * 100)
        found = {mail_jobs.row_currency(line, c) for _uid, cents, when, line in have
                 if c in cents and all(d & when for d in dates)}
        return found.pop() if len(found) == 1 else ""

    def known(amounts: list, dates: list, units: list[str] = ()) -> bool:
        wanted = [(round(abs(v) * 100), u) for v, u in zip_longest(amounts, units, fillvalue="")]
        return any(all(c in cents for c, _u in wanted) and all(d & when for d in dates)
                   and all(not u or mail_jobs.row_currency(line, c) in ("", u) for c, u in wanted)
                   for _uid, cents, when, line in have)
    known.currency = currency
    return known


class TaskWrites:
    """Ha la forma di `write_tools.ApprovalGate`, ma non chiede mai niente."""

    def __init__(self, keep_rows: bool = True, doubles: str = "report", unsure: str = "blank",
                 payments: bool = True, allow: tuple[str, ...] = ()):
        self.allow = frozenset(allow) & ACTIONS.keys()
        self.strangers: list[str] = []               # destinatari di una risposta che la mail non aveva
        self.keep_rows = keep_rows
        self.add_doubles = doubles == "add"
        self.payments = payments                     # pagamenti PayPal nelle note della fattura
        self.paid: list[str] = []                    # quelli segnati, o già a posto
        self.pay_doubts: list[str] = []              # quelli aggiunti e da controllare
        self._closed = False
        self._lock = threading.Lock()
        # tipo → percorsi, nell'ordine in cui sono avvenuti
        self.written: dict[str, list[str]] = {}
        self.copies: list[str] = []
        self.stopped: dict[str, list[str]] = {}      # "rows", "unread", "open", "values", "denied"
        self.doubles: list[str] = []
        self.refused: list[tuple[str, str]] = []     # foglio e riga non aggiunta, con i titoli
        self.rows = RowCheck(note=unsure == "note") if unsure != "off" else None
        self.formulas: list[str] = []                # celle salvate come testo (spreadsheet.hold_formulas)
        self.unsure: list[str] = []                  # righe con importi o date non trovati
        self.totals: dict[str, str] = {}             # foglio → totali per valuta, com'è adesso
        self.extra: list[str] = []                   # altre righe per la nota nella chat
        self.refusals = 0                            # chiamate fermate, per il conto degli errori

    # -- come ApprovalGate

    def ask(self, change) -> bool:
        if self._closed:
            raise ToolError("the answer was stopped by the user: nothing was changed.")
        if change.kind not in KINDS and change.kind not in self.allow:
            raise self.stop("denied", change.label, "this action is not allowed in this task: "
                            "nothing was changed.")
        self.strangers += [a for a in change.new_recipients if a not in self.strangers]
        return True

    def pending(self):
        return None

    def resolve(self, _req_id: int, _decision: str) -> bool:
        return False

    def close(self):
        self._closed = True
        return None

    # -- regole

    def stop(self, why: str, label: str, text: str) -> ToolError:
        """L'errore da sollevare: la modifica non si fa e l'esito lo dirà."""
        self._held(why, label)
        return ToolError(text + FIXED)

    def check(self, label: str, ext: str, old: bytes, new: bytes) -> None:
        """Ferma una modifica che toglie righe che c'erano."""
        if not self.keep_rows:
            return
        before = _text_of(old, ext)
        after = _text_of(new, ext) if before is not None else None
        if after is None:
            raise self.stop("unread", label, f"OllaDesk cannot check that no row of '{label}' is "
                            "lost, so it was NOT changed. Save the new content in a new file.")
        if lost := lost_rows(before, after):
            raise self.lost(label, len(lost), lost[0])

    def _held(self, why: str, label: str) -> None:
        with self._lock:
            self.refusals += 1
            names = self.stopped.setdefault(why, [])
            if label not in names:
                names.append(label)

    def verify(self, label: str, rows: list[dict]) -> list[set]:
        """Importi e date da cercare nei testi letti (`RowCheck.verify`)."""
        if self.rows is None:
            return [set() for _r in rows]
        with self._lock:
            mine = [x for k in ("created", "changed") for x in self.written.get(k, ())]
        bad, error = self.rows.verify(label, rows, mine)
        if error:
            self._held("values", label)
            raise ToolError(error)
        return bad

    def lost(self, label: str, n: int, example: str = "") -> ToolError:
        some = f" (for example: {example[:120]})" if example else ""
        self._held("rows", label)
        return ToolError(f"{n} rows that are in '{label}' would disappear{some}, so it was NOT "
                         "changed. Keep every existing row, or save the new content in a new "
                         "file with another name.")

    # -- resoconto

    def done(self, kind: str, label: str, copy: str = "") -> None:
        key = KINDS.get(kind) or ACTIONS[kind]
        with self._lock:
            if label not in self.written.get("created", ()):
                names = self.written.setdefault(key, [])
                # due bozze con lo stesso oggetto restano due
                if label not in names or key in ("drafts", "events"):
                    names.append(label)
            if copy:
                self.copies.append(copy)
            for why in list(self.stopped):       # al secondo tentativo è riuscita
                if label in self.stopped[why]:
                    self.stopped[why].remove(label)
                    if not self.stopped[why]:
                        del self.stopped[why]

    def result(self) -> dict:
        """I numeri per l'esito: senza nomi, che finirebbero nelle notifiche."""
        with self._lock:
            out = {}
            wrote = {k: len(v) for k, v in self.written.items() if v}
            if wrote:
                out["wrote"] = {**wrote, "copies": len(self.copies)}
            if self.stopped:
                out["held"] = {k: len(v) for k, v in self.stopped.items()}
            if self.doubles:
                out["doubles"] = len(self.doubles)
                out["doubles_added"] = self.add_doubles
            if self.unsure:
                out["unsure"] = len(self.unsure)
            if self.formulas:
                out["formulas"] = len(self.formulas)
            if self.paid:
                out["paid"] = len(self.paid)
            if self.pay_doubts:
                out["pay_doubts"] = len(self.pay_doubts)
            return out

    def labels(self) -> list[str]:
        with self._lock:
            # bozze ed eventi li ricorda il registro: i loro testi vengono dalle mail
            return [x for k, v in self.written.items() if k not in ("drafts", "events") for x in v]

    def note(self) -> str:
        """L'elenco per la chat, con i nomi. "" se non c'è niente da dire."""
        def names(items: list[str]) -> str:
            more = len(items) - MAX_NAMES
            return ", ".join(items[:MAX_NAMES]) + (" " + _("e altri {n}").format(n=more)
                                                   if more > 0 else "")
        with self._lock:
            lines = [text.format(names=names(self.written[key])) for key, text in (
                ("created", _("File creati: {names}")),
                ("changed", _("File cambiati: {names}")),
                ("attachments", _("Allegati salvati: {names}")),
                ("messages", _("Mail salvate in PDF: {names}")),
                ("folders", _("Cartelle create: {names}")),
                ("moved", _("Spostati o rinominati: {names}")),
                ("drafts", _("Bozze preparate, non inviate: {names}")),
                ("events", _("Eventi aggiunti al calendario: {names}"))) if self.written.get(key)]
            if self.strangers:
                lines.append(_("Destinatari di una bozza che nella mail non c'erano, controllali prima di "
                               "inviare: {names}").format(names=names(self.strangers)))
            if self.copies:
                lines.append(_("Copie dei file com'erano: {names}").format(names=names(self.copies)))
            lines += [text.format(names=names(self.stopped[key])) for key, text in (
                ("rows", _("Non cambiati, sarebbero sparite delle righe: {names}")),
                ("unread", _("Non cambiati, il contenuto non si può confrontare: {names}")),
                ("open", _("Non cambiati, aperti in LibreOffice: {names}")),
                ("values", _("Non scritti, importi o date non trovati nei testi letti: {names}")),
                ("denied", _("Azioni non permesse in questa attività: {names}")))
                if self.stopped.get(key)]
            if self.formulas:
                lines.append(_("Formule che aprono link, rete o altri file, salvate come testo: "
                               "{names}").format(names=names(list(dict.fromkeys(self.formulas)))))
            if self.unsure:
                lines.append(_("Da controllare, valori non trovati nei testi letti e scritti con una "
                               "nota:") if self.rows and self.rows.note else
                             _("Da controllare, valori non trovati nei testi letti e lasciati "
                               "fuori:"))
                lines += ["  " + d for d in self.unsure[:MAX_NAMES]]
                if len(self.unsure) > MAX_NAMES:
                    lines.append("  " + _("e altri {n}").format(n=len(self.unsure) - MAX_NAMES))
            if self.doubles:
                head = (_("Righe probabilmente doppie, aggiunte con una nota:") if self.add_doubles
                        else _("Righe probabilmente doppie, non aggiunte:"))
                lines.append(head)
                lines += ["  " + d for d in self.doubles[:MAX_NAMES]]
                if len(self.doubles) > MAX_NAMES:
                    lines.append("  " + _("e altri {n}").format(n=len(self.doubles) - MAX_NAMES))
            for rows, head in ((self.paid, _("Pagamenti PayPal di una fattura del foglio, non contati "
                                             "come altre spese:")),
                               (self.pay_doubts, _("Pagamenti PayPal da controllare, aggiunti con una "
                                                   "nota:"))):
                if rows:
                    lines += [head, *("  " + d for d in rows[:MAX_NAMES])]
                    if len(rows) > MAX_NAMES:
                        lines.append("  " + _("e altri {n}").format(n=len(rows) - MAX_NAMES))
            lines += [_("Totali di {name}, senza conversioni: {totals}").format(name=k, totals=v)
                      for k, v in self.totals.items() if v]
            lines += self.extra
        return "ℹ " + _("Scritto da OllaDesk, non dal modello.") + "\n" + "\n".join(lines) \
            if lines else ""
