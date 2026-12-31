"""Strumenti (tool) che il modello può chiamare durante la risposta.

Il ciclo vive in `engine.py`: con i tool attivi la richiesta a /api/chat
porta l'elenco `tools`; se il modello risponde con `message.tool_calls`, il
motore esegue le chiamate con `ToolWorker`, aggiunge i risultati come
messaggi `role: "tool"` e richiama il modello, fino alla risposta finale o
al tetto di `MAX_ROUNDS` giri.

Qui ci sono il registro dei tool, la normalizzazione delle chiamate di
Ollama e l'esecuzione in un thread. I tool veri (lettura di file, ricerca
web) arrivano con le voci successive del ciclo: il registro del motore parte
vuoto, e con un registro vuoto la richiesta resta quella di sempre.

I testi dei risultati e degli errori sono per il modello, non per l'utente:
sono in inglese, la lingua che i modelli seguono meglio, e non passano da
`_()`.
"""
from __future__ import annotations

import difflib
import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field

from PySide6.QtCore import QThread, Signal

from .i18n import N_, _

# giri di chiamate per una risposta: poi si richiama il modello senza tool,
# così deve rispondere (un modello piccolo può chiamare lo stesso tool
# all'infinito)
MAX_ROUNDS = 8
# con la scrittura servono più giri: leggere, modificare, rileggere, e un
# compito su due file con un modello piccolo arrivava al tetto di 8
MAX_WRITE_ROUNDS = 12
# in un'attività la richiesta ha spesso più compiti e nessuno può scrivere
# «continua»: con 12 giri le bozze e gli eventi restavano da fare (prova
# dell'utente del 2026-12-31)
MAX_TASK_ROUNDS = 30
# chiamate a posta e calendario in un'attività: in chat sono 12 ciascuno
MAX_TASK_CALLS = 40
# chiamate eseguite al massimo in un giro: il tetto dei giri non ferma un
# modello che ne chiede cinquanta insieme
MAX_CALLS_PER_ROUND = 8
# argomenti di una chiamata (in JSON): oltre, la chiamata è un errore e
# l'argomento non si salva nella chat
MAX_ARGS_CHARS = 4_000
# i tool di scrittura portano il testo del file negli argomenti
MAX_WRITE_ARGS_CHARS = 200_000
LARGE_ARGS_TOOLS = frozenset({"write_file", "edit_file", "write_spreadsheet", "edit_spreadsheet",
                              "write_document"})
# tool che cambiano i file (0.5): la vista ne mostra l'esito
WRITE_TOOL_NAMES = frozenset({"write_file", "edit_file", "make_dir", "move_file",
                              "delete_file", "write_spreadsheet", "edit_spreadsheet", "write_document",
                              "save_mail_attachment"})
# tool che hanno fatto qualcosa fuori dalla risposta (i file li copre il
# registro di «Annulla»): riusciti, la risposta si salva anche senza testo
ACTION_TOOL_NAMES = frozenset({"run_command", "save_mail_draft", "mark_mail_read",
                               "add_event", "delete_event"})
# tetto del risultato di una chiamata, nel turno corrente e nel file della chat
MAX_RESULT_CHARS = 16_000
# nei messaggi vecchi (prima dell'ultima risposta) i risultati si accorciano:
# non servono più per intero e riempirebbero il contesto a ogni turno
OLD_RESULT_CHARS = 1_000


# livelli di accesso dei tool di una conversazione (0.5, W1). Nel file della
# chat il campo "tools" manca (spento), vale True (sola lettura: lo leggono
# anche le versioni 0.4) o "write"/"full"
LEVELS = ("off", "read", "write", "full")
WRITE_LEVELS = ("write", "full")


def normalize_level(value) -> str:
    """Livello da un valore salvato o passato: True = lettura, il resto spento."""
    if value is True:
        return "read"
    return value if isinstance(value, str) and value in LEVELS else "off"


def stored_level(level: str):
    """Valore da salvare nel campo "tools" della chat (None = da togliere)."""
    level = normalize_level(level)
    return None if level == "off" else True if level == "read" else level


@dataclass(frozen=True)
class Tool:
    """Uno strumento: nome, descrizione e parametri (JSON Schema) per il
    modello, e la funzione che lo esegue (nel thread di `ToolWorker`)."""

    name: str
    description: str
    run: Callable[[dict], str]
    parameters: dict = field(default_factory=lambda: {"type": "object", "properties": {}})
    read_only: bool = True
    # interrompe da un altro thread una chiamata in corso (connessioni di
    # rete); None = il tool finisce da solo entro i suoi tetti di tempo
    stop: Callable[[], None] | None = None

    def schema(self) -> dict:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


class ToolError(Exception):
    """Errore previsto di un tool (percorso fuori, file assente…): il modello
    legge il messaggio così com'è, senza il nome dell'eccezione."""


class ToolRegistry:
    """Tool disponibili, per nome. Vuoto = nessun tool nella richiesta."""

    def __init__(self, tools=()) -> None:
        self._tools: dict[str, Tool] = {}
        for t in tools:
            self.add(t)

    def add(self, tool: Tool) -> None:
        self._tools[tool.name] = tool

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def names(self) -> list[str]:
        return sorted(self._tools)

    def schemas(self) -> list[dict]:
        return [self._tools[n].schema() for n in self.names()]

    def __len__(self) -> int:
        return len(self._tools)


def shorten(text: str, limit: int) -> str:
    """Accorcia `text` a `limit` caratteri, dicendo al modello quanto manca."""
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n[... truncated: {len(text) - limit} more characters]"


def parse_calls(raw) -> list[dict]:
    """Chiamate di `message.tool_calls` in forma uniforme.

    Ollama manda `{"function": {"name", "arguments"}}`, con gli argomenti
    come oggetto; per sicurezza si accettano anche argomenti in una stringa
    JSON. Le voci senza nome si scartano. Ogni chiamata diventa
    `{"name", "arguments": dict}`, più `"id"` se Ollama lo fornisce.
    """
    calls: list[dict] = []
    if not isinstance(raw, list):
        return calls
    for item in raw:
        if not isinstance(item, dict):
            continue
        fn = item.get("function") if isinstance(item.get("function"), dict) else item
        name = fn.get("name")
        if not isinstance(name, str) or not name:
            continue
        args = fn.get("arguments")
        if isinstance(args, str):
            try:
                args = json.loads(args) if args.strip() else {}
            except ValueError:
                args = {"_raw": args}
        if not isinstance(args, dict):
            args = {}
        size = len(json.dumps(args, ensure_ascii=False, default=str))
        if size > (MAX_WRITE_ARGS_CHARS if name in LARGE_ARGS_TOOLS else MAX_ARGS_CHARS):
            args = {"_too_long": size}
        call = {"name": name, "arguments": args}
        if isinstance(item.get("id"), str) and item["id"]:
            call["id"] = item["id"]
        calls.append(call)
        if len(calls) >= MAX_CALLS_PER_ROUND:
            break
    return calls


def round_note(done: int, limit: int = MAX_ROUNDS) -> str:
    """Riga per il modello dopo il giro `done` di `limit`: quanti giri restano.

    Senza, un modello piccolo non sa del tetto e continua a chiamare tool
    (otto ricerche quasi uguali) finché il motore non lo ferma.
    """
    left = limit - done
    if left <= 0:
        return (f"[tool round {done} of {limit}: no tool rounds left. "
                "Answer now with what you have.]")
    if limit == MAX_TASK_ROUNDS and left <= 6:
        return (f"[tool round {done} of {limit}: only {left} left. Stop searching and use them for "
                "the parts of the request that are still not done.]")
    if left <= 2:
        return (f"[tool round {done} of {limit}: only {left} left. "
                "Answer with what you have unless another call is really needed.]")
    return f"[tool round {done} of {limit}]"


# nomi leggibili dei tool per gli avvisi all'utente; un tool senza etichetta
# (per esempio uno nuovo) si mostra col nome tecnico
TOOL_LABELS = {
    "web_search": N_("ricerca web"),
    "fetch_page": N_("lettura pagina"),
    "list_files": N_("elenco cartella"),
    "read_file": N_("lettura file"),
    "search_text": N_("ricerca nei file"),
    "write_file": N_("scrittura file"), "write_spreadsheet": N_("foglio di calcolo"),
    "edit_spreadsheet": N_("righe del foglio di calcolo"),
    "write_document": N_("documento"),
    "edit_file": N_("modifica file"),
    "make_dir": N_("creazione cartella"),
    "move_file": N_("spostamento file"),
    "delete_file": N_("eliminazione file"),
    "search_mail": N_("ricerca nella posta"),
    "read_mail": N_("lettura email"),
    "read_mail_attachment": N_("allegato email"),
    "save_mail_attachment": N_("salvataggio allegato"),
    "mark_mail_read": N_("email segnata come letta"),
    "save_mail_draft": N_("bozza email"),
    "start_mail_job": N_("lavoro su più email"),
    "continue_mail_job": N_("ripresa del lavoro sulle email"),
    "mark_mails": N_("email completate"),
    "list_mail_folders": N_("cartelle della posta"),
    "list_events": N_("lettura calendario"),
    "add_event": N_("nuovo evento"),
    "delete_event": N_("cancellazione evento"),
    "run_command": N_("comando"),
}


def tool_label(name: str) -> str:
    """Nome del tool per l'utente, tradotto; il nome tecnico se manca."""
    label = TOOL_LABELS.get(name)
    return _(label) if label else name


def tools_used(rounds) -> list[tuple[str, int]]:
    """Tool chiamati nei giri, con quante volte, nell'ordine del primo uso."""
    counts: dict[str, int] = {}
    for c in calls_view(rounds):
        counts[c["name"]] = counts.get(c["name"], 0) + 1
    return list(counts.items())


def calls_spent(tool: str, limit: int) -> str:
    """Errore per il modello che ha finito le chiamate di uno strumento. In
    un'attività il resto della richiesta va fatto lo stesso."""
    then = ("do not call it again, go on with the parts of the request that are still not done."
            if limit == MAX_TASK_CALLS else "answer now with what you found.")
    return f"{tool} tool limit reached ({limit} calls in this answer): {then}"


def limit_notice(rounds, limit: int) -> str:
    """Avviso per l'utente al tetto dei giri: quali strumenti ha usato il modello.

    Non è un errore (il modello risponde comunque con quello che ha
    raccolto), perciò ℹ e non ⚠.
    """
    used = [f"{tool_label(n)} ({k})" for n, k in tools_used(rounds)]
    if not used:
        return "ℹ " + _(
            'Raggiunto il limite di {count} giri di strumenti: il modello '
            'risponde con quello che ha raccolto.').format(count=limit)
    if len(used) == 1:
        return "ℹ " + _(
            'Il modello ha usato lo strumento {tools} fino al limite di {count} giri: '
            'risponde con quello che ha raccolto.').format(tools=used[0], count=limit)
    listed = _("{items} e {last}").format(items=", ".join(used[:-1]), last=used[-1])
    return "ℹ " + _(
        'Il modello ha usato gli strumenti {tools} fino al limite di {count} giri: '
        'risponde con quello che ha raccolto.').format(tools=listed, count=limit)


# chiamata scritta come testo invece che come tool_calls (formato nativo del
# modello che Ollama non ha riconosciuto, per esempio dopo il tetto dei giri,
# quando la richiesta non offre più tool): non va mostrata come risposta
LEAKED_CALL_MARKERS = ("<|tool_call_start|>", "<tool_call>", "<|python_tag|>",
                       "<function_call>", "[TOOL_CALLS]")

NO_ROOM_REQUEST = (
    "There is no room left for more tool calls, so the tools are no longer available. Answer "
    "now in the user's language: say what was done and what was NOT done. Only state names, "
    "numbers and dates that you can see above; for anything else say that it is missing.")
FINAL_ANSWER_REQUEST = (
    "The tool limit for this answer is reached: no tools are available any more. "
    "Write the final answer now, in the user's language, using only the tool results "
    "above. Do not call or mention tools."
)


WEB_UNAVAILABLE_REQUEST = (
    "Web search is unavailable right now: it failed twice in a row, so web_search and "
    "fetch_page were removed for the rest of this answer. Do not try to search again: "
    "answer with what you know or have found, and tell the user that the web search failed."
)

_WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
_MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August",
           "September", "October", "November", "December")


def today_note(day) -> str:
    """Data di oggi per il modello, in inglese e senza dipendere dal locale.

    Con la ricerca web serve: un modello crede di vivere nell'anno del suo
    addestramento e cerca «2024 2025», trovando notizie vecchie.
    """
    return (f"Today's date is {_WEEKDAYS[day.weekday()]} {day.day} {_MONTHS[day.month - 1]} "
            f"{day.year}. Your training data may be older: for recent events, search with "
            "this date in mind and do not assume an earlier year.")


def failed_web_streak(rounds) -> int:
    """Ricerche web fallite di fila, alla fine dei giri completi."""
    streak = 0
    for rnd in rounds or []:
        for c in rnd.get("calls") or []:
            if c.get("name") != "web_search":
                continue
            result = str(c.get("result") or "")
            if not c.get("error"):
                streak = 0
            elif result.startswith(("Error: web search failed", "Error: web search is unavailable")):
                streak += 1
    return streak


def leaked_call_at(text: str) -> int:
    """Posizione della prima chiamata scritta come testo, -1 se non ce n'è."""
    found = [i for i in (text.find(m) for m in LEAKED_CALL_MARKERS) if i >= 0]
    return min(found) if found else -1


def marker_prefix_len(text: str) -> int:
    """Lunghezza della fine di `text` che è l'inizio di un marcatore (0 se
    nessuna): quei caratteri aspettano il frammento successivo."""
    for n in range(min(len(text), max(map(len, LEAKED_CALL_MARKERS)) - 1), 0, -1):
        tail = text[-n:]
        if any(m.startswith(tail) for m in LEAKED_CALL_MARKERS):
            return n
    return 0


_CALL_AFTER_MARKER = re.compile(r"\s*(?:[\[{(\"]|[A-Za-z_][\w.]*\s*\()")


def looks_like_call(held: str) -> bool:
    """True se dopo il marcatore c'è una chiamata (JSON, lista, nome(…)), non
    una frase che parla del marcatore."""
    for m in LEAKED_CALL_MARKERS:
        if held.startswith(m):
            return bool(_CALL_AFTER_MARKER.match(held[len(m):]))
    return True


def call_key(call: dict) -> str:
    """Chiave di una chiamata: stesso nome e stessi argomenti = stessa chiave."""
    args = call.get("arguments") if isinstance(call.get("arguments"), dict) else {}
    return str(call.get("name")) + "\0" + json.dumps(args, sort_keys=True,
                                                     ensure_ascii=False, default=str)


def repeated_result(round_no: int) -> str:
    return (f"Same call as earlier in this answer (tool round {round_no}): the result "
            "is unchanged and already above. Do not repeat it: use that result or answer.")


# nomi inventati visti nelle prove (lfm2.5:24b, 2026-11-29): «write» 5
# volte e «web_fetch» 2, ognuno un giro perso
TOOL_ALIASES = {
    "write": "write_file", "create_file": "write_file", "save_file": "write_file",
    "write_xlsx": "write_spreadsheet", "create_spreadsheet": "write_spreadsheet",
    "write_excel": "write_spreadsheet", "spreadsheet": "write_spreadsheet",
    "update_spreadsheet": "edit_spreadsheet", "add_rows": "edit_spreadsheet",
    "write_pdf": "write_document", "write_docx": "write_document",
    "create_document": "write_document", "write_word": "write_document",
    "read": "read_file", "open_file": "read_file", "cat": "read_file",
    "edit": "edit_file", "replace": "edit_file",
    "ls": "list_files", "list_dir": "list_files", "list_directory": "list_files",
    "grep": "search_text", "search": "search_text", "find": "search_text",
    "web_fetch": "fetch_page", "fetch": "fetch_page", "fetch_url": "fetch_page",
    "open_url": "fetch_page", "browse": "fetch_page",
    "search_web": "web_search", "google": "web_search",
    "mkdir": "make_dir", "create_dir": "make_dir",
    "move": "move_file", "rename": "move_file", "mv": "move_file",
    "save_attachment": "save_mail_attachment", "download_attachment": "save_mail_attachment",
    "download_mail_attachment": "save_mail_attachment",
    "delete": "delete_file", "remove": "delete_file", "rm": "delete_file",
}


def closest_tool(name: str, names: list[str]) -> str | None:
    """Il tool che il modello voleva probabilmente chiamare, se c'è nel
    registro: alias noti, poi il nome più simile."""
    key = name.strip().lower().replace("-", "_")
    alias = TOOL_ALIASES.get(key)
    if alias in names:
        return alias
    found = difflib.get_close_matches(key, names, n=1, cutoff=0.6)
    return found[0] if found else None


# azioni dichiarate senza averle fatte (ROADMAP_0_6 n. 2, prova del
# 2026-12-14: «Ho creato il file polenta.xlsx» senza nessuna chiamata). Si
# cercano frase per frase, fuori dai blocchi di codice, nelle cinque lingue
# dell'interfaccia: un verbo di azione al passato vicino a «file» o a un nome
# con estensione, oppure un'esecuzione di codice
_CODE_BLOCK_RE = re.compile(r"```.*?(```|\Z)|`[^`\n]*`", re.S)
_FILE_ACTION_RE = re.compile(
    r"\b(?:ho|abbiamo|l'ho)\s+(?:\w+\s+)?(?:creato|salvato|scritto|modificato|aggiornato|"
    r"generato|spostato|rinominato|eliminato|cancellato)\b"
    r"|\b(?:file|cartella)\s+(?:\S+\s+)?(?:è stat[oa]\s+)?(?:creat[oa]|salvat[oa])\b"
    r"|\bI(?:'ve|\s+have)?\s+(?:\w+\s+)?(?:created|saved|written|wrote|modified|updated|"
    r"generated|moved|renamed|deleted)\b"
    r"|\b(?:has|have)\s+been\s+(?:created|saved|written|updated)\b"
    r"|\bj'ai\s+(?:\w+\s+)?(?:créé|enregistré|écrit|modifié|mis à jour|généré|déplacé|"
    r"renommé|supprimé)\b|\ba été\s+(?:créé|enregistré)e?\b"
    r"|\b(?:habe|haben)\b[^!?\n]{0,60}?\b(?:erstellt|gespeichert|geschrieben|geändert|"
    r"aktualisiert|erzeugt|verschoben|umbenannt|gelöscht)\b|\bwurde\s+(?:erstellt|gespeichert)\b"
    r"|\b(?:he|hemos)\s+(?:\w+\s+)?(?:creado|guardado|escrito|modificado|actualizado|"
    r"generado|movido|renombrado|eliminado|borrado)\b|\bse ha\s+(?:creado|guardado)\b",
    re.I)
_FILE_OBJECT_RE = re.compile(
    r"\b(?:file|cartella|folder|fichier|dossier|Datei|Ordner|archivo|carpeta|documento|document|"
    r"Dokument|foglio|spreadsheet|tableur|Tabelle|hoja)\b"
    r"|\b[\w-]+\.(?:[a-z]{2,4}\d?)\b", re.I)
_RUN_RE = re.compile(
    r"\b(?:ho|l'ho)\s+eseguit[oa]\b|\b(?:lo|la|li)?\s*eseguo\s+(?:subito|ora|adesso)\b"
    r"|\bI(?:'ve|\s+have)?\s+(?:ran|run|executed)\b|\bI(?:'ll|\s+will)\s+(?:now\s+)?(?:run|execute)\b"
    r"|\bj'ai\s+exécuté\b|\bje\s+l'exécute\b"
    r"|\b(?:habe|haben)\b[^!?\n]{0,40}?\bausgeführt\b|\bführe\s+(?:es|ihn|das)\s+(?:jetzt\s+)?aus\b"
    r"|\b(?:he|hemos)\s+ejecutado\b|\blo\s+ejecuto\b",
    re.I)


# «Non ho modificato alcun file» faceva scattare l'avviso (prova del 2026-12-28)
_NEGATED_RE = re.compile(
    r"\b(?:non|mai|nessun[oa]?|not|never|no|none|nothing|pas|jamais|aucune?|rien|nicht|"
    r"kein\w*|nie|niemals|nunca|jamás|ning[uú]n\w*|nada)\b(?!\s+(?:solo|only|nur|sólo|seulement)\b)"
    r"|\bn['’]", re.I)
_CLAUSE_RE = re.compile(
    r"[,;:()–—]|\b(?:e|ed|ma|quindi|perciò|poi|and|but|so|then|et|mais|donc|puis|und|aber|"
    r"also|dann|y|pero|luego)\b", re.I)


def _claimed(pattern: re.Pattern, sentence: str) -> bool:
    """`pattern` compare almeno una volta senza una negazione nella stessa
    proposizione: «non c'era, quindi ho creato il file» resta una dichiarazione."""
    for m in pattern.finditer(sentence):
        clause = _CLAUSE_RE.split(sentence[:m.start()])[-1] + m[0]
        if not _NEGATED_RE.search(clause):
            return True
    return False


def pretended_actions(text: str) -> set[str]:
    """Cosa dice di aver fatto il testo di una risposta: {"file"} per un file
    creato, salvato o cambiato, {"run"} per del codice eseguito. Il motore lo
    chiede solo con la scrittura attiva e nessuna scrittura riuscita."""
    plain = _CODE_BLOCK_RE.sub(" ", text or "")
    found: set[str] = set()
    for sentence in re.split(r"(?<=[.!?])\s+|\n+", plain):
        if _FILE_OBJECT_RE.search(sentence) and _claimed(_FILE_ACTION_RE, sentence):
            found.add("file")
        if _claimed(_RUN_RE, sentence):
            found.add("run")
    return found


def pretend_notices(actions: set[str]) -> list[str]:
    """Avvisi ⚠ per `pretended_actions`, tradotti."""
    out = []
    if "file" in actions:
        out.append("⚠ " + _("Il modello dice di aver creato o modificato un file, ma in questa "
                            "risposta non ha usato nessuno strumento di scrittura: nessun file "
                            "è stato creato o cambiato."))
    if "run" in actions:
        out.append("⚠ " + _("Il modello dice di aver eseguito del codice, ma non può eseguire "
                            "comandi: non è stato eseguito nulla."))
    return out


def run_call(registry: ToolRegistry, call: dict) -> tuple[str, bool]:
    """Esegue una chiamata: (risultato per il modello, errore?).

    Non solleva mai: un tool che fallisce, o un nome inventato dal modello,
    diventa un risultato d'errore che il modello legge e può correggere.
    """
    tool = registry.get(call.get("name", ""))
    if tool is None:
        available = ", ".join(registry.names()) or "none"
        near = closest_tool(str(call.get("name") or ""), registry.names())
        hint = f" Did you mean {near}?" if near else ""
        return (f"Error: unknown tool '{call.get('name')}'.{hint} "
                f"Available tools: {available}."), True
    args = call.get("arguments") if isinstance(call.get("arguments"), dict) else {}
    if "_too_long" in args:
        limit = MAX_WRITE_ARGS_CHARS if tool.name in LARGE_ARGS_TOOLS else MAX_ARGS_CHARS
        return (f"Error: the arguments are too long ({args['_too_long']} characters, at most "
                f"{limit}): call the tool again with short arguments."), True
    try:
        result = tool.run(args)
    except ToolError as e:
        return shorten(f"Error: {e}", MAX_RESULT_CHARS), True
    except Exception as e:  # noqa: BLE001 — l'errore va al modello, non all'app
        return shorten(f"Error: {type(e).__name__}: {e}", MAX_RESULT_CHARS), True
    if not isinstance(result, str):
        result = json.dumps(result, ensure_ascii=False, default=str)
    return shorten(result, MAX_RESULT_CHARS), False


class ToolWorker(QThread):
    """Esegue in ordine le chiamate di un giro, fuori dal thread della UI."""

    call_started = Signal(int)           # indice della chiamata
    call_done = Signal(int, str, bool)   # indice, risultato, errore?
    all_done = Signal()                  # giro completo (non emesso dopo uno stop)

    def __init__(self, registry: ToolRegistry, calls: list[dict], parent=None, *,
                 seen: dict[str, int] | None = None, round_no: int = 1):
        super().__init__(parent)
        self._registry = registry
        self._calls = list(calls)
        self._stopped = False
        # chiamate di sola lettura già riuscite nella risposta: chiave → giro.
        # Una ripetizione non si riesegue: il modello riceve un rimando
        self._seen = dict(seen or {})
        self._round = round_no
        # esiti già pronti: allo Stop il motore legge da qui quelli il cui
        # segnale è ancora in coda (indice → risultato, errore?)
        self.results: dict[int, tuple[str, bool]] = {}

    def stop(self) -> None:
        """Nessuna nuova chiamata; quella in corso si interrompe se il tool
        ha un `stop`, altrimenti finisce da sola (i tool hanno tetti di
        tempo). Il motore ne scarta il risultato."""
        self._stopped = True
        for name in self._registry.names():
            tool = self._registry.get(name)
            if tool is not None and tool.stop is not None:
                try:
                    tool.stop()
                except Exception:  # noqa: BLE001 — lo stop non deve fallire
                    pass

    def run(self) -> None:
        for i, call in enumerate(self._calls):
            if self._stopped:
                return
            self.call_started.emit(i)
            key = call_key(call)
            tool = self._registry.get(call.get("name", ""))
            if tool is not None and tool.read_only and key in self._seen:
                text, error = repeated_result(self._seen[key]), False
            else:
                text, error = run_call(self._registry, call)
                if not error and tool is not None and tool.read_only:
                    self._seen.setdefault(key, self._round)
                elif not error and tool is not None:
                    # dopo una modifica le letture di prima non valgono più
                    self._seen.clear()
            self.results[i] = (text, error)
            if self._stopped:
                return
            self.call_done.emit(i, text, error)
        if not self._stopped:
            self.all_done.emit()


# --------------------------------------------------------- vista delle chiamate

def calls_view(rounds, open_round: dict | None = None) -> list[dict]:
    """Chiamate di una risposta, in ordine, per l'interfaccia e la companion.

    [{"name", "arguments", "result", "error", "state"}] con state "done"
    per i giri completi (`tool_rounds`) e, per il giro in corso, "running"
    finché non arriva il risultato ("waiting" mentre una modifica aspetta la
    conferma dell'utente). Le chiamate dei tool di scrittura concluse hanno
    anche "outcome": "applied", "rejected" (dall'utente), "failed" o
    "undone" (annullata dopo con il pulsante della risposta). Giri malformati (chat modificate a mano)
    si saltano.
    """
    out: list[dict] = []
    sources = [(r, "done") for r in (rounds or [])]
    if open_round:
        sources.append((open_round, "open"))
    for rnd, kind in sources:
        calls = rnd.get("calls") if isinstance(rnd, dict) else None
        if not isinstance(calls, list):
            continue
        for c in calls:
            if not isinstance(c, dict) or not isinstance(c.get("name"), str):
                continue
            if kind == "done" or c.get("done"):
                state = "done"
            else:
                state = "waiting" if c.get("waiting") else "running"
            args = c.get("arguments")
            item = {
                "name": c["name"],
                "arguments": args if isinstance(args, dict) else {},
                "result": str(c.get("result") or ""),
                "error": bool(c.get("error")),
                "state": state,
            }
            if c.get("stopped") and state == "done":
                item["outcome"] = "stopped"    # fermato con Stop mentre agiva
            elif c["name"] in WRITE_TOOL_NAMES and state == "done":
                item["outcome"] = change_outcome(c)
            elif c["name"] == "run_command" and state == "done" and c.get("error") and \
                    "did not allow" in item["result"]:
                item["outcome"] = "rejected"   # come le modifiche rifiutate
            out.append(item)
    return out


def change_outcome(call: dict) -> str:
    """Esito di una chiamata di scrittura conclusa."""
    if not call.get("error"):
        return "undone" if call.get("undone") else "applied"
    return "rejected" if "the user rejected" in str(call.get("result") or "") or \
        "already rejected" in str(call.get("result") or "") else "failed"


PREVIEW_LINES = 6            # righe del risultato di un tool mostrate all'utente
PREVIEW_CHARS = 500

_WEB_TITLE_RE = re.compile(r"^\[\d+\] ")


_FRAME_RE = re.compile(r"^<<<[A-Z][^\n]*>>>$")


def result_preview(name: str, result: str) -> str:
    """Testo del risultato da mostrare in anteprima (bolla, telefono).

    Di `web_search`, `search_mail` e `list_events` l'intestazione è sempre la
    stessa: si mostrano i titoli dei risultati (le mail: data, mittente,
    oggetto; gli eventi: quando e titolo), uno per riga. Gli altri tool restano come sono, senza le righe che
    racchiudono i dati non fidati («<<<MAIL DATA …>>>»): sono per il
    modello, nell'anteprima coprivano il contenuto.
    """
    result = "\n".join(ln for ln in (result or "").splitlines()
                       if not _FRAME_RE.match(ln)).strip()
    if name in ("web_search", "search_mail", "list_events"):
        titles = [ln for ln in result.splitlines() if _WEB_TITLE_RE.match(ln)]
        if titles:
            return "\n".join(titles)
    return result


def arguments_summary(args: dict, limit: int = 80) -> str:
    """Argomenti su una riga: `path=progetto/a.py, start_line=10`."""
    parts = []
    for k, v in (args or {}).items():
        text = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
        text = " ".join(str(text).split())
        if len(text) > limit:
            text = text[:limit - 1] + "…"
        parts.append(f"{k}={text}")
    return ", ".join(parts)


def calls_text(calls: list[dict]) -> str:
    """Le chiamate di `calls_view` da leggere: nella bolla e nella chat esportata."""
    blocks = []
    outcomes = {"rejected": _("rifiutata"), "undone": _("annullata"),
                "stopped": _("fermato")}
    for c in calls:
        outcome = c.get("outcome")
        mark = "…" if c.get("state") in ("running", "waiting") else \
            "↶" if outcome == "undone" else \
            ("✗" if c.get("error") or outcome == "stopped" else "✓")
        head = f"{mark} {c['name']}({arguments_summary(c.get('arguments') or {})})"
        if outcome in outcomes:
            head += f" — {outcomes[outcome]}"
        lines = [head]
        result = result_preview(c["name"], c.get("result") or "")
        if result and c.get("state") == "running":
            # output di un comando che gira: si vedono le ultime righe
            tail = result[-PREVIEW_CHARS:].splitlines()[-PREVIEW_LINES:]
            lines += ["    …"] * (len(tail) < len(result.splitlines())) + \
                ["    " + ln for ln in tail]
        elif result:
            preview = result[:PREVIEW_CHARS].splitlines()[:PREVIEW_LINES]
            more = len(result) > PREVIEW_CHARS or \
                len(result.splitlines()) > PREVIEW_LINES
            lines += ["    " + ln for ln in preview]
            if more:
                lines.append("    …")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)
