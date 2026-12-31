"""Account di posta dalle impostazioni (0.7): modelli già pronti, password nel
portachiavi, prova della connessione ed errori spiegati all'utente.

Senza Qt: la pagina «Posta» delle Impostazioni (widgets/settings_dialog.py)
e il motore lo usano entrambi. Dalla 0.8 più account in
`settings["mail_accounts"]` (lista di dict, vedi `config.DEFAULT_SETTINGS`)
con un predefinito in `settings["mail_default"]`; la password è nel
portachiavi per indirizzo, quindi due account non possono avere lo stesso
indirizzo.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass

from . import secrets_store
from .i18n import N_, _
from .mail import Account


@dataclass(frozen=True)
class Preset:
    key: str
    label: str          # N_: si traduce quando si mostra
    host: str
    port: int
    security: str
    help: str           # N_, testo con link HTML


PRESETS: tuple[Preset, ...] = (
    Preset("gmail", "Gmail", "imap.gmail.com", 993, "tls", N_(
        "Gmail vuole una <b>password per le app</b>, non quella dell'account: si crea "
        "da <a href=\"https://myaccount.google.com/apppasswords\">myaccount.google.com/"
        "apppasswords</a> (serve la verifica in due passaggi). L'accesso IMAP è già "
        "attivo negli account Gmail.")),
    Preset("disroot", "Disroot", "disroot.org", 993, "tls", N_(
        "Disroot usa la password normale dell'account.")),
    Preset("proton", "Proton Mail Bridge", "127.0.0.1", 1143, "starttls", N_(
        "Proton Mail si legge attraverso <b>Proton Mail Bridge</b>, che deve essere "
        "avviato. Nome utente e password sono quelli che mostra il Bridge, non quelli "
        "dell'account Proton.")),
    Preset("custom", N_("Altro server IMAP"), "", 993, "tls", N_(
        "Indirizzo e porta del server IMAP sono nelle istruzioni del tuo servizio di "
        "posta. OllaDesk usa solo connessioni cifrate.")),
)


def preset(key: str) -> Preset | None:
    return next((p for p in PRESETS if p.key == key), None)


_SECURITY = ("tls", "starttls")


class DuplicateAddress(ValueError):
    """Un altro account ha già questo indirizzo (la password nel portachiavi
    è per indirizzo: due account la sovrascriverebbero a vicenda)."""


def new_id() -> str:
    return "m" + uuid.uuid4().hex[:8]


def _clean(e: object) -> dict | None:
    """Una voce di mail_accounts ripulita, None se inservibile.

    settings.json si può scrivere a mano: tipi sbagliati diventano i valori
    predefiniti invece di far fallire l'avvio."""
    if not isinstance(e, dict):
        return None
    def text(key: str) -> str:
        v = e.get(key)
        return v.strip() if isinstance(v, str) else ""
    aid, address, host = text("id"), text("address"), text("host")
    if not aid or not address or not host:
        return None
    try:
        port = int(e.get("port") or 993)
    except (TypeError, ValueError, OverflowError):
        port = 993
    if not 0 < port < 65536:
        port = 993
    security = e.get("security") if e.get("security") in _SECURITY else "tls"
    return {"id": aid, "name": text("name") or address, "preset": text("preset") or "custom",
            "address": address, "username": text("username"), "host": host,
            "port": port, "security": security}


def entries(s: dict) -> list[dict]:
    """Gli account configurati, ripuliti; id e indirizzi ripetuti tolti
    (resta il primo)."""
    out: list[dict] = []
    ids: set[str] = set()
    addresses: set[str] = set()
    raw = s.get("mail_accounts")
    for e in raw if isinstance(raw, list) else []:
        c = _clean(e)
        if c is None or c["id"] in ids or c["address"].lower() in addresses:
            continue
        ids.add(c["id"])
        addresses.add(c["address"].lower())
        out.append(c)
    return out


def entry(s: dict, account_id: str) -> dict | None:
    return next((e for e in entries(s) if e["id"] == account_id), None)


def default_entry(s: dict) -> dict | None:
    """L'account predefinito: quello di mail_default o, se non c'è più, il primo."""
    all_ = entries(s)
    return next((e for e in all_ if e["id"] == s.get("mail_default")), all_[0] if all_ else None)


def put_entry(s: dict, e: dict, make_default: bool = False) -> dict:
    """Aggiunge o sostituisce (per id) un account in `s`, che modifica.

    DuplicateAddress se un altro account ha lo stesso indirizzo. Il primo
    account diventa il predefinito."""
    c = _clean(e)
    if c is None:
        raise ValueError("account without id, address or server")
    all_ = entries(s)
    if any(o["id"] != c["id"] and o["address"].lower() == c["address"].lower() for o in all_):
        raise DuplicateAddress(c["address"])
    for i, o in enumerate(all_):
        if o["id"] == c["id"]:
            all_[i] = c
            break
    else:
        all_.append(c)
    s["mail_accounts"] = all_
    if make_default or not any(o["id"] == s.get("mail_default") for o in all_):
        s["mail_default"] = c["id"] if make_default else all_[0]["id"]
    return c


def remove_entry(s: dict, account_id: str) -> dict | None:
    """Toglie un account da `s` e ne restituisce la voce (per togliere anche
    la password dal portachiavi). Se era il predefinito, lo diventa il primo
    rimasto."""
    all_ = entries(s)
    gone = next((e for e in all_ if e["id"] == account_id), None)
    if gone is None:
        return None
    rest = [e for e in all_ if e["id"] != account_id]
    s["mail_accounts"] = rest
    if s.get("mail_default") == account_id or not rest:
        s["mail_default"] = rest[0]["id"] if rest else ""
    return gone


def account_from_entry(e: dict | None, password: str | None = None) -> Account | None:
    """L'Account di una voce, con la password del portachiavi (o quella data).
    None se manca qualcosa: indirizzo, server o password."""
    c = _clean(e)
    if c is None:
        return None
    if password is None:
        password = secrets_store.load_mail_password(c["address"])
    if not password:
        return None
    return Account(c["address"], c["host"], password=password, port=c["port"],
                   security=c["security"], username=c["username"])


def account_from_settings(s: dict, password: str | None = None,
                          account_id: str | None = None) -> Account | None:
    """L'account indicato o il predefinito, pronto per collegarsi."""
    e = entry(s, account_id) if account_id else default_entry(s)
    return account_from_entry(e, password)


def configured(s: dict) -> bool:
    """C'è almeno un account con la password nel portachiavi: una chat può
    usarne uno diverso dal predefinito, che si prova per primo."""
    first = default_entry(s)
    rest = [e for e in entries(s) if first is None or e["id"] != first["id"]]
    return any(account_from_entry(e) is not None for e in [first, *rest] if e)


def explain(err: str, account: Account | None = None) -> str:
    """Il messaggio di MailError (inglese, per il modello) spiegato all'utente."""
    low = err.lower()
    gmail = account is not None and account.host.endswith(("gmail.com", "googlemail.com"))
    if "certificate" in low:
        return _("Il certificato del server non è valido: controlla l'indirizzo del server.")
    if "login refused" in low:
        if gmail:
            return _("Gmail ha rifiutato l'accesso. Serve una password per le app, non la "
                     "password dell'account Google.")
        return _("Il server ha rifiutato nome utente o password.")
    if "only to this computer" in low:
        return _("Senza cifratura OllaDesk si collega solo a questo computer.")
    if "cannot reach" in low:
        if account is not None and account.host in ("127.0.0.1", "::1", "localhost"):
            return _("Nessuna risposta su questo computer: il programma ponte (per esempio "
                     "Proton Mail Bridge) è avviato?")
        if "wrong version number" in low or "unexpected eof" in low:
            return _("Il server non risponde come previsto: controlla porta e sicurezza "
                     "(993 con TLS, 143 con STARTTLS).")
        return _("Server non raggiungibile: controlla indirizzo, porta e connessione.")
    if "stopped" in low:
        return _("Prova interrotta.")
    return _("Errore del server di posta: {err}").format(err=err)


def remote_ollama_name(ollama_host: str) -> str:
    """Il computer del server Ollama, vuoto se è questo."""
    from urllib.parse import urlparse

    from .updater import is_local_host
    if is_local_host(ollama_host):
        return ""
    url = ollama_host if "//" in (ollama_host or "") else "http://" + (ollama_host or "")
    try:
        return urlparse(url).hostname or ollama_host
    except ValueError:
        return ollama_host


def remote_files_note(ollama_host: str) -> str:
    """Lo stesso avviso di `remote_ollama_note`, per le cartelle e i file scelti."""
    name = remote_ollama_name(ollama_host)
    return _("⚠ Il server Ollama è su un altro computer ({host}): il testo dei file che il "
             "modello legge viaggia fino a lì.").format(host=name) if name else ""


def remote_ollama_note(ollama_host: str) -> str:
    """Avviso (M6) se il server Ollama non è su questo computer: il testo
    delle mail che il modello legge viaggia fino a quel server. Vuoto se è
    locale."""
    name = remote_ollama_name(ollama_host)
    if not name:
        return ""
    return _("⚠ Il server Ollama è su un altro computer ({host}): il testo delle mail che il "
             "modello legge viaggia fino a lì.").format(host=name)
