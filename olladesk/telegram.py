"""Invio di un messaggio a Telegram con il bot dell'utente, e ciò che si copre prima.

Solo in uscita: si usa `sendMessage` e nient'altro, OllaDesk non legge
messaggi e non riceve comandi. Il token sta nell'indirizzo della richiesta,
quindi il testo delle eccezioni non si mostra e non si registra mai: gli
errori sono codici, spiegati da `explain`.
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request

from PySide6.QtCore import QThread, Signal

from . import net, secrets_store
from .i18n import _

API_ROOT = "https://api.telegram.org"
MAX_TEXT = 3500              # il limite di Telegram è 4096
TIMEOUT = 30
HIDDEN = "[…]"

_TOKEN_RE = re.compile(r"\d{5,20}:[A-Za-z0-9_-]{20,100}")
_CHAT_RE = re.compile(r"-?\d{1,20}|@[A-Za-z][A-Za-z0-9_]{3,40}")


def valid_token(token: str) -> bool:
    return bool(_TOKEN_RE.fullmatch(token))


def valid_chat(chat: str) -> bool:
    return bool(_CHAT_RE.fullmatch(chat))


# -------------------------------------------------------- dati da coprire

_DATE = r"(?<!\d)(?:\d{4}-\d{2}-\d{2}|\d{1,2}[/.\-]\d{1,2}[/.\-]\d{2,4})(?!\d)"
_NUMBER = r"\d(?:[\d.,'’\u00a0\u202f ]*\d)?"
_CURRENCY = r"(?:[€$£¥]|\b(?:EUR|USD|GBP|CHF|JPY|euros?|dollar[ios]?|dollars?|sterline|pounds?|franchi|francs?|Franken)\b)"
_FILES = ("pdf|docx?|xlsx?|xlsm|pptx?|od[tsp]|csv|tsv|txt|md|rtf|eml|msg|ics|vcf|xml|p7m|p7s|json|html?|"
          "jpe?g|png|gif|webp|heic|tiff?|zip|rar|7z|tar|gz")

# domini scritti senza «https://»
_TLDS = ("com|org|net|info|biz|edu|gov|app|dev|cloud|shop|store|online|site|email|"
         "it|eu|de|fr|es|uk|us|ch|at|be|nl|pt|pl|ie|se|dk|io|me|co|ai|tv")

# nell'ordine: un indirizzo web contiene punti e numeri che le altre regole
# spezzerebbero
_RULES = [
    _TOKEN_RE,
    re.compile(r"\b(?:https?://|www\.)\S+", re.I),
    re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"),
    # IBAN, anche a gruppi di quattro
    re.compile(r"\b[A-Z]{2}\d{2}(?:[ \u00a0]{0,2}[A-Z0-9]{4}){2,7}(?:[ \u00a0]{0,2}[A-Z0-9]{1,3})?\b"),
    re.compile(r"\b[a-z]{2}[ \u00a0]?\d{2}(?:[ \u00a0]{0,2}[a-z0-9]){11,30}\b(?<=\d)", re.I),
    re.compile(r"\b[A-Z]{6}\d{2}[A-Z]\d{2}[A-Z]\d{3}[A-Z]\b", re.I),     # codice fiscale
    # percorsi e nomi di file, anche con gli spazi: fra virgolette, fra due
    # barre, o parole con la maiuscola e numeri prima dell'estensione
    re.compile(r"\b[A-Za-z]:\\(?:[^\\\n]{1,80}\\)*\S*"),
    re.compile(rf"[«\"“'‘`][^«»\"“”`\n]{{1,200}}\.(?:{_FILES})[»\"”'’`]", re.I),
    re.compile(rf"(?<![\w/])~?/?[^\s/]+/(?:[^/\n]{{1,80}}/)*[^/\n]{{0,80}}?\.(?:{_FILES})\b", re.I),
    # «/home/anna/Fatture 2026/Rossi Mario»: dopo lo spazio continuano maiuscole e numeri
    re.compile(r"(?<![\w/])~?/(?:[^\s/][^/\n]{0,80}/)*[^\s/]+(?:(?<![.,;:!?/])[ \u00a0][A-Z0-9][^\s/]*)*/?"),
    re.compile(rf"(?:(?-i:\b[A-Z0-9][\w()\-]*)[ \u00a0])*(?<![\w()\-.])[\w()\-.]+\.(?:{_FILES})\b", re.I),
    re.compile(rf"(?<![\w.-])(?:[a-z0-9][a-z0-9-]{{0,62}}\.){{1,6}}(?:(?:{_TLDS})\b(?:[/:?#]\S*)?|[a-z]{{2,}}/\S+)", re.I),
]
_MONEY = re.compile(rf"(?P<date>{_DATE})|{_CURRENCY}\s?{_NUMBER}|{_NUMBER}\s?(?:k|mila|mln)?\s?{_CURRENCY}"
                    r"|(?<![\d.,/:\-])\d{1,3}(?:[.,'’ ]?\d{3})*[.,]\d{2}(?![.,/:\-]?\d)", re.I)
# telefoni, carte, numeri di conto e di pratica
_LONG = re.compile(rf"(?P<date>{_DATE})|(?<!\w)\+?\d(?:[ .\-/]?\d){{7,}}(?!\w)")


def _keep_dates(m: re.Match) -> str:
    return m.group() if m.group("date") else HIDDEN


def mask(text: str, known: list[str] | None = None) -> str:
    """Copre importi, email, IBAN, numeri lunghi, link, percorsi e nomi di file.

    `known`: percorsi e nomi che si conoscono già (le cartelle dell'attività),
    coperti anche se contengono spazi. I nomi di persone e aziende non si
    riconoscono. Nel dubbio copre: una versione «1.26» sembra un importo.
    """
    for item in sorted({k for k in known or [] if len(k) > 2}, key=len, reverse=True):
        text = re.sub(rf"(?<!\w){re.escape(item)}(?!\w)", HIDDEN, text, flags=re.I)
    for rule in _RULES:
        text = rule.sub(HIDDEN, text)
    return _LONG.sub(_keep_dates, _MONEY.sub(_keep_dates, text))


# ------------------------------------------------------------------ invio

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_a, **_k):
        return None          # il messaggio va solo a Telegram


def send(token: str, chat: str, text: str) -> str:
    """Manda il messaggio. "" se è riuscito, altrimenti un codice di `explain`."""
    if not valid_token(token):
        return "token"
    if not valid_chat(chat):
        return "chat"
    if os.environ.get("OLLADESK_TEST") and API_ROOT.startswith("https:"):
        return "network"     # i test non scrivono al bot vero
    body = {"chat_id": chat, "text": text, "link_preview_options": {"is_disabled": True}}
    try:
        req = urllib.request.Request(f"{API_ROOT}/bot{token}/sendMessage", method="POST",
                                     data=json.dumps(body).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
        opener = urllib.request.build_opener(
            urllib.request.HTTPSHandler(context=net.tls_context()), _NoRedirect)
        with opener.open(req, timeout=TIMEOUT) as resp:
            data = json.loads(resp.read(100_000))
        return "" if isinstance(data, dict) and data.get("ok") is True else "server"
    except urllib.error.HTTPError as e:
        code = e.code
        e.close()
        return {401: "token", 404: "token", 400: "chat", 403: "chat", 429: "limit"}.get(code, "server")
    except ValueError:
        return "server"
    except Exception:        # il testo può contenere l'indirizzo, quindi il token
        return "network"


def explain(code: str) -> str:
    return {
        "token": _("Telegram non riconosce il token del bot: controllalo in Impostazioni → Telegram."),
        "chat": _("Il bot non può scrivere a questa chat: controlla l'ID e, se la chat è con te, "
                  "apri il bot su Telegram e premi «Avvia»."),
        "limit": _("Telegram ha ricevuto troppi messaggi dal bot: riprova più tardi."),
        "server": _("Telegram ha risposto con un errore: riprova più tardi."),
        "network": _("Telegram non si raggiunge: controlla la connessione."),
        "keyring": _("Il token del bot non si legge dal portachiavi."),
    }.get(code, "")


def privacy_note() -> str:
    return _("Su Telegram escono il nome dell'attività, l'esito e un breve resoconto scritto dal "
             "modello. OllaDesk copre importi, indirizzi email, IBAN, numeri lunghi, link e nomi di "
             "file, ma non riconosce i nomi di persone e aziende. Le chat con i bot non sono "
             "cifrate end-to-end.")


def configured(settings: dict) -> bool:
    return valid_chat(str(settings.get("telegram_chat") or "")) and \
        bool(secrets_store.load_telegram_token())


class SendWorker(QThread):
    done = Signal(str)       # "" o un codice di `explain`

    def __init__(self, token: str, chat: str, text: str, parent=None):
        super().__init__(parent)
        self._args = (token, chat, text)
        self._stopped = False

    def stop(self) -> None:
        self._stopped = True

    def run(self) -> None:
        code = send(*self._args)
        if not self._stopped:
            self.done.emit(code)
