"""Righe aggiunte e celle corrette in un foglio .xlsx esistente (0.11, F5).

`write_spreadsheet` ricostruisce tutto il file da ciò che scrive il modello:
per aggiungere una fattura a un riepilogo doveva ricopiare ogni riga. Qui il
modello passa solo ciò che cambia, con i nomi delle colonne, e nel file si
tocca solo quello: dell'XML del foglio si sostituiscono i byte delle righe
cambiate, il resto (formati, larghezze, altri fogli) resta com'è.

Una riga nuova va nel gruppo della sua prima colonna (il fornitore), al posto
giusto per data, se il foglio è raggruppato così e spostare le righe non rompe
riferimenti; altrimenti in fondo. Una riga con importo e data uguali a una che
c'è già è un probabile doppione (la fattura e il suo pagamento PayPal): non si
aggiunge finché la richiesta non si ripete.

Se una colonna indica cartelle vere («Cartella»), i nomi scritti che non
corrispondono a una cartella si riportano in `Result.missing`: decide chi chiama.
"""
from __future__ import annotations

import datetime
import io
import os
import re
import zipfile
import zlib
from collections.abc import Callable
from dataclasses import dataclass, field
from xml.parsers import expat
from xml.sax.saxutils import escape, quoteattr

from . import office, spreadsheet
from .i18n import _, language
from .spreadsheet import _BAD_XML_CHARS, MAX_CELL_CHARS, Money, SheetError, _num, col_name

MAX_ADD = 200                       # righe nuove in una chiamata
MAX_CHANGE = 200                    # righe corrette in una chiamata
MAX_ROWS = 20_000                   # righe di un foglio che si modifica
MAX_XML_BYTES = 32 * 1024 * 1024    # XML del foglio
MAX_TOTAL_BYTES = 128 * 1024 * 1024   # tutto l'archivio, decompresso
SAME_AS = " — same amount and date as: "
MAX_LISTED = 5                      # righe nominate in un errore

# parti del foglio che indicano altre righe: con una di queste le righe non si
# spostano, le nuove vanno in fondo
_ANCHORED = {"mergeCells", "conditionalFormatting", "dataValidations", "hyperlinks", "drawing",
             "legacyDrawing", "autoFilter", "rowBreaks", "protectedRanges", "extLst", "f"}
_AMOUNT_WORDS = ("importo", "totale", "prezzo", "amount", "total", "price", "montant", "prix",
                 "betrag", "summe", "preis", "importe", "precio")
_DUE_WORDS = ("scad", "due", "échéance", "echeance", "fällig", "faellig", "venc")
_FOLDER_WORDS = ("cartella", "folder", "directory", "dossier", "ordner", "verzeichnis", "carpeta")
_WHO_WORDS = frozenset("""fornitore venditore negozio esercente beneficiario supplier vendor seller merchant
payee lieferant händler verkäufer fournisseur vendeur marchand proveedor vendedor comercio""".split())
_NOTE_WORDS = {"nota", "note", "notes", "commento", "commenti", "comment", "comments", "remarque",
               "remarques", "commentaire", "anmerkung", "anmerkungen", "bemerkung", "bemerkungen",
               "notiz", "notizen", "notas", "comentario", "comentarios", "observaciones"}
_NUMBER = re.compile(r"-?(?:\d{1,3}(?:[.,' \u00a0\u202f]\d{3})+|\d+)(?:[.,]\d+)?")
_CURRENCY = re.compile(r"^(?:€|\$|£|eur|usd|gbp|chf)\s*|\s*(?:€|\$|£|eur|usd|gbp|chf)$", re.I)
_DATE = re.compile(r"(\d{4})-(\d{2})-(\d{2})")


def number(value) -> int | float | None:
    """Il numero scritto in `value` («1.284,00 €», «10.4»), o None."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return value
    text = _CURRENCY.sub("", str(value).strip()).strip()
    if not _NUMBER.fullmatch(text):
        return None
    if re.fullmatch(r"-?0\d+", text):
        return None                   # «0012» è un codice
    m = re.fullmatch(r"(-?)([\d.,' \u00a0\u202f]*?)(?:[.,](\d+))?", text)
    whole, frac = m[2], m[3] or ""
    # «1.284» sono migliaia; in «1.234,567» i separatori sono due, e l'ultimo è dei decimali
    point = text[-len(frac) - 1] if frac else ""
    # e «1234,567» non è raggruppato: le migliaia hanno al più tre cifre davanti
    if len(frac) == 3 and whole not in ("", "0") and not re.search(rf"[^\d{re.escape(point)}]", whole) \
            and not re.fullmatch(r"\d{4,}", whole):
        whole, frac = whole + frac, ""
    digits = re.sub(r"\D", "", whole) or "0"
    return float(f"{m[1]}{digits}.{frac}") if frac else int(m[1] + digits)


_CODES = {"€": "€", "eur": "€", "euro": "€", "$": "$", "usd": "$", "£": "£", "gbp": "£", "chf": "CHF"}


def currency(text) -> str:
    """La valuta nominata in un importo, in un titolo o in un formato di cella;
    vuota se non c'è o se sono più d'una."""
    found = {_CODES[w] for w in re.findall(r"[€$£]|[^\W\d_]+", str(text).casefold()) if w in _CODES}
    return found.pop() if len(found) == 1 else ""


CODES = {"€": "EUR", "$": "USD", "£": "GBP", "CHF": "CHF"}
_DOLLARS = {"US", "CA", "AU", "NZ", "SG", "HK"}
_EUROS = {"AD", "AT", "BE", "BG", "CY", "DE", "EE", "ES", "FI", "FR", "GR", "HR", "IE", "IT", "LT", "LU", "LV",
          "MC", "ME", "MT", "NL", "PT", "SI", "SK", "SM", "VA", "XK"}


def home_currency() -> str:
    """La valuta di una colonna che non la dice: quella del paese del PC, o un
    segno che non è di nessuna («?») se non è tra quelle che si riconoscono."""
    env = os.environ
    m = re.match(r"[a-z]{2,3}_([A-Z]{2})", env.get("LC_ALL") or env.get("LC_MONETARY") or env.get("LANG") or "")
    if m is None or m[1] in _EUROS:
        return "€"
    return "$" if m[1] in _DOLLARS else {"GB": "£", "CH": "CHF", "LI": "CHF"}.get(m[1], "?")


# un importo accanto alla sua valuta in una nota, anche «1'234,50 CHF» e «1 234,50 CHF»
_AMOUNT_IN = r"\d(?:[\d.,'’]|[ \u00a0\u202f](?=\d{3}(?!\d)))*"
_PRICED = re.compile(rf"(?<!\d)({_AMOUNT_IN})\s?(?:[€$£]|(?:eur|euro|usd|gbp|chf)\b)|"
                     rf"(?:[€$£]|\b(?:eur|euro|usd|gbp|chf))\s?({_AMOUNT_IN})", re.I)


def code(text) -> str:
    """Il codice (EUR, USD…) della valuta di un formato di cella o di un testo."""
    # «[$€-410]»: il dollaro lì apre solo la valuta
    return CODES.get(currency(str(text).replace("[$", "[")), "")


def _stated(value, others, note: str = "") -> str:
    """La valuta che per un numero dicono le altre celle: una colonna «Valuta»,
    o le note («Valuta: USD»). «25 USD, addebitati 23,10 €» e «importo
    originale 25 USD» accanto a 23,10 non la dicono."""
    for x in others:
        if isinstance(x, str) and (cur := _CODES.get(x.strip().casefold())):
            return cur
    cur = currency(note)
    near = [a or b for a, b in _PRICED.findall(note)]
    if cur and all((n := number(x.rstrip(".,'’").replace("’", "'"))) is not None and _close(n, value) for x in near):
        return cur
    return ""


def money_text(value: float, cur: str) -> str:
    """«25,00 USD»: testo, così una somma in un'altra valuta non lo conta."""
    text = f"{value:.2f}" if _close(round(value, 2), value) else f"{value:.4f}"
    return (text if language() == "en" else text.replace(".", ",")) + " " + CODES[cur]


def _totals(found: list[tuple[str, list, str]]) -> list[tuple[str, dict[str, float], int]]:
    """I totali di ogni colonna divisi per valuta, mai convertiti, e quante
    celle si leggono in due modi. `found`: titolo, letture della cella, valuta."""
    out: dict[str, tuple[dict[str, float], list]] = {}
    for title, values, cur in found:
        sums, vague = out.setdefault(title, ({}, []))
        if len(values) > 1:
            vague.append(values)
        else:
            sums[cur] = sums.get(cur, 0) + values[0]
    order = [home_currency(), *CODES, ""]
    return [(t, dict(sorted(sums.items(), key=lambda x: order.index(x[0]))), len(vague))
            for t, (sums, vague) in out.items()]


def totals_text(totals: list) -> str:
    """Per l'utente: «Importo 95,60 € · 25,00 USD»."""
    def one(sums: dict, vague: int) -> str:
        parts = []
        for cur, v in sums.items():
            text = money_text(v, cur or "€").rpartition(" ")[0]
            # se nessuna cella dice la valuta basta il numero
            unit = "€" if cur == "€" else CODES[cur] if cur else _("senza valuta") if len(sums) > 1 else ""
            parts.append(f"{text} {unit}".strip())
        if vague:
            parts.append(_("importi da controllare: {n}").format(n=vague))
        return " · ".join(parts)
    return "; ".join(f"{t} {one(sums, vague)}" for t, sums, vague in totals)


def sheet_totals(sheets: list[dict]) -> list:
    """I totali dei fogli scritti per intero. Contano le righe con una data: le
    altre sono totali e riepiloghi. Una colonna con formule non si somma."""
    out = []
    for sh in sheets:
        titles = [str(t) for t in sh["rows"][0]] if sh["rows"] else []
        body, note = sh["rows"][1:], _note_column(dict(enumerate(titles)))
        found = []
        for c, title in enumerate(titles):
            cells = [(r, r[c]) for r in body if c < len(r)]
            if not amount_title(title) or any(spreadsheet._is_formula(x) for _r, x in cells):
                continue
            points = _points(x for _r, x in cells if isinstance(x, str))
            for r, x in cells:
                if (vs := _readings(x, points)) and any(
                        _days(y) for h, y in zip(titles, r, strict=False) if not amount_title(h) and not due_title(h)):
                    found.append((title, vs, _cell_currency(x, title, r, note)))
        out += [(f"{sh['name']}, {t}" if len(sheets) > 1 else t, *x) for t, *x in _totals(found)]
    return out


def _cell_currency(x, title: str, row: list, note: int | None) -> str:
    """La valuta di un importo in un foglio scritto per intero. Ciò che dice la
    riga vale più del titolo della colonna."""
    said = str(row[note]) if note is not None and note < len(row) else ""
    return getattr(x, "currency", "") or currency(x if isinstance(x, str) else "") \
        or _stated(number(x), row, said) or currency(title)


# «1.234»: migliaia o tre decimali?
_UNCLEAR = re.compile(r"-?[1-9]\d{0,2}([.,])\d{3}")


def _points(texts) -> set[str]:
    """Il separatore dei decimali, dagli importi della colonna che lo mostrano."""
    return {m[1] for x in texts if (m := re.search(r"([.,])\d{1,2}$", _CURRENCY.sub("", str(x)).strip()))}


def _readings(x, points: set[str]) -> list[int | float]:
    """Il valore di una cella; due se «1,789 €» può essere migliaia o decimali
    e le altre della colonna non lo dicono."""
    v = number(x)
    if v is None:
        return []
    text = _CURRENCY.sub("", x).strip() if isinstance(x, str) else ""
    m = _UNCLEAR.fullmatch(text)
    if m is None:
        return [v]
    small = float(text.replace(",", "."))
    return [v, small] if len(points) != 1 else [small] if m[1] in points else [v]


def amounts_as_numbers(sheets: list[dict], then: Callable[[], None] | None = None) -> list[str]:
    """Gli importi scritti come testo («26,95 €») diventano numeri: il testo una
    somma lo salta senza dirlo (prova dell'utente del 2026-12-31). Per i fogli
    scritti per intero, con l'intestazione: si cambiano sul posto.

    In una colonna con più valute diventano numeri solo quelli della più usata:
    sommati agli altri darebbero un totale falso. Restituisce le celle rimaste
    testo perché non si capisce se «1.234» sono migliaia o decimali.
    `then` gira dopo la conversione e può togliere delle righe: le celle si
    nominano alla fine.
    """
    unclear = []
    for sh in sheets:
        titles = [str(t) for t in sh["rows"][0]] if sh["rows"] else []
        note = _note_column(dict(enumerate(titles)))
        for c, title in enumerate(titles):
            bare_numbers = False
            for r in sh["rows"][1:] if amount_title(title) else ():
                if c >= len(r) or isinstance(r[c], str) or number(r[c]) is None:
                    continue
                # 25 con «Valuta: USD» nelle note: la somma lo contava come euro.
                # Con una colonna «Valuta» il numero resta, la valuta è accanto
                said = "" if any(isinstance(x, str) and x.strip().casefold() in _CODES
                                for i, x in enumerate(r) if i != note) else \
                    _stated(r[c], [], str(r[note]) if note is not None and note < len(r) else "")
                if said and said != (currency(title) or home_currency()):
                    r[c] = money_text(r[c], said)
                else:
                    bare_numbers = True
            cells = [(n, r[c].strip()) for n, r in enumerate(sh["rows"][1:], 2)
                     if c < len(r) and isinstance(r[c], str) and number(r[c]) is not None]
            cells = [(n, x, currency(x)) for n, x in cells if amount_title(title) or currency(x)]
            used = [cur for _n, _x, cur in cells if cur]
            main = currency(title) or (max(used, key=used.count) if used else "")
            if not currency(title) and amount_title(title) and (bare_numbers or len(used) < len(cells)):
                main = home_currency()       # accanto a numeri senza valuta gli altri restano testo
            bare = [(n, _CURRENCY.sub("", x).strip(), cur) for n, x, cur in cells if cur in ("", main)]
            points = _points(x for _n, x, _c in bare)
            for n, x, cur in bare:
                row, (value, *other) = sh["rows"][n - 1], _readings(x, points)
                if other:
                    unclear.append((sh, row, c))
                else:
                    row[c] = Money(value, cur) if cur else value
    if then is not None:
        then()
    return [f"{col_name(c)}{n}" for sh, row, c in unclear
            for n, x in enumerate(sh["rows"], 1) if x is row]


def _iso(text: str) -> datetime.date | None:
    m = _DATE.match(str(text).strip())
    try:
        return datetime.date(*map(int, m.groups())) if m else None
    except ValueError:
        return None


_OTHER_DATE = re.compile(r"(\d{1,4})([-/.])(\d{1,2})\2(\d{2,4})")


def _days(text) -> set[datetime.date]:
    """Le date che `text` può indicare: «18/02/2026» una, «03/04/2026» due."""
    if day := _iso(text):
        return {day}
    m = _OTHER_DATE.fullmatch(str(text).strip())
    if not m:
        return set()
    a, sep, b, c = int(m[1]), m[2], int(m[3]), int(m[4])
    if len(m[1]) == 4:
        tries = [(a, b, c)]
    elif len(m[1]) > 2 or len(m[4]) == 3:
        return set()
    else:
        c += 2000 if len(m[4]) == 2 else 0
        tries = [(c, b, a)] + ([(c, a, b)] if sep != "." else [])     # col punto il giorno è primo
    out = set()
    for y, month, d in tries:
        try:
            out.add(datetime.date(y, month, d))
        except ValueError:
            pass
    return out


def _close(have: float, wanted: float) -> bool:
    """Uguali con i decimali di `wanted`, almeno due: 30.499999 è 30,50, ma
    1.234 non è 1.236."""
    decimals = len(repr(float(wanted)).partition(".")[2]) if abs(wanted) < 1e15 else 2
    return abs(round(have, max(2, decimals)) - wanted) < 1e-9 * max(1.0, abs(wanted))


def _norm(text) -> str:
    return " ".join(str(text).split()).casefold()


@dataclass
class _Cell:
    start: int
    end: int
    kind: str = "n"
    style: str = ""
    text: str = ""             # come lo legge read_file
    formula: bool = False


@dataclass(eq=False)
class _Row:
    num: int
    raw: bytes = b""           # byte della riga (vuoto: riga nuova)
    head: int = 0              # lunghezza del tag di apertura
    closed: bool = False       # <row …/>
    cells: dict[int, _Cell] = field(default_factory=dict)
    new: dict[int, object] = field(default_factory=dict)      # valori da scrivere
    styles: dict[int, str] = field(default_factory=dict)      # solo per le righe nuove
    units: dict[int, str] = field(default_factory=dict)       # valute scritte dal modello

    def text(self, col: int) -> str:
        if col in self.new:
            v = self.new[col]
            return office._fmt_number(float(v)) if isinstance(v, (int, float)) else str(v)
        cell = self.cells.get(col)
        return cell.text if cell else ""

    def number(self, col: int) -> int | float | None:
        """Il valore numerico. In una cella numerica il punto è sempre quello
        dei decimali: riletta come testo, 1.234 diventava 1234."""
        if col in self.new:
            return number(self.new[col])
        cell = self.cells.get(col)
        if cell is not None and cell.kind == "n":
            try:
                return float(cell.text)
            except ValueError:
                pass                  # vuota, o una data
        return number(cell.text) if cell else None

    def blank(self) -> bool:
        return not any(self.text(c).strip() for c in {*self.cells, *self.new}) \
            and not any(c.formula for c in self.cells.values())


def _tag_end(data: bytes, i: int) -> int:
    """Indice dopo il «>» del tag che comincia in `i` (non quelli fra virgolette)."""
    quote = 0
    for j in range(i, len(data)):
        b = data[j]
        if quote:
            if b == quote:
                quote = 0
        elif b in (0x22, 0x27):
            quote = b
        elif b == 0x3E:
            return j + 1
    raise SheetError("the sheet is damaged.")


class _Sheet:
    """Le righe di un foglio con la loro posizione nei byte dell'XML."""

    def __init__(self, data: bytes, shared: list[str], date_styles: list[bool], date1904: bool):
        self.data, self.date_styles, self.date1904 = data, date_styles, date1904
        self.rows: list[_Row] = []
        self.tags: set[str] = set()
        self.protected = False
        self.merged: list[tuple[int, int, int, int]] = []     # riga e colonna, da e a
        self.prefix = ""
        self.body: tuple[int, int] | None = None     # contenuto di <sheetData>
        stack: list[tuple[str, int, bool]] = []
        row: _Row | None = None
        base = 0
        col = -1
        cell: _Cell | None = None
        ctype = ""
        value: list[str] = []
        inline: list[str] = []
        where = ""
        # le posizioni di expat e le parti riscritte valgono solo in UTF-8
        if data[:2] in (b"\xff\xfe", b"\xfe\xff") or (
                (m := re.match(rb'(?:\xef\xbb\xbf)?<\?xml[^>]*encoding=["\']([\w-]+)', data))
                and m[1].lower() not in (b"utf-8", b"us-ascii")):
            raise SheetError("the sheet is not UTF-8.")
        p = expat.ParserCreate()
        p.buffer_text = True

        def local(name: str) -> str:
            return name.rsplit(":", 1)[-1]

        def start(name, attrs):
            nonlocal row, base, col, cell, ctype, where
            i = p.CurrentByteIndex
            end = _tag_end(data, i)
            closed = data[end - 2] == 0x2F
            tag = local(name)
            stack.append((tag, i, closed))
            if tag not in ("row", "c", "v", "is", "t", "r"):
                self.tags.add(tag)
            if tag == "sheetProtection":
                self.protected = attrs.get("sheet", "").lower() in ("1", "true")
            elif tag == "mergeCell":
                m = re.fullmatch(r"([A-Z]+)(\d+):([A-Z]+)(\d+)", attrs.get("ref", ""))
                if m:
                    self.merged.append((int(m[2]), office._col_index(m[1] + "1"),
                                        int(m[4]), office._col_index(m[3] + "1")))
            elif tag == "sheetData":
                self.prefix = name[:-len("sheetData")]
                self.body = (end, end) if closed else (end, -1)
            elif tag == "row":
                try:
                    num = int(attrs.get("r") or (self.rows[-1].num + 1 if self.rows else 1))
                except ValueError:
                    raise SheetError("the sheet is damaged.") from None
                if self.rows and num <= self.rows[-1].num:
                    raise SheetError("the sheet has rows in the wrong order.")
                row, base, col = _Row(num, head=end - i, closed=closed), i, -1
                self.rows.append(row)
                if len(self.rows) > MAX_ROWS:
                    raise SheetError(f"the sheet has more than {MAX_ROWS} rows.")
            elif tag == "c" and row is not None:
                col = office._col_index(attrs["r"]) if attrs.get("r") else col + 1
                if col < 0 or col in row.cells:
                    raise SheetError("the sheet is damaged.")
                ctype = attrs.get("t", "n")
                cell = _Cell(i - base, 0, ctype, attrs.get("s", ""))
                value.clear()
                inline.clear()
            elif tag == "f" and cell is not None:
                cell.formula = True
            where = tag

        def end_(name):
            nonlocal row, cell, where
            tag, i, closed = stack.pop()
            stop = _tag_end(data, i if closed else p.CurrentByteIndex)
            where = ""
            if tag == "sheetData" and not closed:
                self.body = (self.body[0], p.CurrentByteIndex)
            elif tag == "row" and row is not None:
                row.raw = data[base:stop]
                row = None
            elif tag == "c" and cell is not None:
                cell.end = stop - base
                cell.text = office._xlsx_cell(ctype, cell.style or "0",
                                              "".join(value) if value else None, inline, shared,
                                              date_styles, date1904)
                row.cells[col] = cell
                cell = None

        def chars(text):
            if cell is None:
                return
            if where == "v":
                value.append(text)
            elif where == "t":
                inline.append(text)

        def doctype(*_a):
            raise SheetError("the sheet is damaged.")

        p.StartElementHandler, p.EndElementHandler = start, end_
        p.CharacterDataHandler, p.StartDoctypeDeclHandler = chars, doctype
        try:
            p.Parse(data, True)
        except expat.ExpatError:
            raise SheetError("the sheet is damaged.") from None
        if self.body is None:
            raise SheetError("the sheet is damaged.")

    # -- scrittura

    def _is_date(self, style: str) -> bool:
        try:
            return self.date_styles[int(style or 0)]
        except (ValueError, IndexError):
            return False

    def _cell_xml(self, col: int, num: int, v, style: str) -> bytes:
        q, ref = self.prefix, f"{col_name(col)}{num}"
        s = f" s={quoteattr(style)}" if style else ""
        if v == "":
            return f'<{q}c r="{ref}"{s}/>'.encode() if style else b""
        day = _iso(v) if isinstance(v, str) and len(v.strip()) == 10 else None
        if day and self._is_date(style):
            base = datetime.date(1904, 1, 1) if self.date1904 else datetime.date(1899, 12, 30)
            v = (day - base).days
        if isinstance(v, (int, float)):
            return f'<{q}c r="{ref}"{s}><{q}v>{_num(v)}</{q}v></{q}c>'.encode()
        space = ' xml:space="preserve"' if v != v.strip() or "\n" in v else ""
        return (f'<{q}c r="{ref}"{s} t="inlineStr"><{q}is><{q}t{space}>{escape(v)}</{q}t>'
                f"</{q}is></{q}c>").encode()

    def _visible(self, col: int, num: int, v) -> None:
        """In una cella coperta da un'unione il testo si salva ma non si vede."""
        for r1, c1, r2, c2 in self.merged:
            if v != "" and r1 <= num <= r2 and c1 <= col <= c2 and (num, col) != (r1, c1):
                raise SheetError(f"the cell {col_name(col)}{num} is merged with {col_name(c1)}{r1}, so "
                                 "what is written there would not be visible. Nothing was changed: "
                                 "tell the user to split the merged cells first.")

    def _row_xml(self, row: _Row, num: int) -> bytes:
        if row.raw and num == row.num and not row.new:
            return row.raw
        q = self.prefix
        if row.raw:
            head = re.sub(rb'(\sr\s*=\s*)(["\'])\d+\2', rb'\g<1>\g<2>%d\g<2>' % num,
                          row.raw[:row.head], count=1)
            # «spans» è facoltativo e una cella nuova può starne fuori
            head = re.sub(rb'\sspans\s*=\s*(["\'])[^"\']*\1', b"", head)
            if row.closed:
                head = re.sub(rb"/>$", b">", head)
        else:
            head = f'<{q}row r="{num}">'.encode()
        out = [head]
        for col in sorted({*row.cells, *row.new, *row.styles}):
            cell = row.cells.get(col)
            style = cell.style if cell else row.styles.get(col, "")
            if col in row.new or cell is None:
                self._visible(col, num, row.new.get(col, ""))
                out.append(self._cell_xml(col, num, row.new.get(col, ""), style))
            else:
                raw = row.raw[cell.start:cell.end]
                tag = _tag_end(raw, 0)
                out.append(re.sub(rb'(\sr\s*=\s*)(["\'])[A-Za-z]+\d+\2',
                                  rb'\g<1>\g<2>%s%d\g<2>' % (col_name(col).encode(), num),
                                  raw[:tag], count=1) + raw[tag:])
        out.append(f"</{q}row>".encode())
        return b"".join(out)

    def build(self) -> bytes:
        """L'XML con le righe nella loro posizione attuale nell'elenco."""
        parts, last, shift = [], 0, 0
        data_end = max((n for n, r in enumerate(self.rows) if not r.blank()), default=-1)
        for n, row in enumerate(self.rows):
            if not row.raw:
                num = last + 1
                shift += 1
            elif n > data_end:
                num = row.num
                if num <= last:
                    continue             # riga vuota coperta da quelle nuove
            else:
                num = row.num + shift
            parts.append(self._row_xml(row, num))
            last = num
        a, b = self.body
        head = self.data[:a]
        if data_end >= 0 and shift:
            head = re.sub(rb'(<(?:\w+:)?dimension\s+ref=["\'][A-Z]+\d+:[A-Z]+)(\d+)',
                          lambda m: m[1] + b"%d" % max(int(m[2]), last), head, count=1)
        return head + b"".join(parts) + self.data[b:]


@dataclass
class Result:
    data: bytes
    sheet: str
    preview: str                  # per la conferma, come un diff
    added: int = 0
    changed: int = 0
    rows_before: int = 0
    rows_after: int = 0
    doubles: list[str] = field(default_factory=list)      # per il modello
    double_keys: list[tuple] = field(default_factory=list)
    refused: list[str] = field(default_factory=list)      # le righe doppie intere, con i titoli
    formulas: bool = False
    missing: list[str] = field(default_factory=list)      # cartelle scritte che non esistono
    twins: list[str] = field(default_factory=list)        # doppioni aggiunti con `add_doubles`
    unsure: list[str] = field(default_factory=list)       # celle che `verify` non ha trovato
    paid: list[str] = field(default_factory=list)         # pagamenti segnati sulla fattura
    same: list[str] = field(default_factory=list)         # pagamenti che c'erano già
    pay_doubts: list[str] = field(default_factory=list)   # aggiunti e segnati: da controllare
    settled: list[tuple] = field(default_factory=list)    # le loro mail (payments.Receipt.where)
    noted: bool = True                                    # c'è la colonna delle note
    totals: list = field(default_factory=list)            # del foglio com'è dopo (`_totals`)


class _Book:
    def __init__(self, data: bytes):
        try:
            self.zf = zipfile.ZipFile(io.BytesIO(data))
            infos = self.zf.infolist()
        except (zipfile.BadZipFile, ValueError, OSError):
            raise SheetError("the file is not a valid .xlsx (it may be damaged or protected by "
                             "a password).") from None
        names = [i.filename for i in infos]
        if len(set(names)) != len(names) or "xl/workbook.xml" not in names:
            raise SheetError("the file is not a valid .xlsx.")
        if sum(i.file_size for i in infos) > MAX_TOTAL_BYTES:
            raise SheetError("the spreadsheet is too large to edit.")
        if any(n.startswith("_xmlsignatures/") for n in names):
            raise SheetError("the spreadsheet is digitally signed: changing it would break the "
                             "signature.")
        self.names = set(names)
        self.sheets: list[tuple[str, str]] = []
        self.date1904 = self.defined = False
        rels = {}
        if "xl/_rels/workbook.xml.rels" in self.names:
            for _ev, el in self._iter("xl/_rels/workbook.xml.rels"):
                if office._local(el.tag) == "Relationship":
                    t = el.get("Target", "").lstrip("/")
                    rels[el.get("Id", "")] = t if t.startswith("xl/") else "xl/" + t
        for _ev, el in self._iter("xl/workbook.xml"):
            tag = office._local(el.tag)
            if tag == "sheet" and rels.get(el.get(office._R_ID, "")) in self.names:
                self.sheets.append((el.get("name", ""), rels[el.get(office._R_ID, "")]))
            elif tag == "workbookPr":
                self.date1904 = el.get("date1904", "").lower() in ("1", "true")
            elif tag == "definedName":
                self.defined = True
        self.shared = self._shared()
        if "xl/styles.xml" in self.names:
            self._plain_xml("xl/styles.xml")
        self.date_styles = office._xlsx_date_styles(self.zf, office._Out(1, None))
        self.currencies = [_CODES.get(code(fmt).casefold(), "")
                           for _f, fmt in office.xlsx_formats(self.zf, office._Out(1, None))]
        self.styles: bytes | None = None             # xl/styles.xml con i formati aggiunti

    def money_style(self, base: str, cur: str) -> str | None:
        """Lo stile `base` con il formato di quella valuta, aggiunto al file se
        manca. None se gli stili non si possono ampliare senza rischi."""
        if "xl/styles.xml" not in self.names:
            return None
        data = self.styles or self.zf.read("xl/styles.xml")
        root = re.search(rb"<(?:\w+:)?styleSheet\b[^>]*>", data)
        box = re.search(rb"<(\w+:)?cellXfs\b[^>]*>(.*?)</(?:\w+:)?cellXfs\s*>", data, re.S)
        if root is None or box is None or b"<!--" in data or re.match(rb"\xff\xfe|\xfe\xff", data):
            return None
        q = box[1] or b""
        xfs = [m[0] for m in re.finditer(rb"<(?:\w+:)?xf\b[^>]*?(?:/>|>.*?</(?:\w+:)?xf\s*>)", box[2], re.S)]
        n = int(base) if base.isdigit() else 0
        if len(xfs) != len(self.currencies) or n >= len(xfs):
            return None

        def look(xf: bytes) -> bytes:
            """L'aspetto della cella, senza il formato del numero."""
            return re.sub(rb'\s(?:numFmtId|applyNumberFormat)\s*=\s*(["\'])[^"\']*\1', b"", xf)
        same = next((i for i, x in enumerate(xfs) if self.currencies[i] == cur and look(x) == look(xfs[n])), None)
        if same is not None:
            return str(same)
        code = b'#,##0.00#\\ &quot;' + "".join(f"&#{ord(x)};" for x in cur).encode() + b"&quot;"
        fmt = re.search(rb'<(?:\w+:)?numFmt\b[^>]*\bnumFmtId="(\d+)"[^>]*\bformatCode="' + re.escape(code) + b'"', data)
        fid = int(fmt[1]) if fmt else max([163, *map(int, re.findall(rb'\bnumFmtId\s*=\s*["\'](\d+)["\']', data))]) + 1
        new = re.sub(rb"^(<(?:\w+:)?xf)", rb'\g<1> numFmtId="%d" applyNumberFormat="1"' % fid, look(xfs[n]))

        def more(m) -> bytes:
            return re.sub(rb'\bcount\s*=\s*["\']\d+["\']',
                          lambda c: b'count="%d"' % (int(re.search(rb"\d+", c[0])[0]) + 1), m[0])
        head = re.sub(rb"^<[^>]*>", more, box[0], count=1)
        end = head.rindex(b"</")
        data = data[:box.start()] + head[:end] + new + head[end:] + data[box.end():]
        if fmt is None:
            item = b'<%snumFmt numFmtId="%d" formatCode="%s"/>' % (q, fid, code)
            had = re.search(rb"<(?:\w+:)?numFmts\b[^>]*[^/]>", data)
            if had:
                data = data[:had.start()] + more(had) + item + data[had.end():]
            elif re.search(rb"<(?:\w+:)?numFmts\b", data):
                return None
            else:                         # è il primo elemento, se c'è
                data = data[:root.end()] + b'<%snumFmts count="1">%s</%snumFmts>' % (q, item, q) + data[root.end():]
        self.styles = data
        self.currencies.append(cur)
        self.date_styles.append(False)
        return str(len(xfs))

    def _plain_xml(self, name: str) -> None:
        """Rifiuta un DOCTYPE, che Excel e LibreOffice non scrivono mai: può
        definire entità. Sta prima dell'elemento radice, e lì ci si ferma."""
        seen = []
        p = expat.ParserCreate()
        p.StartDoctypeDeclHandler = lambda *_a: seen.append("doctype")
        p.StartElementHandler = lambda *_a: seen.append("root")
        try:
            with self.zf.open(name) as fh:
                while not seen and (chunk := fh.read(65536)):
                    p.Parse(chunk)
        except (expat.ExpatError, zipfile.BadZipFile, zlib.error, OSError):
            pass          # se è rovinato lo dice chi lo legge
        if seen[:1] == ["doctype"]:
            raise SheetError("the sheet is damaged.")

    def _iter(self, name: str):
        self._plain_xml(name)
        return office._iterparse(self.zf, name, ("end",))

    def _shared(self) -> list[str]:
        out: list[str] = []
        if "xl/sharedStrings.xml" in self.names:
            for _ev, el in self._iter("xl/sharedStrings.xml"):
                if office._local(el.tag) == "si":
                    skip = {t for r in el.iter() if office._local(r.tag) == "rPh" for t in r.iter()}
                    out.append("".join(t.text or "" for t in el.iter()
                                       if office._local(t.tag) == "t" and t not in skip))
                    el.clear()
        return out

    def formulas(self) -> bool:
        return any(re.search(rb"<(?:\w+:)?f[\s>/]", self.zf.read(p)) for _n, p in self.sheets)

    def with_sheet(self, part: str, xml: bytes, recalc: bool) -> bytes:
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as out:
            for info in self.zf.infolist():
                data = xml if info.filename == part else self.zf.read(info)
                if self.styles is not None and info.filename == "xl/styles.xml":
                    data = self.styles
                if recalc and info.filename == "xl/workbook.xml":
                    # i risultati salvati delle formule sono quelli di prima
                    data = re.sub(rb'<((?:\w+:)?calcPr)\b(?![^>]*fullCalcOnLoad)',
                                  rb'<\1 fullCalcOnLoad="1"', data, count=1)
                out.writestr(info, data, compress_type=info.compress_type)
        return buf.getvalue()


def _entries(value, what: str, limit: int) -> list[dict]:
    if value in (None, "", {}):
        return []
    if isinstance(value, dict):
        value = [value]
    if not isinstance(value, list) or not all(isinstance(v, dict) and v for v in value):
        raise SheetError(f"{what} must be a list of objects.")
    if len(value) > limit:
        raise SheetError(f"too many entries in {what} ({len(value)}, at most {limit}).")
    return value


def edit(data: bytes, add, change, sheet: str = "", known: set[tuple] = frozenset(),
         is_folder: Callable[[str], bool] | None = None, add_doubles: bool = False,
         verify: Callable[[list[dict]], list[set]] | None = None, note_unsure: bool = False,
         payments=None) -> Result:
    """Il file con le righe di `add` ({colonna: valore}) e le correzioni di
    `change` ({"where": {colonna: valore}, "set": {colonna: valore}}).
    `known`: doppioni già segnalati, che ora si aggiungono. `is_folder` dice se
    un nome è una cartella che esiste (None = non si controlla). Con
    `add_doubles` i probabili doppioni si aggiungono subito, segnati nella
    colonna delle note se c'è. `verify` riceve le righe nuove e corrette e
    dice quali importi e date non tornano: restano vuoti (o com'erano), con
    `note_unsure` si scrivono e si segnano. `payments` (payments.Payments)
    riconosce i pagamenti PayPal di una fattura: vanno nelle sue note."""
    add, change = _entries(add, "add", MAX_ADD), _entries(change, "change", MAX_CHANGE)
    if not add and not change:
        raise SheetError("nothing to do: give the rows to add in add, or the corrections in "
                         "change.")
    try:
        book = _Book(data)
        name, part = _pick(book, sheet)
        if book.zf.getinfo(part).file_size > MAX_XML_BYTES:
            raise SheetError("the sheet is too large to edit.")
        s = _Sheet(book.zf.read(part), book.shared, book.date_styles, book.date1904)
        formulas = book.formulas()
    except (KeyError, ValueError, RuntimeError, OSError, zipfile.BadZipFile, office._Stop,
            office.ET.ParseError) as e:
        if isinstance(e, SheetError):
            raise
        raise SheetError("the file cannot be read as a spreadsheet: it may be damaged.") from None
    if s.protected:
        raise SheetError(f"the sheet '{name}' is protected: the user must remove the protection "
                         "first.")
    if "tableParts" in s.tags:
        raise SheetError(f"the sheet '{name}' contains an Excel table, which cannot be edited "
                         "here. Tell the user.")
    t = _Table(s, name, movable=not (formulas or book.defined or s.tags & _ANCHORED),
               currencies=book.currencies)
    out = Result(b"", name, "", rows_before=len(t.rows()), formulas=formulas)
    folders = t.folders(is_folder) if is_folder else []       # prima delle modifiche
    lines = []
    for n, c in enumerate(change, 1):
        t.change(c, n)
        out.changed += 1
    new = []
    added = [t.new_row(a, n) for n, a in enumerate(add, 1)]
    out.noted = _note_column(t.titles) is not None
    if payments is not None:
        added = _settle(t, added, payments, known, name, out, lines, add_doubles)
    wrong: dict[int, set] = {}
    if verify is not None:
        # un probabile doppione segue la sua strada: qui non si controlla
        fresh = [r for r in added if t.double(r) is None]
        marks = verify([t.facts(r, set(was)) for r, was, *_x in t.touched]
                       + [t.facts(r) for r in fresh])
        for (row, was, _head, shown), bad in zip(t.touched, marks, strict=False):
            if bad:
                out.unsure.append(t.unsure(row, bad))
                if note_unsure:
                    t.mark(row, _("da controllare"))
                    continue
                for c in bad:
                    del shown[c]
                    if was[c] is None:
                        row.new.pop(c, None)
                    else:
                        row.new[c] = was[c]
                    row.units.pop(c, None)
                out.changed -= not shown
        wrong = {id(r): bad for r, bad in zip(fresh, marks[len(t.touched):], strict=True) if bad}
    for _row, _was, head, shown in t.touched:
        if shown:
            lines += ["  " + head, *(x for pair in shown.values() for x in pair)]
    for row in added:
        twin = t.double(row)
        if twin is not None:
            key = (name, tuple(sorted((c, str(v)) for c, v in row.new.items())))
            if add_doubles:
                out.twins.append(f"{t.summary(row)}{SAME_AS}{t.summary(twin)}")
                t.mark(row, _("possibile doppione"))
            elif key not in known:
                out.doubles.append(f"{t.summary(row)}{SAME_AS}{t.summary(twin)}")
                out.double_keys.append(key)
                out.refused.append("\n".join("\t".join(" ".join(str(x).split()) for x in cells) for cells in (
                    t.titles.values(), [row.text(c) for c in t.titles])))
                lines.append("≈ " + _("non aggiunta, stessa data e stesso importo di: {row}").format(
                    row=t.summary(twin)) + "\n  " + t.summary(row))
                continue
        if bad := wrong.get(id(row)):
            out.unsure.append(t.unsure(row, bad))
            if note_unsure:
                t.mark(row, _("da controllare"))
            else:
                row.new = {c: v for c, v in row.new.items() if c not in bad}
                # con la cella vuota non risulterebbe doppia, e tornerebbe a ogni esecuzione
                if not row.new or t.same_with_gaps(row, bad):
                    continue
        t.insert(row)
        new.append((row, twin))
        out.added += 1
    for row, twin in new:
        lines.append("+ " + t.details(row))
        if twin is not None:
            lines.append("  ⚠ " + _("stessa data e stesso importo di: {row}").format(
                row=t.summary(twin)))
    for value in dict.fromkeys(str(r.new[c]) for r in t.rows() for c in folders if r.new.get(c)):
        if not is_folder(value):
            out.missing.append(value)
            lines.append("  ⚠ " + _("cartella che non esiste: «{name}»").format(name=value))
    out.rows_after = len(t.rows())
    t.keep_units(book)
    out.totals = t.totals()
    if not (out.added or out.changed):
        return out
    xml = s.build()
    _check(s, xml, book)
    out.data = book.with_sheet(part, xml, formulas)
    out.preview = "\n".join([f"[{name}]  " + _("righe: {before} → {after}").format(
        before=out.rows_before, after=out.rows_after), *lines]) + "\n"
    return out


def _settle(t: _Table, added: list[_Row], payments, known: set[tuple], name: str, out: Result,
            lines: list[str], add_doubles: bool = False) -> list[_Row]:
    """Toglie dalle righe nuove i pagamenti di una fattura che c'è, e li scrive
    nelle sue note; restituisce le altre, le fatture per prime."""
    keep = []
    t.make_line = payments.line
    have = [(r, t.line(r)) for r in t.rows()]
    new = [(r, t.line(r)) for r in added]

    def rank(x) -> int:
        others = [y for _r, y in have + new if y is not x[1]]
        return 0 if payments.receipt(x[1], others) is None else 2 if payments.names_itself(x[1]) else 1
    for row, line in sorted(new, key=rank):
        key = (name, tuple(sorted((c, str(v)) for c, v in row.new.items())))
        if key in known:                 # l'utente la vuole lo stesso
            keep.append(row)
            continue
        others = [x for _r, x in have]
        again = t.double(row) is not None or any(x.amounts & line.amounts and x.days & line.days
                                                 and payments.same_currency(x, line) for x in others)
        rest = [x for r, x in have + new if r is not row]
        pays = payments.settle(line, others, rest)
        late = payments.late(line, others, rest) if pays is None else None
        v = pays or late
        old = next((r for r, x in have if v is not None and x is v.line), None)
        if late is not None and late.kind == "paid" and t.complete(old, row, late.note):
            out.changed += 1
            out.paid.append(f"{late.note}  →  {t.summary(old)}")
            have = [(r, t.line(r)) for r in t.rows()]
            continue
        if pays is not None and pays.kind in ("paid", "same"):
            shown = t.summary(row)
            if pays.kind == "paid":
                out.paid.append(f"{shown}  →  {t.summary(old)}")
                before = old.text(_note_column(t.titles)) if out.noted else ""
                if t.mark(old, pays.note):
                    # la fattura può essere una riga nuova: si vede già aggiunta
                    out.changed += old.num > 0
                    lines.append("✓ " + _("pagamento segnato nelle note di: {row}").format(
                        row=t.summary(old)[:120]) + f"\n- {before or '—'}\n+ {old.text(_note_column(t.titles))}")
            else:
                out.same.append(f"{shown}  →  {t.summary(old)}")
            out.double_keys.append(key)
            if pays.where:
                out.settled.append(pays.where)
            have = [(r, t.line(r) if r is old else x) for r, x in have]
            continue
        if v is not None and v.kind and old is not None and not again:
            t.mark(row, payments.doubt_note(v, t.summary(old)))
            out.pay_doubts.append(f"{t.summary(row)}  ≈  {t.summary(old)}")
        elif pays is not None and pays.note:
            if pays.kind == "currency":
                out.pay_doubts.append(f"{t.summary(row)}  ≈  {pays.note}")
            t.mark(row, pays.note)
        keep.append(row)
        if not again or add_doubles:     # un doppione che resta fuori non riceve un pagamento
            have.append((row, t.line(row)))
    return keep


def settle_sheets(sheets: list[dict], known: Callable[[list, list], bool], payments) -> Result:
    """Come `_settle`, per i fogli scritti per intero (con l'intestazione): si
    cambiano sul posto. Le righe che c'erano già non si toccano, tranne il
    pagamento di una fattura che arriva adesso."""
    out = Result(b"", "", "")
    for sh in sheets:
        titles = [str(x) for x in sh["rows"][0]] if sh["rows"] else []
        col = _note_column(dict(enumerate(titles)))
        who = _who_column(dict(enumerate(titles)))
        out.noted = out.noted and col is not None
        # togliere una riga sposterebbe le celle nominate dalle formule
        fixed = any(spreadsheet._is_formula(x) for r in sh["rows"] for x in r)
        points = {c: _points(r[c] for r in sh["rows"][1:] if c < len(r) and isinstance(r[c], str))
                  for c, h in enumerate(titles) if amount_title(h)}

        def text(h, x) -> str:
            """L'importo con la sua valuta, che può stare nel titolo della colonna."""
            cur = getattr(x, "currency", "") or ("" if currency(x) else currency(h))
            # con due decimali, come li cerca `payments`
            return (f"{x:.2f} {cur}" if isinstance(x, (int, float)) else f"{x} {cur}") if cur else str(x)

        def line(row):
            cells = list(enumerate(zip(titles, row, strict=False)))
            money = {c: v for c, (_h, x) in cells if c in points and (v := _readings(x, points[c]))}
            days = {d for c, (h, x) in cells if not due_title(h) and c not in money for d in _days(x)}
            note = str(row[col]) if col is not None and col < len(row) else ""
            shown = [text(h, x) if c in money else x for c, (h, x) in cells]
            return payments.line(str(row[who]) if who < len(row) else "", shown,
                                 [v for vs in money.values() for v in vs], days, note, row,
                                 vague=any(len(vs) > 1 for vs in money.values()))

        def mark(row, text):
            if col is not None:
                row += [""] * (col + 1 - len(row))
                row[col] = "; ".join(x for x in (str(row[col]), text) if x)

        def show(row):
            return " | ".join(_shown(x) for x in row if x != "")[:200]
        rows = [(r, line(r)) for r in sh["rows"][1:]]
        rows = [(r, x) for r, x in rows if x.amounts and x.days]
        gone, doubted = [], []
        had = [r for r, x in rows
               if known([v for c in points if c < len(r) and (v := number(r[c]))], [x.days])]     # senza gli zeri
        for row, x in rows:
            if any(row is r for r in had) or any(row is g for g in gone):
                continue
            others = [line(r) for r, _y in rows if r is not row and not any(r is g for g in gone)]
            v = payments.settle(x, others)
            late = payments.late(x, others) if v is None else None
            # il pagamento c'era già nel foglio, la fattura arriva adesso: come in `_settle`
            if late is not None and late.line and any(late.line.source is r for r in had):
                old = late.line.source
                if late.kind == "paid" and not fixed:
                    out.paid.append(f"{late.note}  →  {show(row)}")
                    mark(row, "; ".join(n for n in (late.line.note, late.note) if n))
                    gone.append(old)
                else:
                    out.pay_doubts.append(f"{show(row)}  ≈  {show(old)}")
                    mark(row, payments.doubt_note(late, show(old)))
                continue
            if v is None or not v.line:
                if v is not None and v.note:
                    if v.kind == "currency":
                        out.pay_doubts.append(f"{show(row)}  ≈  {v.note}")
                    mark(row, v.note)
                continue
            old = v.line.source
            if v.kind in ("paid", "same") and not fixed:
                (out.paid if v.kind == "paid" else out.same).append(f"{show(row)}  →  {show(old)}")
                if v.kind == "paid":
                    mark(old, v.note)
                gone.append(row)
                if v.where:
                    out.settled.append(v.where)
            elif not any(old is r for r in doubted):      # la coppia è già segnata
                doubted.append(row)
                out.pay_doubts.append(f"{show(row)}  ≈  {show(old)}")
                mark(row, payments.doubt_note(v, show(old)))
        sh["rows"] = [r for r in sh["rows"] if not any(r is g for g in gone)]
    return out


def _pick(book: _Book, sheet: str) -> tuple[str, str]:
    if not book.sheets:
        raise SheetError("the file has no sheets.")
    names = ", ".join(n for n, _p in book.sheets)
    if not str(sheet or "").strip():
        if len(book.sheets) > 1:
            raise SheetError(f"the file has more than one sheet: say which one in sheet ({names}).")
        return book.sheets[0]
    found = next((x for x in book.sheets if _norm(x[0]) == _norm(sheet)), None)
    if found is None:
        raise SheetError(f"there is no sheet named '{sheet}'. Sheets: {names}.")
    return found


def _check(s: _Sheet, xml: bytes, book: _Book) -> None:
    """Il risultato si rilegge: deve contenere le stesse righe che ci si aspetta."""
    again = _Sheet(xml, book.shared, book.date_styles, book.date1904)

    def content(rows):
        return [[(c, x) for c in sorted({*r.cells, *r.new}) if (x := r.text(c)) != ""]
                for r in rows if not r.blank()]
    if content(again.rows) != content(s.rows):
        raise SheetError("the change could not be verified, so nothing was written.")


def amount_title(title: str) -> bool:
    return any(w in title.casefold() for w in _AMOUNT_WORDS)


def due_title(title: str) -> bool:
    return any(w in title.casefold() for w in _DUE_WORDS)


def _unsure(summary: str, cells: list[tuple[str, str]]) -> str:
    return f"{summary}  →  " + ", ".join(f"{title}: {value}" for title, value in cells)


def _shown(x) -> str:
    return f"{x:.2f} {x.currency}" if isinstance(x, spreadsheet.Money) else str(x)


def check_sheets(sheets: list[dict], known: Callable[..., bool],
                 verify: Callable[[list[dict]], list[set]], note: bool) -> list[str]:
    """Come `verify` in `edit`, per i fogli scritti per intero (`spreadsheet.normalize`,
    con l'intestazione): si cambiano sul posto. Si guardano solo le righe con una data
    e un importo: le altre sono totali e riepiloghi, che nelle mail non stanno.
    `known(importi, date, valute)`: la riga c'era già."""
    rows, facts = [], []
    for sh in sheets:
        titles = [str(t) for t in sh["rows"][0]] if sh["rows"] else []
        points = {c: _points(r[c] for r in sh["rows"][1:] if c < len(r) and isinstance(r[c], str))
                  for c, t in enumerate(titles) if amount_title(t)}
        note_col = _note_column(dict(enumerate(titles)))
        for row in sh["rows"][1:]:
            cells = list(enumerate(zip(titles, row, strict=False)))
            read = {c: vs for c, (_t, x) in cells if c in points and (vs := _readings(x, points[c]))}
            amounts = {c: (titles[c], vs[0]) for c, vs in read.items()}
            dates = {c: (t, d) for c, (t, x) in cells if not due_title(t) and c not in amounts
                     and (d := _days(x))}
            for c in read:
                # riscritta senza la valuta che aveva: la riprende
                if dates and not _cell_currency(row[c], titles[c], row, note_col) \
                        and (cur := known.currency(v := number(row[c]), [d for _t, d in dates.values()])) \
                        and cur != home_currency() and not any(
                            x is not row and c < len(x) and number(x[c]) == v
                            and any(_days(y) & d for y in x for _t, d in dates.values()) for x in sh["rows"][1:]):
                    row[c] = money_text(v, cur)
            units = {c: _cell_currency(row[c], titles[c], row, note_col) or home_currency() for c in read}
            if amounts and dates and not known([number(row[c]) for c in amounts],
                                               [d for _t, d in dates.values()], [units[c] for c in amounts]):
                rows.append((titles, row))
                facts.append({"row": " | ".join(_shown(x) for x in row if x != "")[:200],
                              "key": _norm(row[0]), "amounts": amounts, "dates": dates, "only": None,
                              "vague": {c: vs for c, vs in read.items() if len(vs) > 1},
                              "units": units})
    out = []
    for (titles, row), f, bad in zip(rows, facts, verify(facts) if facts else [], strict=True):
        if not bad:
            continue
        out.append(_unsure(f["row"], [(titles[c], _shown(row[c])) for c in sorted(bad)]))
        if not note:
            for c in bad:
                row[c] = ""
            continue
        col = _note_column(dict(enumerate(titles)))
        if col is not None:
            row += [""] * (col + 1 - len(row))
            row[col] = "; ".join(x for x in (str(row[col]), _("da controllare")) if x)
    return out


def _note_column(titles: dict[int, str]) -> int | None:
    return next((c for c, title in titles.items()
                 if set(re.findall(r"\w+", title.casefold())) & _NOTE_WORDS), None)


def _who_column(titles: dict[int, str]) -> int:
    """La colonna del fornitore; se nessuna si chiama così, la prima."""
    return next((c for c, title in titles.items()
                 if set(re.findall(r"\w+", title.casefold())) & _WHO_WORDS), min(titles, default=0))


class _Table:
    """La tabella del foglio: intestazione, colonne, gruppi."""

    def __init__(self, s: _Sheet, name: str, movable: bool, currencies: list[str] = ()):
        self.s, self.name, self.movable = s, name, movable
        self.currencies = currencies                # per ogni stile di cella
        full = [r for r in s.rows if not r.blank()]
        # un titolo sopra la tabella sta in una cella sola
        self.header = next((r for r in full if sum(bool(r.text(c).strip()) for c in r.cells) > 1),
                           full[0] if full else None)
        if self.header is None:
            raise SheetError(f"the sheet '{name}' is empty: use write_spreadsheet to create it.")
        self.titles = {c: " ".join(self.header.text(c).split()) for c in sorted(self.header.cells)
                       if self.header.text(c).strip()}
        self.first = min(self.titles)
        rows = self.rows()
        self.dates = [c for c, title in self.titles.items()
                      if not any(w in title.casefold() for w in _DUE_WORDS)
                      and self._mostly(rows, c, _days)]
        # colonne con le date scritte AAAA-MM-GG: lì si scrivono tutte così
        self.iso = {c for c in self.titles if self._mostly(rows, c, _iso)}
        self.amounts = [c for c, title in self.titles.items()
                        if any(w in title.casefold() for w in _AMOUNT_WORDS)
                        and self._mostly(rows, c, lambda x: number(x) is not None)]
        # numerica: le celle sono numeri veri e non date
        self.numeric = {c for c in self.titles if self._mostly_cells(rows, c)}
        self.currency = {c: self._currency(rows, c) for c in self.numeric}
        # righe corrette: com'erano, il loro inizio e le righe dell'anteprima per colonna
        self.touched: list[tuple[_Row, dict[int, object], str, dict[int, list[str]]]] = []
        self._decimals: dict[int, set[str]] = {}      # separatore dei decimali negli importi testo
        # colonne ancora vuote: si va dal titolo
        self._empty = {c for c in self.titles if not any(r.text(c).strip() for r in rows)}

    @staticmethod
    def _mostly(rows, col, test) -> bool:
        vals = [x for r in rows if (x := r.text(col).strip())]
        return bool(vals) and sum(bool(test(x)) for x in vals) * 2 > len(vals)

    def _mostly_cells(self, rows, col) -> bool:
        cells = [c for r in rows if (c := r.cells.get(col)) and c.text]
        return bool(cells) and sum(c.kind == "n" and not self.s._is_date(c.style)
                                   for c in cells) * 2 > len(cells)

    def _unit(self, row: _Row, col: int, own_only: bool = False) -> str:
        """La valuta di un importo, se la cella mostra solo il numero. Con
        `own_only` non vale quella delle altre celle della colonna."""
        cell, own = row.cells.get(col), ""
        style = cell.style if cell is not None else row.styles.get(col, "")
        if isinstance(row.new[col], str) if col in row.new else cell is not None and cell.kind != "n":
            return "" if currency(row.text(col)) else self._said(row, col) or currency(self.titles.get(col, ""))
        if col in row.new:
            own = row.units.get(col, "")
        elif cell is None or not cell.text:
            return ""
        # il formato può venire dalla riga sopra: una colonna «Valuta» vale di più
        own = own or self._coded(row, col) or self._styled(style)
        # «Valuta: USD» sotto il titolo «Importo (EUR)»: vale la riga
        return own or self._said(row, col) \
            or (currency(self.titles.get(col, "")) if own_only else self.currency.get(col, ""))

    def _styled(self, style: str) -> str:
        return self.currencies[int(style)] if style.isdigit() and int(style) < len(self.currencies) else ""

    def _coded(self, row: _Row, col: int) -> str:
        """La valuta scritta da sola in un'altra cella della riga."""
        return _stated(0, [row.text(c) for c in self.titles if c != col])

    def keep_units(self, book: _Book) -> None:
        """La valuta scritta dal modello («5,00 €» tra numeri che non la dicono)
        resta nel formato della cella: solo nel numero si perderebbe, e alla
        lettura dopo il totale cambierebbe."""
        for row in self.rows():
            for c, cur in list(row.units.items()):
                if not isinstance(row.new.get(c), (int, float)):
                    continue
                del row.units[c]
                cell = row.cells.get(c)
                base = cell.style if cell is not None else row.styles.get(c, "")
                if (self._styled(base) or self._unit(row, c, own_only=True)) == cur:
                    continue
                style = book.money_style(base, cur)
                if style is None:
                    self.mark(row, CODES[cur])
                elif cell is not None:
                    cell.style = style
                else:
                    row.styles[c] = style

    def _said(self, row: _Row, col: int) -> str:
        note = _note_column(self.titles)
        return _stated(row.number(col) or 0, [row.text(c) for c in self.titles if c != col],
                       row.text(note) if note is not None else "")

    def totals(self) -> list:
        """Come `sheet_totals`, per il foglio com'è adesso."""
        found = []
        for c, title in self.titles.items():
            rows = [r for r in self.rows() if (v := r.number(c)) is not None and v == v]
            if not amount_title(title) or any((x := r.cells.get(c)) is not None and x.formula for r in self.rows()):
                continue
            found += [(title, vs, self._currency_of(r, c, own_only=True)) for r in rows if (vs := self._read(r, c, r.number(c)))
                      and any(_days(r.text(d)) for d in self.titles
                              if d != c and not amount_title(self.titles[d]) and not due_title(self.titles[d]))]
        return _totals(found)

    def _currency_of(self, row: _Row, col: int, own_only: bool = False) -> str:
        return currency(row.text(col)) or self._unit(row, col, own_only)

    def _currency(self, rows, col) -> str:
        """La valuta della colonna: dal titolo, o dal formato delle celle."""
        have = [self.currencies[int(c.style)] if c.style.isdigit() and int(c.style) < len(self.currencies) else ""
                for r in rows if (c := r.cells.get(col)) and c.kind == "n" and c.text]
        used = set(have) - {""}
        # una cella in euro tra tante senza valuta non dice quella delle altre
        most = len(used) == 1 and have.count("") * 2 < len(have)
        return currency(self.titles[col]) or (used.pop() if most else "")

    def folders(self, is_folder: Callable[[str], bool]) -> list[int]:
        """Le colonne che indicano cartelle vere: lo dice il titolo e più di metà
        dei nomi già scritti corrisponde a una cartella che esiste."""
        out = []
        for c, title in self.titles.items():
            if any(w in title.casefold() for w in _FOLDER_WORDS):
                vals = {x for r in self.rows() if (x := r.text(c).strip())}
                if sum(map(is_folder, vals)) * 2 > len(vals):
                    out.append(c)
        return out

    def rows(self) -> list[_Row]:
        at = next(i for i, r in enumerate(self.s.rows) if r is self.header)
        return [r for r in self.s.rows[at + 1:] if not r.blank()]

    def summary(self, row: _Row) -> str:
        return " | ".join(x for c in self.titles
                          if (x := " ".join(row.text(c).split())))[:200]

    def details(self, row: _Row) -> str:
        return " · ".join(f"{t}: {' '.join(row.text(c).split())}" for c, t in self.titles.items()
                          if row.text(c).strip())

    # -- valori del modello

    def values(self, obj, what: str) -> dict[int, object]:
        if not isinstance(obj, dict) or not obj:
            raise SheetError(f"{what} must be an object {{column: value}}.")
        out = {}
        for key, v in obj.items():
            cols = [c for c, t in self.titles.items() if _norm(t) == _norm(key)]
            if len(cols) != 1:
                raise SheetError(f"{what}: {'more than one' if cols else 'no'} column is named "
                                 f"'{key}'. Columns: {', '.join(self.titles.values())}. New "
                                 "columns cannot be added here.")
            if v is None:
                v = ""
            if isinstance(v, bool) or not isinstance(v, (str, int, float)):
                v = str(v)
            if isinstance(v, float) and not abs(v) < 1e15:
                raise SheetError(f"{what}: '{key}' is not a valid number.")
            if isinstance(v, str):
                v = v.translate(_BAD_XML_CHARS).strip()
                if len(v) > MAX_CELL_CHARS:
                    raise SheetError(f"{what}: '{key}' is too long.")
                if v.startswith("=") and len(v) > 1:
                    raise SheetError(f"{what}: formulas cannot be written here, only values.")
            out[cols[0]] = v
        return out

    def _typed(self, col: int, v):
        """Un importo scritto come testo diventa un numero, se la colonna ha
        numeri e la valuta è la stessa: 25 USD fra gli euro resta «25 USD». Una
        data prende la forma delle altre."""
        if not isinstance(v, str):
            return v
        if col in self.iso and not _iso(v) and (days := _days(v)):
            if len(days) > 1:
                raise SheetError(f"the date '{v}' can be read in two ways: write it as YYYY-MM-DD.")
            return days.pop().isoformat()
        n = number(v) if col in self.numeric else None
        if n is not None and _UNCLEAR.fullmatch(_CURRENCY.sub("", v).strip()):
            raise SheetError(f"the amount '{v}' can be read in two ways, thousands or decimals: write it "
                             "as a plain number, like 1284 or 1.28.")
        if n is not None and currency(v) not in ("", self.currency[col] or home_currency()):
            return v                      # 25 USD non sono 25 €: la somma non li conta
        return v if n is None else n

    def _same(self, row: _Row, col: int, wanted, unit: str = "") -> bool:
        """`unit`: la valuta di `wanted`, quando è solo un numero."""
        text, have = row.text(col), row.number(col)
        if have is not None and number(wanted) is not None:
            # «25 USD» non è la riga da 25 €; senza valuta vale il numero
            mine, its = currency(wanted) or unit, self._currency_of(row, col)
            if mine and its and mine != its:
                return False
        if have is not None:
            cell = row.cells.get(col)
            have, tries = self._read(row, col, have), [n for n in [number(wanted)] if n is not None]
            if cell is not None and cell.kind != "n":
                # nel testo «1,789 €» si legge come gli altri importi della colonna
                tries = _readings(wanted, self._decimals.get(col, set()))
            if isinstance(wanted, str) and cell is not None and cell.kind == "n":
                try:
                    tries.append(float(wanted))       # copiato da come lo legge read_file
                except ValueError:
                    pass
            if any(_close(h, n) for h in have for n in tries):
                return True
        days = _days(text)
        return _norm(text) == _norm(wanted) or (len(days) == 1 and days == _days(wanted))

    # -- modifiche

    def change(self, c: dict, n: int) -> None:
        if set(c) - {"where", "set"} or "where" not in c or "set" not in c:
            raise SheetError(f"change {n} must be {{where: {{column: value}}, set: {{column: "
                             "new value}}.")
        where = self.values(c["where"], f"change {n}, where")
        values = self.values(c["set"], f"change {n}, set")
        found = [r for r in self.rows() if all(self._same(r, k, v) for k, v in where.items())]
        if len(found) != 1:
            if not found:
                raise SheetError(f"change {n}: no row matches where. Read the file again and copy "
                                 "the values exactly. Nothing was changed.")
            some = "; ".join(self.summary(r) for r in found[:MAX_LISTED])
            raise SheetError(f"change {n}: {len(found)} rows match where, so nothing was changed. "
                             f"Add more columns to where, to choose one. Rows: {some}")
        row = found[0]
        was: dict[int, object] = {}
        shown: dict[int, list[str]] = {}
        head = self.summary(row)
        units = {c: self._currency_of(row, c, own_only=True) for c in self.titles
                 if amount_title(self.titles[c]) and row.number(c) is not None}
        for col, v in values.items():
            cell = row.cells.get(col)
            if cell is not None and cell.formula:
                raise SheetError(f"change {n}: '{self.titles[col]}' is a formula in that row: it "
                                 "cannot be changed here.")
            cur, v = currency(v) if isinstance(v, str) else "", self._typed(col, v)
            old = row.text(col)
            if v == old or (isinstance(v, (int, float)) and cell is not None
                            and cell.kind == "n" and row.number(col) == v):
                continue
            was[col] = row.new.get(col)
            row.new[col] = v
            if cur and isinstance(v, (int, float)):
                row.units[col] = cur
            title = self.titles[col]
            shown[col] = [f"- {title}: {' '.join(old.split()) or '—'}",
                          f"+ {title}: {' '.join(row.text(col).split()) or '—'}"]
        if not shown:
            raise SheetError(f"change {n}: that row already has these values: {head}")
        for c, cur in units.items():
            # la nota cambiata era l'unica a dire la valuta: passa nella cella
            cell = row.cells.get(c)
            if cur and c not in row.new and cell is not None and cell.kind == "n" and not cell.formula \
                    and not self._currency_of(row, c, own_only=True):
                row.new[c], row.units[c] = row.number(c), cur
        named = any(currency(str(row.new.get(c, ""))) and not re.search(r"\d", str(row.new[c])) for c in shown)
        for c, title in self.titles.items():
            # cambiata la colonna «Valuta», o l'importo accanto: anche il formato
            cell, cur = row.cells.get(c), self._coded(row, c)
            if not cur or not amount_title(title) or c in row.units:
                continue
            if isinstance(row.new[c], (int, float)) if c in row.new else (
                    named and cell is not None and cell.kind == "n" and cell.text and not cell.formula):
                row.new[c], row.units[c] = row.number(c), cur
        self.touched.append((row, was, head, shown))

    def same_with_gaps(self, row: _Row, gaps: set[int]) -> bool:
        """C'è già questa riga, con le stesse celle lasciate vuote."""
        return any(not any(r.text(c).strip() for c in gaps)
                   and all(_norm(r.text(c)) == _norm(row.text(c)) for c in row.new)
                   for r in self.rows())

    def facts(self, row: _Row, only: set[int] | None = None) -> dict:
        """Importi e date di una riga, per `verify`."""
        read = {c: self._read(row, c, v) for c in self.titles
                if (c in self.amounts or (c in self._empty and amount_title(self.titles[c])))
                and (v := row.number(c)) is not None}
        amounts = {c: (self.titles[c], vs[0]) for c, vs in read.items()}
        dates = {c: (self.titles[c], d) for c in self.titles
                 if (c in self.dates or (c in self._empty and not due_title(self.titles[c])))
                 and (d := _days(row.text(c)))}
        return {"row": self.summary(row), "key": _norm(row.text(self.first)), "amounts": amounts,
                "dates": dates, "only": only, "vague": {c: vs for c, vs in read.items() if len(vs) > 1},
                "units": {c: self._currency_of(row, c) or home_currency() for c in read}}

    def unsure(self, row: _Row, bad: set[int]) -> str:
        return _unsure(self.summary(row), [(self.titles[c], row.text(c)) for c in sorted(bad)])

    def new_row(self, a: dict, n: int) -> _Row:
        given = {c: v for c, v in self.values(a, f"add {n}").items() if v != ""}
        if not given:
            raise SheetError(f"add {n}: the row is empty.")
        note = _note_column(self.titles)
        if not any(str(x).strip().casefold() in _CODES for c, x in given.items() if c != note):
            for c, v in given.items():
                # 25 con «Valuta: USD» nelle note, come in `amounts_as_numbers`
                if isinstance(v, (int, float)) and amount_title(self.titles[c]) \
                        and (cur := _stated(v, [], str(given.get(note, "")))) \
                        and cur != (self.currency.get(c) or currency(self.titles[c]) or home_currency()):
                    given[c] = money_text(v, cur)
        values = {c: self._typed(c, v) for c, v in given.items()}
        row = _Row(0, new=values, units={
            c: cur for c, v in given.items() if isinstance(v, str) and not isinstance(values[c], str)
            and (cur := currency(v))})
        for c, v in values.items():
            # 25 con «USD» nella colonna «Valuta»: anche il formato della cella
            if isinstance(v, (int, float)) and amount_title(self.titles[c]) and (cur := self._coded(row, c)):
                row.units.setdefault(c, cur)
        return row

    def double(self, row: _Row) -> _Row | None:
        """Una riga con lo stesso importo e una data uguale, o uguale in tutto."""
        def money(r: _Row) -> list[tuple[int, str]]:
            return [(round(x * 100), self._currency_of(r, c))
                    for c in self.amounts if (v := r.number(c)) is not None for x in self._read(r, c, v)]
        amounts, home = money(row), home_currency()
        days = {d for c in self.dates for d in _days(row.text(c))}
        for r in self.rows():
            if all(self._same(r, c, row.new.get(c, ""), self._unit(row, c)) for c in self.titles):
                return r
            # 25 € e 25 USD non sono lo stesso importo; senza valuta sono euro, o ciò che si usa qui
            if any(n == m and (a or home) == (b or home) for n, a in amounts for m, b in money(r)) \
                    and days & {d for c in self.dates for d in _days(r.text(c))}:
                return r
        return None

    def mark(self, row: _Row, text: str) -> bool:
        """Scrive `text` nella colonna delle note, dopo ciò che c'è già."""
        col = _note_column(self.titles)
        if col is None or ((cell := row.cells.get(col)) is not None and cell.formula):
            return False
        old = " ".join(row.text(col).split())
        row.new[col] = f"{old}; {text}" if old else text
        return True

    def line(self, row: _Row):
        """La riga per `payments`."""
        f = self.facts(row)
        note = _note_column(self.titles)
        amounts = {c: self._read(row, c, v) for c, (_t, v) in f["amounts"].items()}
        return self.make_line(row.text(_who_column(self.titles)), [
            f"{row.text(c)} {unit}" if c in f["amounts"] and (unit := self._unit(row, c)) else row.text(c)
            for c in self.titles],
                             [v for vs in amounts.values() for v in vs],
                             {d for _t, x in f["dates"].values() for d in x},
                             row.text(note) if note is not None else "",
                             vague=any(len(vs) > 1 for vs in amounts.values()))

    def _read(self, row: _Row, col: int, value) -> list:
        """`_readings` di una cella: solo il testo può averne due."""
        cell = row.cells.get(col)
        new = row.new.get(col)
        if not isinstance(new, str) if col in row.new else cell is None or cell.kind == "n":
            return [value]
        if col not in self._decimals:
            # com'erano prima delle modifiche, che non decidono come leggersi da sole
            self._decimals[col] = _points(x.text for r in self.rows()
                                          if (x := r.cells.get(col)) is not None and x.kind != "n")
        return _readings(row.text(col), self._decimals[col])

    def complete(self, row: _Row, new: _Row, note: str) -> bool:
        """La fattura `new` al posto della riga del suo pagamento: i valori della
        fattura, più ciò che nella riga c'era e lei non ha. Va tra le righe
        corrette, che `verify` controlla."""
        col = _note_column(self.titles)
        if any((x := row.cells.get(c)) is not None and x.formula for c in {*new.new, col}):
            return False
        head, was, shown = self.summary(row), {}, {}
        values = {c: v for c, v in new.new.items() if c != col}
        if col is not None:
            values[col] = "; ".join(x for x in (row.text(col), str(new.new.get(col, "")), note) if x)
        for c, v in values.items():
            old = " ".join(row.text(c).split())
            before = row.new.get(c)
            row.new[c] = v
            if row.text(c) == old:
                continue
            was[c] = before
            shown[c] = [f"- {self.titles[c]}: {old or '—'}", f"+ {self.titles[c]}: {row.text(c)}"]
        row.units.update({c: u for c, u in new.units.items() if c in row.new})
        self.touched.append((row, was, head, shown))
        return True

    def insert(self, row: _Row) -> None:
        rows = self.rows()
        if rows and any(c.formula for c in rows[-1].cells.values()):
            raise SheetError("the last row contains formulas (a total?): rows cannot be added "
                             "here yet. Tell the user.")
        after = self._place(row, rows) if self.movable else None
        if after is None:
            after = rows[-1] if rows else self.header
        near = after if after is not self.header else (rows[0] if rows else None)
        if near is not None:
            row.styles = dict(near.styles) if not near.raw else {
                c: x.style for c, x in near.cells.items() if x.style}
        at = next(i for i, r in enumerate(self.s.rows) if r is after)
        self.s.rows.insert(at + 1, row)

    def _place(self, row: _Row, rows: list[_Row]) -> _Row | None:
        """La riga dopo cui mettere quella nuova, se il foglio è raggruppato per
        la prima colonna e il gruppo c'è già."""
        runs: list[tuple[str, list[_Row]]] = []
        for r in rows:
            k = _norm(r.text(self.first))
            if runs and runs[-1][0] == k:
                runs[-1][1].append(r)
            else:
                runs.append((k, [r]))
        # raggruppato anche se qualche riga è fuori posto (nel riepilogo vero una
        # polizza sta lontana dalle altre dello stesso fornitore)
        broken = len(runs) - len({k for k, _g in runs})
        if len(rows) - len(runs) <= 2 * broken:
            return None
        group = max((g for k, g in runs if k and k == _norm(row.text(self.first))),
                    key=len, default=None)
        if group is None:
            return None
        col = next((c for c in self.dates if _iso(row.text(c))), None)
        if col is None:
            return group[-1]

        def order(groups) -> int:
            """> 0 se le date vanno dalla più recente, < 0 il contrario."""
            pairs = [(_iso(a.text(col)), _iso(b.text(col))) for g in groups for a, b in zip(g, g[1:])]
            return sum((a > b) - (a < b) for a, b in pairs if a and b)
        newest_first = (order([group]) or order([g for _k, g in runs])) >= 0
        day = _iso(row.text(col))
        prev = rows[rows.index(group[0]) - 1] if group[0] is not rows[0] else self.header
        for r in group:
            d = _iso(r.text(col))
            if d and (d < day if newest_first else d > day):
                return prev
            prev = r
        return group[-1]
