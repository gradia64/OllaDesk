"""Posta via IMAP, per i tool della posta (`mail_tools`).

Solo libreria standard. Il modello cerca e legge i messaggi dell'account
configurato; non può inviare, spostare né cancellare.

Sola lettura davvero, non per convenzione:
- i comandi passano da `_Session._cmd`, che accetta solo quelli di lettura
  (`ALLOWED_COMMANDS`): niente STORE, COPY, MOVE, EXPUNGE, APPEND, CREATE…;
- le cartelle si aprono con EXAMINE (``select(readonly=True)``);
- i messaggi si scaricano con BODY.PEEK: non diventano «letti»;
- non c'è codice SMTP: nulla parte da qui.

Due sole scritture, fuori da `_cmd` e sempre dopo la conferma
dell'utente: il flag ``\\Seen`` di un messaggio (`mark_seen`, 0.7) e una
bozza nella cartella Bozze (`save_draft`, 0.8), con APPEND e il flag
``\\Draft``. La bozza resta nella casella: la invia l'utente, se vuole, dal
suo programma di posta.

Gmail (capacità ``X-GM-EXT-1``): la ricerca usa la sua sintassi
(``X-GM-RAW``), la cartella predefinita è quella con l'attributo ``\\All``
(«Tutti i messaggi», il nome cambia con la lingua) e ogni risultato porta
le sue etichette (``X-GM-LABELS``). Nel prototipo, senza questo, il modello
cercava le etichette una per una e finiva i giri senza rispondere.

Il testo delle mail è scritto da terzi: chi lo usa (mail_tools) lo passa al
modello come dato non fidato. Qui si tolgono i caratteri invisibili e di
controllo, che potrebbero nascondere testo a chi legge la risposta.
"""
from __future__ import annotations

import base64
import datetime as dt
import email
import email.policy
import hashlib
import html
import imaplib
import mimetypes
import re
import socket
import ssl
import threading
import time
from dataclasses import dataclass, field
from email.header import decode_header, make_header
from email.headerregistry import Address
from email.errors import HeaderParseError
from email.message import EmailMessage
from email.utils import formatdate, getaddresses, make_msgid, parsedate_to_datetime

from .i18n import _

TIMEOUT = 30                  # secondi di silenzio del server, poi si rinuncia
MAX_COMMAND_SECONDS = 120     # e in tutto per un comando: un server che manda un
                              # byte ogni tanto non farebbe mai scattare TIMEOUT
MAX_LITERAL = 30_000_000      # byte di un blocco del server, qualunque dimensione dichiari
MAX_HTML = 1_000_000          # caratteri di HTML convertiti in testo
MAX_FETCHED = 300             # mail scaricate da una ricerca che ne lascia fuori di già trattate
MAX_RESULTS = 50              # risultati di una ricerca
SNIPPET_CHARS = 130           # anteprima del testo in una ricerca
FETCH_BATCH = 8_000_000       # byte di messaggi chiesti con un solo comando
FETCH_TOTAL = 40_000_000      # byte di una ricerca: oltre, solo l'inizio delle mail
BODY_CHARS = 6000             # testo di un messaggio passato al modello
MAX_FULL_FETCH = 5_000_000    # oltre, di un messaggio si scaricano intestazioni
PARTIAL_TEXT = 500_000        # e al massimo questi byte di corpo
MAX_ATTACH_MESSAGE = 25_000_000   # allegati: messaggio scaricato per intero fin qui
MAX_ATTACHMENT = 10_000_000       # byte di un allegato da leggere
ATTACHMENT_CHARS = 8000           # testo di un allegato passato al modello
ATTACHMENT_SECONDS = 10.0         # tempo per estrarre il testo (PDF lenti)

# comandi IMAP ammessi: solo lettura (UID li usa per SEARCH e FETCH)
ALLOWED_COMMANDS = frozenset({
    "CAPABILITY", "LOGIN", "AUTHENTICATE", "STARTTLS", "ENABLE", "LIST", "EXAMINE",
    "SELECT", "SEARCH", "FETCH", "UID", "NOOP", "LOGOUT",
})

# cartella Bozze senza l'attributo \\Drafts (RFC 6154): per nome, ultima parte
DRAFTS_NAMES = ("drafts", "draft", "bozze", "brouillons", "entwürfe", "borradores")
MAX_RECIPIENTS = 20
MAX_SUBJECT = 300
MAX_DRAFT_BODY = 100_000

SECURITY = ("tls", "starttls", "none")   # "none" solo verso questo computer
LOOPBACK = ("127.0.0.1", "::1", "localhost")


class MailError(Exception):
    """Errore della posta, con un testo in inglese che il modello legge."""


class ServerError(MailError):
    """Il server non risponde o rifiuta: la stessa richiesta può riuscire dopo."""


class AttachmentNotFound(MailError):
    """Nessun allegato con quel nome. I nomi veri sono in ``names`` e non nel
    testo: li scrive il mittente, e mail_tools li passa al modello dentro il
    riquadro dei dati non fidati."""

    def __init__(self, text: str, names: list[str]):
        super().__init__(text)
        self.names = names


@dataclass(frozen=True)
class Account:
    """Un account IMAP. `security`: "tls" (porta 993) o "starttls" (143,
    Proton Bridge su 127.0.0.1:1143). La password non si salva qui: arriva
    dal portachiavi."""

    address: str
    host: str
    password: str = field(repr=False, default="")
    port: int = 993
    security: str = "tls"
    username: str = ""          # vuoto = l'indirizzo

    @property
    def login(self) -> str:
        return self.username or self.address


# ----------------------------------------------------------------- messaggi

# anche i riempitivi delle newsletter (U+034F, U+00AD, U+2060…): in una ricerca
# occupavano più token del testo (prova del 2026-12-27)
_INVISIBLE = re.compile("[\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180e\u200b-\u200f"
                        "\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff]")
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def clean(text: str) -> str:
    """Toglie i caratteri invisibili, bidirezionali e di controllo."""
    return _CONTROL.sub("", _INVISIBLE.sub("", text or ""))


def header(msg, name: str) -> str:
    raw = msg.get(name)
    if raw is None:
        return ""
    try:
        text = str(make_header(decode_header(str(raw))))
    except Exception:  # noqa: BLE001 — intestazioni rotte
        text = str(raw)
    return " ".join(clean(text).split())


_NEEDS_QUOTES = re.compile(r'[,;:<>@()\[\]"\\]')


def address_list(msg, name: str) -> list[tuple[str, str]]:
    """(nome, indirizzo) di un'intestazione, dalla sua struttura MIME.

    Mai dal testo già decodificato: un nome come «Rossi, Mario» o «a@b.it, X»
    codificato in un'encoded-word, una volta decodificato, sembrerebbe un
    elenco di più indirizzi."""
    raw = msg.get(name)
    if raw is None:
        return []
    try:
        return [(" ".join(clean(a.display_name).split()), clean(a.addr_spec))
                for a in raw.addresses if a.domain]
    except Exception:  # noqa: BLE001 — intestazioni rotte o senza struttura
        return []


def show_address(name: str, addr: str) -> str:
    """«Nome <indirizzo>», col nome tra virgolette se contiene caratteri che
    lo farebbero leggere come un altro indirizzo."""
    if not name:
        return addr
    if _NEEDS_QUOTES.search(name):
        name = '"' + name.replace("\\", "\\\\").replace('"', '\\"') + '"'
    return f"{name} <{addr}>"


def address_header(msg, name: str) -> str:
    """Come `header`, per From, To, Cc e Reply-To."""
    found = address_list(msg, name)
    return ", ".join(show_address(n, a) for n, a in found) if found else header(msg, name)


def message_date(msg) -> dt.datetime | None:
    """La data della mail nel fuso del PC: «30 dicembre 17:11» scritto in
    California è il 31 in Italia (visto dall'utente il 2026-12-31)."""
    try:
        d = parsedate_to_datetime(msg.get("Date", ""))
    except (TypeError, ValueError, IndexError):
        return None
    if d is not None and d.tzinfo is None:
        d = d.replace(tzinfo=dt.timezone.utc)
    try:
        return d.astimezone() if d is not None else None
    except (OverflowError, ValueError, OSError):     # anno 1 o 9999
        return d


_TAG_STOP = re.compile(r"""=\s{0,20}(["'])|>""")


def _tag_end(s: str, i: int) -> int:
    """La posizione dopo il «>» che chiude un tag, 0 se non c'è. Quelli fra
    le virgolette di un attributo non contano."""
    while m := _TAG_STOP.search(s, i):
        if m.group() == ">":
            return m.end()
        i = s.find(m.group(1), m.end()) + 1
        if not i:
            break
    return 0


def _drop_blocks(s: str) -> str:
    """Toglie script, style, head e commenti col contenuto. I commenti vanno
    tolti interi e non come tag: «<!-- <b>x</b> -->» lascerebbe nel testo «<!--»
    e parole che chi apre la mail non vede (le condizioni per Outlook,
    «<!--[if mso]>…<![endif]-->», sono in quasi tutte le newsletter). Un «<!--»
    dentro un attributo invece non apre niente: `title="<!--"` nasconderebbe
    il testo che segue. Un solo passaggio: una mail con migliaia di «<script»
    mai chiusi non deve bloccare la lettura."""
    out, pos, unclosed = [], 0, set()
    for m in re.finditer(r"(?i)<(!--|(?:script|style|head)\b|/?[a-z])", s):
        tag = m.group(1).lower()
        if m.start() < pos or tag in unclosed:
            continue
        if tag not in ("!--", "script", "style", "head"):
            if "tag" in unclosed:
                continue
            stop = _tag_end(s, m.end())
            if not stop:            # mai chiuso: da qui in poi si guarda solo «<!--»
                unclosed.add("tag")
            elif "<" in s[m.end():stop] or ">" in s[m.end():stop - 1]:
                out += [s[pos:m.start()], "<", re.sub("[<>]", "", s[m.start():stop]), ">"]
                pos = stop
            else:
                out.append(s[pos:stop])
                pos = stop
            continue
        if tag == "!--":        # «<!-->» è un commento vuoto, già chiuso
            end = re.compile(r"--!?>").search(s, m.start() + 2)
        else:
            end = re.compile(rf"(?i)</{tag}\s{{0,20}}>").search(s, m.end())
        if end is None:
            unclosed.add(tag)
            continue
        # un commento non separa: «1<!-- x -->00 €» si legge «100 €»
        out += [s[pos:m.start()], "" if tag == "!--" else " "]
        pos = end.end()
    # un commento mai chiuso (mail tagliata a metà): via il segno, resta il testo
    return ("".join(out) + s[pos:]).replace("<!--", " ")


CUT = "[…]"                  # in fondo a un testo di cui manca la fine
_INLINE_DATA = re.compile(r"data:[\w/+.;=-]{0,100},[A-Za-z0-9+/=%_-]{100,}")


def html_to_text(s: str) -> str:
    # un logo dentro l'HTML può pesare più di tutto il testo
    s = _INLINE_DATA.sub("", s)
    if len(s) > MAX_HTML:
        return _html_to_text(s[:MAX_HTML]) + "\n" + CUT
    return _html_to_text(s)


def _html_to_text(s: str) -> str:
    s = _drop_blocks(s)
    s = re.sub(r"(?i)<br\s*/?>|</p\s*>|</div\s*>|</tr\s*>|</li\s*>|</h\d\s*>", "\n", s)
    # «[^<>]»: con tanti «<» mai chiusi la ricerca resta lineare
    s = re.sub(r"<[^<>]*>", " ", s)
    s = html.unescape(s)
    s = re.sub(r"[ \t\r\f\v]+", " ", s)
    s = re.sub(r" *\n *", "\n", s)
    return re.sub(r"\n{3,}", "\n\n", s).strip()


def _is_attachment(part) -> bool:
    disposition = (part.get("Content-Disposition") or "").lower()
    return bool(part.get_filename()) or disposition.startswith("attachment")


# nelle anteprime: un link con i suoi parametri si prendeva tutto lo spazio
_LINK = re.compile(r"<?\b(?:https?://|www\.)[^\s<>]+>?", re.I)


def attachment_parts(msg) -> list[tuple[object, str]]:
    """Allegati del messaggio con un nome unico per ciascuno, lo stesso in
    read_mail e in read_mail_attachment. Due «doc.txt» diventano «doc.txt» e
    «doc (2).txt»; quelli senza nome «(unnamed)», con l'estensione presa dal
    tipo MIME quando si conosce («(unnamed).pdf»), così si possono leggere. Due
    nomi che cambiano solo per gli spazi contano come uguali: negli elenchi si
    leggono allo stesso modo, e si salverebbe quello sbagliato."""
    out: list[tuple[object, str]] = []
    seen: set[str] = set()
    for part in msg.walk():
        if part.is_multipart() or not _is_attachment(part):
            continue
        name = part.get_filename()
        if name:
            base = clean(str(name))
        else:
            ext = mimetypes.guess_extension(part.get_content_type()) or ""
            base = "(unnamed)" + ext
        stem, dot, ext = base.rpartition(".")
        stem, suffix = (stem, dot + ext) if stem and ext.isalnum() else (base, "")
        unique, n = base, 1
        while " ".join(unique.split()).lower() in seen:
            n += 1
            unique = f"{stem} ({n}){suffix}"
        seen.add(" ".join(unique.split()).lower())
        out.append((part, unique))
    return out


_PRICE = re.compile(r"(?<![\d.,])\d[\d.,'’\u00a0\u202f ]{0,14}[.,]\d{2}(?![\d.,]*\d)")
MAX_ONLY_HTML = 120          # righe prese dall'HTML
MAX_ONLY_HTML_CHARS = 6000


def _missing_lines(text: str, alt: str) -> str:
    """Le righe dell'HTML che il testo semplice non ha: quelle con un importo,
    una data o un codice nuovi, e quelle con più della metà delle parole nuove.
    Si guardano le parole e non le righe, che nelle due versioni vanno a capo in
    punti diversi. Se sono troppe gli importi hanno la precedenza."""
    def prices(s: str) -> set[str]:
        return {re.sub(r"\D", "", m) for m in _PRICE.findall(s)}
    def words(s: str) -> list[str]:
        return [w for w in re.findall(r"[^\W_]+", _LINK.sub(" ", s).casefold()) if len(w) > 2 or w.isdigit()]
    have, known = prices(text), set(words(text))
    lines = [x for x in alt.splitlines() if x.strip()]
    first: dict[int, None] = {}           # con un importo, e il titolo della cella prima
    others: list[int] = []
    for n, line in enumerate(lines):
        if prices(line) - have:
            if n and not re.search(r"[^\W\d_]{4}", line):
                first[n - 1] = None
            first[n] = None
            continue
        mine = words(line)
        new = [w for w in mine if w not in known]
        if any(any(c.isdigit() for c in w) for w in new) or len(new) * 2 > len(mine):
            others.append(n)
            known.update(new)             # la stessa riga ripetuta vale una volta
    keep, size = set(), 0
    for n in [*first, *others]:
        size += len(lines[n]) + 1
        if len(keep) >= MAX_ONLY_HTML or size > MAX_ONLY_HTML_CHARS:
            break
        keep.add(n)
    return "\n".join(lines[n] for n in sorted(keep))


def body_text(msg) -> tuple[str, list[str]]:
    """Testo leggibile del messaggio e nomi degli allegati.

    Si preferisce il testo semplice; l'HTML convertito quando il testo è
    vuoto o molto più povero: molte mail commerciali hanno come parte di
    testo solo «apri la versione HTML» (visto nel prototipo). Se il testo è
    lungo ma importi, date o altre righe stanno solo nell'HTML, si aggiungono in
    fondo (revisione della 0.12).
    """
    plain: list[str] = []
    rich: list[str] = []
    attachments = [n for _part, n in attachment_parts(msg)]
    for part in msg.walk():
        if part.is_multipart() or _is_attachment(part):
            continue
        ctype = part.get_content_type()
        if ctype not in ("text/plain", "text/html"):
            continue
        try:
            text = part.get_content()
        except Exception:  # noqa: BLE001 — charset sconosciuti, codifiche rotte
            text = (part.get_payload(decode=True) or b"").decode("utf-8", "replace")
        (plain if ctype == "text/plain" else rich).append(str(text))
    text = "\n\n".join(plain).strip()
    if rich:
        alt = html_to_text("\n".join(rich))
        if len(text) < 200 and len(alt) > 2 * len(text):
            text = alt
        elif extra := _missing_lines(text, alt):
            text += "\n\n" + _("[Solo nella versione HTML della mail:]") + "\n" + extra
    return clean(text).strip(), attachments


def utf7_decode(name: str) -> str:
    """Nomi delle cartelle IMAP (UTF-7 modificato, RFC 3501 5.1.3)."""
    def dec(m):
        b64 = m.group(1).replace(",", "/")
        if not b64:
            return "&"
        b64 += "=" * (-len(b64) % 4)
        try:
            return base64.b64decode(b64).decode("utf-16-be", "replace")
        except ValueError:
            return m.group(0)
    return re.sub(r"&([A-Za-z0-9+,]*)-", dec, name)


def utf7_encode(name: str) -> str:
    out, buf = [], []

    def flush():
        if buf:
            raw = "".join(buf).encode("utf-16-be")
            out.append("&" + base64.b64encode(raw).decode().rstrip("=").replace("/", ",") + "-")
            buf.clear()
    for ch in name:
        if 0x20 <= ord(ch) <= 0x7e:
            flush()
            out.append("&-" if ch == "&" else ch)
        else:
            buf.append(ch)
    flush()
    return "".join(out)


_LINE_BREAK = re.compile(r"[\r\n\0]")


def _one_line(s: str) -> str:
    """Un comando IMAP finisce all'a capo: quello che segue sarebbe un altro
    comando, fuori da `ALLOWED_COMMANDS` e senza conferma. Non tutte le
    versioni di Python lo controllano in `imaplib` (la 3.12 dell'AppImage no)."""
    if _LINE_BREAK.search(s):
        raise MailError("line breaks are not allowed in mail searches and folder names: "
                        "write the text on one line")
    return s


def quote(s: str) -> str:
    s = _one_line(s)
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


_LIST_RE = re.compile(rb'\(([^)]*)\)\s+(?:"(?:[^"\\]|\\.)*"|NIL)\s+(?:"((?:[^"\\]|\\.)*)"|(\S+))\s*$')


def parse_list(data, utf7: bool = True) -> list[tuple[str, str]]:
    """Risposta di LIST → [(nome della cartella, attributi)]. Con UTF8=ACCEPT
    attivo i nomi arrivano già in UTF-8 (`utf7=False`)."""
    dec = utf7_decode if utf7 else (lambda s: s)
    out = []
    for line in data or []:
        if isinstance(line, tuple):    # nome come literal
            head, lit = line
            m = re.match(rb"\(([^)]*)\)", head)
            if m:
                out.append((dec(lit.decode("utf-8", "replace")),
                            m.group(1).decode("ascii", "replace")))
            continue
        if not isinstance(line, bytes):
            continue
        m = _LIST_RE.match(line)
        if not m:
            continue
        raw = m.group(2) if m.group(2) is not None else m.group(3)
        name = re.sub(rb'\\(.)', rb"\1", raw).decode("utf-8", "replace")
        out.append((dec(name), m.group(1).decode("ascii", "replace")))
    return out


def parse_labels(meta: bytes) -> list[str]:
    """Etichette di Gmail dalla risposta di FETCH (X-GM-LABELS (...))."""
    m = re.search(rb"X-GM-LABELS \(([^)]*)\)", meta or b"")
    if not m:
        return []
    out = []
    for q, bare in re.findall(rb'"((?:[^"\\]|\\.)*)"|(\S+)', m.group(1)):
        name = re.sub(rb'\\(.)', rb"\1", q or bare).decode("utf-8", "replace")
        if name.startswith("\\"):
            # di sistema: si tengono solo quelle utili per rispondere
            name = {"\\Inbox": "Inbox", "\\Starred": "Starred", "\\Important": "Important",
                    "\\Sent": "Sent", "\\Draft": "Drafts"}.get(name, "")
            if name:
                out.append(name)
        else:
            out.append(utf7_decode(name))
    return out


def _parse_day(value, field_name: str) -> dt.date | None:
    if value in (None, ""):
        return None
    try:
        return dt.date.fromisoformat(str(value).strip()[:10])
    except ValueError:
        raise MailError(f"{field_name} must be a date like 2026-12-15, got {value!r}") from None


_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def imap_date(day: dt.date) -> str:
    """Data per SEARCH (01-Dec-2026), senza dipendere dal locale."""
    return f"{day.day:02d}-{_MONTHS[day.month - 1]}-{day.year}"


# ------------------------------------------------------------------ sessione

def _bounded(read, size: int) -> bytes:
    """Un blocco letto dal server, se non è troppo grande: la dimensione
    dichiarata prima (RFC822.SIZE) può essere falsa."""
    if size > MAX_LITERAL:
        raise imaplib.IMAP4.abort("the server sent too much data")
    return read(size)


class _Session:
    """La connessione IMAP di una risposta, usata da un thread alla volta.

    Si apre alla prima chiamata e resta aperta fino a `close`; `abort` la
    interrompe da un altro thread (Stop).
    """

    def __init__(self, account: Account, connect=None):
        self.account = account
        self._connect = connect or self._open
        self.imap = None
        self.gmail = False
        self.utf8 = False
        self.all_folder: str | None = None
        self._folder: str | None = None
        self.validity = ""           # UIDVALIDITY della cartella aperta
        self._folders: list[tuple[str, str]] | None = None
        self._lock = threading.Lock()
        self._aborted = False
        self._sock = None

    def _open(self):
        a = self.account
        if a.security not in SECURITY:
            raise MailError(f"unknown security {a.security!r}")
        if a.security == "none" and a.host not in LOOPBACK:
            raise MailError("an unencrypted connection is allowed only to this computer")
        session = self

        # il socket si registra appena aperto, prima del saluto del server:
        # così Stop interrompe anche un server che non risponde
        class _Plain(imaplib.IMAP4):
            def open(self, *args, **kw):
                super().open(*args, **kw)
                session._sock = self.sock
                if session._aborted:
                    raise OSError("stopped")

            def read(self, size):
                return _bounded(super().read, size)

        class _Tls(imaplib.IMAP4_SSL):
            def open(self, *args, **kw):
                super().open(*args, **kw)
                session._sock = self.sock
                if session._aborted:
                    raise OSError("stopped")

            def read(self, size):
                return _bounded(super().read, size)

        class _Handshake:
            """Contesto TLS che registra il socket prima dell'handshake: con
            quello di serie Stop non avrebbe nulla da chiudere, e un server
            muto terrebbe il thread fino a TIMEOUT."""

            def __init__(self, context):
                self.context = context

            def wrap_socket(self, sock, server_hostname=None, **_kw):
                tls = self.context.wrap_socket(sock, server_hostname=server_hostname,
                                               do_handshake_on_connect=False)
                session._sock = tls
                if session._aborted:
                    tls.close()
                    raise OSError("stopped")
                try:
                    tls.do_handshake()      # verifica anche certificato e nome
                except BaseException:
                    tls.close()
                    raise
                return tls

        ctx = ssl.create_default_context()
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2    # il predefinito cambia col sistema
        if a.host in LOOPBACK:
            # un ponte locale (Proton Mail Bridge) usa un certificato fatto da
            # sé; il traffico non lascia questo computer
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
        if a.security == "tls":
            return _Tls(a.host, a.port, ssl_context=_Handshake(ctx), timeout=TIMEOUT)
        conn = _Plain(a.host, a.port, timeout=TIMEOUT)
        if a.security == "starttls":
            conn.starttls(ssl_context=_Handshake(ctx))
        return conn

    def ensure(self):
        if self._aborted:
            raise MailError("stopped")
        if self.imap is not None:
            return
        try:
            imap = self._connect()
        except (OSError, imaplib.IMAP4.error, ssl.SSLError) as e:
            if self._aborted:
                raise MailError("stopped") from None
            raise ServerError(f"cannot reach the mail server {self.account.host}: {e}") from None
        with self._lock:
            self.imap = imap
        try:
            self._cmd("login", self.account.login, self.account.password)
        except (imaplib.IMAP4.error, MailError) as e:
            self.close()
            if self._aborted:
                raise MailError("stopped") from None
            if isinstance(e, MailError):
                raise
            # mai il testo del server: può ripetere il comando, password
            # compresa, e questo errore arriva alla chat, al modello e al telefono
            app = "password" in str(e).lower() and "app" in str(e).lower()
            raise ServerError("login refused by the mail server: wrong user name or password"
                            + (" (it may need an app password)" if app else "")) from None
        caps = set(getattr(imap, "capabilities", ()) or ())
        self.gmail = "X-GM-EXT-1" in caps
        if "UTF8=ACCEPT" in caps:
            try:
                self._cmd("enable", "UTF8=ACCEPT")
                self.utf8 = True
            except imaplib.IMAP4.error:
                pass
        if self.gmail:
            for name, attrs in self.list_folders():
                if "\\All" in attrs.split():
                    self.all_folder = name

    def _cmd(self, name: str, *args, **kw):
        """Unico punto da cui partono i comandi: solo quelli di lettura."""
        cmd = "EXAMINE" if name == "select" and kw.get("readonly") else name.upper()
        if name == "uid":
            cmd = str(args[0]).upper()
        if cmd not in ALLOWED_COMMANDS or (name == "select" and not kw.get("readonly")):
            raise MailError(f"command {cmd} is not allowed: the mailbox is read-only")
        if cmd == "FETCH" and re.search(r"(?i)BODY\[|RFC822(?![.]SIZE)",
                                        " ".join(str(a) for a in args)):
            raise MailError("FETCH without PEEK would mark messages as read")
        return self._raw(name, *args, **kw)

    def _raw(self, name: str, *args, **kw):
        if self._aborted:
            raise MailError("stopped")
        for a in args:
            if isinstance(a, str):     # il testo di una bozza è in byte, come literal
                _one_line(a)
        late = threading.Event()
        sock = getattr(self.imap, "sock", None) or self._sock

        def expire():
            late.set()
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except (OSError, AttributeError):
                pass

        timer = threading.Timer(MAX_COMMAND_SECONDS, expire)
        timer.daemon = True
        timer.start()
        try:
            return getattr(self.imap, name)(*args, **kw)
        except (OSError, ssl.SSLError) as e:
            self.imap = None
            self._folder = None
            if self._aborted:
                raise MailError("stopped") from None
            if late.is_set():
                raise ServerError("the mail server took too long to answer") from None
            raise ServerError(f"connection to the mail server lost: {e}") from None
        except imaplib.IMAP4.abort as e:
            self.imap = None
            self._folder = None
            if self._aborted:
                raise MailError("stopped") from None
            if late.is_set():
                raise ServerError("the mail server took too long to answer") from None
            # durante il LOGIN il testo del server può ripetere la password
            why = "" if name == "login" else f": {_text(e)}"
            raise ServerError(f"the mail server closed the connection{why}") from None
        finally:
            timer.cancel()

    def list_folders(self) -> list[tuple[str, str]]:
        if self._folders is None:
            typ, data = self._cmd("list")
            if typ != "OK":
                raise MailError("the server refused to list the folders")
            self._folders = parse_list(data, utf7=not self.utf8)
        return self._folders

    def examine(self, folder: str):
        if folder == self._folder:
            return
        # un SELECT fallito chiude la cartella di prima: ricordandola, le ricerche
        # dopo fallivano tutte (prova del 2026-12-29 con Inkling)
        self._folder, self.validity = None, ""
        try:
            name = folder if self.utf8 else utf7_encode(folder)
            typ, _data = self._cmd("select", quote(name), readonly=True)
        except imaplib.IMAP4.error:
            typ = "NO"
        if typ != "OK":
            raise MailError(f"folder {folder!r} not found: use list_mail_folders")
        self._folder = folder
        # gli uid valgono finché questo numero non cambia ("" se il server non lo dà)
        try:
            got = self.imap.response("UIDVALIDITY")[1][0]
            self.validity = got.decode() if isinstance(got, bytes) and got.isdigit() else ""
        except (AttributeError, IndexError, TypeError, imaplib.IMAP4.error):
            pass

    def mark_seen(self, folder: str, uid: str):
        """L'unica scrittura: il flag \\Seen di un messaggio, dopo la conferma
        dell'utente (mail_tools.mark_mail_read). SELECT in scrittura solo per
        questo, poi di nuovo EXAMINE: mai CLOSE, che cancellerebbe i messaggi
        segnati come eliminati."""
        if not uid.isdigit():
            raise MailError("uid must be the number shown by search_mail")
        name = folder if self.utf8 else utf7_encode(folder)
        self._folder = None
        try:
            typ, _data = self._raw("select", quote(name))
        except imaplib.IMAP4.error:
            typ = "NO"
        if typ != "OK":
            raise MailError(f"folder {folder!r} not found: use list_mail_folders")
        try:
            typ, _data = self._raw("uid", "STORE", uid, "+FLAGS.SILENT", "(\\Seen)")
        except imaplib.IMAP4.error as e:
            raise MailError(f"the server refused to mark the message as read: {_text(e)}") from None
        finally:
            try:
                self.examine(folder)      # di nuovo in sola lettura
            except MailError:
                self._folder = None
        if typ != "OK":
            raise MailError("the server refused to mark the message as read")

    def drafts_folder(self) -> str:
        """La cartella Bozze: quella con l'attributo \\Drafts (Gmail la chiama
        «[Gmail]/Bozze» o con il nome della sua lingua), altrimenti la prima
        con un nome noto. Nessuna cartella si crea: senza, un errore."""
        folders = [(name, attrs.lower().split()) for name, attrs in self.list_folders()
                   if name.upper() != "INBOX" and "\\noselect" not in attrs.lower().split()]

        def own(name: str) -> bool:
            """Al primo livello, sotto INBOX o [Gmail]: una «Condivise/Drafts»
            è di qualcun altro e si usa solo se non c'è di meglio."""
            top = re.split(r"[/.]", name)
            return len(top) == 1 or (len(top) == 2 and top[0].lower() in
                                     ("inbox", "[gmail]", "[google mail]"))

        flagged = [n for n, attrs in folders if "\\drafts" in attrs]
        named = [n for n, _attrs in folders
                 if re.split(r"[/.]", n)[-1].strip().lower() in DRAFTS_NAMES]
        for group in ([n for n in flagged if own(n)], [n for n in named if own(n)],
                      flagged, named):
            if group:
                return group[0]
        raise MailError("no Drafts folder in this mailbox: create one in your mail program")

    def append_draft(self, folder: str, data: bytes) -> str:
        """La seconda scrittura: APPEND di una bozza nella cartella Bozze,
        sempre con il flag \\Draft, dopo la conferma dell'utente
        (mail_tools). Restituisce l'uid della bozza, se il server lo dice
        (UIDPLUS), altrimenti ""."""
        name = folder if self.utf8 else utf7_encode(folder)
        if not data.isascii():
            raise MailError("the draft must be 7-bit text")   # build_draft lo garantisce
        # literal semplice anche con UTF8=ACCEPT attivo (RFC 6855 lo ammette per
        # i messaggi a 7 bit): imaplib di Python 3.12 mette «UTF8 (» dentro il
        # messaggio e la bozza arriverebbe rovinata. Il nome della cartella
        # resta in UTF-8 (_encoding non cambia).
        imap = self.imap
        utf8_was = getattr(imap, "utf8_enabled", False)
        if imap is not None:
            imap.utf8_enabled = False
        try:
            typ, data_ = self._raw("append", quote(name), "(\\Draft)",
                                   imaplib.Time2Internaldate(time.time()), data)
        except imaplib.IMAP4.error as e:
            raise MailError(f"the server refused to save the draft: {_text(e)}") from None
        finally:
            if imap is not None:
                imap.utf8_enabled = utf8_was
        if typ != "OK":
            raise MailError("the server refused to save the draft")
        m = re.search(rb"APPENDUID \d+ (\d+)", b" ".join(
            x for x in (data_ or []) if isinstance(x, bytes)))
        return m.group(1).decode() if m else ""

    def close(self):
        with self._lock:
            imap, self.imap = self.imap, None
        self._folder = None
        if imap is not None:
            try:
                imap.logout()
            except Exception:  # noqa: BLE001 — chiusura in ogni caso
                try:
                    imap.shutdown()
                except Exception:  # noqa: BLE001
                    pass

    def abort(self):
        """Interrompe da un altro thread una chiamata in corso."""
        self._aborted = True
        with self._lock:
            imap = self.imap
        sock = getattr(imap, "sock", None) or self._sock
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass


def _text(e: Exception) -> str:
    s = e.args[0] if e.args else str(e)
    if isinstance(s, bytes):
        s = s.decode("utf-8", "replace")
    return clean(str(s))[:300]


# -------------------------------------------------------------------- casella

class Mailbox:
    """Ricerca e lettura dei messaggi di un account, in sola lettura."""

    def __init__(self, account: Account, connect=None):
        self._s = _Session(account, connect)
        # uid, cartella → da quale mail viene un evento (mail_tools.make_tools)
        self.source = None
        self.where = None            # uid, cartella → (cartella, uid) del registro
        # argomenti del tool → allegato originale, per save_mail_attachment
        # (write_tools), con gli stessi controlli sull'uid degli altri tool
        self.fetch_file = None
        self.lost: set = set()       # ricerche e mail che il server ha rifiutato, non riprovate con successo
        self.matched = 0             # mail trovate dall'ultima ricerca, oltre il limite
        # (cartella, uid) già elencati al modello in questa risposta
        self.shown: set[tuple[str, str]] = set()
        self.job = None              # lavoro su molte mail (mail_jobs.MailJob)
        # primo giorno e giorno dopo l'ultimo entro cui cercare (periodo di un'attività)
        self.window: tuple = (None, None)
        self.ledger = None           # mail già trattate da un'attività (task_mails.Ledger)
        self.payments = None         # pagamenti PayPal (payments.Payments), se si può scrivere
        self.passed = 0              # quante l'ultima ricerca ne ha lasciate fuori
        self.new_group = None        # azzera i conteggi delle chiamate a ogni gruppo

    @property
    def gmail(self) -> bool:
        self._s.ensure()
        return self._s.gmail

    @property
    def default_folder(self) -> str:
        self._s.ensure()
        return self._s.all_folder or "INBOX"

    def folders(self) -> list[str]:
        self._s.ensure()
        return [n for n, attrs in self._s.list_folders() if "\\Noselect" not in attrs.split()]

    def search(self, query: str = "", folder: str = "", sender: str = "", since=None,
               before=None, unread_only: bool = False, limit: int = 10,
               cap: int = MAX_RESULTS) -> tuple[str, list[dict]]:
        """(cartella usata, risultati dal più recente). Ogni risultato:
        uid, date, from, subject, snippet, unread, attachments (i nomi),
        images (quante immagini del testo, come i loghi), partial (messaggio
        letto solo all'inizio: può avere altri allegati), labels."""
        s = self._s
        s.ensure()
        folder = (folder or "").strip() or self.default_folder
        since_d = _parse_day(since, "since")
        before_d = _parse_day(before, "before")
        first, end = self.window
        # chi cerca può restringere il periodo dell'attività, mai allargarlo.
        # BEFORE esclude il suo giorno: con «prima del 31» Inkling intendeva
        # «fino al 31» e perdeva l'ultimo giorno (prova del 2026-12-31)
        last = end - dt.timedelta(days=1) if end else dt.date.today() if first else None
        if before_d is not None and before_d == last:
            before_d = None
        since_d = max(filter(None, (since_d, first)), default=None)
        before_d = min(filter(None, (before_d, end)), default=None)
        limit = max(1, min(int(limit or 10), cap))
        query, sender = (query or "").strip(), (sender or "").strip()
        if not s.utf8:
            # senza UTF8=ACCEPT imaplib manda solo ASCII: le parole con
            # accenti si saltano invece di far fallire la ricerca
            query = " ".join(w for w in query.split() if w.isascii())
            sender = sender if sender.isascii() else ""
        crit: list[str] = []
        if query and s.gmail:
            crit += ["X-GM-RAW", quote(query)]
        elif query:
            for word in search_terms(query)[:8]:
                crit += ["TEXT", quote(word)]
        if sender:
            crit += ["FROM", quote(sender)]
        if since_d:
            crit += ["SINCE", imap_date(since_d)]
        if before_d:
            crit += ["BEFORE", imap_date(before_d)]
        if unread_only:
            crit.append("UNSEEN")
        s.examine(folder)
        try:
            typ, data = s._cmd("uid", "SEARCH", *(crit or ["ALL"]))
        except imaplib.IMAP4.error as e:
            raise ServerError(f"the server refused the search: {_text(e)}") from None
        if typ != "OK":
            raise ServerError("the server refused the search")
        uids = [u.decode() for u in (data[0] or b"").split() if u.isdigit()]
        total = len(uids)
        if self.ledger is not None:
            uids = [u for u in uids if not self.ledger.at(folder, s.validity, u)]
        self.passed = total - len(uids)
        out: list[tuple] = []
        left, fetched = uids, 0
        while left and len(out) < limit and fetched < MAX_FETCHED:
            # le mail già trattate non tolgono il posto a quelle più vecchie
            part, left = left[-(limit - len(out)):], left[:-(limit - len(out))]
            fetched += len(part)
            found = self._results(part)
            if self.ledger is None:
                out = found
                break
            fresh = [x for x in found if not self.ledger.known(folder, s.validity, x[1])]
            self.passed += len(found) - len(fresh)
            out += fresh
        self.matched = total - self.passed
        # dal più recente per data, non per ordine di arrivo sul server
        epoch = dt.datetime.min.replace(tzinfo=dt.timezone.utc)
        out.sort(key=lambda p: p[0] or epoch, reverse=True)
        return folder, [item for _d, item in out]

    @property
    def validity(self) -> str:
        """UIDVALIDITY della cartella aperta."""
        return self._s.validity

    def _results(self, uids: list[str]) -> list[tuple]:
        """(data, risultato) dei messaggi `uids`, come in `search`."""
        got = self._fetch(uids)
        out: list[tuple] = []
        for uid in reversed(uids):
            if uid not in got:
                if uid in self._refused:      # c'è, ma il server non l'ha mandata
                    out.append((None, {"uid": uid, "date": "?", "from": "", "snippet": "",
                                       "subject": "(the server did not send this message)"}))
                continue
            msg, meta = got[uid]
            text, _names = body_text(msg)
            text = _LINK.sub(" ", text[:20_000])
            d = message_date(msg)
            item = {"uid": uid, "date": d.strftime("%Y-%m-%d %H:%M") if d else "?",
                    "from": address_header(msg, "From"), "subject": header(msg, "Subject") or "(no subject)",
                    "snippet": " ".join(text.split())[:SNIPPET_CHARS],
                    "unread": b"\\Seen" not in meta}
            if msgid := " ".join(header(msg, "Message-ID").split()):
                item["msgid"] = msgid[:200]
            images = 0
            for part, name in attachment_parts(msg):
                if part.get("Content-ID") and part.get_content_maintype() == "image":
                    images += 1
                else:
                    item.setdefault("attachments", []).append(name)
            if images:
                item["images"] = images
            if b"PARTIAL" in meta:
                item["partial"] = True
            labels = parse_labels(meta)
            if labels:
                item["labels"] = labels
            out.append((d, item))
        return out

    def read(self, uid, folder: str = "") -> dict:
        """Un messaggio: intestazioni, testo (tagliato), nomi degli allegati."""
        s = self._s
        s.ensure()
        uid = str(uid or "").strip()
        if not uid.isdigit():
            raise MailError("uid must be the number shown by search_mail")
        folder = (folder or "").strip() or self.default_folder
        s.examine(folder)
        got = self._fetch([uid])
        if uid in self._refused:
            raise ServerError("the server refused to send the message")
        if uid not in got:
            raise MailError(f"no message with uid {uid} in {folder!r}: search again")
        msg, meta = got[uid]
        text, att = body_text(msg)
        d = message_date(msg)
        out = {"uid": uid, "folder": folder, "from": address_header(msg, "From"), "to": address_header(msg, "To"),
               "cc": address_header(msg, "Cc"), "reply_to": address_header(msg, "Reply-To"),
               "date": d.strftime("%Y-%m-%d %H:%M") if d else "?",
               "subject": header(msg, "Subject") or "(no subject)", "attachments": att,
               "text": text[:BODY_CHARS], "truncated": len(text) > BODY_CHARS,
               "unread": b"\\Seen" not in meta}
        if b"PARTIAL" in meta:
            out["truncated"] = True
        labels = parse_labels(meta)
        if labels:
            out["labels"] = labels
        return out

    def _whole(self, uid, folder: str):
        """(uid, cartella, messaggio) scaricato per intero con BODY.PEEK[]:
        resta non letto."""
        s = self._s
        s.ensure()
        uid = str(uid or "").strip()
        if not uid.isdigit():
            raise MailError("uid must be the number shown by search_mail")
        folder = (folder or "").strip() or self.default_folder
        s.examine(folder)
        typ, data = s._cmd("uid", "FETCH", uid, "(UID RFC822.SIZE)")
        if typ != "OK":
            raise ServerError("the server refused to send the message")
        sz = re.search(rb"RFC822\.SIZE (\d+)", b" ".join(
            p if isinstance(p, bytes) else p[0] for p in data or [] if p))
        if not sz:
            raise MailError(f"no message with uid {uid} in {folder!r}: search again")
        if int(sz.group(1)) > MAX_ATTACH_MESSAGE:
            raise MailError("the message is too large to download "
                            f"(over {MAX_ATTACH_MESSAGE // 1_000_000} MB)")
        typ, data = s._cmd("uid", "FETCH", uid, "(UID BODY.PEEK[])")
        if typ != "OK":
            raise ServerError("the server refused to send the message")
        bodies = dict(_fetched(data))
        if uid not in bodies:
            raise MailError(f"no message with uid {uid} in {folder!r}: search again")
        return uid, folder, email.message_from_bytes(bodies[uid], policy=email.policy.default)

    @staticmethod
    def _about(msg) -> dict:
        """Mittente, oggetto e data per la scheda di conferma."""
        d = message_date(msg)
        return {"from": address_header(msg, "From"),
                "subject": header(msg, "Subject") or "(no subject)",
                "date": d.strftime("%Y-%m-%d %H:%M") if d else "?"}

    def message_file(self, uid, folder: str = "") -> dict:
        """Il testo intero di una mail, per salvarla in PDF (F7)."""
        uid, folder, msg = self._whole(uid, folder)
        text, names = body_text(msg)
        about = self._about(msg)
        # la stessa mail si riconosce anche se il PDF è fatto in un altro momento
        same = (about["from"], header(msg, "Message-ID") or header(msg, "Date"), about["subject"], text)
        return {"uid": uid, "folder": folder, "text": text, "attachments": names, **about,
                "mark": hashlib.sha256("\n".join(same).encode("utf-8", "replace")).hexdigest()}

    def attachment_file(self, uid, name: str, folder: str = "") -> dict:
        """Un allegato com'è nella mail (byte originali), con mittente, oggetto
        e data del messaggio per la scheda di conferma."""
        wanted = clean(str(name or "")).strip()
        if not wanted:
            raise MailError("name must be an attachment name shown by read_mail")
        uid, folder, msg = self._whole(uid, folder)
        found = attachment_parts(msg)
        match = [(part, n) for part, n in found if n == wanted] or \
                [(part, n) for part, n in found if n.lower() == wanted.lower()]
        if not match:
            # i modelli riscrivono i doppi spazi come uno solo: vale se il nome
            # resta uno (prove del 2026-12-29, un giro perso ogni volta)
            near = [(part, n) for part, n in found
                    if " ".join(n.split()).lower() == " ".join(wanted.split()).lower()]
            match = near if len(near) == 1 else []
        if not match:
            raise AttachmentNotFound(f"no attachment named {wanted!r} in this message",
                                     [n for _part, n in found])
        part, wanted = match[0]      # il nome vero, non come l'ha scritto il modello
        payload = part.get_payload(decode=True) or b""
        if len(payload) > MAX_ATTACHMENT:
            raise MailError(f"the attachment is too large "
                            f"(over {MAX_ATTACHMENT // 1_000_000} MB)")
        return {"uid": uid, "folder": folder, "name": wanted, "data": payload, **self._about(msg)}

    def attachment(self, uid, name: str, folder: str = "") -> dict:
        """Testo di un allegato (PDF, documenti, testo), con lo stesso codice
        degli allegati della chat (context.extract_text). Immagini e formati
        sconosciuti si rifiutano con un errore chiaro."""
        import os
        import shutil
        import tempfile
        import time
        from pathlib import Path

        from . import context

        a = self.attachment_file(uid, name, folder)
        uid, folder, wanted, payload = a["uid"], a["folder"], a["name"], a["data"]
        # solo l'estensione dal nome: il nome intero viene da chi ha scritto
        suffix = Path(wanted).suffix.lower()
        if not suffix or not suffix[1:].isalnum():
            suffix = ""
        kind = context.classify(Path("allegato" + suffix))
        if kind == "image":
            raise MailError("images cannot be read: only PDF, documents and text files")
        if kind == "unknown":
            raise MailError(f"cannot read {suffix or 'this'} files: only PDF, documents "
                            "(docx, odt, xlsx, ods…) and text files")
        tmp = tempfile.mkdtemp(prefix="olladesk-mail-")
        try:
            os.chmod(tmp, 0o700)
            path = Path(tmp) / ("allegato" + suffix)
            path.write_bytes(payload)
            text, note = context.extract_text(path, ATTACHMENT_CHARS,
                                              time.monotonic() + ATTACHMENT_SECONDS)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        text = clean(text).strip()
        return {"uid": uid, "folder": folder, "name": wanted, "size": len(payload),
                "text": text, "note": (note or "").replace("allegato" + suffix, wanted)}

    def _headers(self, uid, folder: str, fields: str):
        """(intestazioni, metadati, cartella) di un messaggio: solo i campi
        `fields`, con PEEK (non diventa «letto»)."""
        s = self._s
        s.ensure()
        uid = str(uid or "").strip()
        if not uid.isdigit():
            raise MailError("uid must be the number shown by search_mail")
        folder = (folder or "").strip() or self.default_folder
        s.examine(folder)
        typ, data = s._cmd("uid", "FETCH", uid,
                           f"(UID FLAGS BODY.PEEK[HEADER.FIELDS ({fields})])")
        # un solo uid: i flag possono stare prima o dopo il literal
        parts = data or [] if typ == "OK" else []
        meta = b" ".join(p[0] if isinstance(p, tuple) else p for p in parts
                         if isinstance(p, (tuple, bytes)))
        head = next((p[1] for p in parts if isinstance(p, tuple)), b"")
        if not re.search(rb"UID " + uid.encode() + rb"\b", meta):
            raise MailError(f"no message with uid {uid} in {folder!r}: search again")
        return email.message_from_bytes(head, policy=email.policy.default), meta, folder

    def describe(self, uid, folder: str = "") -> dict:
        """Mittente, oggetto, data e stato di lettura di un messaggio, per la
        scheda di conferma: solo le intestazioni, con PEEK."""
        msg, meta, folder = self._headers(uid, folder, "FROM SUBJECT DATE")
        uid = str(uid).strip()
        d = message_date(msg)
        return {"uid": uid, "folder": folder, "from": address_header(msg, "From"),
                "subject": header(msg, "Subject") or "(no subject)",
                "date": d.strftime("%Y-%m-%d %H:%M") if d else "?",
                "seen": b"\\Seen" in meta}

    def reply_info(self, uid, folder: str = "") -> dict:
        """Le intestazioni che servono a una bozza di risposta (B2) e, per la
        conferma (B4), gli indirizzi già presenti nella mail."""
        msg, _meta, folder = self._headers(
            uid, folder, "FROM REPLY-TO TO CC SUBJECT MESSAGE-ID REFERENCES IN-REPLY-TO")
        info = {"uid": str(uid).strip(), "folder": folder,
                **{k: address_header(msg, h) for k, h in (
                    ("from", "From"), ("reply_to", "Reply-To"), ("to", "To"), ("cc", "Cc"))},
                **{k: header(msg, h) for k, h in (
                    ("subject", "Subject"), ("message_id", "Message-ID"),
                    ("references", "References"), ("in_reply_to", "In-Reply-To"))}}
        info["addresses"] = sorted({a.lower() for h in ("From", "Reply-To", "To", "Cc")
                                    for _n, a in address_list(msg, h)})
        return info

    def mark_seen(self, uid, folder: str = ""):
        s = self._s
        s.ensure()
        folder = (folder or "").strip() or self.default_folder
        s.mark_seen(folder, str(uid or "").strip())

    def drafts_folder(self) -> str:
        self._s.ensure()
        return self._s.drafts_folder()

    def save_draft(self, msg: EmailMessage, folder: str = "") -> dict:
        """Salva `msg` (da `build_draft`) in `folder`, quella mostrata nella
        conferma, o nella cartella Bozze. Nulla parte."""
        s = self._s
        s.ensure()
        folder = folder or s.drafts_folder()
        uid = s.append_draft(folder, msg.as_bytes(policy=email.policy.SMTP))
        return {"folder": folder, "uid": uid, "message_id": msg["Message-ID"]}

    def _fetch(self, uids: list[str]) -> dict:
        """uid → (messaggio, metadati). Messaggi enormi: intestazioni e
        l'inizio del corpo, non decine di MB di allegati. Quelli che il server
        rifiuta finiscono in `_refused`."""
        self._refused: set[str] = set()
        if not uids:
            return {}
        s = self._s
        extra = " X-GM-LABELS" if s.gmail else ""
        typ, data = s._cmd("uid", "FETCH", ",".join(uids), f"(UID RFC822.SIZE FLAGS{extra})")
        if typ != "OK":
            raise ServerError("the server refused to send the messages")
        sizes, metas = {}, {}
        for part in data or []:
            raw = part[0] if isinstance(part, tuple) else part
            if not isinstance(raw, bytes):
                continue
            m = re.search(rb"UID (\d+)", raw)
            if m:
                uid = m.group(1).decode()
                sz = re.search(rb"RFC822\.SIZE (\d+)", raw)
                sizes[uid] = int(sz.group(1)) if sz else 0
                metas[uid] = raw
        small = [u for u in uids if u in sizes and sizes[u] <= MAX_FULL_FETCH]
        # dalle più recenti (in fondo): oltre il totale basta l'inizio
        total, batches = 0, []
        for u in reversed(small):
            total += sizes[u]
            if total > FETCH_TOTAL and batches:
                break
            if not batches or batches[-1][1] + sizes[u] > FETCH_BATCH:
                batches.append([[], 0])
            batches[-1][0].append(u)
            batches[-1][1] += sizes[u]
        whole = {u for b, _size in batches for u in b}
        big = [u for u in uids if u in sizes and u not in whole]
        out = {}
        for batch, _size in batches:        # più comandi: ognuno ha il suo tempo massimo
            typ, data = s._cmd("uid", "FETCH", ",".join(batch), "(UID BODY.PEEK[])")
            if typ != "OK":
                raise ServerError("the server refused to send the messages")
            for uid, body in _fetched(data):
                out[uid] = (email.message_from_bytes(body, policy=email.policy.default),
                            metas.get(uid, b""))
        for uid in big:
            typ, data = s._cmd("uid", "FETCH", uid,
                               f"(UID BODY.PEEK[HEADER] BODY.PEEK[TEXT]<0.{PARTIAL_TEXT}>)")
            if typ != "OK":
                self._refused.add(uid)
                continue
            # l'ordine dei pezzi lo decide il server: prima le intestazioni
            pieces = [p[1] for p in sorted((p for p in data or [] if isinstance(p, tuple)),
                                           key=lambda p: b"[HEADER]" not in p[0].upper())]
            if pieces:
                out[uid] = (email.message_from_bytes(b"".join(pieces), policy=email.policy.default),
                            metas.get(uid, b"")
                            + (b" PARTIAL" if sizes[uid] > PARTIAL_TEXT else b""))
        return out

    def close(self):
        self._s.close()

    def abort(self):
        self._s.abort()


# --------------------------------------------------------------------- bozze

def _addresses(value, field_name: str) -> list[Address]:
    """Indirizzi di To o Cc (stringa con virgole o elenco) → elenco pulito.
    Un nome con virgole o chioccioline resta un nome: lo virgoletta `Address`.
    Niente a capo né caratteri di controllo: in un'intestazione
    aggiungerebbero altre intestazioni."""
    items = value if isinstance(value, (list, tuple)) else [value or ""]
    raw = [str(x) for x in items if str(x or "").strip()]
    if any(re.search(r"[\x00-\x1f\x7f]", x) for x in raw):
        raise MailError(f"{field_name}: line breaks are not allowed")
    out = []
    for name, addr in getaddresses(raw):
        addr = addr.strip()
        if not re.fullmatch(r"[^@\s<>,;]+@[^@\s<>,;]+\.[^@\s<>,;]+", addr):
            raise MailError(f"{field_name}: {addr or name or '?'!r} is not an e-mail address")
        try:
            out.append(Address(" ".join(clean(name).split()), addr_spec=addr))
        except (ValueError, HeaderParseError):
            raise MailError(f"{field_name}: {addr!r} is not an e-mail address") from None
    if len(out) > MAX_RECIPIENTS:
        raise MailError(f"{field_name}: at most {MAX_RECIPIENTS} addresses")
    return out


_MSGID_RE = re.compile(r"<[^<>\s@]+@[^<>\s@]+>")
_REPLY_PREFIX_RE = re.compile(r"^\s*(re|r|aw|sv|rif|antw|réf)\s*(\[\d+\])?\s*:", re.IGNORECASE)
MAX_REFERENCES = 20


def reply_fields(info: dict) -> tuple[str, str, str]:
    """(In-Reply-To, References, oggetto con «Re: ») di una risposta al
    messaggio di `reply_info`, perché il programma di posta la agganci alla
    conversazione. Gli id non validi si scartano; References tiene gli
    ultimi MAX_REFERENCES."""
    msgid = next(iter(_MSGID_RE.findall(info.get("message_id") or "")), "")
    chain = _MSGID_RE.findall(info.get("references") or "") or \
        _MSGID_RE.findall(info.get("in_reply_to") or "")[:1]
    if msgid:
        chain = [m for m in chain if m != msgid] + [msgid]
    subject = (info.get("subject") or "").strip()
    if not _REPLY_PREFIX_RE.match(subject):
        subject = f"Re: {subject}" if subject else "Re:"
    return msgid, " ".join(chain[-MAX_REFERENCES:]), subject


def quoted(intro: str, text: str) -> str:
    """La mail a cui si risponde, citata in fondo alla bozza: la riga
    «Il … ha scritto:» e ogni riga del testo preceduta da «>»."""
    lines = [f"> {line}" if line.strip() else ">"
             for line in (text or "").strip().splitlines()]
    return intro + "\n" + "\n".join(lines) if lines else ""


def build_draft(sender: str, to, subject: str, body: str, cc=(),
                in_reply_to: str = "", references: str = "",
                quote: str = "") -> EmailMessage:
    """Il messaggio di una bozza: testo semplice UTF-8, mittente l'indirizzo
    dell'account, Date e Message-ID nuovi. Niente HTML né allegati. `quote`
    (da `quoted`) va in fondo, dopo il testo del modello."""
    to_list = _addresses(to, "to")
    cc_list = _addresses(cc, "cc")
    if not to_list:
        raise MailError("to: at least one recipient is needed")
    subject = str(subject or "")
    if re.search(r"[\x00-\x1f\x7f]", subject):
        raise MailError("subject: line breaks are not allowed")
    subject = subject.strip()[:MAX_SUBJECT]
    body = str(body or "").replace("\r\n", "\n")
    if not body.strip():
        raise MailError("body: the draft has no text")
    if len(body) > MAX_DRAFT_BODY:
        raise MailError(f"body: at most {MAX_DRAFT_BODY} characters")
    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = to_list
    if cc_list:
        msg["Cc"] = cc_list
    msg["Subject"] = subject
    msg["Date"] = formatdate(localtime=True)
    domain = sender.rpartition("@")[2] or None
    msg["Message-ID"] = make_msgid(domain=domain)
    for name, value in (("In-Reply-To", in_reply_to), ("References", references)):
        value = " ".join(str(value or "").split())
        if value:
            msg[name] = value
    if quote:
        body = body.rstrip() + "\n\n" + quote.replace("\r\n", "\n")
    msg.set_content(body, charset="utf-8", cte="quoted-printable")
    # i destinatari riletti dai byte che si salvano: devono essere proprio
    # quelli, o la conferma mostrerebbe altro
    back = email.message_from_bytes(msg.as_bytes(policy=email.policy.SMTP),
                                    policy=email.policy.default)
    for name, want in (("To", to_list), ("Cc", cc_list)):
        if [a for _n, a in address_list(back, name)] != [a.addr_spec for a in want]:
            raise MailError(f"{name.lower()}: these recipients cannot be written safely")
    return msg


def search_terms(query: str) -> list[str]:
    """Parole e frasi tra virgolette da cercare nel testo: fuori da Gmail le
    virgolette sono caratteri qualunque, e «"cena"» non trovava «cena»."""
    return [" ".join((a or b).split()) for a, b in re.findall(r'"([^"]*)"|([^\s"]+)', query)
            if (a or b).strip()]


def _fetched(data):
    """(uid, byte del messaggio) dalla risposta di UID FETCH ... BODY.PEEK[]."""
    parts = list(data or [])
    for i, part in enumerate(parts):
        if not isinstance(part, tuple):
            continue
        meta, body = part
        # l'uid può stare anche dopo il messaggio, nel pezzo che lo chiude
        tail = parts[i + 1] if i + 1 < len(parts) and isinstance(parts[i + 1], bytes) else b""
        m = re.search(rb"UID (\d+)", meta) or re.search(rb"UID (\d+)", tail)
        if m and isinstance(body, bytes):
            yield m.group(1).decode(), body
