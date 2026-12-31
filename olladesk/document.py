"""Documenti .pdf, .odt e .docx dal Markdown, per il tool write_document.

Il Markdown lo interpreta Qt (`QTextDocument.setMarkdown`, dialetto GitHub,
senza HTML). Il PDF lo disegna Qt stesso; .docx e .odt li costruisce questo
modulo percorrendo lo stesso documento (`_walk`), così i tre formati hanno la
stessa struttura. Lo scrittore ODF di Qt non si usa: una tabella subito dopo
un elenco finiva dentro l'elenco con l'XML malformato e LibreOffice la
scartava (prova del 2026-12-14).

Si copre ciò che un modello scrive di solito: titoli, paragrafi, grassetto,
corsivo, barrato, codice, link, elenchi puntati e numerati (anche annidati),
citazioni, blocchi di codice, righe orizzontali e tabelle.

Le immagini non si inseriscono: Qt le caricherebbe dai file locali e un
percorso scelto dal modello finirebbe dentro il documento. Al loro posto
resta il testo alternativo fra parentesi quadre.

Funziona anche fuori dal thread principale (i tool girano in un QThread):
QTextDocument e QPdfWriter non sono widget, ma serve una QGuiApplication.
"""

from __future__ import annotations

import io
import re
import zipfile
from dataclasses import dataclass, field
from xml.sax.saxutils import escape

from PySide6.QtCore import QBuffer, QByteArray, QCoreApplication, QIODevice, QMarginsF, Qt
from PySide6.QtGui import (QColor, QFont, QGuiApplication, QImage, QPageLayout, QPageSize,
                           QPainter, QPdfWriter, QTextCharFormat, QTextCursor, QTextDocument,
                           QTextFormat, QTextImageFormat, QTextLayout, QTextListFormat)

from .i18n import _

EXTS = (".pdf", ".odt", ".docx")

MAX_CHARS = 200_000          # Markdown accettato per un documento
MAX_MAIL = 2_000_000         # testo di una mail in PDF: due secondi
MAX_PREVIEW_LINES = 400      # righe del Markdown mostrate nella conferma

# caratteri che l'XML 1.0 non ammette (tranne tab, a capo e ritorno)
_BAD_XML_CHARS = dict.fromkeys([c for c in range(0x20) if c not in (0x09, 0x0A, 0x0D)]
                               + [0xFFFE, 0xFFFF])
_LINE_SEP, _PARA_SEP = chr(0x2028), chr(0x2029)   # a capo dentro un blocco di Qt
_NUMBERED = (QTextListFormat.Style.ListDecimal, QTextListFormat.Style.ListLowerAlpha,
             QTextListFormat.Style.ListUpperAlpha, QTextListFormat.Style.ListLowerRoman,
             QTextListFormat.Style.ListUpperRoman)
# una emoji con ciò che la compone (variante, colore della pelle, unioni), una
# bandiera o un tasto; quali siano davvero a colori lo dice il font
_SYM = "[\u203c-\u3299\U0001f000-\U0001faff]\ufe0f?[\U0001f3fb-\U0001f3ff]?"
_EMOJI_RE = re.compile("[\U0001f1e6-\U0001f1ff]{2}|[0-9#*]\ufe0f?\u20e3|"
                       f"{_SYM}(?:\u200d{_SYM})*")
_EMOJI_PX = 96               # lato dell'immagine di una emoji nel PDF
_MONO = "Liberation Mono"
_SANS = "Liberation Sans"


class DocumentError(ValueError):
    """Contenuto non valido: il messaggio va al modello."""


def parse(markdown, title: str = "", limit: int | None = MAX_CHARS) -> QTextDocument:
    """QTextDocument dal Markdown, senza HTML e senza immagini."""
    if not isinstance(markdown, str) or not markdown.strip():
        raise DocumentError("content must be the document text in Markdown, not empty.")
    if limit is not None and len(markdown) > limit:
        raise DocumentError(f"the document is too long ({len(markdown)} characters, at most "
                            f"{limit}).")
    if not isinstance(QCoreApplication.instance(), QGuiApplication):
        # con la sola QCoreApplication (o nessuna) Qt abortisce al primo font
        raise DocumentError("documents cannot be built here (no Qt application).")
    doc = QTextDocument()
    font = QFont()
    font.setPointSizeF(11)
    doc.setDefaultFont(font)
    feats = QTextDocument.MarkdownFeature
    doc.setMarkdown(markdown, feats.MarkdownDialectGitHub | feats.MarkdownNoHTML)
    _drop_images(doc)
    _fix_first_cells(doc)
    if title:
        doc.setMetaInformation(QTextDocument.MetaInformation.DocumentTitle, title)
    return doc


def _drop_images(doc: QTextDocument) -> None:
    """Sostituisce ogni immagine con «[testo alternativo]» prima che Qt la carichi."""
    found = []
    block = doc.begin()
    while block.isValid():
        it = block.begin()
        while not it.atEnd():
            frag = it.fragment()
            if frag.charFormat().isImageFormat():
                fmt = frag.charFormat().toImageFormat()
                alt = fmt.property(QTextFormat.Property.ImageAltText) or ""
                found.append((frag.position(), frag.length(), str(alt) or "image"))
            it += 1
        block = block.next()
    for pos, length, alt in reversed(found):
        cur = QTextCursor(doc)
        cur.setPosition(pos)
        cur.setPosition(pos + length, QTextCursor.MoveMode.KeepAnchor)
        cur.insertText(f"[{alt}]")


def _fix_first_cells(doc: QTextDocument) -> None:
    """Prima cella di una tabella che segue un blocco di codice: Qt vi mette
    davanti un paragrafo vuoto e perde il grassetto dell'intestazione."""
    block = doc.begin()
    while block.isValid():
        table = QTextCursor(block).currentTable()
        if table is not None and block.position() == table.firstPosition():
            cell = table.cellAt(0, 0)
            if not block.text() and block.next().position() <= cell.lastPosition():
                cur = QTextCursor(block)
                cur.deleteChar()
                block = doc.findBlock(table.firstPosition())
                cur = QTextCursor(block)
                fmt = cur.blockFormat()
                fmt.setTopMargin(0)
                fmt.setBottomMargin(0)
                cur.setBlockFormat(fmt)
                cur.movePosition(QTextCursor.MoveOperation.EndOfBlock,
                                 QTextCursor.MoveMode.KeepAnchor)
                bold = QTextCharFormat()
                bold.setFontWeight(QFont.Weight.Bold)
                cur.mergeCharFormat(bold)
        block = block.next()


def _wrap_code(doc: QTextDocument) -> None:
    """Righe di codice lunghe a capo: nel PDF uscivano dal foglio, tagliate."""
    block = doc.begin()
    while block.isValid():
        fmt = block.blockFormat()
        if fmt.nonBreakableLines():
            fmt.setNonBreakableLines(False)
            QTextCursor(block).setBlockFormat(fmt)
        block = block.next()


def _emoji_image(text: str) -> QImage | None:
    """La emoji disegnata, o None se il font che la disegna non è a colori."""
    font = QFont()
    font.setPixelSize(_EMOJI_PX * 3 // 4)
    layout = QTextLayout(text, font)
    layout.beginLayout()
    line = layout.createLine()
    layout.endLayout()
    if not any("emoji" in run.rawFont().familyName().lower() for run in layout.glyphRuns()):
        return None
    image = QImage(max(1, round(line.naturalTextWidth())), max(1, round(line.height())),
                   QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(QColor(0, 0, 0, 0))
    painter = QPainter(image)
    layout.draw(painter, line.position())
    painter.end()
    return image


def _draw_emoji(doc: QTextDocument) -> None:
    """Emoji a colori come immagini: QPdfWriter ne incorpora il font ma non i
    disegni, e nel PDF restava uno spazio vuoto."""
    images: dict[str, QImage | None] = {}
    found = []
    block = doc.begin()
    while block.isValid():
        # posizioni di Qt: unità UTF-16, due per le emoji fuori dal piano base
        text = block.text()
        for m in _EMOJI_RE.finditer(text):
            if m[0] not in images:
                images[m[0]] = _emoji_image(m[0])
            if images[m[0]] is not None:
                start = block.position() + len(text[:m.start()].encode("utf-16-le")) // 2
                found.append((start, len(m[0].encode("utf-16-le")) // 2, m[0]))
        block = block.next()
    for text, image in images.items():
        if image is not None:
            doc.addResource(QTextDocument.ResourceType.ImageResource, f"emoji:{text}", image)
    base = QFont(doc.defaultFont()).pointSizeF() * 96 / 72
    for pos, length, text in reversed(found):
        cur = QTextCursor(doc)
        cur.setPosition(pos)
        cur.setPosition(pos + length, QTextCursor.MoveMode.KeepAnchor)
        step = cur.charFormat().intProperty(QTextFormat.Property.FontSizeAdjustment)
        fmt = QTextImageFormat()
        fmt.setName(f"emoji:{text}")
        height = base * {1: 1.2, 2: 1.5, 3: 2.0}.get(step, 1.0) * 1.15
        fmt.setHeight(height)
        fmt.setWidth(height * images[text].width() / images[text].height())
        cur.insertImage(fmt)


_MARK_RE = re.compile(rb"%OllaDesk-mail ([0-9a-f]{64})\n")


def mail_pdf(subject: str, lines: list[str], text: str, note: str, mark: str) -> bytes:
    """Una mail in PDF (F7): il suo testo com'è, non come Markdown. `mark`,
    un'impronta della mail, resta in un commento del PDF: due PDF della stessa
    mail non sono uguali byte per byte, perché dentro c'è l'ora."""
    if not isinstance(QCoreApplication.instance(), QGuiApplication):
        raise DocumentError("documents cannot be built here (no Qt application).")
    doc = QTextDocument()
    font = QFont()
    font.setPointSizeF(11)
    if hasattr(font, "setFeature"):      # Qt 6.7: «fi» resta due lettere, così si cerca
        font.setFeature(QFont.Tag("liga"), 0)
    doc.setDefaultFont(font)
    doc.setMetaInformation(QTextDocument.MetaInformation.DocumentTitle, subject)
    plain, title, small = QTextCharFormat(), QTextCharFormat(), QTextCharFormat()
    title.setFontPointSize(15)
    title.setFontWeight(QFont.Weight.Bold)
    small.setFontPointSize(9)
    small.setForeground(QColor("#666666"))
    cur = QTextCursor(doc)
    cur.insertText(subject + "\n", title)
    cur.insertText("\n".join(lines) + "\n", plain)
    cur.insertText(note + "\n", small)
    # «[…]» in fondo: la casella ha già accorciato il testo
    cut = len(text) > MAX_MAIL or text.endswith("[…]")
    if cut:
        small.setForeground(QColor("#b00020"))
        cur.insertText(_("Attenzione: questa mail è troppo lunga e qui manca la fine. L'originale è nella "
                         "casella.") + "\n", small)
    cur.insertText("\n", small)
    cur.insertText(text[:MAX_MAIL] + ("\n[…]" if len(text) > MAX_MAIL else ""), plain)
    data = build_pdf(doc)
    # prima di «startxref»: le posizioni degli oggetti non cambiano
    head, key, tail = data.rpartition(b"startxref")
    return head + b"%OllaDesk-mail " + mark.encode("ascii") + b"\n" + key + tail


def mail_mark(tail: bytes) -> str:
    """L'impronta della mail nella fine di un PDF fatto da `mail_pdf`, o ""."""
    m = _MARK_RE.search(tail)
    return m[1].decode("ascii") if m else ""


def build_pdf(doc: QTextDocument) -> bytes:
    """Il PDF; `doc` cambia (a capo del codice, emoji) e poi non serve più."""
    _wrap_code(doc)
    _draw_emoji(doc)
    data = QByteArray()
    buf = QBuffer(data)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    writer = QPdfWriter(buf)
    writer.setPageLayout(QPageLayout(QPageSize(QPageSize.PageSizeId.A4),
                                     QPageLayout.Orientation.Portrait,
                                     # i 2 cm di margine li aggiunge print_()
                                     QMarginsF(0, 0, 0, 0), QPageLayout.Unit.Millimeter))
    writer.setCreator("OllaDesk")
    title = doc.metaInformation(QTextDocument.MetaInformation.DocumentTitle)
    if title:
        writer.setTitle(title)
    doc.print_(writer)
    del writer               # chiude il PDF
    buf.close()
    return bytes(data)


# ------------------------------------------------- struttura del documento

@dataclass
class _Run:
    text: str
    bold: bool = False
    italic: bool = False
    strike: bool = False
    mono: bool = False
    href: str = ""


@dataclass
class _Para:
    runs: list[_Run]
    heading: int = 0             # 1-6, 0 = paragrafo
    kind: str = ""               # "", "code", "quote", "hr"
    quote: int = 0               # livello della citazione
    list_id: int = 0             # 0 = fuori da un elenco
    numbered: bool = False
    level: int = 0               # livello dell'elenco, da 0
    align: str = ""              # "", "right", "center"


@dataclass
class _Table:
    rows: list[list[list[_Para]]] = field(default_factory=list)   # righe → celle → paragrafi


def _runs(block) -> list[_Run]:
    out = []
    it = block.begin()
    while not it.atEnd():
        frag = it.fragment()
        it += 1
        text = frag.text()
        if not text:
            continue
        cf = frag.charFormat()
        href = cf.anchorHref() if cf.isAnchor() else ""
        out.append(_Run(text.replace(_PARA_SEP, _LINE_SEP),
                        bold=cf.fontWeight() >= QFont.Weight.DemiBold,
                        italic=cf.fontItalic(), strike=cf.fontStrikeOut(),
                        mono=cf.fontFixedPitch() or "monospace" in (cf.fontFamilies() or []),
                        href=href if href.startswith(("http://", "https://", "mailto:")) else ""))
    return out


def _para(block, lists: dict[int, int], in_table: bool = False) -> _Para:
    bf = block.blockFormat()
    p = _Para(_runs(block))
    if not in_table:
        p.heading = min(bf.headingLevel(), 6)
    if bf.hasProperty(QTextFormat.Property.BlockCodeFence) or bf.nonBreakableLines():
        p.kind = "code"
    elif bf.hasProperty(QTextFormat.Property.BlockQuoteLevel):
        p.kind = "quote"
        p.quote = max(1, int(bf.property(QTextFormat.Property.BlockQuoteLevel) or 1))
    elif bf.hasProperty(QTextFormat.Property.BlockTrailingHorizontalRulerWidth):
        p.kind = "hr"
    tl = block.textList()
    if tl is not None:
        fmt = tl.format()
        key = tl.objectIndex()   # id() dei wrapper Python cambia a ogni chiamata
        lists.setdefault(key, len(lists) + 1)
        p.list_id = lists[key]
        p.numbered = fmt.style() in _NUMBERED
        p.level = max(0, min(8, fmt.indent() - 1))
    align = bf.alignment()
    if align & Qt.AlignmentFlag.AlignRight:
        p.align = "right"
    elif align & Qt.AlignmentFlag.AlignHCenter:
        p.align = "center"
    return p


def _walk(doc: QTextDocument) -> list[_Para | _Table]:
    """Blocchi del documento in ordine: paragrafi e tabelle."""
    out: list[_Para | _Table] = []
    lists: dict[int, int] = {}
    done_tables = set()
    block = doc.begin()
    while block.isValid():
        table = QTextCursor(block).currentTable()
        if table is None:
            out.append(_para(block, lists))
        elif table.firstPosition() not in done_tables:
            done_tables.add(table.firstPosition())
            t = _Table()
            for r in range(table.rows()):
                row = []
                for c in range(table.columns()):
                    cell = table.cellAt(r, c)
                    if cell.row() != r or cell.column() != c:
                        continue          # cella unita (il Markdown non ne produce)
                    paras = []
                    b = doc.findBlock(cell.firstPosition())
                    while b.isValid() and b.position() <= cell.lastPosition():
                        paras.append(_para(b, lists, in_table=True))
                        b = b.next()
                    row.append(paras)
                t.rows.append(row)
            out.append(t)
        block = block.next()
    return out


def _x(text: str) -> str:
    return escape(text.translate(_BAD_XML_CHARS))


def _attr(text: str) -> str:
    return _x(text).replace('"', "&quot;")


def _zip(files: list[tuple[str, str | bytes]], stored_first: str = "") -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files:
            if name == stored_first:
                z.writestr(zipfile.ZipInfo(name), data, compress_type=zipfile.ZIP_STORED)
            else:
                z.writestr(name, data)
    return buf.getvalue()


# ------------------------------------------------------------------ .docx

_W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
_R = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_INDENT = 720                # twip per livello (mezzo pollice)
_TEXT_WIDTH = 11906 - 2 * 1134   # larghezza utile di una pagina A4, in twip


class _Docx:
    def __init__(self, blocks: list[_Para | _Table], title: str):
        self.blocks = blocks
        self.title = title
        self.links: list[str] = []
        self.lists: dict[int, bool] = {}       # numId → numerato

    def runs(self, runs: list[_Run]) -> str:
        out = []
        for r in runs:
            props = []
            if r.bold:
                props.append("<w:b/>")
            if r.italic:
                props.append("<w:i/>")
            if r.strike:
                props.append("<w:strike/>")
            if r.mono:
                props.append(f'<w:rFonts w:ascii="{_MONO}" w:hAnsi="{_MONO}" w:cs="{_MONO}"/>')
            if r.href:
                props.append('<w:rStyle w:val="Hyperlink"/>')
            rpr = f"<w:rPr>{''.join(props)}</w:rPr>" if props else ""
            pieces = []
            for n, line in enumerate(r.text.split(_LINE_SEP)):
                if n:
                    pieces.append("<w:br/>")
                if line:
                    pieces.append(f'<w:t xml:space="preserve">{_x(line)}</w:t>')
            run = f"<w:r>{rpr}{''.join(pieces)}</w:r>"
            if r.href:
                self.links.append(r.href)
                run = f'<w:hyperlink r:id="rIdLink{len(self.links)}">{run}</w:hyperlink>'
            out.append(run)
        return "".join(out)

    def paragraph(self, p: _Para) -> str:
        ppr = []
        if p.heading:
            ppr.append(f'<w:pStyle w:val="Heading{p.heading}"/>')
        elif p.kind == "code":
            ppr.append('<w:pStyle w:val="Code"/>')
        elif p.kind == "quote":
            ppr.append('<w:pStyle w:val="Quote"/>')
            ppr.append(f'<w:ind w:left="{_INDENT * p.quote}"/>')
        if p.list_id:
            self.lists.setdefault(p.list_id, p.numbered)
            ppr.append(f'<w:numPr><w:ilvl w:val="{p.level}"/>'
                       f'<w:numId w:val="{p.list_id}"/></w:numPr>')
        if p.align:
            ppr.append(f'<w:jc w:val="{p.align}"/>')
        if p.kind == "hr":
            ppr.append('<w:pBdr><w:bottom w:val="single" w:sz="6" w:space="1" '
                       'w:color="999999"/></w:pBdr>')
        pp = f"<w:pPr>{''.join(ppr)}</w:pPr>" if ppr else ""
        return f"<w:p>{pp}{self.runs(p.runs)}</w:p>"

    def table(self, t: _Table) -> str:
        cols = max([len(r) for r in t.rows] + [1])
        # senza larghezze esplicite LibreOffice stringe le colonne oltre la prima
        width = _TEXT_WIDTH // cols
        rows = []
        for n, row in enumerate(t.rows):
            cells = "".join(
                f'<w:tc><w:tcPr><w:tcW w:w="{width}" w:type="dxa"/></w:tcPr>'
                f"{''.join(self.paragraph(p) for p in cell) or '<w:p/>'}</w:tc>"
                for cell in row)
            header = "<w:trPr><w:tblHeader/></w:trPr>" if n == 0 else ""
            rows.append(f"<w:tr>{header}{cells}</w:tr>")
        border = '<w:{0} w:val="single" w:sz="4" w:space="0" w:color="999999"/>'
        borders = "".join(border.format(s) for s in
                          ("top", "left", "bottom", "right", "insideH", "insideV"))
        grid = f'<w:gridCol w:w="{width}"/>' * cols
        return (f'<w:tbl><w:tblPr><w:tblW w:w="{width * cols}" w:type="dxa"/>'
                f'<w:tblBorders>{borders}</w:tblBorders><w:tblLayout w:type="fixed"/>'
                f'<w:tblCellMar><w:left w:w="80" w:type="dxa"/>'
                f'<w:right w:w="80" w:type="dxa"/></w:tblCellMar></w:tblPr>'
                f"<w:tblGrid>{grid}</w:tblGrid>{''.join(rows)}</w:tbl><w:p/>")

    def build(self) -> bytes:
        body = "".join(self.table(b) if isinstance(b, _Table) else self.paragraph(b)
                       for b in self.blocks)
        document = (f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                    f"<w:document {_W} {_R}><w:body>{body}"
                    '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
                    '<w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="1134" '
                    'w:header="708" w:footer="708" w:gutter="0"/></w:sectPr>'
                    "</w:body></w:document>")
        rels = "".join(
            f'<Relationship Id="rIdLink{n}" Type="{_REL}/hyperlink" '
            f'Target="{_attr(href)}" TargetMode="External"/>'
            for n, href in enumerate(self.links, 1))
        doc_rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/'
                    'relationships">'
                    f'<Relationship Id="rIdStyles" Type="{_REL}/styles" Target="styles.xml"/>'
                    f'<Relationship Id="rIdNum" Type="{_REL}/numbering" Target="numbering.xml"/>'
                    f"{rels}</Relationships>")
        return _zip([("[Content_Types].xml", _CONTENT_TYPES), ("_rels/.rels", _ROOT_RELS),
                     ("docProps/core.xml", _core(self.title)), ("word/document.xml", document),
                     ("word/_rels/document.xml.rels", doc_rels), ("word/styles.xml", _STYLES),
                     ("word/numbering.xml", self.numbering())])

    def numbering(self) -> str:
        def levels(numbered: bool) -> str:
            out = []
            for lvl in range(9):
                if numbered:
                    fmt, text = ("decimal", "lowerLetter", "lowerRoman")[lvl % 3], f"%{lvl + 1}."
                else:
                    fmt, text = "bullet", ("•", "◦", "▪")[lvl % 3]
                out.append(f'<w:lvl w:ilvl="{lvl}"><w:start w:val="1"/><w:numFmt w:val="{fmt}"/>'
                           f'<w:lvlText w:val="{text}"/><w:lvlJc w:val="left"/><w:pPr>'
                           f'<w:ind w:left="{_INDENT * (lvl + 1)}" w:hanging="360"/></w:pPr></w:lvl>')
            return "".join(out)
        nums = "".join(
            f'<w:num w:numId="{num_id}"><w:abstractNumId w:val="{1 if numbered else 0}"/>'
            + ('<w:lvlOverride w:ilvl="0"><w:startOverride w:val="1"/></w:lvlOverride>'
               if numbered else "") + "</w:num>"
            for num_id, numbered in sorted(self.lists.items()))
        return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                f"<w:numbering {_W}>"
                f'<w:abstractNum w:abstractNumId="0"><w:multiLevelType w:val="hybridMultilevel"/>'
                f"{levels(False)}</w:abstractNum>"
                f'<w:abstractNum w:abstractNumId="1"><w:multiLevelType w:val="hybridMultilevel"/>'
                f"{levels(True)}</w:abstractNum>{nums}</w:numbering>")


def _core(title: str) -> str:
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/'
            'metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/">'
            f"<dc:title>{_x(title)}</dc:title><dc:creator>OllaDesk</dc:creator>"
            "</cp:coreProperties>")


_CONTENT_TYPES = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.'
    'relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/>'
    '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-'
    'officedocument.wordprocessingml.document.main+xml"/>'
    '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-'
    'officedocument.wordprocessingml.styles+xml"/>'
    '<Override PartName="/word/numbering.xml" ContentType="application/vnd.openxmlformats-'
    'officedocument.wordprocessingml.numbering+xml"/>'
    '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-'
    'package.core-properties+xml"/>'
    "</Types>")

_ROOT_RELS = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    f'<Relationship Id="rId1" Type="{_REL}/officeDocument" Target="word/document.xml"/>'
    '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/'
    'relationships/metadata/core-properties" Target="docProps/core.xml"/>'
    "</Relationships>")

_HEADING_PT = {1: 18, 2: 15, 3: 13, 4: 12, 5: 11, 6: 11}

_STYLES = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
    f"<w:styles {_W}>"
    f'<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="{_SANS}" w:hAnsi="{_SANS}" '
    f'w:cs="{_SANS}"/><w:sz w:val="22"/></w:rPr></w:rPrDefault>'
    '<w:pPrDefault><w:pPr><w:spacing w:after="120" w:line="276" w:lineRule="auto"/>'
    "</w:pPr></w:pPrDefault></w:docDefaults>"
    '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/>'
    "<w:qFormat/></w:style>"
    + "".join(
        f'<w:style w:type="paragraph" w:styleId="Heading{n}"><w:name w:val="heading {n}"/>'
        f'<w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:qFormat/>'
        f'<w:pPr><w:keepNext/><w:spacing w:before="240" w:after="120"/>'
        f'<w:outlineLvl w:val="{n - 1}"/></w:pPr>'
        f'<w:rPr><w:b/><w:sz w:val="{pt * 2}"/></w:rPr></w:style>'
        for n, pt in _HEADING_PT.items())
    + '<w:style w:type="paragraph" w:styleId="Code"><w:name w:val="Code"/>'
    '<w:basedOn w:val="Normal"/><w:pPr><w:spacing w:after="0"/>'
    '<w:shd w:val="clear" w:color="auto" w:fill="F2F2F2"/></w:pPr>'
    f'<w:rPr><w:rFonts w:ascii="{_MONO}" w:hAnsi="{_MONO}" w:cs="{_MONO}"/>'
    '<w:sz w:val="20"/></w:rPr></w:style>'
    '<w:style w:type="paragraph" w:styleId="Quote"><w:name w:val="Quote"/>'
    '<w:basedOn w:val="Normal"/><w:rPr><w:i/><w:color w:val="555555"/></w:rPr></w:style>'
    '<w:style w:type="character" w:styleId="Hyperlink"><w:name w:val="Hyperlink"/>'
    '<w:rPr><w:color w:val="0563C1"/><w:u w:val="single"/></w:rPr></w:style>'
    "</w:styles>")


# ------------------------------------------------------------------- .odt

_ODF_NS = (
    'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
    'xmlns:style="urn:oasis:names:tc:opendocument:xmlns:style:1.0" '
    'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" '
    'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" '
    'xmlns:fo="urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0" '
    'xmlns:xlink="http://www.w3.org/1999/xlink" '
    'xmlns:dc="http://purl.org/dc/elements/1.1/" '
    'xmlns:meta="urn:oasis:names:tc:opendocument:xmlns:meta:1.0" '
    'office:version="1.3"')


class _Odt:
    def __init__(self, blocks: list[_Para | _Table], title: str):
        self.blocks = blocks
        self.title = title
        self.text_styles: dict[tuple, str] = {}   # (bold, italic, strike, mono) → nome
        self.para_styles: dict[tuple, str] = {}   # (stile, allineamento, rientro) → nome
        self.tables = 0

    def text_style(self, r: _Run) -> str:
        key = (r.bold, r.italic, r.strike, r.mono)
        if not any(key):
            return ""
        if key not in self.text_styles:
            self.text_styles[key] = f"T{len(self.text_styles) + 1}"
        return self.text_styles[key]

    def para_style(self, base: str, align: str = "", indent: int = 0) -> str:
        if not align and not indent:
            return base
        key = (base, align, indent)
        if key not in self.para_styles:
            self.para_styles[key] = f"P{len(self.para_styles) + 1}"
        return self.para_styles[key]

    @staticmethod
    def spaces(text: str) -> str:
        """Testo con spazi multipli e tabulazioni come in ODF."""
        out, run = [], 0
        for ch in text:
            if ch == " ":
                run += 1
                continue
            if run:
                out.append(" " + (f'<text:s text:c="{run - 1}"/>' if run > 1 else ""))
                run = 0
            out.append("<text:tab/>" if ch == "\t" else _x(ch))
        if run:
            out.append(" " + (f'<text:s text:c="{run - 1}"/>' if run > 1 else ""))
        return "".join(out)

    def runs(self, runs: list[_Run]) -> str:
        out = []
        for r in runs:
            text = "<text:line-break/>".join(self.spaces(s) for s in r.text.split(_LINE_SEP))
            name = self.text_style(r)
            if name:
                text = f'<text:span text:style-name="{name}">{text}</text:span>'
            if r.href:
                text = (f'<text:a xlink:type="simple" xlink:href="{_attr(r.href)}">'
                        f"{text}</text:a>")
            out.append(text)
        return "".join(out)

    def paragraph(self, p: _Para) -> str:
        body = self.runs(p.runs)
        if p.heading:
            name = self.para_style(f"Heading_20_{p.heading}", p.align)
            return (f'<text:h text:style-name="{name}" text:outline-level="{p.heading}">'
                    f"{body}</text:h>")
        base = {"code": "Code", "quote": "Quote", "hr": "Rule"}.get(p.kind, "Standard")
        name = self.para_style(base, p.align, p.quote if p.kind == "quote" else 0)
        return f'<text:p text:style-name="{name}">{body}</text:p>'

    def table(self, t: _Table) -> str:
        self.tables += 1
        cols = max([len(r) for r in t.rows] + [1])
        rows = []
        for row in t.rows:
            cells = "".join(
                '<table:table-cell table:style-name="Cell" office:value-type="string">'
                f"{''.join(self.paragraph(p) for p in cell) or '<text:p/>'}</table:table-cell>"
                for cell in row)
            missing = '<table:table-cell table:style-name="Cell"/>' * (cols - len(row))
            rows.append(f"<table:table-row>{cells}{missing}</table:table-row>")
        return (f'<table:table table:name="Table{self.tables}" table:style-name="Tab">'
                f'<table:table-column table:number-columns-repeated="{cols}"/>'
                f"{''.join(rows)}</table:table>")

    def lists(self, items: list[_Para]) -> str:
        """Un elenco (anche annidato) dai suoi paragrafi consecutivi. Quelli
        senza elenco (codice, citazioni) stanno dentro la voce che li precede."""
        def start(p: _Para) -> str:
            return f'<text:list text:style-name="{"LN" if p.numbered else "LB"}">'

        out = [start(items[0])]
        depth = 0
        for n, p in enumerate(items):
            if not p.list_id:
                out.append(self.paragraph(p))
                continue
            level = min(p.level, depth + 1) if n else 0
            if n:
                if level > depth:
                    out.append(start(p))
                else:
                    out.append("</text:list-item>")
                    for _ in range(depth - level):
                        out.append("</text:list></text:list-item>")
            out.append("<text:list-item>" + self.paragraph(p))
            depth = level
        out.append("</text:list-item>")
        for _ in range(depth):
            out.append("</text:list></text:list-item>")
        out.append("</text:list>")
        return "".join(out)

    def _in_list(self, j: int, list_id: int) -> bool:
        """Il blocco `j` fa parte dell'elenco `list_id` cominciato prima?
        Anche un paragrafo fuori elenco, se poi l'elenco continua: chiuderlo
        lì faceva ricominciare i numeri da 1."""
        outside = False
        for b in self.blocks[j:]:
            if not isinstance(b, _Para) or b.heading or b.kind == "hr":
                return False
            if b.list_id == list_id:
                return True
            if not b.list_id:
                outside = True
            elif b.level == 0:
                return False         # un altro elenco
            elif not outside:
                return True
        return False

    def body(self) -> str:
        out, i = [], 0
        while i < len(self.blocks):
            b = self.blocks[i]
            if isinstance(b, _Table):
                out.append(self.table(b))
            elif b.list_id:
                j = i
                while self._in_list(j, b.list_id):
                    j += 1
                out.append(self.lists(self.blocks[i:j]))
                i = j
                continue
            else:
                out.append(self.paragraph(b))
            i += 1
        return "".join(out)

    def automatic(self) -> str:
        out = []
        for (bold, italic, strike, mono), name in self.text_styles.items():
            props = []
            if bold:
                props.append('fo:font-weight="bold"')
            if italic:
                props.append('fo:font-style="italic"')
            if strike:
                props.append('style:text-line-through-style="solid"')
            if mono:
                props.append(f'style:font-name="{_MONO}"')
            out.append(f'<style:style style:name="{name}" style:family="text">'
                       f"<style:text-properties {' '.join(props)}/></style:style>")
        for (base, align, indent), name in self.para_styles.items():
            props = []
            if align:
                props.append(f'fo:text-align="{"end" if align == "right" else "center"}"')
            if indent:
                props.append(f'fo:margin-left="{indent}cm"')
            out.append(f'<style:style style:name="{name}" style:family="paragraph" '
                       f'style:parent-style-name="{base}">'
                       f"<style:paragraph-properties {' '.join(props)}/></style:style>")
        return "".join(out)

    def build(self) -> bytes:
        body = self.body()
        content = ('<?xml version="1.0" encoding="UTF-8"?>\n'
                   f"<office:document-content {_ODF_NS}>"
                   f"<office:font-face-decls>{_FONT_DECLS}</office:font-face-decls>"
                   f"<office:automatic-styles>{_TABLE_STYLES}{self.automatic()}"
                   "</office:automatic-styles>"
                   f"<office:body><office:text>{body}</office:text></office:body>"
                   "</office:document-content>")
        meta = ('<?xml version="1.0" encoding="UTF-8"?>\n'
                f"<office:document-meta {_ODF_NS}><office:meta>"
                f"<dc:title>{_x(self.title)}</dc:title>"
                "<meta:generator>OllaDesk</meta:generator></office:meta>"
                "</office:document-meta>")
        manifest = ('<?xml version="1.0" encoding="UTF-8"?>\n'
                    '<manifest:manifest xmlns:manifest="urn:oasis:names:tc:opendocument:'
                    'xmlns:manifest:1.0" manifest:version="1.3">'
                    '<manifest:file-entry manifest:full-path="/" manifest:version="1.3" '
                    'manifest:media-type="application/vnd.oasis.opendocument.text"/>'
                    + "".join(f'<manifest:file-entry manifest:full-path="{n}" '
                              'manifest:media-type="text/xml"/>'
                              for n in ("content.xml", "styles.xml", "meta.xml"))
                    + "</manifest:manifest>")
        return _zip([("mimetype", "application/vnd.oasis.opendocument.text"),
                     ("META-INF/manifest.xml", manifest), ("content.xml", content),
                     ("styles.xml", _ODT_STYLES), ("meta.xml", meta)],
                    stored_first="mimetype")


_FONT_DECLS = (f'<style:font-face style:name="{_SANS}" svg:font-family="&apos;{_SANS}&apos;" '
               'xmlns:svg="urn:oasis:names:tc:opendocument:xmlns:svg-compatible:1.0"/>'
               f'<style:font-face style:name="{_MONO}" svg:font-family="&apos;{_MONO}&apos;" '
               'style:font-pitch="fixed" '
               'xmlns:svg="urn:oasis:names:tc:opendocument:xmlns:svg-compatible:1.0"/>')

_TABLE_STYLES = (
    '<style:style style:name="Tab" style:family="table">'
    '<style:table-properties style:width="17cm" table:align="left"/></style:style>'
    '<style:style style:name="Cell" style:family="table-cell">'
    '<style:table-cell-properties fo:padding="0.1cm" fo:border="0.5pt solid #999999"/>'
    "</style:style>")


def _odt_list_style(name: str, numbered: bool) -> str:
    levels = []
    for lvl in range(1, 11):
        indent = f"{0.6 * lvl:.1f}cm"
        props = ('<style:list-level-properties text:list-level-position-and-space-mode='
                 '"label-alignment"><style:list-level-label-alignment text:label-followed-by='
                 f'"listtab" fo:text-indent="-0.5cm" fo:margin-left="{indent}"/>'
                 "</style:list-level-properties>")
        if numbered:
            fmt = ("1", "a", "i")[(lvl - 1) % 3]
            levels.append(f'<text:list-level-style-number text:level="{lvl}" '
                          f'style:num-suffix="." style:num-format="{fmt}">{props}'
                          "</text:list-level-style-number>")
        else:
            bullet = ("•", "◦", "▪")[(lvl - 1) % 3]
            levels.append(f'<text:list-level-style-bullet text:level="{lvl}" '
                          f'text:bullet-char="{bullet}">{props}</text:list-level-style-bullet>')
    return f'<text:list-style style:name="{name}">{"".join(levels)}</text:list-style>'


_ODT_STYLES = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    f"<office:document-styles {_ODF_NS}>"
    f"<office:font-face-decls>{_FONT_DECLS}</office:font-face-decls>"
    "<office:styles>"
    '<style:default-style style:family="paragraph">'
    f'<style:text-properties style:font-name="{_SANS}" fo:font-size="11pt"/></style:default-style>'
    '<style:style style:name="Standard" style:family="paragraph">'
    '<style:paragraph-properties fo:margin-bottom="0.2cm"/></style:style>'
    + "".join(
        f'<style:style style:name="Heading_20_{n}" style:display-name="Heading {n}" '
        f'style:family="paragraph" style:parent-style-name="Standard" '
        f'style:default-outline-level="{n}">'
        '<style:paragraph-properties fo:margin-top="0.4cm" fo:margin-bottom="0.2cm" '
        'fo:keep-with-next="always"/>'
        f'<style:text-properties fo:font-size="{pt}pt" fo:font-weight="bold"/></style:style>'
        for n, pt in _HEADING_PT.items())
    + '<style:style style:name="Code" style:family="paragraph" '
    'style:parent-style-name="Standard"><style:paragraph-properties fo:margin-bottom="0cm" '
    'fo:background-color="#f2f2f2"/>'
    f'<style:text-properties style:font-name="{_MONO}" fo:font-size="10pt"/></style:style>'
    '<style:style style:name="Quote" style:family="paragraph" '
    'style:parent-style-name="Standard"><style:paragraph-properties fo:margin-left="1cm"/>'
    '<style:text-properties fo:font-style="italic" fo:color="#555555"/></style:style>'
    '<style:style style:name="Rule" style:family="paragraph" '
    'style:parent-style-name="Standard"><style:paragraph-properties '
    'fo:border-bottom="0.5pt solid #999999" fo:padding-bottom="0.1cm"/></style:style>'
    + _odt_list_style("LB", False) + _odt_list_style("LN", True)
    + "</office:styles>"
    '<office:automatic-styles><style:page-layout style:name="pm1">'
    '<style:page-layout-properties fo:page-width="21cm" fo:page-height="29.7cm" '
    'fo:margin-top="2cm" fo:margin-bottom="2cm" fo:margin-left="2cm" fo:margin-right="2cm"/>'
    "</style:page-layout></office:automatic-styles>"
    '<office:master-styles><style:master-page style:name="Standard" '
    'style:page-layout-name="pm1"/></office:master-styles>'
    "</office:document-styles>")


# ---------------------------------------------------------------- comuni

def build(ext: str, markdown, title: str = "", limit: int | None = MAX_CHARS) -> bytes:
    """Il file. `limit`: caratteri accettati (None = quanti sono)."""
    doc = parse(markdown, title, limit)
    if ext == ".pdf":
        return build_pdf(doc)
    if ext == ".docx":
        return _Docx(_walk(doc), title).build()
    if ext == ".odt":
        return _Odt(_walk(doc), title).build()
    raise DocumentError(f"unsupported document type {ext}.")


def preview(markdown: str) -> str:
    """Il Markdown per la conferma, accorciato se è molto lungo."""
    lines = markdown.splitlines()
    if len(lines) <= MAX_PREVIEW_LINES:
        return markdown.rstrip("\n") + "\n"
    return "\n".join(lines[:MAX_PREVIEW_LINES]) + "\n…\n"
