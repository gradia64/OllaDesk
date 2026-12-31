"""Chiave API nel portachiavi di sistema (KWallet su Plasma, via keyring).

Se il modulo `keyring` non è installato o non c'è un backend funzionante, si
degrada senza errori: la chiave resta in settings.json (protettto con chmod
600 da config.py) e la UI continua a offrire il campo password.
"""
from __future__ import annotations

_SERVICE = "olladesk"
_KEY_NAME = "ollama-cloud-api-key"


def _keyring():
    try:
        import keyring
        kr = keyring.get_keyring()
        # il backend "fail" risponde sempre con errori: equivale a niente
        if kr is None or kr.__class__.__module__.endswith("fail"):
            return None
        return kr
    except Exception:
        return None


# l'ultima lettura di una password non è riuscita: portachiavi chiuso, sblocco
# annullato o servizio assente. Diverso da «la password non c'è»
_refused = False
_missed = False         # l'ultima lettura non ha dato niente, per qualunque motivo


def refused() -> bool:
    return _refused


def rescan() -> None:
    """Dopo una lettura a vuoto cerca di nuovo i portachiavi: `keyring` lo fa
    una volta sola, e all'accesso KWallet può partire dopo OllaDesk."""
    global _refused, _missed
    if _missed:
        try:
            from keyring import backend, core
            backend.get_all_keyring.reset()
            core.init_backend()
        except Exception:
            pass            # versione diversa di keyring: resta l'elenco di prima
    _refused = _missed = False


def available() -> bool:
    return _keyring() is not None


def save_api_key(key: str) -> bool:
    """Salva (o rimuove, con stringa vuota) la chiave nel portachiavi."""
    kr = _keyring()
    if kr is None:
        return False
    try:
        if key:
            kr.set_password(_SERVICE, _KEY_NAME, key)
        else:
            try:
                kr.delete_password(_SERVICE, _KEY_NAME)
            except Exception:
                pass
        return True
    except Exception:
        return False


def load_api_key() -> str:
    kr = _keyring()
    if kr is None:
        return ""
    try:
        return kr.get_password(_SERVICE, _KEY_NAME) or ""
    except Exception:
        return ""


# ------------------------------------ password di posta (0.7) e calendario (0.9)
# Una voce per indirizzo di posta, o per utente e server del calendario; mai in
# settings.json: senza portachiavi posta e calendario non si attivano.

def _save_password(name: str, password: str) -> bool:
    """Salva (o rimuove, con stringa vuota) una password."""
    kr = _keyring()
    if kr is None or not name:
        return False
    try:
        if password:
            kr.set_password(_SERVICE, name, password)
        elif kr.get_password(_SERVICE, name) is not None:
            kr.delete_password(_SERVICE, name)
        return True
    except Exception:
        return False


def _load_password(name: str) -> str:
    global _refused, _missed
    if not name:
        return ""
    kr, password = _keyring(), ""
    try:
        if kr is not None:
            password = kr.get_password(_SERVICE, name) or ""
        _refused = kr is None
    except Exception:
        _refused = True
    _missed = not password
    return password


def _name(kind: str, key: str) -> str:
    key = key.strip().lower()
    return f"{kind}:{key}" if key else ""


def save_mail_password(address: str, password: str) -> bool:
    return _save_password(_name("mail", address), password)


def load_mail_password(address: str) -> str:
    return _load_password(_name("mail", address))


def save_telegram_token(token: str) -> bool:
    return _save_password("telegram:bot", token)


def load_telegram_token() -> str:
    return _load_password("telegram:bot")


def save_calendar_password(key: str, password: str) -> bool:
    """`key`: vedi `calendar_account.password_key`."""
    return _save_password(_name("calendar", key), password)


def load_calendar_password(key: str) -> str:
    return _load_password(_name("calendar", key))
