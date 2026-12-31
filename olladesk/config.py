"""Persistenza di impostazioni, parametri dei modelli e conversazioni.

I file vivono in ``$XDG_CONFIG_HOME/olladesk`` (di default ``~/.config/olladesk``).
"""
from __future__ import annotations

import hashlib
import ipaddress
import json
import os
import re
import shutil
import time
import urllib.parse
import uuid
from pathlib import Path
from typing import Any, Iterable

from . import servers
from .i18n import _

APP_NAME = "olladesk"
LEGACY_APP_NAME = "ollama-gui"   # nome usato prima del rebranding: i dati vengono migrati

DEFAULT_SETTINGS: dict[str, Any] = {
    "host": "http://localhost:11434",    # indirizzo del server in uso
    # server a cui collegarsi (servers.py, 0.12): {"id", "name", "host",
    # "model"}; "server" è l'id di quello in uso. servers.sync li accorda con
    # "host" a ogni lettura e salvataggio
    "servers": [],
    "server": "",
    "theme": "dark",            # "dark" | "light" | "system"
    "language": "auto",         # "auto" (lingua del sistema) | "it" | "en" | "fr" | "de" | "es"
    "font_size": 10,
    "send_on_enter": True,
    "show_timestamps": False,
    "show_suggestions": True,   # esempi di domanda nella pagina iniziale
    "stream": True,
    "thinking": True,           # False → invia "think": false (disattiva il ragionamento)
    # livello di ragionamento scelto per modello: {modello: "low"…}; chi non
    # c'è usa il predefinito del modello (engine.think_level)
    "think_levels": {},
    "history_limit": 20,        # messaggi di cronologia inviati come contesto
    "system_prompt": "",
    "web_results": 5,           # risultati di ricerca web allegati al contesto
    "web_provider": "duckduckgo",   # "duckduckgo" | "ollama" | "searxng"
    # provider di riserva se il principale fallisce: "" = nessuno (la query
    # non va a un servizio che l'utente non ha scelto)
    "web_fallback": "",
    "web_api_key": "",          # chiave API per il provider "ollama" (ollama.com)
    "web_searxng_url": "http://localhost:8888",  # istanza SearXNG personale
    # icona nella tray: chiusura (X) ridotta a icona invece di uscire
    "tray_icon": True,
    "close_to_tray": True,
    # companion web: OllaDesk dal telefono nella rete locale (companion.py)
    "companion": False,
    "companion_port": 8765,
    # aggiornamenti di OllaDesk (solo avviso): vedi app_update.py
    "app_update_check": True,       # controllo automatico all'avvio (max 1 volta al giorno)
    "app_update_last_check": 0.0,   # epoch dell'ultimo controllo riuscito
    "app_update_skip": "",          # versione per cui l'utente ha scelto «Salta»
    # aggiornamenti di Ollama: controllo all'avvio (max 1 volta al giorno) e
    # ultima versione trovata, per il badge nella barra superiore
    "ollama_update_check": True,
    "ollama_update_last_check": 0.0,
    "ollama_latest": "",
    # archivio: le chat senza messaggi da N giorni vanno nell'archivio
    # all'avvio (0 = mai, solo a mano)
    "archive_after_days": 0,
    # posta (mail.py, mail_account.py, 0.8): più account, ognuno un dict
    # {"id", "name", "preset", "address", "username", "host", "port",
    # "security"}; la password è nel portachiavi per indirizzo, mai qui.
    # Le chiavi piatte mail_* della 0.7 diventano il primo account in
    # load_settings (_legacy_mail_account).
    "mail_accounts": [],
    "mail_default": "",         # id dell'account predefinito
    # calendario (calendar_account.py, 0.9): {"id", "name", "preset", "url",
    # "username"}; la password è nel portachiavi per utente e server
    "calendar_accounts": [],
    "calendar_default": "",
    # avviso delle attività su Telegram (telegram.py, 0.12): chat a cui
    # scrive il bot; il token è nel portachiavi, mai qui
    "telegram_chat": "",
}


def _is_real_config(base: Path) -> bool:
    """True se `base` è la cartella di configurazione vera dell'utente."""
    try:
        return base.expanduser().resolve() == (Path.home() / ".config").resolve()
    except OSError:
        return False


def config_dir() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    if os.environ.get("OLLADESK_TEST") and _is_real_config(Path(base)):
        # i test impostano OLLADESK_TEST e una configurazione temporanea: se
        # qualcosa arriva qui con quella vera, il test fallisce invece di
        # sovrascrivere le impostazioni di chi lo lancia
        raise RuntimeError(f"test senza configurazione isolata: {base}")
    d = Path(base) / APP_NAME
    if not d.exists():
        legacy = Path(base) / LEGACY_APP_NAME
        if legacy.exists():
            # prima installazione col nuovo nome: recupera i dati del vecchio
            try:
                shutil.copytree(legacy, d)
            except OSError:
                pass
    d.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(d, 0o700)   # contiene conversazioni e (eventuali) chiavi API
    except OSError:
        pass
    return d


def _read_json(path: Path, fallback: Any) -> Any:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return fallback


def _write_json(path: Path, data: Any) -> bool:
    """Scrittura atomica (file temporaneo + rename). False se non riuscita."""
    tmp = path.with_suffix(".tmp")
    try:
        try:
            text = json.dumps(data, ensure_ascii=False, indent=2)
            text.encode("utf-8")
        except UnicodeEncodeError:
            # nomi di file non UTF-8 (byte surrogati di Path): in UTF-8 non si
            # scrivono, con gli escape \udcxx sì, e json.load li ridà uguali
            text = json.dumps(data, ensure_ascii=True, indent=2)
        # 0600 fin dalla creazione: niente letture da altri utenti
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            # senza fsync un calo di corrente dopo il rename può lasciare
            # un file vuoto al posto di quello vecchio
            os.fsync(fh.fileno())
        tmp.replace(path)
        os.chmod(path, 0o600)
        return True
    except (OSError, TypeError, ValueError):   # ValueError: anche i riferimenti circolari
        try:
            tmp.unlink()
        except OSError:
            pass
        return False


# ---------------------------------------------------------------- impostazioni

# copia di un settings.json illeggibile fatta in questa sessione (vedi
# load_settings): la finestra principale lo dice all'utente
_settings_backup: Path | None = None


def settings_backup() -> Path | None:
    """Copia del settings.json trovato illeggibile all'avvio, se c'è stata."""
    return _settings_backup


def _backup_unreadable_settings(path: Path) -> None:
    """Conserva un settings.json esistente ma illeggibile prima che il primo
    salvataggio lo sostituisca con i predefiniti: il contenuto (e l'indizio
    di chi l'ha rovinato) non va perso."""
    global _settings_backup
    if _settings_backup is not None:
        return   # già copiato in questa sessione
    dest = path.with_name(f"settings.json.corrupt-{time.strftime('%Y%m%d-%H%M%S')}")
    try:
        shutil.copy2(path, dest)
        os.chmod(dest, 0o600)
    except OSError:
        return
    _settings_backup = dest


def load_settings() -> dict:
    path = config_dir() / "settings.json"
    data = _read_json(path, None)
    if not isinstance(data, dict):
        # JSON non valido, vuoto, non un oggetto o non leggibile: si riparte
        # dai predefiniti, ma prima si conserva il file com'era
        if path.exists():
            _backup_unreadable_settings(path)
        data = {}
    out = dict(DEFAULT_SETTINGS)
    for k, v in data.items():
        if k in out:
            v = _coerce_setting(v, DEFAULT_SETTINGS[k])
            if v is not None:
                out[k] = v
    if "mail_accounts" not in data:
        legacy = _legacy_mail_account(data)
        if legacy is not None:
            out["mail_accounts"] = [legacy]
            out["mail_default"] = legacy["id"]
    servers.sync(out)
    return out


def _legacy_mail_account(data: dict) -> dict | None:
    """L'account della 0.7 (chiavi piatte mail_*) come primo della lista.

    L'id dipende dall'indirizzo, così è lo stesso a ogni avvio finché il
    file non viene salvato con la lista nuova (le chiavi vecchie spariscono
    al primo salvataggio, come tutte quelle che non sono nei predefiniti).
    La password resta dov'era: nel portachiavi la chiave è già l'indirizzo.
    """
    address = data.get("mail_address")
    host = data.get("mail_host")
    if not (isinstance(address, str) and address.strip()
            and isinstance(host, str) and host.strip()):
        return None
    address = address.strip()
    try:
        port = int(data.get("mail_port") or 993)
    except (TypeError, ValueError, OverflowError):
        port = 993
    security = data.get("mail_security")
    preset = data.get("mail_preset")
    username = data.get("mail_username")
    return {
        "id": "m" + hashlib.sha1(address.lower().encode()).hexdigest()[:8],
        "name": address,
        "preset": preset if isinstance(preset, str) and preset else "custom",
        "address": address,
        "username": username.strip() if isinstance(username, str) else "",
        "host": host.strip(),
        "port": port,
        "security": security if security in ("tls", "starttls") else "tls",
    }


def _coerce_setting(value: Any, default: Any) -> Any:
    """Il valore se è del tipo del predefinito (o vi si converte), altrimenti None.

    settings.json può essere scritto a mano, corrotto o importato da un'altra
    installazione (F4): un numero come testo o un tipo sbagliato faceva
    fallire l'avvio (tema, porta della companion) o l'invio.
    """
    if isinstance(default, bool):
        return value if isinstance(value, bool) else None
    if isinstance(default, int):
        if isinstance(value, bool):
            return None
        try:
            return int(value)
        except (TypeError, ValueError, OverflowError):
            return None
    if isinstance(default, float):
        if isinstance(value, bool):
            return None
        try:
            return float(value)
        except (TypeError, ValueError, OverflowError):
            return None
    if default is None or isinstance(value, type(default)):
        return value
    return None


def legacy_share_port() -> int | None:
    """Porta della condivisione dell'API (rimossa nella 0.3), se era attiva.

    `load_settings` scarta già le chiavi share_* e il primo salvataggio le
    toglie dal file: questa lettura grezza serve solo a spiegarlo all'utente
    una volta.
    """
    data = _read_json(config_dir() / "settings.json", {})
    if not (isinstance(data, dict) and data.get("share_api")):
        return None
    try:
        return int(data.get("share_port", 11434))
    except (TypeError, ValueError):
        return 11434


_settings_frozen = False
MAIL_ACCOUNT_KEYS = ("id", "name", "preset", "address", "username", "host", "port", "security")
CALENDAR_ACCOUNT_KEYS = ("id", "name", "preset", "url", "username")


def freeze_settings() -> None:
    """Da qui all'uscita save_settings non scrive più.

    Dopo un'importazione dalle Impostazioni (F4) l'app si chiude, ma la
    finestra ha in memoria le impostazioni di prima: un salvataggio in coda
    (controllo degli aggiornamenti finito durante il riepilogo, companion…)
    riscriverebbe settings.json appena importato.
    """
    global _settings_frozen
    _settings_frozen = True


def save_settings(settings: dict) -> bool:
    if _settings_frozen:
        return False
    merged = {**DEFAULT_SETTINGS, **settings}
    for name, keys in (("mail_accounts", MAIL_ACCOUNT_KEYS),
                       ("calendar_accounts", CALENDAR_ACCOUNT_KEYS)):
        accounts = merged.get(name)
        if isinstance(accounts, list):
            # solo i campi noti: una "password" aggiunta a mano non resta nel file
            merged[name] = [{k: v for k, v in e.items() if k in keys}
                            for e in accounts if isinstance(e, dict)]
    servers.sync(merged)
    return _write_json(config_dir() / "settings.json", merged)


def _is_local_host(name: str) -> bool:
    """Indirizzo di questo computer: localhost (anche .localdomain e
    *.localhost), tutto 127.0.0.0/8, ::1 e 0.0.0.0."""
    name = name.lower().rstrip(".")
    if name in ("localhost", "localhost.localdomain") or name.endswith(".localhost"):
        return True
    try:
        ip = ipaddress.ip_address(name)
    except ValueError:
        return False
    return ip.is_loopback or ip.is_unspecified


def reset_share_host(settings: dict, share_port: int) -> bool:
    """Riporta «Server Ollama» al predefinito se puntava alla condivisione.

    Con la condivisione dell'API attiva (fino alla 0.2.x) OllaDesk avviava
    un suo `ollama serve` su un'altra porta (spesso 11435) e il campo poteva
    puntare lì: dalla 0.3 quell'istanza non esiste più e OllaDesk restava
    offline finché l'utente non correggeva l'indirizzo a mano. Vale solo per
    un indirizzo locale su quella porta; restituisce True se l'ha cambiato.
    """
    default = DEFAULT_SETTINGS["host"]
    host = str(settings.get("host", "")).strip()
    if host and "://" not in host:
        host = "http://" + host   # «localhost:11435» salvato senza schema
    try:
        parts = urllib.parse.urlsplit(host)
        port = parts.port
    except ValueError:
        return False
    if share_port == 11434 or port != share_port or not _is_local_host(parts.hostname or ""):
        return False
    settings["host"] = default
    servers.sync(settings)
    return True


# ---------------------------------------------------- parametri per modello

def load_model_params() -> dict:
    """{modello: {parametro: {"enabled": bool, "value": ...}}}"""
    data = _read_json(config_dir() / "model_params.json", {})
    return data if isinstance(data, dict) else {}


def save_model_params(params: dict) -> bool:
    return _write_json(config_dir() / "model_params.json", params)


def _contexts_path() -> Path:
    return config_dir() / "contexts.json"


def load_contexts(host: str) -> dict[str, dict]:
    """Finestre di contesto viste su un server: {modello: {"digest", "ctx"}}.
    Le voci malformate si saltano."""
    data = _read_json(_contexts_path(), {})
    seen = data.get(host) if isinstance(data, dict) else None
    return {name: e for name, e in (seen.items() if isinstance(seen, dict) else ())
            if isinstance(e, dict) and isinstance(e.get("digest"), str)
            and type(e.get("ctx")) is int and e["ctx"] > 0}


def save_contexts(host: str, seen: dict[str, dict]) -> bool:
    data = _read_json(_contexts_path(), {})
    data = data if isinstance(data, dict) else {}
    data[host] = seen
    return _write_json(_contexts_path(), data)


# ------------------------------------------------------------ conversazioni
# Ogni conversazione vive in un proprio file (chats/<id>.json); l'indice con
# i soli metadati sta in chats/index.json. Salvare un messaggio non riscrive
# più tutto l'archivio, e gli allegati restano come percorsi, non come testo.

def chats_dir() -> Path:
    d = config_dir() / "chats"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _chats_index_path() -> Path:
    return config_dir() / "chats" / "index.json"


# id delle conversazioni: new_chat_id() produce 12 cifre esadecimali; la
# companion accetta dalla rete solo id in questa forma
CHAT_ID_PATTERN = r"[A-Za-z0-9_-]{1,64}"


def _chat_path(chat_id: object) -> Path | None:
    """File della conversazione, o None se l'id non è valido.

    Un id come «../settings» o «index» non deve mai indicare un file diverso
    da chats/<id>.json.
    """
    if not isinstance(chat_id, str) or chat_id == "index":
        return None
    if not re.fullmatch(CHAT_ID_PATTERN, chat_id):
        return None
    return chats_dir() / f"{chat_id}.json"


def _migrate_legacy_chats() -> None:
    """Converte il vecchio chats.json monolitico nei file per conversazione."""
    legacy = config_dir() / "chats.json"
    if not legacy.exists():
        return
    chats = _read_json(legacy, [])
    if isinstance(chats, list):
        for c in chats:
            if isinstance(c, dict) and c.get("id") and isinstance(c.get("messages"), list):
                save_chat(c)   # scrive il file dedicato e aggiorna l'indice
    try:
        legacy.rename(legacy.with_suffix(".json.bak"))
    except OSError:
        pass


def chat_project(chat: dict) -> str:
    """Id del progetto scritto nella conversazione, o "". Può essere di un
    progetto che non c'è più: chi legge lo confronta con `load_projects`."""
    value = chat.get("project")
    return value if isinstance(value, str) and re.fullmatch(CHAT_ID_PATTERN, value) else ""


def index_entry(chat: dict) -> dict:
    return {
        "id": chat["id"],
        "title": chat.get("title", _("Conversazione")),
        "model": chat.get("model", ""),
        "updated": chat.get("updated", 0),
        # nel file della chat, non solo qui: _rebuild_index lo ritrova
        "archived": chat.get("archived") is True,
        "project": chat_project(chat),
    }


def _read_index() -> list[dict] | None:
    """Voci valide dell'indice, o None se l'indice manca o è illeggibile."""
    index = _read_json(_chats_index_path(), None)
    if not isinstance(index, list):
        return None
    return [e for e in index if isinstance(e, dict) and e.get("id")]


def _rebuild_index() -> list[dict]:
    """Ricostruisce l'indice dai file chats/<id>.json.

    Senza questo passo un index.json corrotto o cancellato renderebbe
    invisibili tutte le conversazioni, e il salvataggio successivo lo
    riscriverebbe con una sola voce.
    """
    index = []
    for f in chats_dir().glob("*.json"):
        if f.name == "index.json":
            continue
        chat = load_chat(f.stem)
        if chat is not None:
            index.append(index_entry(chat))
    _write_json(_chats_index_path(), index)
    return index


def _load_index() -> list[dict]:
    index = _read_index()
    return index if index is not None else _rebuild_index()


def load_chats() -> list[dict]:
    """Indice dei metadati delle conversazioni, dalla più recente."""
    if not _chats_index_path().exists():
        _migrate_legacy_chats()
    out = _load_index()
    # scritte senza riuscire ad aggiornare l'indice (disco pieno): il file c'è
    known = {e["id"] for e in out} | {"index"}
    lost = [c for f in chats_dir().glob("*.json") if f.stem not in known and (c := load_chat(f.stem))]
    if lost:
        out += map(index_entry, lost)
        _write_json(_chats_index_path(), out)
    if any("project" not in e for e in out):
        # voci scritte da una versione senza progetti (prima della 0.11, o dopo
        # un ritorno indietro): il progetto è rimasto nel file della chat
        for e in out:
            if "project" not in e:
                e["project"] = chat_project(load_chat(e["id"]) or {})
        _write_json(_chats_index_path(), out)
    out.sort(key=lambda c: c.get("updated", 0), reverse=True)
    return out


def load_chat(chat_id: str) -> dict | None:
    path = _chat_path(chat_id)
    if path is None:
        return None
    data = _read_json(path, None)
    if isinstance(data, dict) and data.get("id") == chat_id and isinstance(data.get("messages"), list):
        # chat modificate a mano: un messaggio che non è un dict con un ruolo
        # farebbe fallire finestra, companion e cronologia del motore
        data["messages"] = [m for m in data["messages"]
                            if isinstance(m, dict) and isinstance(m.get("role"), str)]
        return data
    return None


def save_chat(chat: dict) -> bool:
    """Salva la conversazione (messaggi) e aggiorna l'indice. False se fallisce."""
    chat_id = chat.get("id")
    path = _chat_path(chat_id)
    if path is None:
        return False
    if not _write_json(path, chat):
        return False
    index = [e for e in _load_index() if e.get("id") != chat_id]
    index.append(index_entry(chat))
    return _write_json(_chats_index_path(), index)


def rename_chat(chat_id: str, title: str) -> bool:
    """Rinomina nel file della conversazione E nell'indice.

    Aggiornare solo l'indice non basta: il salvataggio successivo della
    conversazione riscriverebbe l'indice con il titolo vecchio del file.
    """
    chat = load_chat(chat_id)
    if chat is None:
        return False
    chat["title"] = title
    return save_chat(chat)


def set_chat_archived(chat_id: str, archived: bool) -> bool:
    """Archivia o ripristina, nel file della conversazione E nell'indice."""
    chat = load_chat(chat_id)
    if chat is None:
        return False
    if archived:
        chat["archived"] = True
    else:
        chat.pop("archived", None)
    return save_chat(chat)


def set_chat_project(chat_id: str, project_id: str) -> bool:
    """Mette la conversazione in un progetto ("" = fuori), nel file E nell'indice."""
    chat = load_chat(chat_id)
    if chat is None:
        return False
    before = dict(chat)
    if project_id:
        chat["project"] = project_id
    else:
        chat.pop("project", None)
    if save_chat(chat):
        return True
    save_chat(before)      # il file può essere scritto e l'indice no: resta dov'era
    return False


# ------------------------------------------------------------ progetti
# Un progetto raggruppa le conversazioni sullo stesso argomento. L'elenco sta
# in projects.json; l'appartenenza nel file di ogni chat (campo "project"),
# così un indice ricostruito la ritrova.

MAX_PROJECT_NAME = 80
MAX_PROJECT_PATHS = 20                # cartelle e file condivisi di un progetto
MAX_PROJECT_INSTRUCTIONS = 4000       # caratteri: occupano contesto a ogni risposta


def project_name(text: object) -> str:
    """Nome di progetto su una riga, senza caratteri di controllo; "" se vuoto."""
    clean = "".join(ch if ch.isprintable() else " " for ch in str(text or ""))
    return " ".join(clean.split())[:MAX_PROJECT_NAME].strip()


def project_settings(raw: object) -> dict:
    """Impostazioni di un progetto, tutte presenti e del tipo giusto.

    Valgono alla nascita delle sue chat, tranne `instructions`, letta a ogni
    risposta. `tools` arriva al massimo a "write": spostare, cancellare ed
    eseguire comandi si accende chat per chat. La ricerca web non c'è di
    proposito: manda testo fuori dal PC e la accende l'utente ogni volta.
    """
    raw = raw if isinstance(raw, dict) else {}

    def text(key: str, limit: int) -> str:
        value = raw.get(key)
        return value.strip()[:limit].strip() if isinstance(value, str) else ""
    paths = raw.get("paths")
    paths = [p for p in paths if isinstance(p, str) and os.path.isabs(p) and "\0" not in p] \
        if isinstance(paths, list) else []
    level = raw.get("tools")
    mail = raw.get("mail") is True
    return {
        "paths": list(dict.fromkeys(paths))[:MAX_PROJECT_PATHS],
        "mail": mail,
        "mail_account": text("mail_account", 64) if mail else "",   # "" = predefinita
        "calendar": raw.get("calendar") is True,
        "model": text("model", 200),                                # "" = da scegliere
        "tools": {"read": "read", "write": "write", "full": "write"}.get(level, "off")
        if isinstance(level, str) else "off",
        "instructions": text("instructions", MAX_PROJECT_INSTRUCTIONS),
    }


def _projects_path() -> Path:
    return config_dir() / "projects.json"


def load_projects() -> list[dict]:
    """Progetti ({"id", "name", "created", "settings"}); le voci non valide si
    saltano."""
    data = _read_json(_projects_path(), [])
    out, seen = [], set()
    for p in data if isinstance(data, list) else []:
        if not isinstance(p, dict):
            continue
        pid, name = chat_project({"project": p.get("id")}), project_name(p.get("name"))
        if pid and name and pid not in seen:
            seen.add(pid)
            created = p.get("created")
            out.append({**p, "id": pid, "name": name,
                        "created": created if isinstance(created, (int, float)) else 0,
                        "settings": project_settings(p.get("settings"))})
    return out


def save_projects(projects: list[dict]) -> bool:
    path = _projects_path()
    if path.exists() and not isinstance(_read_json(path, None), list):
        # file rovinato: i nomi che contiene non vanno persi del tutto
        try:
            path.replace(path.with_suffix(".json.bak"))
        except OSError:
            return False
    return _write_json(path, projects)


def _attachment_path(p: object) -> Path | None:
    """Percorso assoluto di un allegato, senza seguire l'ultimo componente.

    Solo la cartella viene risolta: così un link simbolico resta un link e
    non indica il file a cui punta.
    """
    if not isinstance(p, str) or not p:
        return None
    raw = Path(p)
    if raw.name in ("", ".", ".."):
        return None
    try:
        return raw.parent.resolve() / raw.name
    except (OSError, RuntimeError):
        return None


def _attachment_paths(chat: dict | None) -> set[Path]:
    """Percorsi degli allegati citati dai messaggi di una conversazione."""
    out: set[Path] = set()
    messages = (chat or {}).get("messages")
    for m in messages if isinstance(messages, list) else []:
        meta = m.get("attachments_meta") if isinstance(m, dict) else None
        for a in meta if isinstance(meta, list) else []:
            path = _attachment_path(a.get("path")) if isinstance(a, dict) else None
            if path is not None:
                out.add(path)
    return out


def _all_attachment_refs() -> set[Path] | None:
    """Allegati citati da tutti i file in chats/, o None se uno non si legge.

    Si leggono i file e non l'indice: una conversazione assente dall'indice,
    o con un id interno diverso dal nome del file, usa comunque i suoi
    allegati.
    """
    refs: set[Path] = set()
    for f in chats_dir().glob("*.json"):
        if f.name == "index.json":
            continue
        data = _read_json(f, None)
        if not isinstance(data, dict) or not isinstance(data.get("messages"), list):
            return None
        refs |= _attachment_paths(data)
    return refs


def _with_link_targets(refs: set[Path]) -> set[Path]:
    """Riferimenti più i file a cui puntano quelli che sono link simbolici.

    Un link citato da una chat protegge anche il suo bersaglio, che un'altra
    chat può citare per nome: cancellarlo lascerebbe il link rotto.
    """
    out = set(refs)
    for p in refs:
        try:
            if p.is_symlink():
                out.add(p.resolve())
        except (OSError, RuntimeError):
            pass
    return out


def delete_chat(chat_id: str, keep_from: Iterable[dict] = ()) -> None:
    """Elimina la conversazione e gli allegati che nessun'altra usa.

    Si toccano solo file regolari dentro la cartella privata degli allegati:
    un percorso scritto nel JSON non può far cancellare altro. Se un'altra
    conversazione non si legge gli allegati restano tutti: meglio un file
    orfano che uno ancora citato. `keep_from`: conversazioni in memoria
    (anche non salvate, per esempio dopo un salvataggio fallito) i cui
    allegati restano comunque.
    """
    orphans = _attachment_paths(load_chat(chat_id))
    path = _chat_path(chat_id)
    if path is not None:   # con un id non valido si toglie solo la voce dell'indice
        try:
            path.unlink()
        except OSError:
            pass
    index = [e for e in _load_index() if e.get("id") != chat_id]
    _write_json(_chats_index_path(), index)
    if not orphans:
        return
    refs = _all_attachment_refs()
    if refs is None:
        return
    for chat in keep_from:
        refs |= _attachment_paths(chat)
    refs = _with_link_targets(refs)
    root = attachments_dir().resolve()
    for p in orphans - refs:
        if root in p.parents and not p.is_symlink() and p.is_file():
            try:
                p.unlink()
            except OSError:
                pass


def attachments_dir() -> Path:
    """Cartella privata per gli allegati generati dall'app (immagini incollate)."""
    d = config_dir() / "attachments"
    d.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(d, 0o700)
    except OSError:
        pass
    return d


def new_chat_id() -> str:
    return uuid.uuid4().hex[:12]


def now() -> float:
    return time.time()


# ------------------------------------------------------------ companion web

def load_companion() -> dict:
    """Dati della companion web (hash dei token dei dispositivi abbinati)."""
    data = _read_json(config_dir() / "companion.json", {})
    return data if isinstance(data, dict) else {}


def save_companion(data: dict) -> bool:
    return _write_json(config_dir() / "companion.json", data)
