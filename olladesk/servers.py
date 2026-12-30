"""Server a cui OllaDesk si può collegare (0.12): elenco, scelta, predefiniti.

Ogni voce di `settings["servers"]` è {"id", "name", "host", "model"}: `model`
è il modello con cui nasce una chat nuova su quel server ("" = nessuno, si
sceglie a mano). `settings["server"]` è l'id di quello in uso.

`settings["host"]` resta l'indirizzo in uso, come nelle versioni con un solo
server: chi si collega legge quello, e una versione precedente di OllaDesk
continua a funzionare con lo stesso file. Se i due non vanno d'accordo (file
scritto a mano o da una versione precedente) vale `host`: vedi `sync`.

Solo libreria standard e nessun import di `config`, che usa questo modulo.
"""
from __future__ import annotations

import uuid
from urllib.parse import urlsplit

KEYS = ("id", "name", "host", "model")
DEFAULT_NAME = "Ollama"
DEFAULT_HOST = "http://localhost:11434"
MAX_NAME = 40


def new_id() -> str:
    return "s" + uuid.uuid4().hex[:8]


def normalize_host(text: object) -> str:
    """Indirizzo con lo schema e senza la barra finale; "" se non è valido."""
    host = text.strip() if isinstance(text, str) else ""
    if not host:
        return ""
    if not host.lower().startswith(("http://", "https://")):
        host = "http://" + host
    host = host.rstrip("/")
    try:
        parts = urlsplit(host)
        ok = bool(parts.hostname) and (parts.port is None or parts.port > 0)
    except ValueError:      # porta non numerica, IPv6 a metà
        return ""
    return host if ok and not any(c.isspace() for c in host) else ""


def _key(host: str) -> tuple:
    """Per riconoscere lo stesso server scritto in due modi («localhost» e
    «127.0.0.1»)."""
    from .updater import is_local_host
    try:
        parts = urlsplit(normalize_host(host))
        port = parts.port or (443 if parts.scheme == "https" else 80)
        return ("" if is_local_host(host) else (parts.hostname or ""), port, parts.path)
    except ValueError:
        return (host,)


def same_server(a: str, b: str) -> bool:
    return _key(a) == _key(b)


def entries(settings: dict) -> list[dict]:
    """Copie delle voci valide, con tutti i campi e id senza doppioni."""
    raw = settings.get("servers")
    out: list[dict] = []
    seen: set[str] = set()
    for e in raw if isinstance(raw, list) else []:
        if not isinstance(e, dict):
            continue
        sid, host = e.get("id"), normalize_host(e.get("host"))
        if not (isinstance(sid, str) and sid and sid not in seen and host):
            continue
        seen.add(sid)
        name, model = e.get("name"), e.get("model")
        name = " ".join(name.split())[:MAX_NAME] if isinstance(name, str) else ""
        out.append({"id": sid, "name": name or host, "host": host,
                    "model": model if isinstance(model, str) else ""})
    return out


def entry(settings: dict, server_id: object) -> dict | None:
    return next((e for e in entries(settings) if e["id"] == server_id), None)


def by_host(settings: dict, host: str) -> dict:
    """La voce con quell'indirizzo; se non c'è, una senza id né predefinito."""
    host = normalize_host(host) or DEFAULT_HOST
    found = entries(settings)
    active = settings.get("server")
    found.sort(key=lambda e: e["id"] != active)      # a pari indirizzo, quello in uso
    return next((e for e in found if e["host"] == host),
                {"id": "", "name": DEFAULT_NAME, "host": host, "model": ""})


def current(settings: dict) -> dict:
    """Il server in uso."""
    return by_host(settings, settings.get("host", ""))


def sync(settings: dict) -> None:
    """Accorda `servers` e `server` con `host`, che vale su tutto.

    Senza elenco (prima della 0.12) l'indirizzo in uso diventa la prima voce,
    «Ollama». Un indirizzo che non è di nessuno è quello del server in uso,
    cambiato da fuori. L'elenco è sempre nuovo: quello dei predefiniti di
    `config` è uno solo per tutti.
    """
    found = entries(settings)
    text = str(settings.get("host") or "").strip()
    host = normalize_host(text) or text or DEFAULT_HOST
    settings["host"] = host
    if not found:
        found = [{"id": "s1", "name": DEFAULT_NAME, "host": host, "model": ""}]
    active = next((e for e in found if e["id"] == settings.get("server")), None)
    if active is None or active["host"] != host:
        match = next((e for e in found if e["host"] == host), None)
        if match is None:
            match = active or found[0]
            match["host"] = host
        active = match
    settings["servers"] = found
    settings["server"] = active["id"]


def select(settings: dict, server_id: str) -> bool:
    """Passa al server indicato. False se non c'è."""
    e = entry(settings, server_id)
    if e is None:
        return False
    settings["server"], settings["host"] = e["id"], e["host"]
    return True


def set_model(settings: dict, server_id: str, model: str) -> None:
    """Modello predefinito del server ("" = nessuno)."""
    settings["servers"] = [{**e, "model": model} if e["id"] == server_id else e
                           for e in entries(settings)]


def is_colibri(version: str) -> bool:
    """Il server è il gateway di Colibrì («0.12.0-colibri»), non Ollama: ha le
    sue versioni e una finestra di contesto decisa quando si avvia."""
    return "colibri" in (version or "").lower()


def looks_like_ollama(name: str) -> bool:
    """Dal nome: a server spento non c'è una versione che lo dica."""
    return "ollama" in (name or "").lower()


def gpu_rivals(settings: dict, host: str) -> list[dict]:
    """Gli altri server su questo computer: con quello a `host` dividono la
    GPU senza saperlo. Vuoto se `host` è altrove (la GPU è la sua)."""
    from .updater import is_local_host
    if not is_local_host(host):
        return []
    out: list[dict] = []
    for e in entries(settings):
        if is_local_host(e["host"]) and not any(
                same_server(e["host"], h) for h in [host] + [o["host"] for o in out]):
            out.append(e)
    return out
