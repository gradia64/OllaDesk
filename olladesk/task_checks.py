"""Righe dei fogli controllate con i testi letti, nelle attività (F3b).

In chat l'utente vede la scheda prima di confermare. In un'attività no: un
importo sbagliato finirebbe nel foglio senza che nessuno lo guardi. Qui ogni
importo e ogni data di una riga nuova si cerca nei testi che il modello ha
avuto davanti in questa esecuzione (mail, allegati, file): devono stare
tutti nello stesso.

La prima volta il modello riceve l'errore, con ciò che quei testi contengono.
Se insiste, la cella resta vuota, o si scrive con «da controllare»: lo ha
scelto l'utente. Il controllo dice che il numero c'è, non che sia il totale:
potrebbe essere l'imponibile.

Vale per tutte le mail viste, non solo per i lavori di `mail_jobs`: nella
prova sulla posta vera del 2026-12-31 Inkling ha letto le fatture una per una.
"""
from __future__ import annotations

import datetime
import re

from . import mail_jobs, sheet_edit

UNSURE = ("blank", "note", "off")
MAX_ASKS = 3            # errori per foglio: poi si applica la scelta dell'utente
MAX_SHOWN = 12          # importi e date di un testo detti al modello
MAX_ROWS_TOLD = 10
_LINE_NO = re.compile(r"^ {0,6}\d+ {2}", re.M)       # i numeri di riga di read_file


def _same_file(read: str, label: str) -> bool:
    """Il percorso letto e l'etichetta di un file scritto: il modello può darlo
    intero o abbreviato, ma due file omonimi in cartelle diverse sono due."""
    a, b = "/" + read.strip("/"), "/" + label.strip("/")
    return a.endswith(b) or b.endswith(a)


class _Doc:
    def __init__(self, name: str):
        self.name = name
        self.text = ""
        self._amounts: dict[int, bool] | None = None
        self._dates: list[datetime.date] | None = None

    def add(self, text: str) -> None:
        if text and text not in self.text:
            self.text = (self.text + "\n" + text)[-mail_jobs.MAX_TEXT:]
            self._amounts = self._dates = None

    def amounts(self) -> dict[int, bool]:
        """Centesimi → sembra un prezzo (ha la valuta o i decimali)."""
        if self._amounts is None:
            self._amounts = {}
            for n, price in mail_jobs.amounts_in(self.text):
                self._amounts[n] = self._amounts.get(n, False) or price
        return self._amounts

    def dates(self) -> list[datetime.date]:
        if self._dates is None:
            self._dates = mail_jobs.dates_in(self.text)
        return self._dates

    def has_amount(self, value: float, unit: str = "") -> bool:
        """`unit`: la valuta scritta nel foglio; se la mail ne dice un'altra non vale."""
        price = self.amounts().get(round(abs(value) * 100))
        # un «59» dentro un link non è un importo, se il documento ha dei prezzi
        # (prova dell'utente del 2026-12-31: la fattura era di 59,31 €)
        if price is None or (not price and any(self.amounts().values())):
            return False
        # una spesa si può segnare con il meno; un rimborso senza meno no
        code = " " + sheet_edit.CODES[unit] if unit in sheet_edit.CODES else ""
        return mail_jobs.has_amount(f"{value:.2f}{code}", self.text) or (
            value < 0 and mail_jobs.has_amount(f"{-value:.2f}{code}", self.text))

    def has_date(self, days: set[datetime.date]) -> bool:
        return bool(days & set(self.dates()))


class RowCheck:
    """I testi letti in un'esecuzione e il controllo delle righe."""

    def __init__(self, note: bool = False):
        self.note = note                   # scrivere il valore con la nota, invece di lasciar vuoto
        self.mail = False                  # l'attività usa la posta: senza non si controlla niente
        self._docs: dict[tuple, _Doc] = {}
        self._told: dict[str, set[str]] = {}
        self._asks: dict[str, int] = {}

    # -- che cosa ha letto

    def saw_mail(self, folder: str, uid: object, text: str) -> None:
        self.mail = True
        self._doc(("mail", folder, str(uid)), f"message uid {uid}").add(text)

    def saw_prompt(self, text: str) -> None:
        """Un importo può averlo scritto l'utente: «aggiungi 50 € di affitto»."""
        self._doc(("prompt",), "request").add(text)

    def reading(self, run):
        """`read_file` che ricorda i testi letti."""
        def read(args: dict) -> str:
            out = run(args)
            path = str(args.get("path") or "").strip("/")
            self._doc(("file", path), f"file {path}").add(_LINE_NO.sub("", out))
            return out
        return read

    def _doc(self, key: tuple, name: str) -> _Doc:
        return self._docs.setdefault(key, _Doc(name))

    # -- controllo

    def verify(self, label: str, rows: list[dict], written: list[str] = ()
               ) -> tuple[list[set], str]:
        """Per ogni riga le colonne da non scrivere come sono; il testo
        dell'errore per il modello, se è la prima volta che succede.

        Una riga è {"row": testo, "key": chi, "amounts": {colonna: (titolo,
        numero)}, "dates": {colonna: (titolo, date possibili)}, "only":
        colonne cambiate o None, "vague": {colonna: i due numeri di «1,250 €»},
        che nessuna mail può confermare, "units": {colonna: valuta}}. `written`: i file scritti in questa esecuzione.
        """
        if not self.mail:
            return [set() for _r in rows], ""
        # il foglio stesso, e ciò che il modello ha scritto, non provano niente
        docs = [d for k, d in self._docs.items() if k[0] != "file" or not any(
            _same_file(k[1], x) for x in (label, *written))]
        out, lines = [], []
        told, first = self._told.setdefault(label, set()), False
        for n, r in enumerate(rows, 1):
            bad = self._wrong(r, docs)
            if r.get("only") is not None:
                bad &= r["only"]
            out.append(bad)
            if not bad:
                continue
            if r["key"] not in told:
                first = True
                told.add(r["key"])
            if len(lines) < MAX_ROWS_TOLD:
                lines.append(self._explain(n, r, bad, docs))
        if not first or self._asks.get(label, 0) >= MAX_ASKS:
            return out, ""
        self._asks[label] = self._asks.get(label, 0) + 1
        then = "marks them as to be checked" if self.note else "leaves those cells empty"
        return out, (
            "nothing was written yet: some values are not in the messages and files you read.\n"
            + "\n".join(lines) + "\nAmount and date of a row must come from the same document. Make "
            "the call again with ALL the rows and the right values, copied exactly from the "
            "document; read it again if you need to. If a value is really not there leave it out: "
            f"the next time OllaDesk {then} and tells the user. Do not stop here: until you call "
            "again, none of these rows is in the file.")

    @staticmethod
    def _wrong(r: dict, docs: list[_Doc]) -> set:
        amounts, dates, vague = r["amounts"], r["dates"], r.get("vague") or {}
        units = r.get("units") or {}
        if len(dates) > 1:
            # «Registrata il»: accanto alla data del documento quella di oggi va bene
            today = datetime.date.today()
            dates = {c: x for c, x in dates.items() if today not in x[1]} or dates
        if not amounts and not dates:
            return set()

        def missing(doc: _Doc) -> set:
            return {c for c, (_t, v) in amounts.items() if c in vague or not doc.has_amount(v, units.get(c, ""))} \
                | {c for c, (_t, d) in dates.items() if not doc.has_date(d)}
        best = None
        for doc in docs:
            gone = missing(doc)
            if not gone:
                return set()
            # vince chi ha l'importo: la data si corregge più facilmente
            rank = (len(gone & set(amounts)), len(gone))
            if best is None or rank < best[0]:
                best = (rank, gone)
        if best is None:
            return {*amounts, *dates}
        if amounts and best[0][0] == len(amounts):
            # nessun documento ha l'importo: la data vale se sta in uno qualsiasi
            return set(amounts) | {c for c, (_t, d) in dates.items()
                                   if not any(x.has_date(d) for x in docs)}
        return best[1]

    @staticmethod
    def _explain(n: int, r: dict, bad: set, docs: list[_Doc]) -> str:
        """Solo numeri e date: il resto di una mail lo scrive chiunque."""
        vague = {c: vs for c, vs in (r.get("vague") or {}).items() if c in bad}
        cells = [f"{t} {v:g}" if isinstance(v, int) else f"{t} {v:.2f}"
                 for c, (t, v) in r["amounts"].items() if c in bad and c not in vague]
        cells += [f"{t} {min(d).isoformat()}" for c, (t, d) in r["dates"].items() if c in bad]
        # la cifra c'è, ma in dollari: «not found» da solo farebbe cercare un altro numero
        other = [t for c, (t, v) in r["amounts"].items() if c in bad and c not in vague
                 and any(d.has_amount(v) for d in docs)
                 and not any(d.has_amount(v, (r.get("units") or {}).get(c, "")) for d in docs)]
        words = {w for w in re.findall(r"\w{4,}", r["key"])}

        def rank(doc: _Doc) -> int:
            low = doc.text.casefold()
            return (4 * any(doc.has_amount(v) for _t, v in r["amounts"].values())
                    + 3 * any(w in low for w in words)
                    + 2 * any(doc.has_date(d) for _t, d in r["dates"].values()))
        near = [d for d in sorted(docs, key=rank, reverse=True) if rank(d)][:2]
        out = f"- row {n}:" + (f" {', '.join(cells)} not found." if cells else "")
        for c, vs in vague.items():
            out += (f" {r['amounts'][c][0]} can be read in two ways, thousands or decimals: write it with "
                    f"two decimals, {' or '.join(f'{v:.2f}' for v in vs)}.")
        if other:
            out += (f" {', '.join(other)}: that number is there in another currency. Write the amount with the "
                    "currency of the document, like '25.00 USD', and never convert it.")
        for d in near:
            prices = [f"{c / 100:.2f}" for c, price in d.amounts().items() if price][:MAX_SHOWN]
            days = [x.isoformat() for x in dict.fromkeys(d.dates())][:MAX_SHOWN]
            out += (f" The {d.name} contains the amounts {', '.join(prices) or 'none'} and the dates "
                    f"{', '.join(days) or 'none'}.")
        return out
