"""Account del calendario dalle impostazioni (0.9): modelli già pronti,
password nel portachiavi, errori spiegati all'utente.

Senza Qt, come `mail_account`. Gli account sono in
`settings["calendar_accounts"]` (lista di dict, vedi `config.DEFAULT_SETTINGS`)
con un predefinito in `settings["calendar_default"]`.

Nel portachiavi la password è legata a server e utente insieme
(`password_key`): se in un account cambia il server, quella salvata non vale
più e va riscritta. Così non può finire a un server diverso, nemmeno
modificando settings.json a mano.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from urllib.parse import urlsplit

from . import secrets_store
from .calendar_dav import Account, CalendarError, server_url
from .i18n import N_, _


@dataclass(frozen=True)
class Preset:
    key: str
    label: str          # N_: si traduce quando si mostra
    url: str
    fixed: bool         # il server è sempre quello
    help: str           # N_, testo con link HTML


PRESETS: tuple[Preset, ...] = (
    Preset("nextcloud", "Nextcloud", "", False, N_(
        "Basta il nome del server, per esempio cloud.esempio.it. Con la verifica in due "
        "passaggi la password normale non funziona: serve una <b>password per app</b>, che "
        "si crea nelle impostazioni di sicurezza del tuo account Nextcloud.")),
    Preset("disroot", "Disroot", "https://cloud.disroot.org/", True, N_(
        "Nome utente e password dell'account Disroot. Con la verifica in due passaggi serve "
        "una <b>password per app</b>, che si crea nelle impostazioni di sicurezza di "
        "cloud.disroot.org.")),
    Preset("fastmail", "Fastmail", "https://caldav.fastmail.com/", True, N_(
        "Il nome utente è l'indirizzo Fastmail completo. Fastmail vuole una <b>password per "
        "app</b>, non quella dell'account.")),
    Preset("radicale", "Radicale", "http://localhost:5232/", False, N_(
        "Senza cifratura OllaDesk si collega solo a questo computer; un Radicale su un altro "
        "computer deve usare https://.")),
    Preset("custom", N_("Altro server CalDAV"), "", False, N_(
        "Indirizzo del server CalDAV: di solito basta il nome, altrimenti quello completo "
        "delle istruzioni del tuo servizio. OllaDesk usa solo connessioni cifrate.")),
)


def preset(key: str) -> Preset | None:
    return next((p for p in PRESETS if p.key == key), None)


class DuplicateAccount(ValueError):
    """Un altro account ha già lo stesso server e lo stesso utente."""


def new_id() -> str:
    return "c" + uuid.uuid4().hex[:8]


def server_name(url: str) -> str:
    """Il server di un indirizzo, con la porta se non è quella solita."""
    u = urlsplit(url)
    host = (u.hostname or "").lower()
    if ":" in host:
        host = f"[{host}]"
    port = u.port or 0
    return f"{host}:{port}" if port and port != {"https": 443, "http": 80}.get(u.scheme) else host


def password_key(e: dict) -> str:
    """Nome della password nel portachiavi: utente e server."""
    return f"{e['username'].lower()}@{server_name(e['url'])}"


def clean_entry(e: object) -> dict | None:
    """Una voce ripulita, None se inservibile (settings.json si può scrivere
    a mano: non deve far fallire l'avvio)."""
    if not isinstance(e, dict):
        return None

    def text(key: str) -> str:
        v = e.get(key)
        return v.strip() if isinstance(v, str) else ""
    try:
        url = server_url(text("url"))
    except CalendarError:
        return None
    if not text("id") or not text("username"):
        return None
    out = {"id": text("id"), "name": text("name"), "preset": text("preset") or "custom",
           "url": url, "username": text("username")}
    out["name"] = out["name"] or default_name(out)
    return out


def default_name(e: dict) -> str:
    return f"{e['username']} · {server_name(e['url'])}"


def entries(s: dict) -> list[dict]:
    """Gli account configurati, ripuliti; id e account ripetuti tolti."""
    out: list[dict] = []
    seen: set[str] = set()
    raw = s.get("calendar_accounts")
    for e in raw if isinstance(raw, list) else []:
        c = clean_entry(e)
        if c is None or c["id"] in seen or password_key(c) in seen:
            continue
        seen |= {c["id"], password_key(c)}
        out.append(c)
    return out


def default_entry(s: dict) -> dict | None:
    """L'account predefinito o, se non c'è più, il primo."""
    all_ = entries(s)
    return next((e for e in all_ if e["id"] == s.get("calendar_default")), all_[0] if all_ else None)


def put_entry(s: dict, e: dict) -> dict:
    """Aggiunge o sostituisce (per id) un account in `s`, che modifica."""
    c = clean_entry(e)
    if c is None:
        raise ValueError("account without id, server or user name")
    all_ = entries(s)
    if any(o["id"] != c["id"] and password_key(o) == password_key(c) for o in all_):
        raise DuplicateAccount(password_key(c))
    if any(o["id"] == c["id"] for o in all_):
        all_ = [c if o["id"] == c["id"] else o for o in all_]
    else:
        all_.append(c)
    s["calendar_accounts"] = all_
    s["calendar_default"] = default_entry(s)["id"]
    return c


def remove_entry(s: dict, account_id: str) -> None:
    """Toglie un account da `s`. Se era il predefinito, lo diventa il primo
    rimasto."""
    s["calendar_accounts"] = [e for e in entries(s) if e["id"] != account_id]
    first = default_entry(s)
    s["calendar_default"] = first["id"] if first else ""


def account_from_entry(e: dict | None, password: str | None = None) -> Account | None:
    """L'Account di una voce, con la password del portachiavi (o quella data).
    None se manca qualcosa."""
    c = clean_entry(e)
    if c is None:
        return None
    if password is None:
        password = secrets_store.load_calendar_password(password_key(c))
    return Account(c["url"], c["username"], password) if password else None


def usable(s: dict) -> tuple[list[tuple[str, Account]], list[tuple[str, bool]]]:
    """Gli account con la password nel portachiavi, (nome, Account), il
    predefinito per primo; e quelli senza, (nome, è il predefinito)."""
    first = default_entry(s)
    ready, missing = [], []
    for e in sorted(entries(s), key=lambda e: e["id"] != first["id"]) if first else []:
        account = account_from_entry(e)
        if account is None:
            missing.append((e["name"], e["id"] == first["id"]))
        else:
            ready.append((e["name"], account))
    return ready, missing


def configured(s: dict) -> bool:
    """C'è almeno un account con la password."""
    return any(account_from_entry(e) is not None for e in entries(s))


def explain(err: str, account: Account | None = None) -> str:
    """Il messaggio di CalendarError (inglese, per il modello) spiegato
    all'utente, col server che ha risposto."""
    low = err.lower()
    host = server_name(account.url) if account is not None else ""
    if "refused the user name" in low:
        return _("{host} ha risposto, ma non accetta questo nome utente con questa password. "
                 "Con la verifica in due passaggi serve una password per app.").format(host=host)
    if "http 429" in low:
        return _("{host} ha ricevuto troppi tentativi: aspetta qualche minuto e riprova.").format(host=host)
    if "certificate" in low:
        return _("Il certificato del server non è valido: controlla l'indirizzo del server.")
    if "must start with https" in low:
        return _("L'indirizzo deve cominciare con https://. Senza cifratura OllaDesk si collega "
                 "solo a questo computer.")
    if "must not contain a user name" in low:
        return _("Togli nome utente e password dall'indirizzo: vanno nei loro campi.")
    if "address is not valid" in low:
        return _("L'indirizzo del server non è valido.")
    if "another address" in low:
        return _("{host} rimanda a un altro server, a cui la password non è stata mandata. "
                 "Scrivi l'indirizzo completo del calendario.").format(host=host)
    if "no caldav calendar" in low or "propfind with http" in low or "invalid answer" in low:
        return _("Su {host} non trovo un calendario CalDAV: controlla l'indirizzo.").format(host=host)
    if "in time" in low:
        return _("{host} non ha risposto in tempo.").format(host=host)
    if "could not connect" in low:
        return _("Server non raggiungibile: controlla indirizzo e connessione.")
    if "stopped" in low:
        return _("Prova interrotta.")
    return _("Errore del server del calendario: {err}").format(err=err)


def remote_ollama_note(ollama_host: str) -> str:
    """Avviso se Ollama è su un altro computer: gli appuntamenti che il
    modello legge viaggiano fino a lì. Vuoto se è locale."""
    from .mail_account import remote_ollama_name
    name = remote_ollama_name(ollama_host)
    return _("⚠ Il server Ollama è su un altro computer ({host}): gli appuntamenti che il "
             "modello legge viaggiano fino a lì.").format(host=name) if name else ""
