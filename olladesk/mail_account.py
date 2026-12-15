"""Account di posta dalle impostazioni (0.7): modelli già pronti, password nel
portachiavi, prova della connessione ed errori spiegati all'utente.

Senza Qt: la pagina «Posta» delle Impostazioni (widgets/settings_dialog.py)
e il motore lo usano entrambi. Un account solo (scelta del 2026-12-15).
"""
from __future__ import annotations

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


def account_from_settings(s: dict, password: str | None = None) -> Account | None:
    """L'account configurato, con la password del portachiavi (o quella data).

    None se manca qualcosa: indirizzo, server o password."""
    address = str(s.get("mail_address") or "").strip()
    host = str(s.get("mail_host") or "").strip()
    if not address or not host:
        return None
    if password is None:
        password = secrets_store.load_mail_password(address)
    if not password:
        return None
    security = s.get("mail_security") if s.get("mail_security") in ("tls", "starttls") else "tls"
    try:
        port = int(s.get("mail_port") or 993)
    except (TypeError, ValueError):
        port = 993
    return Account(address, host, password=password, port=port, security=security,
                   username=str(s.get("mail_username") or "").strip())


def configured(s: dict) -> bool:
    return account_from_settings(s) is not None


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


def remote_ollama_note(ollama_host: str) -> str:
    """Avviso (M6) se il server Ollama non è su questo computer: il testo
    delle mail che il modello legge viaggia fino a quel server. Vuoto se è
    locale."""
    from urllib.parse import urlparse

    from .updater import is_local_host
    if is_local_host(ollama_host):
        return ""
    url = ollama_host if "//" in (ollama_host or "") else "http://" + (ollama_host or "")
    try:
        name = urlparse(url).hostname or ollama_host
    except ValueError:
        name = ollama_host
    return _("⚠ Il server Ollama è su un altro computer ({host}): il testo delle mail che il "
             "modello legge viaggia fino a lì.").format(host=name)
