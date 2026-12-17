"""Configurazione di pytest: raccoglie solo tests/unit_test.py.

Gli altri script hanno il loro runner e si eseguono con python3, come in CI:
- release_tools_test.py: le sue funzioni prendono un portachiavi temporaneo
  condiviso (tmp, keys) che non è una fixture di pytest; raccolte da pytest
  davano 10 errori;
- engine_test.py, companion_test.py, companion_send_test.py, sync_test.py,
  companion_models_test.py:
  girano al livello del modulo (finto Ollama, server su porta casuale, ciclo
  eventi Qt) e importati da pytest partirebbero alla raccolta.
I gui_*.py e gli altri script non seguono i nomi test_*/_test.
"""
import os
import tempfile

# i test confrontano i testi in italiano, la lingua sorgente dell'interfaccia
os.environ["OLLADESK_LANG"] = "it"
# mai la configurazione vera di chi lancia i test: cartella temporanea per
# tutta la sessione, e config.py rifiuta ~/.config se qualcosa sfugge
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="olladesk_pytest_config_")
os.environ["OLLADESK_TEST"] = "1"

collect_ignore = [
    "release_tools_test.py",
    "engine_test.py",
    "companion_test.py",
    "companion_send_test.py",
    "sync_test.py",
    "companion_models_test.py",
]


def pytest_sessionfinish(session, exitstatus):
    """Nessun QThread vivo alla chiusura dell'interprete.

    Un QThread distrutto mentre gira fa abortire il processo («QThread:
    Destroyed while thread is still running», exit 134) anche con tutti i test
    passati. Il 2026-12-17 è successo una volta su più di 20 esecuzioni dopo la
    correzione di d5dc4da, senza riprodursi: qui si fermano e si aspettano i
    thread rimasti, e si scrive quali erano per trovare il test che li lascia.
    """
    import gc
    import sys

    try:
        from PySide6.QtCore import QThread
    except ImportError:
        return
    for obj in gc.get_objects():
        try:
            running = isinstance(obj, QThread) and obj.isRunning()
        except RuntimeError:     # oggetto C++ già distrutto
            continue
        if not running:
            continue
        print(f"\nconftest: QThread ancora attivo a fine sessione: "
              f"{type(obj).__module__}.{type(obj).__name__}", file=sys.stderr)
        stop = getattr(obj, "stop", None)
        if callable(stop):
            stop()
        obj.quit()
        if not obj.wait(10_000):
            print("conftest: il thread non si è fermato in 10 s", file=sys.stderr)
