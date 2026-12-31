"""Fogli di calcolo .xlsx e .ods costruiti da OllaDesk (ROADMAP_0_6 n. 3).

Il modello non scrive il file binario: passa fogli e righe al tool
`write_spreadsheet` (`write_tools`) e il file si costruisce qui, con la sola
libreria standard. Entrambi i formati sono archivi zip con dentro dell'XML.

Celle: testo, numeri (int o float, non bool) e formule scritte come testo
che comincia con «=» (`=B2*4`, `=SUM(B2:B5)`). Le formule si salvano e
basta: il valore lo calcola il programma che apre il file. Nel .ods i
riferimenti si convertono nella sintassi OpenFormula (`of:=[.B2]*4`, `;` fra
gli argomenti).

Formattazione: solo la prima riga in grassetto (se `header`) e la larghezza
delle colonne stimata dal contenuto. Nient'altro, di proposito.
"""
from __future__ import annotations

import io
import re
import zipfile
from xml.sax.saxutils import escape

from .i18n import _

EXTS = (".xlsx", ".ods")
MAX_SHEETS = 20
MAX_ROWS = 5_000
MAX_COLS = 50
MAX_CELL_CHARS = 2_000
MAX_PREVIEW_ROWS = 40         # righe di ogni foglio mostrate nella conferma
MAX_PREVIEW_CELL = 24         # caratteri di una cella nell'anteprima
_BAD_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
# caratteri che l'XML 1.0 non ammette (tranne tab, a capo e ritorno)
_BAD_XML_CHARS = dict.fromkeys([c for c in range(0x20) if c not in (0x09, 0x0A, 0x0D)]
                               + [0xFFFE, 0xFFFF])
# riferimenti di cella (A1, $B$2, A1:C3), fuori dalle stringhe della formula
_REF_RE = re.compile(r"(?<![A-Za-z0-9_.])(\$?[A-Z]{1,3}\$?\d+)(?::(\$?[A-Z]{1,3}\$?\d+))?"
                     r"(?![A-Za-z0-9_(])")
# foglio esplicito: 'Nome foglio'!A1 o Foglio!A1
_SHEET_REF_RE = re.compile(r"(?:'((?:[^']|'')+)'|([A-Za-z_][\w.]*))!"
                           r"(\$?[A-Z]{1,3}\$?\d+)(?::(\$?[A-Z]{1,3}\$?\d+))?")


# valute che si mostrano nella cella: il valore resta un numero e si somma
CURRENCIES = ("€", "$", "£", "CHF")


class Money(float):
    """Un importo con la sua valuta (una di `CURRENCIES`)."""

    def __new__(cls, value: float, currency: str):
        self = super().__new__(cls, value)
        self.currency = currency
        return self


class SheetError(ValueError):
    """Contenuto non valido: il messaggio è per il modello (in inglese)."""


def normalize(raw_sheets) -> list[dict]:
    """Fogli validati: [{"name": str, "rows": [[cella, ...], ...]}].

    Una cella è str, int o float; None e "" sono celle vuote; altri tipi
    (bool, liste, oggetti) diventano testo.
    """
    if not isinstance(raw_sheets, list) or not raw_sheets:
        raise SheetError("sheets must be a non-empty list of {name, rows}.")
    if len(raw_sheets) > MAX_SHEETS:
        raise SheetError(f"too many sheets ({len(raw_sheets)}, at most {MAX_SHEETS}).")
    out, names = [], set()
    for n, sh in enumerate(raw_sheets, 1):
        if not isinstance(sh, dict):
            raise SheetError(f"sheet {n} must be an object with name and rows.")
        extra = sorted(str(k) for k in sh if k not in ("name", "rows"))
        if extra:
            # prova del 2026-12-14: un secondo foglio passato come «name2» e
            # «rows2» nello stesso oggetto si perdeva senza dire nulla
            raise SheetError(f"sheet {n} has unknown keys ({', '.join(extra)}): each sheet is "
                             "only {name, rows}. For more sheets put one object per sheet in "
                             "the sheets list.")
        name = str(sh.get("name") or f"Sheet{n}").strip()
        name = _BAD_SHEET_CHARS.sub("_", name.translate(_BAD_XML_CHARS)).strip("'")[:31] \
            or f"Sheet{n}"
        if name.lower() in names:
            raise SheetError(f"two sheets are named '{name}': sheet names must be different.")
        names.add(name.lower())
        rows = sh.get("rows")
        if not isinstance(rows, list):
            raise SheetError(f"sheet '{name}': rows must be a list of rows (lists of cells).")
        if len(rows) > MAX_ROWS:
            raise SheetError(f"sheet '{name}': too many rows ({len(rows)}, at most {MAX_ROWS}).")
        clean = []
        for r, row in enumerate(rows, 1):
            if not isinstance(row, list):
                raise SheetError(f"sheet '{name}', row {r}: a row must be a list of cells.")
            if len(row) > MAX_COLS:
                raise SheetError(f"sheet '{name}', row {r}: too many cells ({len(row)}, "
                                 f"at most {MAX_COLS}).")
            clean.append([_cell(c, name, r) for c in row])
        out.append({"name": name, "rows": clean})
    return out


def _cell(value, sheet: str, row: int):
    if value is None:
        return ""
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        value = str(value)
    if isinstance(value, float) and value != value or value in (float("inf"), float("-inf")):
        return str(value)
    if isinstance(value, str):
        value = value.translate(_BAD_XML_CHARS)
        if len(value) > MAX_CELL_CHARS:
            raise SheetError(f"sheet '{sheet}', row {row}: a cell is too long "
                             f"({len(value)} characters, at most {MAX_CELL_CHARS}).")
    return value


class Literal(str):
    """Un testo che comincia con «=» e resta testo."""


# funzioni che aprono un link, usano la rete o altri file, o eseguono qualcosa
_REACH = re.compile(
    r"(?<![A-Z0-9_])(?:HYPERLINK|WEBSERVICE|FILTERXML|IMPORT(?:DATA|XML|HTML|FEED|RANGE)|IMAGE|DDE|RTD|"
    r"CALL|REGISTER(?:\.ID)?|EXEC|INDIRECT|SQL\.REQUEST|STOCKHISTORY|CUBE[A-Z]+|PY)\s*\(", re.I)
# altri programmi (cmd|'/c …'!A1), altri file ([libro.xlsx]Foglio!A1, 'file:///…'#$A.A1)
_OUTSIDE = re.compile(r"\|[^!]*!|\[[^\]]*\]|[a-z][a-z0-9+.-]*:/|file:|\\\\|#\s*\$?['A-Z]", re.I)


def reaches_out(formula: str) -> bool:
    """La formula esce dal foglio: in un'attività può averla scritta chi ha
    mandato la mail, e nessuno la guarda prima (revisione della 0.12)."""
    bare = re.sub(r'"(?:[^"]|"")*"', '""', formula)
    return bool(_REACH.search(bare) or _OUTSIDE.search(bare))


def hold_formulas(sheets: list[dict]) -> list[str]:
    """Le formule che escono dal foglio diventano testo; restituisce le celle."""
    held = []
    for sh in sheets:
        for r, row in enumerate(sh["rows"], 1):
            for c, v in enumerate(row):
                if _is_formula(v) and reaches_out(v):
                    row[c] = Literal(v)
                    held.append(f"{sh['name']}!{col_name(c)}{r}")
    return held


def hold_csv(old: str, new: str) -> tuple[str, int]:
    """Come `hold_formulas` per un `.csv`, che Excel legge allo stesso modo: un
    apostrofo davanti. Le righe che c'erano già non si toccano."""
    had, out, n = set(old.splitlines()), [], 0
    for line in new.splitlines(keepends=True):
        if line.rstrip("\r\n") not in had:
            for m in reversed(list(re.finditer(r'(?:^|[;,\t])\s*"?(?=[=+@]|-[^\s;,\t])', line))):
                # nel CSV le virgolette dentro una cella sono doppie
                cell = line[m.end():].replace('""', '"')
                if reaches_out(cell):
                    line, n = line[:m.end()] + "'" + line[m.end():], n + 1
        out.append(line)
    return "".join(out), n


def _is_formula(v) -> bool:
    return isinstance(v, str) and len(v) > 1 and v.startswith("=") and not isinstance(v, Literal)


def col_name(i: int) -> str:
    """0 → A, 25 → Z, 26 → AA."""
    s = ""
    i += 1
    while i:
        i, rem = divmod(i - 1, 26)
        s = chr(65 + rem) + s
    return s


def _widths(rows: list[list]) -> list[float]:
    """Larghezza delle colonne in caratteri, dal contenuto (8–50)."""
    n = max((len(r) for r in rows), default=0)
    w = [8.0] * n
    for row in rows:
        for i, v in enumerate(row):
            text = "" if _is_formula(v) else str(v)
            if isinstance(v, Money):        # «1.234,50 €» è più largo di «1234.5»
                text += " " * 6
            longest = max((len(line) for line in text.split("\n")), default=0)
            w[i] = min(50.0, max(w[i], longest + 2.0))
    return w


# ------------------------------------------------------------------- xlsx

def build_xlsx(sheets: list[dict], header: bool = True) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", _xlsx_types(len(sheets)))
        z.writestr("_rels/.rels",
                   '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/'
                   'relationships"><Relationship Id="rId1" Type="http://schemas.openxml'
                   'formats.org/officeDocument/2006/relationships/officeDocument" '
                   'Target="xl/workbook.xml"/></Relationships>')
        z.writestr("xl/workbook.xml", _xlsx_workbook(sheets))
        z.writestr("xl/_rels/workbook.xml.rels", _xlsx_workbook_rels(len(sheets)))
        z.writestr("xl/styles.xml", _XLSX_STYLES)
        for n, sh in enumerate(sheets, 1):
            z.writestr(f"xl/worksheets/sheet{n}.xml", _xlsx_sheet(sh["rows"], header))
    return buf.getvalue()


def _xlsx_types(n: int) -> str:
    sheets = "".join(
        f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/'
        'vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        for i in range(1, n + 1))
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.'
            'relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxml'
            'formats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxml'
            'formats-officedocument.spreadsheetml.styles+xml"/>' + sheets + '</Types>')


def _xlsx_workbook(sheets: list[dict]) -> str:
    items = "".join(f'<sheet name="{escape(sh["name"], {chr(34): "&quot;"})}" '
                    f'sheetId="{i}" r:id="rId{i}"/>' for i, sh in enumerate(sheets, 1))
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            # i valori delle formule li ricalcola chi apre il file
            '<sheets>' + items + '</sheets><calcPr calcId="0" fullCalcOnLoad="1"/></workbook>')


def _xlsx_workbook_rels(n: int) -> str:
    rels = "".join(
        f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/'
        f'2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>'
        for i in range(1, n + 1))
    rels += (f'<Relationship Id="rId{n + 1}" Type="http://schemas.openxmlformats.org/'
             'officeDocument/2006/relationships/styles" Target="styles.xml"/>')
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/'
            'relationships">' + rels + '</Relationships>')


# stile 0 normale, stile 1 grassetto (intestazione), stile 2 testo a capo, poi
# uno per valuta; il terzo decimale si vede solo se c'è (1,789 € al litro)
_MONEY_STYLE = 3
_XLSX_STYLES = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
    f'<numFmts count="{len(CURRENCIES)}">' + "".join(
        f'<numFmt numFmtId="{164 + i}" formatCode="#,##0.00#\\ &quot;{c}&quot;"/>'
        for i, c in enumerate(CURRENCIES)) + '</numFmts>'
    '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
    '<font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
    '<fills count="2"><fill><patternFill patternType="none"/></fill>'
    '<fill><patternFill patternType="gray125"/></fill></fills>'
    '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
    '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
    f'<cellXfs count="{_MONEY_STYLE + len(CURRENCIES)}">'
    '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
    '<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/>'
    '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyAlignment="1">'
    '<alignment wrapText="1" vertical="top"/></xf>' + "".join(
        f'<xf numFmtId="{164 + i}" fontId="0" fillId="0" borderId="0" xfId="0" '
        'applyNumberFormat="1"/>' for i in range(len(CURRENCIES))) + '</cellXfs>'
    '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>'
    '</styleSheet>')


def _xlsx_sheet(rows: list[list], header: bool) -> str:
    parts = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
             '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">']
    widths = _widths(rows)
    if widths:
        parts.append("<cols>" + "".join(
            f'<col min="{i}" max="{i}" width="{w:.1f}" customWidth="1"/>'
            for i, w in enumerate(widths, 1)) + "</cols>")
    parts.append("<sheetData>")
    for r, row in enumerate(rows, 1):
        cells = []
        for c, v in enumerate(row):
            if v == "":
                continue
            ref = f"{col_name(c)}{r}"
            style = 1 if header and r == 1 else (2 if isinstance(v, str) and "\n" in v else 0)
            if isinstance(v, Money):
                style = _MONEY_STYLE + CURRENCIES.index(v.currency)
            s = f' s="{style}"' if style else ""
            if _is_formula(v):
                cells.append(f'<c r="{ref}"{s}><f>{escape(v[1:])}</f></c>')
            elif isinstance(v, (int, float)):
                cells.append(f'<c r="{ref}"{s}><v>{_num(v)}</v></c>')
            else:
                space = ' xml:space="preserve"' if v != v.strip() or "\n" in v else ""
                cells.append(f'<c r="{ref}"{s} t="inlineStr"><is><t{space}>{escape(v)}</t>'
                             '</is></c>')
        parts.append(f'<row r="{r}">' + "".join(cells) + "</row>")
    parts.append("</sheetData></worksheet>")
    return "".join(parts)


def _num(v) -> str:
    return str(v) if isinstance(v, int) else repr(float(v))


# -------------------------------------------------------------------- ods

def build_ods(sheets: list[dict], header: bool = True) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        # il mimetype per primo e non compresso, come vuole OpenDocument
        z.writestr(zipfile.ZipInfo("mimetype"), "application/vnd.oasis.opendocument.spreadsheet",
                   compress_type=zipfile.ZIP_STORED)
        z.writestr("META-INF/manifest.xml",
                   '<?xml version="1.0" encoding="UTF-8"?>\n'
                   '<manifest:manifest xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:'
                   'manifest:1.0" manifest:version="1.2"><manifest:file-entry manifest:'
                   'full-path="/" manifest:media-type="application/vnd.oasis.opendocument.'
                   'spreadsheet"/><manifest:file-entry manifest:full-path="content.xml" '
                   'manifest:media-type="text/xml"/></manifest:manifest>')
        z.writestr("content.xml", _ods_content(sheets, header))
    return buf.getvalue()


_ODS_NS = ('xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
           'xmlns:style="urn:oasis:names:tc:opendocument:xmlns:style:1.0" '
           'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" '
           'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" '
           'xmlns:fo="urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0" '
           'xmlns:number="urn:oasis:names:tc:opendocument:xmlns:datastyle:1.0" '
           'xmlns:of="urn:oasis:names:tc:opendocument:xmlns:of:1.2" '
           'office:version="1.2"')


def _ods_content(sheets: list[dict], header: bool) -> str:
    styles = ['<style:style style:name="bold" style:family="table-cell">'
              '<style:text-properties fo:font-weight="bold"/></style:style>']
    for i, c in enumerate(CURRENCIES):
        styles.append(f'<number:number-style style:name="cur{i}"><number:number '
                      'number:decimal-places="3" number:min-decimal-places="2" '
                      'number:min-integer-digits="1" number:grouping="true"/>'
                      f'<number:text> {c}</number:text></number:number-style>'
                      f'<style:style style:name="money{i}" style:family="table-cell" '
                      f'style:data-style-name="cur{i}"/>')
    body = []
    for n, sh in enumerate(sheets, 1):
        rows = sh["rows"]
        cols = []
        for c, w in enumerate(_widths(rows)):
            name = f"co{n}_{c}"
            # un carattere ≈ 0,19 cm con il carattere predefinito
            styles.append(f'<style:style style:name="{name}" style:family="table-column">'
                          f'<style:table-column-properties style:column-width="{w * 0.19:.2f}cm"/>'
                          '</style:style>')
            cols.append(f'<table:table-column table:style-name="{name}"/>')
        out = [f'<table:table table:name="{escape(sh["name"], {chr(34): "&quot;"})}">',
               *cols]
        names = {s["name"] for s in sheets}
        for r, row in enumerate(rows, 1):
            cells = []
            for v in row:
                st = ' table:style-name="bold"' if header and r == 1 else ""
                if v == "":
                    cells.append(f"<table:table-cell{st}/>")
                elif _is_formula(v):
                    cells.append(f'<table:table-cell{st} table:formula="'
                                 f'{escape(ods_formula(v, names), {chr(34): "&quot;"})}"/>')
                elif isinstance(v, Money):
                    cells.append(f'<table:table-cell table:style-name="money'
                                 f'{CURRENCIES.index(v.currency)}" office:value-type="float" '
                                 f'office:value="{_num(v)}"><text:p>{_num(v)} {v.currency}</text:p>'
                                 '</table:table-cell>')
                elif isinstance(v, (int, float)):
                    cells.append(f'<table:table-cell{st} office:value-type="float" '
                                 f'office:value="{_num(v)}"><text:p>{_num(v)}</text:p>'
                                 '</table:table-cell>')
                else:
                    paras = "".join(f"<text:p>{_ods_text(line)}</text:p>"
                                    for line in v.split("\n"))
                    cells.append(f'<table:table-cell{st} office:value-type="string">'
                                 f"{paras}</table:table-cell>")
            out.append("<table:table-row>" + "".join(cells) + "</table:table-row>")
        if not rows:
            out.append("<table:table-row><table:table-cell/></table:table-row>")
        out.append("</table:table>")
        body.append("".join(out))
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            f"<office:document-content {_ODS_NS}><office:automatic-styles>"
            + "".join(styles) + "</office:automatic-styles><office:body>"
            "<office:spreadsheet>" + "".join(body)
            + "</office:spreadsheet></office:body></office:document-content>")


def _ods_text(line: str) -> str:
    """Spazi multipli e tab come vuole ODF (altrimenti si perdono)."""
    out = escape(line).replace("\t", "<text:tab/>")
    return re.sub(r"  +", lambda m: " " + f'<text:s text:c="{len(m.group()) - 1}"/>', out)


def ods_formula(formula: str, sheet_names=()) -> str:
    """`=SUM(A1:A3)*2` → `of:=SUM([.A1:.A3])*2`; `'Dati'!B2` → `['Dati'.B2]`.

    Le stringhe fra virgolette restano com'erano; fuori, «,» diventa «;»
    (separatore degli argomenti in OpenFormula).
    """
    out = []
    for i, part in enumerate(re.split(r'("(?:[^"]|"")*")', formula[1:])):
        if i % 2:
            out.append(part)
            continue
        part = _SHEET_REF_RE.sub(_sheet_ref, part)
        # i riferimenti già tradotti stanno fra [ ]: si saltano
        pieces = re.split(r"(\[[^\]]*\])", part)
        for j, p in enumerate(pieces):
            if j % 2 == 0:
                p = _REF_RE.sub(lambda m: f"[.{m.group(1)}" + (f":.{m.group(2)}" if m.group(2)
                                                                 else "") + "]", p)
                p = p.replace(",", ";")
            pieces[j] = p
        out.append("".join(pieces))
    return "of:=" + "".join(out)


def _sheet_ref(m: re.Match) -> str:
    name = m.group(1).replace("''", "'") if m.group(1) is not None else m.group(2)
    sheet = "$'" + name.replace("'", "''") + "'"
    end = f":{sheet}.{m.group(4)}" if m.group(4) else ""
    return f"[{sheet}.{m.group(3)}{end}]"


def build(ext: str, sheets: list[dict], header: bool = True) -> bytes:
    if ext == ".xlsx":
        return build_xlsx(sheets, header)
    if ext == ".ods":
        return build_ods(sheets, header)
    raise SheetError(f"unsupported format {ext}: use .xlsx or .ods.")


# --------------------------------------------------------------- anteprima

def preview(sheets: list[dict]) -> str:
    """Testo a colonne per la conferma (lo vede l'utente, tradotto): ogni
    foglio con le prime righe."""
    out = []
    for sh in sheets:
        rows = sh["rows"]
        count = _("1 riga") if len(rows) == 1 else _("{n} righe").format(n=len(rows))
        out.append(f"[{sh['name']}]  ({count})")
        shown = rows[:MAX_PREVIEW_ROWS]
        n = max((len(r) for r in shown), default=0)
        cells = [[_short(v) for v in r] + [""] * (n - len(r)) for r in shown]
        widths = [max((len(r[i]) for r in cells), default=0) for i in range(n)]
        for r in cells:
            out.append(" | ".join(v.ljust(widths[i]) for i, v in enumerate(r)).rstrip())
        if len(rows) > len(shown):
            out.append("… " + _("altre {n} righe").format(n=len(rows) - len(shown)))
        out.append("")
    return "\n".join(out).rstrip() + "\n"


def _short(v) -> str:
    text = _num(v) if isinstance(v, (int, float)) else str(v)
    if isinstance(v, Money):
        text += f" {v.currency}"
    text = text.replace("\n", " ⏎ ")
    return text if len(text) <= MAX_PREVIEW_CELL else text[:MAX_PREVIEW_CELL - 1] + "…"
