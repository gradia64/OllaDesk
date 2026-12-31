"""Esportare una conversazione in un file: .md, .pdf, .docx o .odt.

Il testo è quello salvato, senza passare da un modello. Si compone un unico
Markdown (`chat_markdown`): per il .md si scrive così com'è, per gli altri lo
trasforma `document.build`, lo stesso di write_document.

Ragionamento e strumenti usati restano fuori se non li si chiede: possono
contenere pezzi di mail e di file che nella risposta non si leggono.
Degli allegati e delle immagini resta il nome, mai il percorso.
"""

from __future__ import annotations

import copy
import re
import time
from pathlib import Path

from PySide6.QtCore import QIODevice, QSaveFile, QThread, Signal

from . import document, mail_jobs, tools, web_search
from .i18n import _

FORMATS = ((".md", "Markdown"), (".pdf", "PDF"), (".docx", "Word (DOCX)"),
           (".odt", "OpenDocument (ODT)"))
EXTS = tuple(ext for ext, _name in FORMATS)
MAX_NAME = 80                # caratteri del titolo nel nome proposto

_FENCE_RE = re.compile(r"^(\s*)(`{3,}|~{3,})(.*)$")
_SPECIAL_RE = re.compile(r"([\\`*_\[\]<>#|~])")


def _escape(text: object) -> str:
    """Testo su una riga, senza che il Markdown ne interpreti i segni."""
    return _SPECIAL_RE.sub(r"\\\1", " ".join(str(text or "").split()))


def _body(text: object) -> str:
    """Testo di un messaggio, pronto per stare insieme agli altri.

    Un blocco di codice rimasto aperto (risposta fermata a metà) si chiude, o
    si mangerebbe il resto della conversazione. Gli a capo semplici diventano
    a capo del Markdown (due spazi in fondo), come si vedono nella chat.
    """
    lines = str(text or "").replace("\x00", "\ufffd").strip("\n").splitlines()
    out: list[str] = []
    fence = indent = ""
    for i, line in enumerate(lines):
        m = _FENCE_RE.match(line)
        if fence:
            if m and m[2][0] == fence[0] and len(m[2]) >= len(fence) and not m[3].strip():
                fence = ""
            out.append(line)
            continue
        if m and not (m[2][0] == "`" and "`" in m[3]):
            indent, fence = m[1], m[2]
            out.append(line)
            continue
        soft = line.strip() and line.lstrip()[0] != "|" and i + 1 < len(lines) and lines[i + 1].strip()
        out.append(line.rstrip() + "  " if soft else line)
    if fence:
        out.append(indent + fence)
    return "\n".join(out)


def _quote(text: str) -> str:
    return "\n".join(("> " + ln).rstrip(" ") if not ln.strip() else "> " + ln
                     for ln in text.splitlines())


def _code(text: str) -> str:
    """Blocco di codice, con più apici di quanti ne contenga il testo."""
    longest = max((len(r) for r in re.findall(r"`+", text)), default=0)
    fence = "`" * max(3, longest + 1)
    return f"{fence}\n{text}\n{fence}"


def _when(ts: object) -> str:
    try:
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(float(ts))) if ts else ""
    except (OverflowError, OSError, TypeError, ValueError):
        return ""


def _question(m: dict) -> list[str]:
    out = [_body(m.get("display", m.get("content", "")))]
    names = m.get("attachments")
    if isinstance(names, list) and names:
        out.append(_("Allegati: {names}").format(names=", ".join(map(_escape, names))))
    return out


def _answer(m: dict, sources: list[dict], thinking: bool, with_tools: bool) -> list[str]:
    out = []
    if thinking and m.get("thinking"):
        out += [f"**{_('Pensiero')}**", _quote(_body(m["thinking"]))]
    calls = tools.calls_view(m.get("tool_rounds")) if with_tools else []
    if calls:
        out += ["**" + _("Strumenti usati ({n})").format(n=len(calls)) + "**",
                _code(tools.calls_text(calls))]
    out.append(_body(m.get("content", "")))
    job = mail_jobs.report_view(m.get("mail_job"))
    if job:
        out.append("  \n".join(_escape(ln) for ln in job["text"].splitlines()))
        if with_tools and job["rows"]:       # nella chat sono in un blocco chiuso
            out += [_("Mail da ricontrollare ({n})").format(n=len(job["rows"])),
                    "\n".join("- " + _escape(r) for r in job["rows"])]
    if isinstance(m.get("notice"), str):
        out.append(_escape(m["notice"]))
    if sources:
        # l'indirizzo fra <>: può contenere parentesi
        out += [f"**{_('Fonti')}**", "\n".join(
            f"{i}. [{_escape(s.get('title') or s['url'])}](<{s['url']}>)"
            for i, s in enumerate(sources, 1))]
    return out


def chat_markdown(chat: dict, thinking: bool = False, with_tools: bool = False) -> str:
    """La conversazione in Markdown: titolo, data, modello e messaggi in ordine."""
    messages = chat.get("messages") or []
    head = [f"# {_escape(chat.get('title')) or _('Conversazione')}"]
    info = []
    first = next((w for m in messages if (w := _when(m.get("ts")))), "")
    if first:
        info.append(_("Data: {date}").format(date=first))
    if chat.get("model"):
        # la chat ricorda solo l'ultimo: può essere cambiato lungo la strada
        info.append(_("Ultimo modello usato: {model}").format(model=_escape(chat["model"])))
    if info:
        head.append("  \n".join(info))
    blocks = head
    for i, m in enumerate(messages):
        if m.get("role") == "user":
            who, parts = _("Domanda"), _question(m)
        elif m.get("role") == "assistant":
            who = _("Risposta")
            parts = _answer(m, web_search.answer_sources(messages, i), thinking, with_tools)
        else:
            continue
        when = _when(m.get("ts"))
        blocks += ["---", f"## {who}" + (f" · {when}" if when else "")]
        blocks += [p for p in parts if p.strip()]
    return "\n\n".join(blocks) + "\n"


def build(chat: dict, ext: str, thinking: bool = False, with_tools: bool = False) -> bytes:
    """Il contenuto del file. DocumentError se non si può costruire."""
    text = chat_markdown(chat, thinking, with_tools)
    if ext == ".md":
        return text.encode("utf-8", "replace")
    title = " ".join(str(chat.get("title") or "").split())
    # il tetto di write_document è per il modello: qui il testo c'è già
    return document.build(ext, text, title, limit=None)


def file_name(title: object, ext: str) -> str:
    """Nome proposto: il titolo, senza i caratteri che un file system rifiuta
    (anche quelli di Windows: il file può finire su una chiavetta)."""
    name = re.sub(r'[\x00-\x1f\x7f/\\:*?"<>|]+', " ", str(title or ""))
    name = " ".join(name.split())[:MAX_NAME].strip(" .…")
    return (name or _("Conversazione")) + ext


def target_path(chosen: str, ext: str) -> tuple[Path, str]:
    """Percorso e formato dal nome scelto nella finestra di salvataggio:
    un'estensione conosciuta scritta a mano vince sul formato scelto prima."""
    path = Path(chosen)
    if path.suffix.lower() in EXTS:
        return path, path.suffix.lower()
    return path.with_name(path.name + ext), ext


def write(path: Path, data: bytes) -> str:
    """Scrive il file; "" o il motivo dell'errore. Se non riesce, quello che
    c'era prima resta intero."""
    f = QSaveFile(str(path))
    if not f.open(QIODevice.OpenModeFlag.WriteOnly):
        return f.errorString()
    if f.write(data) != len(data):
        error = f.errorString()
        f.cancelWriting()
        f.commit()
        return error
    return "" if f.commit() else f.errorString()


class ExportWorker(QThread):
    """Costruisce e scrive il file: una chat lunga in PDF prende secondi."""

    done = Signal(str, str)      # percorso, errore ("" = riuscito)

    def __init__(self, chat: dict, path: Path, ext: str, thinking: bool, with_tools: bool,
                 parent=None):
        super().__init__(parent)
        # copia: intanto nella chat può arrivare un messaggio nuovo
        self._args = (copy.deepcopy(chat), ext, thinking, with_tools)
        self._path = path

    def stop(self) -> None:
        """Niente da interrompere: il file si scrive tutto o per niente."""

    def run(self) -> None:
        try:
            error = write(self._path, build(*self._args))
        except Exception as e:        # una chat modificata a mano può avere di tutto
            error = f"{type(e).__name__}: {e}"
        self.done.emit(str(self._path), error)
