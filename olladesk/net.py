"""Richieste HTTP in uscita con almeno TLS 1.2.

`urllib.request.urlopen` usa il contesto TLS predefinito, il cui minimo
dipende da Python e da OpenSSL del sistema. Qui è fissato per tutte le
richieste: Ollama, ricerche web e controllo degli aggiornamenti. La posta, il
calendario e la lettura delle pagine, che aprono da sé le connessioni, lo
fissano nei loro moduli.
"""

from __future__ import annotations

import functools
import ssl
import urllib.request


@functools.lru_cache(maxsize=1)
def tls_context() -> ssl.SSLContext:
    """Contesto condiviso: verifica certificato e nome, almeno TLS 1.2.

    Si crea una volta sola: caricare i certificati del sistema costa troppo
    per rifarlo a ogni controllo del server.
    """
    ctx = ssl.create_default_context()
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.set_alpn_protocols(["http/1.1"])    # come il contesto di http.client
    return ctx


def urlopen(req: urllib.request.Request | str, timeout: float):
    """`urllib.request.urlopen` con il contesto di `tls_context`."""
    return urllib.request.urlopen(req, timeout=timeout, context=tls_context())
