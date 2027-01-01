"""Tool di scrittura sui file condivisi in chat (0.5, voci W2 e W3).

Il modello può creare o sostituire un file di testo (`write_file`),
cambiarne un pezzo esatto (`edit_file`), creare cartelle (`make_dir`) e
spostare o rinominare file e cartelle (`move_file`); con «Accesso
completo» anche mandarli nel cestino (`delete_file`),
solo dentro le cartelle e i file allegati alla conversazione e con le
stesse esclusioni della lettura (`file_tools`): nascosti, dipendenze,
`.gitignore`, credenziali, collegamenti. Un file allegato da solo si può
modificare, ma accanto non si crea nulla.

Ogni modifica passa da `approve`: riceve la `Change` (con il diff) e
risponde True per applicarla. Nel motore è `ApprovalGate.ask`, che
aspetta la scelta dell'utente; gli script di prova e i test la approvano da
soli. Prima di toccare
un file esistente se ne tiene una copia nel `WriteJournal`, che può
annullare le modifiche di una risposta.

Testi e errori sono per il modello, in inglese (vedi `tools.py`).
"""
from __future__ import annotations

import difflib
import errno
import hashlib
import itertools
import json
import os
import re
import secrets
import shutil
import stat
import tempfile
import threading
import time
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path

from . import config, context, document, office, sheet_edit, spreadsheet, task_writes
from .file_tools import Shared, _Files, _label_path
from .i18n import _, language
from .tools import Tool, ToolError

MAX_WRITE_BYTES = 512 * 1024     # dimensione massima di un file scritto
MAX_SHEET_BYTES = 5 * 1024 * 1024   # foglio di calcolo costruito o sostituito
MAX_TWIN_FILES = 20_000   # file guardati cercando una copia identica
MAX_FOLDERS_TOLD = 5     # cartelle inesistenti nominate al modello
MAX_FOLDERS_LISTED = 40  # cartelle che ci sono, elencate al modello
MAX_BACKUPS = 10          # copie di sicurezza tenute per ogni file
MAX_DIFF_LINES = 400             # righe del diff mostrate per la conferma
DIFF_CUT_MARK = "[... "          # inizio dell'ultima riga di un diff tagliato
MAX_REPLY_CONTEXT = 3            # righe di contesto nella risposta di edit_file
# righe più lunghe nella scheda: di una riga cambiata si mostra solo il pezzo
# attorno alla modifica, con EXCERPT_MARK al posto delle parti uguali
LONG_LINE = 500
EXCERPT_CONTEXT = 120
EXCERPT_MARK = "⟪…⟫"
MAX_REJECTS_PER_PATH = 3         # rifiuti su un percorso, poi non si chiede più

# nota di sistema al posto di file_tools.READ_ONLY_NOTE quando la chat
# permette la scrittura
WRITE_NOTE = (
    "You can create and change text files in the folders and files shared in this "
    "conversation with write_file, edit_file and make_dir. Read a file with read_file "
    "before changing it. For a small change use edit_file with an exact piece of the "
    "current text; use write_file only for new files or to rewrite a whole short file. "
    "The user sees and approves every change: if a change is rejected, do not try the "
    "same change again. You can move or rename files and folders with move_file, only as the "
    "user asked. You cannot delete files and you cannot run commands. For a new spreadsheet (.xlsx or .ods) use write_spreadsheet; to add rows to an "
    "existing .xlsx or correct its cells use edit_spreadsheet. For a .pdf, .docx "
    "or .odt document use write_document. You cannot create other binary files (images, "
    "archives, presentations). Never claim a change that a tool did not confirm."
)

# con il livello «full»: anche cestinare. Sui comandi la nota la
# completa il motore: COMMAND_NOTE (command_tools) se c'è una cartella
# condivisa, altrimenti NO_COMMANDS_NOTE
NO_COMMANDS_NOTE = "You cannot run commands."
# in un'attività programmata nessuno conferma
_APPROVED = ("The user sees and approves every change: if a change is rejected, do not try the "
             "same change again. ")
TASK_MOVE_NOTE = (WRITE_NOTE.replace(_APPROVED, "").replace("shared in this conversation", "of this task")
                  .replace("only as the user asked", "only as the task asks"))
# lì spostare è un permesso a parte, spento all'inizio
TASK_WRITE_NOTE = TASK_MOVE_NOTE.replace(
    "You can move or rename files and folders with move_file, only as the task asks. You cannot delete "
    "files and you cannot run commands.",
    "You cannot move, rename or delete files and you cannot run commands.")
FULL_NOTE = (
    "You can create and change text files in the folders and files shared in this "
    "conversation with write_file, edit_file and make_dir, move or rename files and "
    "folders with move_file and move them to the trash with delete_file. Read a file with "
    "read_file before changing it. For a small change use edit_file with an exact piece "
    "of the current text; use write_file only for new files or to rewrite a whole short "
    "file. The user sees and approves every change: if a change is rejected, do not try "
    "the same change again. Move or delete only what the user asked for. For a new "
    "spreadsheet (.xlsx or .ods) use write_spreadsheet; to add rows to an existing .xlsx or "
    "correct its cells use edit_spreadsheet. For a .pdf, .docx or .odt "
    "document use write_document. These tools cannot create other binary files (images, "
    "archives, presentations). Never claim a change that a tool did not confirm."
)

# formati binari che i modelli dicevano di aver creato (prova del 2026-11-29:
# un .xlsx mai scritto): l'errore dice cosa scrivere al loro posto
SPREADSHEET_EXTS = frozenset({".xlsx", ".xlsm", ".xls", ".ods"})
DOCUMENT_EXTS = frozenset({".docx", ".docm", ".doc", ".odt", ".rtf", ".pdf", ".pptx", ".odp"})


def backup_line() -> str:
    return _("(prima OllaDesk ne salva una copia in «{folder}»)").format(folder=backup_dir()) + "\n"


def sheet_replaced() -> str:
    return _("(il file esistente viene sostituito per intero)") + "\n" + backup_line()


def backup_dir() -> str:
    return context.BACKUP_DIRS.get(language(), context.BACKUP_DIRS["en"])


def _backup_stem(stem: str) -> str:
    """Il nome con la data non deve superare i 255 byte. Accorciato porta
    un'impronta: due nomi lunghi con lo stesso inizio restano distinti."""
    raw = stem.encode("utf-8")
    if len(raw) <= 200:
        return stem
    return raw[:180].decode("utf-8", "ignore") + "~" + hashlib.sha256(raw).hexdigest()[:8]


def save_backup(root: Path, parts, name: str, data: bytes, mode: int) -> Path:
    """Copia di `data` in «Copie di sicurezza» accanto al file, riletta e
    confrontata; OSError se non riesce. Non sovrascrive mai."""
    stem, ext = _backup_stem(Path(name).stem), Path(name).suffix
    now = time.localtime()
    minute, second = time.strftime("%Y-%m-%d %H.%M", now), time.strftime("%Y-%m-%d %H.%M.%S", now)
    folder = backup_dir()
    dfd, _created = _open_dir(root, (*parts, folder), create=True)
    try:
        for stamp in (minute, second, *(f"{second}-{n}" for n in range(2, 10))):
            copy = f"{stem} ({stamp}){ext}"
            try:
                fd = os.open(copy, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
                             | os.O_CLOEXEC, 0o600, dir_fd=dfd)
            except FileExistsError:
                continue
            try:
                with os.fdopen(fd, "wb") as fh:
                    fh.write(data)
                    fh.flush()
                    os.fchmod(fh.fileno(), mode & 0o666)
                    os.fsync(fh.fileno())
                if _read_at(dfd, copy) != data:
                    raise OSError("the copy is different from the file")
            except BaseException:
                try:
                    os.unlink(copy, dir_fd=dfd)
                except OSError:
                    pass
                raise
            return root.joinpath(*parts, folder, copy)
        raise FileExistsError("too many copies in the same second")
    finally:
        os.close(dfd)


MAX_BACKUP_FILES = 500        # originali di cui si ricordano le copie


def _backup_log() -> tuple[Path, dict]:
    """Le copie fatte da OllaDesk: {originale: {cartella/nome della copia: impronta}}."""
    path = config.config_dir() / "backups.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    return path, data if isinstance(data, dict) else {}


def prune_backups(copy: Path, original: Path, data: bytes, trash: Callable[[Path], object]) -> None:
    """Annota la copia appena fatta e tiene le ultime MAX_BACKUPS di `original`;
    le altre nel cestino. Solo file scritti da OllaDesk e mai cambiati: il nome
    non basta, può averlo un file dell'utente. Se il cestino non va, restano.
    La cartella è nel registro perché cambia nome con la lingua."""
    path, log = _backup_log()
    key = str(original)
    mine = log.pop(key, None)
    mine = {n: h for n, h in mine.items() if isinstance(h, str)
            and len(Path(n).parts) == 2 and context.is_backup(*Path(n).parts)} \
        if isinstance(mine, dict) else {}
    base, name = copy.parent.parent, f"{copy.parent.name}/{copy.name}"
    mine.pop(name, None)
    mine[name] = hashlib.sha256(data).hexdigest()
    try:
        mine = {n: h for n, h in mine.items() if not (base / n).parent.is_symlink()
                and (base / n).exists() and stat.S_ISREG((base / n).lstat().st_mode)}
        for n in list(mine)[:-MAX_BACKUPS]:
            if hashlib.sha256((base / n).read_bytes()).hexdigest() == mine[n]:
                trash(base / n)
            del mine[n]
    except OSError:
        pass
    log[key] = mine
    config._write_json(path, dict(list(log.items())[-MAX_BACKUP_FILES:]))


def binary_refusal(label: str, suffix: str) -> str:
    """Errore per un file che non è di testo, con l'alternativa possibile."""
    ext = suffix.lower()
    if ext in spreadsheet.EXTS:
        hint = ("For a spreadsheet use write_spreadsheet with the same path: it builds the "
                + ext + " file from sheets and rows.")
    elif ext in SPREADSHEET_EXTS:
        hint = ("For a table use write_spreadsheet with a .xlsx path, or write_file with a "
                ".csv path.")
    elif ext in document.EXTS:
        hint = ("For a document use write_document with the same path: it builds the "
                + ext + " file from Markdown text.")
    elif ext in DOCUMENT_EXTS:
        hint = ("For a document use write_document with a .docx, .odt or .pdf path, or "
                "write_file with a .md path.")
    else:
        hint = "Images, archives and other binary files cannot be created."
    return (f"'{label}' is not a text or code file: you can only write text files, "
            f"so this file was NOT created. {hint} Tell the user, and never say that a "
            "file exists unless write_file confirmed it.")


# modifiche coperte da «consenti per il resto della risposta»: spostare e
# cestinare chiedono sempre
ALLOW_REST_KINDS = frozenset({"create", "replace", "edit", "mkdir", "attachment", "mail_pdf"})
# dato su un allegato vale solo per gli allegati, che sono sempre file nuovi: non
# deve far passare senza scheda la riscrittura di un file che c'è già
MAX_CHECKED_CHARS = 2_000_000
ONLY_FILE = "This is about the file only: an index or a list may still miss it."
BY_SUBFOLDER = "_by_subfolder"     # argomento interno: lavoro che divide in sottocartelle
ALLOW_REST_OF = {k: frozenset({k}) for k in ("attachment", "mail_pdf")}
# allegati della posta che si possono salvare (S1): documenti e immagini. Niente
# programmi, script, HTML, archivi né documenti con macro: li manda chiunque
ATTACHMENT_EXTS = frozenset({
    ".pdf", ".xml", ".p7m", ".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".tif", ".tiff",
    ".heic", ".docx", ".odt", ".rtf", ".xlsx", ".ods", ".pptx", ".odp", ".csv", ".txt", ".ics"})
# voci di una cartella da spostare o cestinare: oltre, la si rifiuta
MAX_TREE_ENTRIES = 2000
MAX_LISTED_ENTRIES = 60          # voci elencate nella conferma di una cartella


@dataclass
class Change:
    """Una modifica proposta, per la conferma."""

    kind: str          # "create", "replace", "edit", "mkdir", "move", "delete", "attachment", "mail_pdf"
    label: str         # percorso per il modello e per l'utente (progetto/src/a.py)
    path: Path         # percorso vero
    diff: str = ""     # diff unificato (vuoto per mkdir e move; contenuto per delete)
    target: str = ""   # destinazione di move (etichetta)
    # bozza di risposta (B4): destinatari che nella mail a cui risponde non
    # compaiono (né mittente, né Reply-To, né destinatari, né copia)
    new_recipients: tuple[str, ...] = ()
    # mail nuova: gli stessi, ma confrontati con le mail viste e con quello
    # che ha scritto l'utente (la scheda lo spiega con un altro testo)
    new_mail: bool = False


@dataclass
class WriteJournal:
    """Modifiche applicate in una risposta, per annullarle.

    Un elenco di operazioni nell'ordine in cui sono avvenute: prima di ogni
    scrittura una copia del file (o il segno che non esisteva), le cartelle
    create, gli spostamenti, i file mandati nel cestino (con il posto nel
    cestino, se noto). `undo` le disfa dall'ultima alla prima.

    Durante la risposta le copie stanno in una cartella temporanea; a fine
    risposta `save` le sposta nella cartella dell'app con `journal.json`, e
    `load` le rilegge: il pulsante «Annulla» vale anche dopo un riavvio.
    `save` annota anche lo stato finale di ogni percorso toccato, così
    `changed_since` sa dire quali file sono cambiati dopo la risposta.
    """

    ops: list[dict] = field(default_factory=list)
    final: dict[str, str | None] = field(default_factory=dict)   # percorso → impronta
    _dir: Path | None = None
    _saved: bool = False
    # il thread dei tool scrive tenendo `lock`; il motore lo prende per
    # salvare o scartare il registro e lo chiude: dopo, nessuna scrittura
    # (Stop o chiusura subito dopo «Applica»)
    lock: threading.Lock = field(default_factory=threading.Lock, repr=False, compare=False)
    closed: bool = False
    in_trash: list[str] = field(default_factory=list)   # rimasti nel cestino dopo undo

    def close(self) -> None:
        with self.lock:
            self.closed = True

    def remember(self, path: Path, label: str = "", data: bytes | None = None) -> None:
        """Stato di `path` prima di una scrittura: `data` è il contenuto
        attuale già letto (None: lo legge qui, se il file c'è)."""
        op = {"kind": "write", "path": str(path), "label": label, "copy": None}
        if data is None and path.exists():
            data = path.read_bytes()
        if data is not None:
            if self._dir is None:
                self._dir = Path(tempfile.mkdtemp(prefix="olladesk-undo-"))
            copy = self._dir / f"copy-{len(self.ops)}"
            fd = os.open(copy, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC, 0o600)
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
            op["copy"] = copy.name
        self.ops.append(op)

    def created_dir(self, path: Path, label: str = "") -> None:
        self.ops.append({"kind": "mkdir", "path": str(path), "label": label})

    def moved(self, src: Path, dst: Path, label: str = "", target: str = "") -> None:
        self.ops.append({"kind": "move", "path": str(src), "dst": str(dst),
                         "label": label, "target": target})

    def trashed(self, path: Path, where: Path | None, label: str = "") -> None:
        self.ops.append({"kind": "trash", "path": str(path), "label": label,
                         "where": str(where) if where is not None else None})

    def __bool__(self) -> bool:
        return bool(self.ops)

    # -- persistenza

    def _touched(self) -> dict[str, str]:
        """Percorsi toccati (vero → etichetta) da controllare prima di annullare."""
        out: dict[str, str] = {}
        for op in self.ops:
            out.setdefault(op["path"], op.get("label") or Path(op["path"]).name)
            if op["kind"] == "move":
                out.setdefault(op["dst"], op.get("target") or Path(op["dst"]).name)
        return out

    def save(self, folder: Path) -> None:
        """Copie e `journal.json` in `folder` (nuova), con lo stato finale."""
        folder.mkdir(parents=True, exist_ok=False)
        os.chmod(folder, 0o700)
        for op in self.ops:
            if op.get("copy") and self._dir is not None:
                shutil.move(str(self._dir / op["copy"]), str(folder / op["copy"]))
        self.final = {p: _fingerprint(Path(p)) for p in self._touched()}
        data = {"version": 1, "ops": self.ops, "final": self.final}
        (folder / "journal.json").write_text(json.dumps(data, ensure_ascii=False, indent=1),
                                             encoding="utf-8")
        self.discard()
        self._dir = folder
        self._saved = True

    @classmethod
    def load(cls, folder: Path) -> WriteJournal | None:
        """Registro salvato, o None se manca o non è valido. Il file sta
        nella cartella dell'app ma si tratta come non attendibile: un
        registro con un campo strano si rifiuta tutto, e `undo` controlla
        comunque che ogni percorso stia nelle cartelle condivise."""
        try:
            data = json.loads((folder / "journal.json").read_text(encoding="utf-8"))
            if data.get("version") != 1:
                return None
            ops = data["ops"]
            final = data.get("final") or {}
            if not isinstance(ops, list) or not isinstance(final, dict) \
                    or not all(_valid_op(op) for op in ops) \
                    or not all(isinstance(k, str) and (v is None or isinstance(v, str))
                               for k, v in final.items()):
                return None
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return None
        return cls(ops=ops, final=dict(final), _dir=folder, _saved=True)

    def changed_since(self, roots: list[Path] | None = None) -> list[str]:
        """Etichette dei percorsi cambiati dopo `save` (annullando si perdono
        quelle modifiche); con `roots`, solo quelli dentro le condivisioni."""
        touched = self._touched()
        return [touched[p] for p, fp in self.final.items()
                if p in touched and (roots is None or _inside(Path(p), roots))
                and _fingerprint(Path(p)) != fp]

    def undo(self, roots: list[Path] | None = None) -> list[str]:
        """Rimette tutto com'era; restituisce le etichette dei percorsi che non
        è riuscito a ripristinare (una destinazione occupata nel frattempo, un
        cestino svuotato, un percorso fuori da `roots`, le cartelle condivise
        dalla chat). I file cestinati senza posto noto nel cestino (dal
        portale del Flatpak, fino alla 0.5.2: possono stare nelle chat copiate
        da lì) finiscono in `in_trash`: si ripristinano dal cestino.

        Se un passo non riesce, quelli di prima sugli stessi percorsi si
        saltano: troverebbero un altro file e lo cancellerebbero (revisione
        della 0.12). Restano in `ops` con le loro copie, per riprovare."""
        failed, kept, stuck = [], [], set()
        self.in_trash = []
        for op in reversed(self.ops):
            kind, path = op["kind"], Path(op["path"])
            paths = {path, Path(op["dst"])} if kind == "move" else {path}
            try:
                if any(p == b or p in b.parents or b in p.parents for p in paths for b in stuck):
                    raise OSError("a later change could not be undone")
                if roots is not None and not (
                        _inside(path, roots)
                        and (kind != "move" or _inside(Path(op["dst"]), roots))):
                    raise OSError("outside the shared folders")
                if kind == "trash" and op.get("where") is None:
                    self.in_trash.append(op.get("label") or path.name)
                    continue
                if kind == "write":
                    if op.get("copy") is None:
                        path.unlink(missing_ok=True)
                    else:
                        if self._dir is None:
                            raise OSError("copy missing")
                        _atomic_write(path, (self._dir / op["copy"]).read_bytes())
                elif kind == "mkdir":
                    try:
                        path.rmdir()          # solo se vuota: niente perdite
                    except OSError:
                        pass
                elif kind == "move":
                    if path.exists() or path.is_symlink():
                        raise OSError("destination taken")
                    _move(Path(op["dst"]), path)
                elif kind == "trash":
                    where = op.get("where")
                    _restore_from_trash(path, Path(where) if where else None)
            except Exception:  # noqa: BLE001 — un'operazione non blocca le altre
                stuck |= paths
                kept.insert(0, op)
                # una cartella creata che resta non è un file perso
                if kind != "mkdir" and (name := op.get("label") or path.name) not in failed:
                    failed.append(name)
        self.ops[:] = kept
        if not kept:
            self.discard()
        elif self._saved:
            try:
                self._write()
            except OSError:
                pass                      # resta il registro di prima, con tutte le copie
        return failed

    def _write(self) -> None:
        self.final = {p: _fingerprint(Path(p)) for p in self._touched()}
        data = {"version": 1, "ops": self.ops, "final": self.final}
        _atomic_write(self._dir / "journal.json",
                      json.dumps(data, ensure_ascii=False, indent=1).encode("utf-8"))

    def discard(self) -> None:
        """Toglie le copie (temporanee o salvate)."""
        if self._dir is not None:
            shutil.rmtree(self._dir, ignore_errors=True)
            self._dir = None


def _move(src: Path, dst: Path) -> None:
    """Sposta `src`; su un altro disco prima lo copia per intero con un nome
    provvisorio: se lo spazio finisce non resta un file a metà."""
    try:
        os.rename(src, dst)
        return
    except OSError as e:
        if e.errno != errno.EXDEV:
            raise
    part = dst.parent / f".olladesk-{os.urandom(6).hex()}"
    try:
        if src.is_dir() and not src.is_symlink():
            shutil.copytree(src, part, symlinks=True)
        else:
            shutil.copy2(src, part, follow_symlinks=False)
        os.rename(part, dst)
    except BaseException:
        _remove(part)
        raise
    try:
        if src.is_dir() and not src.is_symlink():
            # con un altro nome sparisce tutta insieme, o non sparisce
            gone = src.parent / f".olladesk-{os.urandom(6).hex()}"
            os.rename(src, gone)
            shutil.rmtree(gone, ignore_errors=True)
        else:
            os.unlink(src)
    except OSError:
        _remove(dst)                      # l'originale c'è ancora
        raise


def _remove(path: Path) -> None:
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path, ignore_errors=True)
    else:
        path.unlink(missing_ok=True)


_COPY_NAME = re.compile(r"^copy-[0-9]{1,6}$")


def _valid_op(op) -> bool:
    """Un'operazione di `journal.json` con i campi del tipo giusto."""
    if not isinstance(op, dict) or not isinstance(op.get("label", ""), str):
        return False
    kind, path = op.get("kind"), op.get("path")
    if not (isinstance(path, str) and os.path.isabs(path)):
        return False
    if kind == "write":
        copy = op.get("copy")
        return copy is None or (isinstance(copy, str) and bool(_COPY_NAME.match(copy)))
    if kind == "mkdir":
        return True
    if kind == "move":
        dst = op.get("dst")
        return isinstance(dst, str) and os.path.isabs(dst) and isinstance(op.get("target", ""), str)
    if kind == "trash":
        where = op.get("where")
        if where is None:
            return True
        # solo una voce della cartella files/ di un cestino
        return isinstance(where, str) and os.path.isabs(where) and \
            Path(where).parent.name == "files"
    return False


def _inside(path: Path, roots: list[Path]) -> bool:
    """`path` è una delle voci condivise o sta dentro una cartella condivisa,
    confrontando i percorsi veri (una cartella condivisa può essere un link)."""
    try:
        path = Path(os.path.realpath(path.parent)) / path.name
        roots = [Path(os.path.realpath(r)) for r in roots]
    except (OSError, ValueError):
        return False
    return any(path == r or r in path.parents for r in roots)


def _fingerprint(path: Path) -> str | None:
    """Stato di un percorso: None se non c'è, "dir" per una cartella,
    l'hash del contenuto per un file."""
    try:
        if path.is_symlink():
            return "link"
        if path.is_dir():
            return "dir"
        if not path.exists():
            return None
        h = hashlib.sha256()
        with open(path, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        return "?"


def _stat_key(path: Path) -> tuple | None:
    """Identità di un file da spostare o cestinare (senza leggerlo tutto)."""
    try:
        st = path.lstat()
    except OSError:
        return None
    return (st.st_ino, st.st_mode, st.st_size, st.st_mtime_ns)


def move_to_trash(path: Path) -> Path | None:
    """Manda `path` nel cestino del sistema; restituisce dove è finito.
    OSError se non riesce: non si cancella mai per sempre."""
    from PySide6.QtCore import QFile

    f = QFile(str(path))
    if not f.moveToTrash():
        raise OSError(f.errorString() or "the trash is not available")
    return Path(f.fileName())


def _restore_from_trash(path: Path, where: Path | None) -> None:
    if where is None or not (where.exists() or where.is_symlink()):
        raise OSError("not found in the trash")
    if path.exists() or path.is_symlink():
        raise OSError("destination taken")
    if where.parent.name != "files" or not (where.parent.parent / "info").is_dir():
        raise OSError("not a trash folder")
    shutil.move(str(where), str(path))     # il cestino può stare su un altro disco
    info = where.parent.parent / "info" / (where.name + ".trashinfo")
    info.unlink(missing_ok=True)


# scelte dell'utente su una modifica proposta
APPLY, REJECT, ALLOW_REST = "apply", "reject", "allow_rest"
DECISIONS = (APPLY, REJECT, ALLOW_REST)
# id mai riusati, nemmeno tra una risposta e l'altra: un clic su una scheda
# vecchia non deve decidere una richiesta nuova
_REQUEST_IDS = itertools.count(1)


@dataclass
class Request:
    """Una modifica che aspetta la scelta dell'utente."""

    id: int
    change: Change
    decision: str = ""
    event: threading.Event = field(default_factory=threading.Event)

    def view(self) -> dict:
        """La richiesta per l'interfaccia e il telefono (solo testo).

        I caratteri invisibili o di controllo (bidi, larghezza zero, a capo
        dentro un nome) si mostrano come ⟦U+XXXX⟧: chi approva deve vedere
        il testo com'è, non come lo dispone il bidi (Trojan Source).
        """
        added = removed = 0
        lines = self.change.diff.splitlines()
        head = 2 if lines[:1] and lines[0].startswith("--- ") and \
            lines[1:2] and lines[1].startswith("+++ ") else 0
        for line in lines[head:]:
            if line.startswith("+"):
                added += 1
            elif line.startswith("-"):
                removed += 1
        strict = self.change.kind == "command"
        diff, n_diff = visible(self.change.diff, strict)
        label, n_label = visible(self.change.label, strict)
        target, n_target = visible(self.change.target)
        out = {"id": self.id, "kind": self.change.kind, "label": label,
                "target": target, "diff": diff,
                "added": added, "removed": removed,
                # diff (o elenco) tagliato: la scheda lo dice chiaramente
                "truncated": any(line.startswith(DIFF_CUT_MARK) for line in lines[-1:]),
                # righe cambiate accorciate attorno alla modifica: le altre righe
                # lunghe si vedono intere (vanno a capo), e un paragrafo di un
                # documento nuovo dava l'avviso per niente (prova del 2026-12-14)
                "long_lines": EXCERPT_MARK in diff,
                # un comando è sia l'etichetta sia il testo mostrato: si conta una volta
                "hidden": n_diff + (0 if self.change.kind == "command" else n_label) + n_target,
                # spostare e cestinare chiedono sempre: niente «consenti per il resto»
                "allow_rest": self.change.kind in ALLOW_REST_KINDS}
        if self.change.kind == "draft":
            out["new_recipients"] = [visible(a)[0] for a in self.change.new_recipients]
            out["new_mail"] = self.change.new_mail
        return out


def _hidden_char(ch: str) -> bool:
    return ch not in "\n\t" and unicodedata.category(ch) in ("Cc", "Cf", "Zl", "Zp")


# senza segno sullo schermo pur non essendo caratteri di controllo: riempitivi
# coreani e Braille, giuntura dei combinanti
_BLANK_CHARS = "\u034f\u115f\u1160\u17b4\u17b5\u2800\u3164\uffa0"


def _lookalike(ch: str) -> bool:
    """Spazi che non sono lo spazio, selettori di variante e riempitivi: in un
    testo sono normali (francese, emoji), in un comando bash li legge come
    parte di una parola."""
    return (ch != " " and unicodedata.category(ch) == "Zs") or ch in _BLANK_CHARS \
        or "\ufe00" <= ch <= "\ufe0f" or "\U000e0100" <= ch <= "\U000e01ef"


def visible(text: str, strict: bool = False) -> tuple[str, int]:
    """`text` con i caratteri invisibili o di controllo scritti come
    ⟦U+XXXX⟧ (un a capo CRLF resta a capo) e quanti sono. `strict`, per i
    comandi: anche il CR di un CRLF e gli spazi particolari."""
    out, n = [], 0
    for i, ch in enumerate(text):
        if not strict and ch == "\r" and text[i + 1:i + 2] == "\n":
            continue
        if _hidden_char(ch) or (strict and _lookalike(ch)):
            out.append(f"⟦U+{ord(ch):04X}⟧")
            n += 1
        else:
            out.append(ch)
    return "".join(out), n


def bad_name(name: str) -> bool:
    """Un nome di file con caratteri invisibili o di controllo."""
    return any(_hidden_char(ch) or ch == "\n" or ch == "\t" for ch in name)


class Rejected(ToolError):
    """Modifica rifiutata dall'utente: non è un errore da ritentare."""


class ApprovalGate:
    """Conferma delle modifiche di una risposta, tra il thread dei tool e la UI.

    `ask` gira nel thread dei tool: registra la richiesta, chiama `notify`
    (che deve solo accodare un segnale verso il thread principale) e aspetta
    `resolve`, chiamato dalla UI, o `close` (Stop, chiusura dell'app), che
    vale come rifiuto. Una modifica identica a una già rifiutata non si
    ripropone all'utente: il modello riceve subito il rifiuto. Con
    «consenti per il resto della risposta» le modifiche successive passano
    senza chiedere; dato su un allegato vale solo per gli altri allegati.
    """

    def __init__(self, notify: Callable[[Request], None] | None = None):
        self._notify = notify
        self._lock = threading.Lock()
        self._pending: Request | None = None
        self._closed = False
        self._allowed: frozenset[str] = frozenset()     # tipi che passano senza chiedere
        self._rejected: set[str] = set()
        self._rejects: dict[str, int] = {}      # rifiuti per percorso

    @staticmethod
    def _key(change: Change) -> str:
        return "\0".join((change.kind, change.label, change.target, change.diff))

    def ask(self, change: Change) -> bool:
        key = self._key(change)
        with self._lock:
            if self._closed:
                raise ToolError("the answer was stopped by the user: nothing was changed.")
            if key in self._rejected:
                raise Rejected(f"the user already rejected this same change to {change.label} "
                                "earlier in this answer, so it was not proposed again. Do not "
                                "repeat it: tell the user or ask what they want instead.")
            if self._rejects.get(change.label, 0) >= MAX_REJECTS_PER_PATH:
                raise Rejected(f"the user rejected {MAX_REJECTS_PER_PATH} changes to "
                                f"{change.label} in this answer, so no more changes to it are "
                                "proposed. Stop and ask the user what they want.")
            if change.kind in self._allowed:
                return True
            req = self._pending = Request(next(_REQUEST_IDS), change)
        if self._notify is not None:
            self._notify(req)
        req.event.wait()
        with self._lock:
            if self._pending is req:
                self._pending = None
            if req.decision == REJECT:
                self._rejected.add(key)
                self._rejects[change.label] = self._rejects.get(change.label, 0) + 1
            elif req.decision == ALLOW_REST:
                self._allowed |= ALLOW_REST_OF.get(change.kind, ALLOW_REST_KINDS)
        if not req.decision:
            raise ToolError("the answer was stopped by the user: nothing was changed.")
        return req.decision in (APPLY, ALLOW_REST)

    def pending(self) -> Request | None:
        with self._lock:
            return self._pending

    def resolve(self, req_id: int, decision: str) -> bool:
        """Scelta dell'utente sulla richiesta `req_id`; False se non è più
        quella in attesa (già decisa, risposta fermata)."""
        if decision not in DECISIONS:
            return False
        with self._lock:
            req = self._pending
            if req is None or req.id != req_id or req.event.is_set():
                return False
            if decision == ALLOW_REST and req.change.kind not in ALLOW_REST_KINDS:
                return False      # comandi, bozze, cestino: sempre uno per uno
            req.decision = decision
            req.event.set()
            return True

    def close(self) -> Request | None:
        """Nessuna nuova richiesta; quella in attesa finisce senza scelta
        (rifiutata). Restituisce la richiesta chiusa, se c'era."""
        with self._lock:
            self._closed = True
            req = self._pending
            if req is not None and not req.event.is_set():
                req.event.set()
                return req
            return None


def _atomic_write(path: Path, data: bytes) -> None:
    """Scrittura atomica di `path` (per l'annullamento)."""
    dfd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    try:
        _atomic_write_at(dfd, path.name, data)
    finally:
        os.close(dfd)


def _atomic_write_at(dfd: int, name: str, data: bytes) -> None:
    """File temporaneo nella cartella aperta `dfd` + rename; mantiene
    permessi e gruppo. Tutto relativo al descrittore: un link messo al
    posto di una cartella del percorso non si segue."""
    try:
        st = os.stat(name, dir_fd=dfd, follow_symlinks=False)
        mode, gid = stat.S_IMODE(st.st_mode), st.st_gid
    except FileNotFoundError:
        mode, gid = 0o644 & ~_umask(), None
    tmp = f".olladesk-{secrets.token_hex(8)}.tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                 0o600, dir_fd=dfd)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            if gid is not None:
                try:
                    os.fchown(fh.fileno(), -1, gid)
                except OSError:
                    pass
            os.fchmod(fh.fileno(), mode)
            os.fsync(fh.fileno())
        os.replace(tmp, name, src_dir_fd=dfd, dst_dir_fd=dfd)
    except BaseException:
        try:
            os.unlink(tmp, dir_fd=dfd)
        except OSError:
            pass
        raise


def _open_dir(root: Path, parts, create: bool = False) -> tuple[int, list[Path]]:
    """Apre la cartella `root/parts` scendendo un nome alla volta senza
    seguire link (O_NOFOLLOW); con `create` crea quelle che mancano.
    Restituisce il descrittore e le cartelle create, dall'alto in basso."""
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC)
    created: list[Path] = []
    cur = root
    try:
        for name in parts:
            cur = cur / name
            if create:
                try:
                    os.mkdir(name, 0o777, dir_fd=fd)
                    created.append(cur)
                except FileExistsError:
                    pass
            nfd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                          dir_fd=fd)
            os.close(fd)
            fd = nfd
    except BaseException:
        os.close(fd)
        raise
    return fd, created


def _read_at(dfd: int, name: str) -> bytes | None:
    """Contenuto del file `name` nella cartella `dfd` (None se non c'è);
    OSError se è un link o non è un file regolare."""
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
                     dir_fd=dfd)
    except FileNotFoundError:
        return None
    with os.fdopen(fd, "rb") as fh:
        if not stat.S_ISREG(os.fstat(fh.fileno()).st_mode):
            raise OSError("not a regular file")
        return fh.read()


def _umask() -> int:
    old = os.umask(0)
    os.umask(old)
    return old


def _diff(label: str, old: str, new: str) -> str:
    lines = _excerpt_long(list(difflib.unified_diff(
        old.splitlines(keepends=True), new.splitlines(keepends=True),
        fromfile=label if old else "/dev/null", tofile=label, n=2)))
    if len(lines) > MAX_DIFF_LINES:
        lines = lines[:MAX_DIFF_LINES] + [f"{DIFF_CUT_MARK}{len(lines) - MAX_DIFF_LINES} more diff lines]\n"]
    return "".join(line if line.endswith("\n") else line + "\n" for line in lines)


def _excerpt_long(lines: list[str]) -> list[str]:
    """Una riga lunga cambiata (una «-» seguita dalla sua «+») si accorcia
    attorno al punto che cambia: in un JSON o un file minimizzato su una
    riga la modifica altrimenti sta migliaia di caratteri più in là."""
    out = lines[:2]
    i = 2
    while i < len(lines):
        j = i
        while j < len(lines) and lines[j].startswith("-"):
            j += 1
        k = j
        while k < len(lines) and lines[k].startswith("+"):
            k += 1
        if j > i and k - j == j - i:
            pairs = [_cut_pair(a, b) if max(len(a), len(b)) > LONG_LINE else (a, b)
                     for a, b in zip(lines[i:j], lines[j:k])]
            out += [a for a, _b in pairs] + [b for _a, b in pairs]
            i = k
        else:
            out.extend(lines[i:max(k, i + 1)])
            i = max(k, i + 1)
    return out


def _cut_pair(a: str, b: str) -> tuple[str, str]:
    """Le due righe ("-…", "+…") ridotte alla parte diversa, con
    EXCERPT_CONTEXT caratteri attorno e EXCERPT_MARK dove si taglia."""
    ta, tb = a[1:].rstrip("\n"), b[1:].rstrip("\n")
    p = 0
    while p < min(len(ta), len(tb)) and ta[p] == tb[p]:
        p += 1
    q = 0
    while q < min(len(ta), len(tb)) - p and ta[-1 - q] == tb[-1 - q]:
        q += 1
    start = max(0, p - EXCERPT_CONTEXT)

    def cut(t: str) -> str:
        end = min(len(t), len(t) - q + EXCERPT_CONTEXT)
        return (EXCERPT_MARK if start else "") + t[start:end] + (EXCERPT_MARK if end < len(t) else "")

    return a[0] + cut(ta) + "\n", b[0] + cut(tb) + "\n"


class _Targets:
    """Percorsi di scrittura: come `_Files.resolve`, ma il file può non esistere."""

    def __init__(self, files: _Files):
        self.files = files

    def resolve(self, raw, want_dir: bool = False) -> tuple[Shared, str, Path]:
        files = self.files
        text = str(raw or "").strip().strip("/")
        if not text:
            raise ToolError("Missing path. " + files.overview())
        match = None
        for label in sorted(files._by_label, key=len, reverse=True):
            if text == label or text.startswith(label + "/"):
                match = label
                break
        if match is None:
            raise ToolError(f"'{text}' is not shared. " + files.overview())
        s = files._by_label[match]
        rel = text[len(match):].strip("/")
        if not s.is_dir:
            # un file allegato da solo: si modifica lui, accanto non si crea nulla
            if rel or want_dir:
                raise ToolError(f"'{match}' is a single shared file: only that file can be "
                                "changed, nothing can be created next to it.")
            if s.path.is_symlink():
                raise ToolError(f"'{match}' is a link: it cannot be changed.")
            return s, "", s.path
        parts = [p for p in rel.split("/") if p not in ("", ".")]
        if not parts:
            raise ToolError(f"'{match}' is the shared folder itself: give a path inside it.")
        if ".." in parts:
            raise ToolError("Paths with '..' are not allowed.")
        if any("\\" in p or "\0" in p or bad_name(p) for p in parts):
            raise ToolError("Invalid characters in the path (control or invisible "
                            "characters are not allowed in file names).")
        rel = "/".join(parts)
        root = s.path.resolve()
        target = s.path.joinpath(*parts)
        # la cartella che lo contiene deve stare dentro la condivisione anche
        # seguendo i link; il file stesso non può essere un link
        try:
            parent_real = target.parent.resolve()
            parent_parts = list(parent_real.relative_to(root).parts)
        except (OSError, RuntimeError, ValueError):
            raise ToolError(f"'{text}' points outside the shared folder.") from None
        if target.is_symlink():
            raise ToolError(f"'{text}' is a link: it cannot be changed.")
        for checked, is_dir in ((parts, want_dir), (parent_parts + [parts[-1]], want_dir)):
            reason = files.excluded(s, checked, is_dir)
            if reason:
                # una regola fissa: i modelli piccoli altrimenti ritentano
                # la stessa scrittura fino al tetto dei giri
                raise ToolError(f"'{text}' {reason.replace('not shared', 'it cannot be changed')}"
                                " This is a fixed rule: do not try again, tell the user.")
        return s, rel, parent_real / parts[-1]


def make_write_tools(shared: list[Shared], approve: Callable[[Change], bool] | None = None,
                     journal: WriteJournal | None = None, *, full: bool = False,
                     trash: Callable[[Path], Path | None] | None = None,
                     attachments: Callable[[dict], dict] | None = None,
                     sheet_written: Callable[[str, str], str] | None = None,
                     task=None, payments=None) -> list[Tool]:
    """I tool di scrittura sulle voci condivise; nessuno se non c'è nulla.

    `approve` decide ogni modifica (None = approvate tutte: solo prototipo e
    test). `journal` raccoglie le copie per l'annullamento. `move_file` c'è
    sempre in chat, in un'attività solo con il suo permesso. Con `full`
    (livello «Accesso completo») anche `delete_file`; `trash`
    manda nel cestino (predefinito: `move_to_trash`; i test ne passano uno
    finto, per non riempire il cestino vero). `attachments`
    (`Mailbox.fetch_file`, con ✉ acceso) aggiunge `save_mail_attachment`.
    `sheet_written` riceve percorso e testo di un foglio dopo la scrittura e
    restituisce ciò che il modello deve ancora sapere. `task`
    (`task_writes.TaskWrites`) sono le regole di un'attività programmata: copia
    di ogni file prima di cambiarlo, niente righe perse, righe doppie decise
    dall'utente e non dal modello che insiste. `payments` (`payments.Payments`)
    mette i pagamenti PayPal nelle note della loro fattura.
    """
    if not shared:
        return []
    targets = _Targets(_Files(shared, writable=True))
    jr = journal if journal is not None else WriteJournal()
    names = ", ".join(s.label + ("/" if s.is_dir else "") for s in shared)
    stopped = "the answer was stopped by the user: nothing was changed."

    def ask(change: Change) -> None:
        if approve is not None and not approve(change):
            raise Rejected(f"the user rejected this change to {change.label}. "
                            "Do not try the same change again.")

    def changed(label: str) -> ToolError:
        return ToolError(f"'{label}' changed while the user was deciding, so nothing was "
                         "changed. Look at it again (read_file or list_files) before "
                         "proposing a change.")

    def again(raw, real: Path, want_dir: bool = False) -> None:
        # dopo l'attesa della conferma (anche minuti) il percorso deve
        # portare allo stesso posto, sempre dentro la condivisione
        try:
            _s, _rel, now = targets.resolve(raw, want_dir=want_dir)
        except ToolError:
            now = None
        if now != real:
            raise changed(str(raw))

    def dir_of(s: Shared, real: Path) -> tuple[Path, tuple]:
        """Cartella condivisa da cui scendere e nomi fino alla cartella di `real`."""
        root = s.path.resolve() if s.is_dir else real.parent
        return root, real.parent.relative_to(root).parts

    def current_text(real: Path, label: str) -> str:
        if not stat.S_ISREG(real.stat().st_mode):
            raise ToolError(f"'{label}' is not a regular file.")
        if real.stat().st_size > MAX_WRITE_BYTES:
            raise ToolError(f"'{label}' is too large to change ({real.stat().st_size} bytes).")
        if not os.access(real, os.W_OK):
            raise ToolError(f"'{label}' is read-only: it cannot be changed. Tell the user.")
        try:
            return real.read_bytes().decode("utf-8")
        except UnicodeDecodeError:
            raise ToolError(f"'{label}' is not UTF-8 text: it cannot be changed.") from None

    def check_kind(real: Path, label: str) -> None:
        if context.classify(real) != "text":
            raise ToolError(binary_refusal(label, real.suffix))

    def apply(s: Shared, raw, real: Path, label: str, old: str | None, new: str,
              kind: str) -> str:
        said = ""
        if task is not None and real.suffix.lower() in (".csv", ".tsv"):
            new, held = spreadsheet.hold_csv(old or "", new)
            if held:
                task.formulas += [label] * held
                said = (f" {held} cells hold a formula that opens links, the network or other files, so "
                        "OllaDesk wrote an apostrophe before it. Say it in the answer.")
        data = new.encode("utf-8")
        if len(data) > MAX_WRITE_BYTES:
            raise ToolError(f"the new content is too large ({len(data)} bytes, at most "
                            f"{MAX_WRITE_BYTES}).")
        return apply_data(s, raw, real, label, old.encode("utf-8") if old is not None else None,
                          data, kind, _diff(label, old or "", new), backup=task is not None) + said

    # file binari già scritti in questa risposta: la copia di sicurezza è dello
    # stato di prima della risposta, una sola volta. Con l'impronta di ciò che
    # si è scritto: allo stesso percorso può esserci un altro file
    backed_up: dict[Path, bytes] = {}

    def print_of(data: bytes) -> bytes:
        return hashlib.sha256(data).digest()

    def back_up(root: Path, parts, real: Path, label: str, old: bytes) -> Path:
        try:
            return save_backup(root, parts, real.name, old, real.stat().st_mode)
        except OSError as e:
            raise ToolError(f"the safety copy of '{label}' could not be saved "
                            f"({e.strerror or e}), so the file was NOT changed. Tell the "
                            "user.") from None

    def apply_data(s: Shared, raw, real: Path, label: str, old: bytes | None, data: bytes,
                   kind: str, diff: str, backup: bool = False, rows_kept: bool = False) -> str:
        """Conferma e scrittura atomica di `data` al posto di `old` (None:
        file nuovo); `diff` è ciò che l'utente vede nella scheda. Con `backup`
        prima si salva una copia di `old`: se non riesce non si scrive. Il
        testo restituito dice al modello dov'è la copia."""
        copy: Path | None = None
        if task is not None and old is not None and not rows_kept:
            task.check(label, real.suffix.lower(), old, data)
        ask(Change(kind, label, real, diff))
        again(raw, real)
        root, parts = dir_of(s, real)
        with jr.lock:
            if jr.closed:
                raise ToolError(stopped)
            try:
                dfd, created = _open_dir(root, parts, create=True)
            except OSError as e:
                raise ToolError(f"cannot create the folder of '{label}': "
                                f"{e.strerror or e}") from None
            try:
                for d in created:
                    jr.created_dir(d)
                try:
                    now = _read_at(dfd, real.name)
                except OSError:
                    raise changed(label) from None
                # il file è ancora quello del diff mostrato all'utente?
                if now != old:
                    raise changed(label)
                if old is not None:
                    check_open(real, label)      # aperto mentre si aspettava la conferma
                if backup and old is not None and backed_up.get(real) != print_of(old):
                    copy = back_up(root, parts, real, label, old)
                jr.remember(real, label, now)
                _atomic_write_at(dfd, real.name, data)
                if backup:
                    backed_up[real] = print_of(data)
            except OSError as e:
                raise ToolError(f"cannot write '{label}': {e.strerror or e}") from None
            finally:
                os.close(dfd)
            if task is not None:
                where = "" if copy is None else f"{copy.parent.name}/{copy.name}"
                if where and s.is_dir:
                    where = _label_path(s, "/".join((*parts, where)))
                task.done(kind, label, where)
            if copy is None:
                return ""
            prune_backups(copy, real, old, trash_fn)
        return (f" OllaDesk first saved a safety copy of the previous file: "
                f"{copy.parent.name}/{copy.name}, next to it.")

    def write_file(args: dict) -> str:
        raw = args.get("path")
        s, rel, real = targets.resolve(raw)
        label = _label_path(s, rel)
        content = args.get("content")
        if not isinstance(content, str):
            raise ToolError("Missing content (the whole text of the file).")
        check_kind(real, label)
        old = current_text(real, label) if real.exists() else None
        if old == content:
            return f"{label} already has exactly this content: nothing changed."
        # le cartelle mancanti si creano con il file (tutti i modelli provati
        # scrivevano prima il file e solo dopo l'errore chiamavano make_dir)
        missing = _missing_dirs(real.parent, s.path.resolve())
        if any(p.exists() for p in missing):
            raise ToolError(f"the folder of '{label}' is a file.")
        copied = apply(s, raw, real, label, old, content,
                       "replace" if old is not None else "create")
        n = content.count("\n") + (0 if content.endswith("\n") or not content else 1)
        verb = "Replaced" if old is not None else "Created"
        return f"{verb} {label} ({n} lines, {len(content.encode('utf-8'))} bytes).{copied}"

    def edit_file(args: dict) -> str:
        raw = args.get("path")
        s, rel, real = targets.resolve(raw)
        label = _label_path(s, rel)
        old_text = args.get("old_text")
        new_text = args.get("new_text")
        if not isinstance(old_text, str) or not old_text:
            raise ToolError("Missing old_text: an exact piece of the current file to replace.")
        if not isinstance(new_text, str):
            raise ToolError("Missing new_text (use an empty string to remove old_text).")
        if not real.exists():
            raise ToolError(f"'{label}' does not exist: create it with write_file.")
        check_kind(real, label)
        old = current_text(real, label)
        if "\r\n" in old and old.count("\r\n") == old.count("\n"):
            # file con a capo CRLF: il modello scrive «\n», il file resta CRLF
            old_text, new_text = _crlf(old_text), _crlf(new_text)
        count = old.count(old_text)
        replace_all = args.get("replace_all") is True
        note = ""
        if count == 0:
            # i modelli contano male i rientri copiando da read_file (le righe
            # hanno il numero davanti): stesse righe a meno del rientro, una
            # sola volta, si accettano rientrando new_text come il file
            fixed = _indent_match(old, old_text, new_text)
            if fixed is None:
                raise ToolError(_not_found(label, old, old_text))
            begin, end, new_text = fixed
            new = old[:begin] + new_text + old[end:]
            first = begin
            note = " (old_text matched with a different indentation: new_text was re-indented)"
        else:
            if count > 1 and not replace_all:
                raise ToolError(f"old_text appears {count} times in {label}: add more of the "
                                "surrounding lines so it is unique, or set replace_all to true.")
            new = old.replace(old_text, new_text) if replace_all \
                else old.replace(old_text, new_text, 1)
            first = old.find(old_text)
        if new == old:
            return "old_text and new_text are the same: nothing changed."
        copied = apply(s, raw, real, label, old, new, "edit")
        start = old[:first].count("\n") + 1   # prima sostituzione
        lines = new.splitlines()
        lo = max(1, start - MAX_REPLY_CONTEXT)
        hi = min(len(lines), start + new_text.count("\n") + MAX_REPLY_CONTEXT)
        snippet = "\n".join(f"{i:>5}  {lines[i - 1]}" for i in range(lo, hi + 1))
        times = f"{count} occurrences" if replace_all and count > 1 else "1 occurrence"
        return f"Replaced {times} in {label}{note}.{copied} Lines {lo}-{hi} now:\n{snippet}"

    def after_sheet(real: Path, label: str) -> str:
        """Il controllo delle fatture che mancano nel foglio (lavori sulle mail)."""
        if sheet_written is None:
            return ""
        try:
            text, note = office.office_text(real, MAX_CHECKED_CHARS, money=sheet_edit.code)
        except Exception:      # il foglio è già scritto: il controllo non lo fa fallire
            return ""
        # letto solo in parte, direbbe che mancano righe che ci sono
        return "" if note or len(text) >= MAX_CHECKED_CHARS else sheet_written(label, text)

    def noted() -> bool:
        return task is not None and task.rows is not None and task.rows.note

    def tell_unsure(rows: list[str]) -> str:
        """Annota le celle non trovate nei testi letti; il testo per il modello."""
        if not rows:
            return ""
        task.unsure += [r for r in rows if r not in task.unsure]
        how = ("were written with a note" if noted() else
               "were NOT written: those cells are empty, or as they were")
        return (f" These values are not in the messages and files you read, so they {how}: "
                + "; ".join(rows) + ". Do not write them again: list them in the answer as to be "
                "checked by the user.")

    def tell_totals(totals: list, label: str) -> str:
        """I totali del foglio per valuta: il cambio non si conosce."""
        text = sheet_edit.totals_text(totals)
        if task is not None:
            task.totals[label] = text
        return (f" Totals of the sheet, computed by OllaDesk, one per currency: {text}. Report them like this: "
                "never convert or add different currencies.") if text else ""

    def tell_payments(r: sheet_edit.Result | None, label: str) -> str:
        """Annota i pagamenti PayPal sistemati; il testo per il modello."""
        if r is None or payments is None:
            return ""
        payments.record(r.settled, label)
        done, out = [*r.paid, *r.same], ""
        if task is not None:
            task.paid += [x for x in done if x not in task.paid]
            task.pay_doubts += [x for x in r.pay_doubts if x not in task.pay_doubts]
        if done:
            out += (" These PayPal payments belong to an invoice that is in the sheet, so they are NOT "
                    "separate rows"
                    + (" and are written in the notes of the invoice" if r.noted else
                       " (the sheet has no notes column to write them in)")
                    + ": " + "; ".join(done) + ". They are done: do not add them again, list them in "
                    "the answer.")
        if r.pay_doubts:
            out += (" These PayPal payments were added but may belong to an invoice that is in the "
                    "sheet: " + "; ".join(r.pay_doubts) + ". Do not decide: list them in the answer as "
                    "to be checked by the user.")
        return out

    def write_spreadsheet(args: dict) -> str:
        raw = args.get("path")
        s, rel, real = targets.resolve(raw)
        label = _label_path(s, rel)
        ext = real.suffix.lower()
        if ext not in spreadsheet.EXTS:
            raise ToolError(f"'{label}' must end with .xlsx or .ods (for a .csv use write_file).")
        try:
            raw_sheets = args.get("sheets")
            if isinstance(raw_sheets, str):
                # alcuni modelli passano la lista come testo JSON (prova con
                # mimo-v2.6:9b: due giri persi prima di riuscire)
                try:
                    raw_sheets = json.loads(raw_sheets)
                except ValueError:
                    pass
            sheets = spreadsheet.normalize(raw_sheets)
            unsure, settled, unclear = [], None, []
            held = spreadsheet.hold_formulas(sheets) if task is not None else []

            def settle() -> None:
                nonlocal settled
                if payments is not None:
                    settled = sheet_edit.settle_sheets(
                        sheets, task_writes.known_rows(existing_binary(real, label), ext), payments)
            if args.get("header") is not False:
                # prima di tutto: «1,789 €» si confronta e si cerca com'è scritto nella cella
                unclear = sheet_edit.amounts_as_numbers(sheets, settle)
            if task is not None and task.rows is not None and args.get("header") is not False:
                unsure = sheet_edit.check_sheets(
                    sheets, task_writes.known_rows(existing_binary(real, label), ext),
                    lambda rows: task.verify(label, rows), noted())
            data = spreadsheet.build(ext, sheets, args.get("header") is not False)
        except spreadsheet.SheetError as e:
            raise ToolError(str(e)) from None
        if len(data) > MAX_SHEET_BYTES:
            raise ToolError(f"the spreadsheet is too large ({len(data)} bytes, at most "
                            f"{MAX_SHEET_BYTES}).")
        old = existing_binary(real, label)
        check_parent(s, real, label)
        view = spreadsheet.preview(sheets)
        # la scheda di conferma è per l'utente: al posto del vecchio contenuto
        before = sheet_replaced() if old is not None else ""
        note = apply_data(s, raw, real, label, old, data,
                          "replace" if old is not None else "create",
                          _diff(label, before, view), backup=True)
        note += tell_unsure(unsure) + tell_payments(settled, label)
        if args.get("header") is not False:
            note += tell_totals(sheet_edit.sheet_totals(sheets), label)
        if held:
            task.formulas += [f"{label}, {x}" for x in held]
            note += (f" These cells hold a formula that opens links, the network or other files, so they "
                     f"were saved as plain text: {', '.join(held[:20])}. Say it in the answer.")
        if unclear:
            note += (f" These amounts were left as text, so a sum skips them: {', '.join(unclear[:20])}. "
                     "It is not clear if the separator is for thousands or decimals: write them again "
                     "as numbers.")
        rows = sum(len(sh["rows"]) for sh in sheets)
        verb = "Replaced" if old is not None else "Created"
        return (f"{verb} {label} ({len(sheets)} sheet{'s' if len(sheets) != 1 else ''}, "
                f"{rows} rows). Formulas are saved as written: the program that opens the "
                f"file calculates them.{note}{after_sheet(real, label)}")

    # probabili doppioni già segnalati in questa risposta, per file
    doubles_told: dict[Path, set[tuple]] = {}
    # cartelle che non esistono già segnalate, per file
    folders_told: dict[Path, set[str]] = {}

    def folder_test(real: Path) -> Callable[[str], bool]:
        """Dice se un nome scritto nel foglio `real` è una cartella condivisa che
        esiste: accanto al foglio, dentro una condivisione o con il suo nome."""
        roots = [(x.label, x.path.resolve()) for x in shared if x.is_dir]
        inside = [r for _l, r in roots]

        def test(value: str) -> bool:
            value = value.strip()
            places = [real.parent / value, *(r / value for r in inside)]
            places += [r / value[len(label) + 1:] for label, r in roots
                       if value == label or value.startswith(label + "/")]
            for p in places:
                try:
                    if os.path.isdir(p) and _inside(p.resolve(), inside):
                        return True
                except (OSError, RuntimeError, ValueError):
                    pass
            return False
        return test

    def check_folders(s: Shared, real: Path, missing: list[str]) -> None:
        """Il nome di una cartella che non c'è («FUMASONI IRENE BIOLOGA
        NUTRIZIONISTA», come in fattura, invece di «FUMASONI IRENE»: prova del
        2026-12-29) si segnala prima della conferma, con le cartelle che ci sono.
        Se il modello ripete la richiesta, il nome è voluto."""
        told = folders_told.setdefault(real, set())
        new = [m for m in missing if m not in told]
        if not new:
            return
        told.update(new)
        root = s.path.resolve()
        there: list[str] = []
        for base in dict.fromkeys((real.parent, root)):
            parts = base.relative_to(root).parts
            try:
                there += sorted(p.name for p in base.iterdir()
                                if p.is_dir() and not p.is_symlink()
                                and p.name not in context.BACKUP_DIRS.values() and p.name not in there
                                and not targets.files.excluded(s, [*parts, p.name], True))
            except OSError:
                pass
        lines = []
        for m in new[:MAX_FOLDERS_TOLD]:
            near = [n for n in there if similar_names(n, m)]
            lines.append(f"'{m}'" + (f" (probably: {', '.join(repr(n) for n in near[:3])})"
                                     if near else ""))
        more = f" and {len(there) - MAX_FOLDERS_LISTED} more" if len(there) > MAX_FOLDERS_LISTED \
            else ""
        raise ToolError("nothing was changed yet: these folders written in the sheet do not "
                        f"exist: {'; '.join(lines)}. Existing folders: "
                        f"{', '.join(repr(n) for n in there[:MAX_FOLDERS_LISTED])}{more}. Call "
                        "edit_spreadsheet again with the right folder name, and leave the other "
                        "columns as they were. If none of them is right, make this same call "
                        "again and tell the user that the folder does not exist.")

    def edit_spreadsheet(args: dict) -> str:
        raw = args.get("path")
        s, rel, real = targets.resolve(raw)
        label = _label_path(s, rel)
        if real.suffix.lower() != ".xlsx":
            raise ToolError(f"'{label}' cannot be edited: only .xlsx files can. For another "
                            "format use write_spreadsheet with the whole content.")
        old = existing_binary(real, label)
        if old is None:
            raise ToolError(f"'{label}' does not exist: create it with write_spreadsheet.")
        lists = []
        for key in ("add", "change"):
            value = args.get(key)
            if isinstance(value, str):      # alcuni modelli passano il JSON come testo
                try:
                    value = json.loads(value)
                except ValueError:
                    pass
            lists.append(value)
        # in un'attività insistere non cambia la scelta dell'utente
        told = doubles_told.setdefault(real, set()) if task is None else set()
        try:
            r = sheet_edit.edit(old, *lists, str(args.get("sheet") or ""), told,
                                folder_test(real) if s.is_dir else None,
                                add_doubles=task is not None and task.add_doubles,
                                verify=(lambda rows: task.verify(label, rows)) if task else None,
                                note_unsure=noted(), payments=payments)
        except spreadsheet.SheetError as e:
            raise ToolError(str(e)) from None
        if r.data:
            if task is not None and task.keep_rows and r.rows_after < r.rows_before + r.added:
                raise task.lost(label, r.rows_before + r.added - r.rows_after)
            check_folders(s, real, r.missing)
        doubles = ""
        if r.doubles:
            doubles = (" NOT added, because the sheet already has a row with the same amount and "
                       "the same date (often an invoice and its payment): " + "; ".join(r.doubles)
                       + (". Tell the user. Only if they are really different purchases, call "
                          "edit_spreadsheet again with just those rows." if task is None else
                          ". The user chose this for the task: do not add them in any way, list "
                          "them in the answer."))
        if r.twins:
            doubles += (" Added as the user chose, although the sheet already had a row with the "
                        "same amount and date: " + "; ".join(r.twins) + ". Say it in the answer.")

        def tell_doubles() -> None:
            if task is not None:
                # l'elenco è per l'utente, non per il modello
                rows = [d.replace(sheet_edit.SAME_AS, "  ≈  ") for d in (*r.doubles, *r.twins)]
                task.doubles += [d for d in rows if d not in task.doubles]
                # due righe uguali nella stessa chiamata sono due; la stessa ripetuta dopo no
                for text in dict.fromkeys(r.refused):
                    task.refused += [(label, text)] * (r.refused.count(text) - task.refused.count((label, text)))
        if not r.data:
            tell_doubles()
            doubles += tell_unsure(r.unsure) + tell_payments(r, label)
            told.update(r.double_keys)
            return f"{label} was not changed.{doubles}{after_sheet(real, label)}"
        lines = (r.preview + backup_line()).splitlines()
        if len(lines) > MAX_DIFF_LINES:
            lines = lines[:MAX_DIFF_LINES] + [f"{DIFF_CUT_MARK}{len(lines) - MAX_DIFF_LINES} "
                                              "more lines]"]
        note = apply_data(s, raw, real, label, old, r.data, "edit", "\n".join(lines) + "\n",
                          backup=True, rows_kept=True)
        tell_doubles()
        doubles += tell_unsure(r.unsure) + tell_payments(r, label)
        doubles += tell_totals(r.totals, label)
        told.update(r.double_keys)
        formulas = (" The formulas were not extended to new rows: tell the user to check them."
                    if r.formulas and r.added else "")
        absent = (" Tell the user that these folders written in the sheet do not exist: "
                  f"{', '.join(repr(m) for m in r.missing[:MAX_FOLDERS_TOLD])}."
                  if r.missing else "")
        return (f"Changed {label}, sheet '{r.sheet}': {r.added} rows added, {r.changed} rows "
                f"corrected; it had {r.rows_before} rows, now {r.rows_after}. Everything else is "
                f"unchanged.{formulas}{absent}{doubles}{note}{after_sheet(real, label)}")

    def write_document(args: dict) -> str:
        raw = args.get("path")
        s, rel, real = targets.resolve(raw)
        label = _label_path(s, rel)
        ext = real.suffix.lower()
        if ext not in document.EXTS:
            raise ToolError(f"'{label}' must end with .pdf, .docx or .odt (for Markdown or "
                            "plain text use write_file).")
        content = args.get("content")
        title = args.get("title") if isinstance(args.get("title"), str) else ""
        try:
            data = document.build(ext, content, title.strip()[:200] or real.stem)
        except document.DocumentError as e:
            raise ToolError(str(e)) from None
        if len(data) > MAX_SHEET_BYTES:
            raise ToolError(f"the document is too large ({len(data)} bytes, at most "
                            f"{MAX_SHEET_BYTES}).")
        old = existing_binary(real, label)
        check_parent(s, real, label)
        # la scheda mostra il Markdown che diventa il documento
        before = sheet_replaced() if old is not None else ""
        note = apply_data(s, raw, real, label, old, data,
                          "replace" if old is not None else "create",
                          _diff(label, before, document.preview(content)), backup=True)
        verb = "Replaced" if old is not None else "Created"
        return f"{verb} {label} ({len(data) // 1024 or 1} KB) from the Markdown text.{note}"

    def check_open(real: Path, label: str) -> None:
        """LibreOffice salverebbe la sua versione sopra quella nuova."""
        lock = f".~lock.{real.name}#"
        if os.path.exists(real.parent / lock):     # falso anche se il nome è troppo lungo
            if task is not None:
                raise task.stop("open", label, f"'{label}' is open in LibreOffice, so it was NOT "
                                "changed.")
            raise ToolError(f"'{label}' is open in LibreOffice, so it was NOT changed. Ask "
                            "the user to save and close it, then try again. If it is already "
                            f"closed, the user can delete the leftover file {lock}.")

    def existing_binary(real: Path, label: str) -> bytes | None:
        """Contenuto di un file binario da sostituire per intero (per l'annullamento)."""
        if not real.exists():
            old = None
        else:
            st = real.stat()
            if not stat.S_ISREG(st.st_mode):
                raise ToolError(f"'{label}' is not a regular file.")
            if st.st_size > MAX_SHEET_BYTES:
                raise ToolError(f"'{label}' is too large to replace ({st.st_size} bytes).")
            if not os.access(real, os.W_OK):
                raise ToolError(f"'{label}' is read-only: it cannot be changed. Tell the user.")
            check_open(real, label)
            old = real.read_bytes()
        return old

    def check_parent(s: Shared, real: Path, label: str) -> None:
        missing = _missing_dirs(real.parent, s.path.resolve())
        if any(p.exists() for p in missing):
            raise ToolError(f"the folder of '{label}' is a file.")

    similar_told: set[Path] = set()

    def check_similar(s: Shared, folder: Path, wanted: Path) -> None:
        """Una cartella nuova quasi uguale a una che c'è già («EFarma 2026»
        accanto a «eFarma», prova del 2026-12-29) si segnala: se il modello
        rifà la stessa richiesta per `wanted`, è voluta. Con un altro file si
        segnala di nuovo: così è nata «Fumasoni Irene» accanto a «FUMASONI IRENE»."""
        root = s.path.resolve()
        missing = _missing_dirs(folder, root)
        if not missing or wanted in similar_told:
            return
        new = missing[-1]
        base = new.parent.relative_to(root).parts
        try:
            near = sorted(p.name for p in new.parent.iterdir()
                          if p.is_dir() and not p.is_symlink() and similar_names(p.name, new.name)
                          and not targets.files.excluded(s, [*base, p.name], True))
        except OSError:
            return
        if near:
            similar_told.add(wanted)
            there = ", ".join(_label_path(s, "/".join((*base, n))) + "/" for n in near[:5])
            raise ToolError(f"nothing was created: a folder with almost the same name already "
                            f"exists: {there}. Use it, unless the user asked for a separate "
                            "folder: in that case make this same call again.")

    def save_attachment(args: dict) -> str:
        raw = str(args.get("path") or "").strip()
        into = raw.endswith("/") or raw in targets.files._by_label
        folder = raw.strip("/")
        shared_dir = targets.files._by_label.get(folder)
        # il percorso si controlla prima di scaricare la mail
        if shared_dir is None or not shared_dir.is_dir:
            real = targets.resolve(raw, want_dir=into)[2]
            into = into or real.is_dir()
        a = attachments(args)
        ext = Path(a["name"]).suffix.lower()
        if ext not in ATTACHMENT_EXTS:
            # l'estensione la sceglie il mittente: si ripete solo se è una vera
            kind = ext if ext[1:].isalnum() and len(ext) <= 8 else "unknown"
            raise ToolError(f"attachments of type '{kind}' cannot be saved: only "
                            "PDF, images, documents, XML and P7M. This is a fixed rule: do not "
                            "try again, tell the user.")
        if into:
            raw = f"{folder}/{attachment_name(a['name'])}"
        elif "/" in a["name"] and raw.endswith("/" + a["name"].strip("/")):
            # «INV/2026/1000123.pdf» è il nome dato dal mittente: le sue barre non
            # sono cartelle chieste dall'utente (prova sulla posta vera del 2026-12-31)
            raw = raw[:-len(a["name"].strip("/"))] + attachment_name(a["name"].strip("/"))
        s, rel, real = targets.resolve(raw)
        label = _label_path(s, rel)
        if real.suffix.lower() != ext:
            raise ToolError(f"the attachment is a {ext} file: end the path with a file name "
                            f"ending in {ext}, or with / to save it in that folder with its "
                            "own name.")
        data = a["data"]
        if not data:
            raise ToolError("the attachment is empty: there is nothing to save. Tell the user.")
        check_parent(s, real, label)
        # la mail stessa in PDF (F7): la copia si riconosce dall'impronta
        mark = str(a.get("mark") or "")
        same = "made from this same message" if mark else "byte for byte"
        twin = same_file(s, real, data, mark)
        if twin is not None:
            return (f"Already there: {_label_path(s, twin)} is the same file, {same}. "
                    f"Nothing was saved again. {ONLY_FILE}")
        if real.exists():
            raise ToolError(f"'{label}' already exists and is a DIFFERENT file: it was not "
                            "overwritten. Choose another file name.")
        whole = True
        # la ripetizione si riconosce dall'allegato, non dal percorso: muse-glimmer
        # riprovava con un altro nome e la copia chiesta non si faceva mai
        # (prova sulla posta vera del 2026-12-29)
        source = str(args.get("uid") or "").strip(), a["name"]
        warn = ""
        if source not in twin_told:
            twin, whole = twin_elsewhere(s, real, data, mark)
            # in una sottocartella precisa («salva in Prove fatture») la copia può
            # essere voluta, e il modello spesso non insiste: decide l'utente dalla
            # scheda. Non se la copia è già lì sotto, né in un lavoro in cui la
            # sottocartella la sceglie il modello: lì sarebbe un doppione
            root = s.path.resolve()
            if twin is not None and not args.get(BY_SUBFOLDER) and real.parent != root \
                    and real.parent not in root.joinpath(twin).parents:
                warn = _label_path(s, twin)
            elif twin is not None:
                twin_told.add(source)
                return (f"Already there: {_label_path(s, twin)} is the same file, {same}, "
                        f"in another folder. Nothing was saved again: tell the user where it is. {ONLY_FILE} "
                        "Only if the user explicitly asked for a second copy, or for all the "
                        "files in this folder, make this same call again.")
        check_similar(s, real.parent, real)
        size = f"{len(data) // 1024 or 1} KB"
        view = "\n".join((
            _("Mail salvata in PDF ({size}), senza immagini").format(size=size) if mark else
            _("Allegato: {name} ({size})").format(name=_one_line(a["name"]), size=size),
            _("Da: {sender}").format(sender=_one_line(a["from"])),
            _("Oggetto: {subject}").format(subject=_one_line(a["subject"])),
            _("Data: {date}").format(date=a["date"]),
            *([_("⚠ C'è già una copia identica: {path}").format(path=_one_line(warn))]
              if warn else []))) + "\n"
        if mark:
            shown = a["text"].splitlines()
            more = len(shown) > document.MAX_PREVIEW_LINES
            view += "\n" + "\n".join(shown[:document.MAX_PREVIEW_LINES] + ["…"] * more) + "\n"
        try:
            apply_data(s, raw, real, label, None, data, "mail_pdf" if mark else "attachment", view)
        except Rejected:
            if not warn:
                raise
            return (f"Already there: {warn} is the same file, {same}, in another folder. "
                    "The user chose not to make a second copy: do not ask again.")
        twin_told.discard(source)      # una copia in più: per un'altra ancora si richiede
        # Nanbeige (prova del 2026-12-29) passava solo la cartella e poi diceva
        # di aver messo la data nel nome, come chiesto
        own = "" if not into else (
            " OllaDesk made the file name from date, sender and subject." if mark else
            " The file kept the attachment's own name: nothing was added to it.")
        if warn:
            own += f" An identical copy was already in {warn}: tell the user."
        if not whole:
            own += (" The shared folder has too many files to check them all: tell the user that "
                    "the same file may already be in another subfolder.")
        what = ("a PDF of the original text of the message, without its images." if mark
                else "the original attachment, unchanged.")
        return f"Saved {label} ({size}): {what}{own}"

    def is_twin(path: Path, st: os.stat_result, data: bytes, mark: str) -> bool:
        if mark:
            if path.suffix.lower() != ".pdf":
                return False
            with path.open("rb") as fh:
                fh.seek(max(0, st.st_size - 1024))
                return document.mail_mark(fh.read()) == mark
        return st.st_size == len(data) and path.read_bytes() == data

    def same_file(s: Shared, real: Path, data: bytes, mark: str = "") -> str | None:
        """Percorso relativo di un file identico nella cartella di `real`: il
        modello può dare allo stesso allegato un nome diverso ogni volta."""
        try:
            names = sorted(os.listdir(real.parent), key=lambda n: (n != real.name, n))
        except OSError:
            return None
        base = real.parent.relative_to(s.path.resolve()).parts
        for name in names:
            path = real.parent / name
            try:
                st = path.lstat()
                if (stat.S_ISREG(st.st_mode)
                        and not targets.files.excluded(s, [*base, name], False)
                        and is_twin(path, st, data, mark)):
                    return "/".join((*base, name))
            except OSError:
                continue
        return None

    twin_told: set[tuple[str, str]] = set()

    def twin_elsewhere(s: Shared, real: Path, data: bytes,
                       mark: str = "") -> tuple[str | None, bool]:
        """Un file identico nel resto della cartella condivisa: 15 PDF già nelle
        sottocartelle dei fornitori sono stati salvati di nuovo nella cartella
        che le contiene (prova del 2026-12-29). Solo tra i file che il modello
        può vedere; False se erano troppi per guardarli tutti."""
        root, seen = s.path.resolve(), 0
        for dirpath, dirnames, filenames in os.walk(root):
            base = Path(dirpath).relative_to(root).parts
            dirnames[:] = sorted(d for d in dirnames
                                 if not targets.files.excluded(s, [*base, d], True))
            for name in sorted(filenames):
                seen += 1
                if seen > MAX_TWIN_FILES:
                    return None, False
                path = Path(dirpath, name)
                try:
                    st = path.lstat()
                    if (stat.S_ISREG(st.st_mode)
                            and not targets.files.excluded(s, [*base, name], False)
                            and is_twin(path, st, data, mark)):
                        return "/".join((*base, name)), True
                except OSError:
                    continue
        return None, True

    def make_dirs(s: Shared, real: Path, label: str) -> None:
        """Crea `real` e le cartelle che mancano, senza seguire link."""
        root = s.path.resolve()
        try:
            dfd, created = _open_dir(root, real.relative_to(root).parts, create=True)
        except OSError as e:
            raise ToolError(f"cannot create '{label}': {e.strerror or e}") from None
        os.close(dfd)
        for d in created:
            jr.created_dir(d)

    def make_dir(args: dict) -> str:
        raw = args.get("path")
        s, rel, real = targets.resolve(raw, want_dir=True)
        label = _label_path(s, rel)
        if real.is_dir():
            return f"{label}/ already exists."
        if real.exists():
            raise ToolError(f"'{label}' exists and is a file.")
        check_similar(s, real, real)
        ask(Change("mkdir", label, real))
        again(raw, real, want_dir=True)
        with jr.lock:
            if jr.closed:
                raise ToolError(stopped)
            make_dirs(s, real, label)
        if task is not None:
            task.done("mkdir", label + "/")
        return f"Created folder {label}/."

    trash_fn = trash or move_to_trash

    def existing(raw) -> tuple[Shared, str, Path, str]:
        # una cartella si controlla con le regole delle cartelle
        # (`node_modules/`, `.git/`), un file con quelle dei file
        dir_error: ToolError | None = None
        try:
            s, rel, real = targets.resolve(raw, want_dir=True)
            is_dir = s.is_dir and real.is_dir() and not real.is_symlink()
        except ToolError as e:
            dir_error, is_dir = e, False
        if not is_dir:
            s, rel, real = targets.resolve(raw)
            if dir_error is not None and real.is_dir():
                raise dir_error
        label = _label_path(s, rel)
        if not (real.exists() or real.is_symlink()):
            raise ToolError(f"'{label}' does not exist.")
        if not is_dir and not stat.S_ISREG(real.stat().st_mode):
            raise ToolError(f"'{label}' is not a regular file or folder.")
        return s, rel, real, label

    def check_tree(s: Shared, rel: str, real: Path, label: str) -> list[str]:
        """Voci di una cartella da spostare o cestinare. Dentro non ci deve
        essere nulla che il modello non vede (nascosti, `.git/`, dipendenze,
        credenziali, link, file speciali): sposterebbe o cancellerebbe alla
        cieca."""
        out: list[str] = []
        base = rel.split("/") if rel else []
        for dirpath, dirnames, filenames in os.walk(real):
            sub = list(Path(dirpath).relative_to(real).parts)
            for name, is_dir in [(n, True) for n in sorted(dirnames)] + \
                    [(n, False) for n in sorted(filenames)]:
                item = "/".join(sub + [name])
                entry = Path(dirpath) / name
                if entry.is_symlink():
                    raise ToolError(f"'{label}' contains a link ({item}): it cannot be moved "
                                    "or deleted. This is a fixed rule: do not try again, "
                                    "tell the user.")
                if not is_dir and not stat.S_ISREG(entry.lstat().st_mode):
                    raise ToolError(f"'{label}' contains a special file ({item}): it cannot "
                                    "be moved or deleted. This is a fixed rule: do not try "
                                    "again, tell the user.")
                reason = targets.files.excluded(s, base + sub + [name], is_dir)
                if reason:
                    why = reason.split(":")[0]
                    raise ToolError(f"'{label}' contains {item}, which {why}: the folder "
                                    "cannot be moved or deleted. This is a fixed rule: do "
                                    "not try again, tell the user.")
                out.append(item + ("/" if is_dir else ""))
                if len(out) > MAX_TREE_ENTRIES:
                    raise ToolError(f"'{label}' has more than {MAX_TREE_ENTRIES} files and "
                                    "folders: it is too large to move or delete here.")
        return out

    def snapshot(s: Shared, rel: str, real: Path, label: str):
        """Ciò che l'utente approva: l'elenco di una cartella, l'identità di
        un file. Dopo la conferma deve essere uguale."""
        if real.is_dir() and not real.is_symlink():
            return check_tree(s, rel, real, label)
        return _stat_key(real)

    def still(raw, real: Path, label: str, before) -> Shared:
        try:
            s, rel, now, _l = existing(raw)
        except ToolError:
            raise changed(label) from None
        if now != real or snapshot(s, rel, now, label) != before:
            raise changed(label)
        return s

    def move_file(args: dict) -> str:
        raw_src, raw_dst = args.get("source"), args.get("destination")
        s1, rel1, src, label1 = existing(raw_src)
        if not s1.is_dir:
            raise ToolError(f"'{label1}' is a single shared file: it can be changed but not "
                            "moved or renamed.")
        is_dir = src.is_dir()
        s2, rel2, dst = targets.resolve(raw_dst, want_dir=is_dir)
        label2 = _label_path(s2, rel2)
        if dst.exists() or dst.is_symlink():
            raise ToolError(f"'{label2}' already exists: choose another destination "
                            "(nothing is overwritten).")
        if is_dir and src in dst.parents:
            raise ToolError("a folder cannot be moved inside itself.")
        before = snapshot(s1, rel1, src, label1)
        missing = _missing_dirs(dst.parent, s2.path.resolve())
        if any(p.exists() for p in missing):
            raise ToolError(f"the folder of '{label2}' is a file.")
        ask(Change("move", label1, src, target=label2))
        still(raw_src, src, label1, before)
        again(raw_dst, dst, want_dir=is_dir)
        with jr.lock:
            if jr.closed:
                raise ToolError(stopped)
            if dst.exists() or dst.is_symlink():
                raise changed(label2)
            if missing:
                make_dirs(s2, dst.parent, label2)
            try:
                _move(src, dst)
            except OSError as e:
                raise ToolError(f"cannot move '{label1}': {e.strerror or e}") from None
            jr.moved(src, dst, label1, label2)
            for p in [p for p in backed_up if p == src or src in p.parents]:
                backed_up[dst / p.relative_to(src)] = backed_up.pop(p)
        if task is not None:
            task.done("move", f"{label1} → {label2}")
        verb = "Renamed" if src.parent == dst.parent else "Moved"
        return f"{verb} {label1}{'/' if is_dir else ''} to {label2}{'/' if is_dir else ''}."

    def delete_file(args: dict) -> str:
        raw = args.get("path")
        s, rel, real, label = existing(raw)
        before = snapshot(s, rel, real, label)
        if isinstance(before, list):
            shown = before[:MAX_LISTED_ENTRIES]
            preview = "\n".join(shown) + "\n"
            if len(before) > len(shown):
                preview += f"{DIFF_CUT_MARK}+{len(before) - len(shown)} more]\n"
            what = f"{label}/ ({len(before)} items inside)"
        else:
            try:   # il testo che sparisce, se è un file di testo non enorme
                preview = _diff(label, current_text(real, label), "") \
                    if context.classify(real) == "text" else ""
            except (ToolError, OSError):
                preview = ""
            what = label
        ask(Change("delete", label, real, preview))
        still(raw, real, label, before)
        with jr.lock:
            if jr.closed:
                raise ToolError(stopped)
            try:
                where = trash_fn(real)
            except OSError as e:
                raise ToolError(f"cannot move '{label}' to the trash: {e}. Nothing was "
                                "deleted.") from None
            jr.trashed(real, where, label)
        return f"Moved {what} to the trash."

    path_prop = {"type": "string",
                 "description": f"Path starting with a shared name. Shared: {names}"}
    result = [
        Tool("write_file",
             "Create a new text file, or replace the WHOLE content of an existing one, in "
             f"the shared folders ({names}); missing folders are created. For small changes to an existing file use "
             "edit_file instead. The user approves every change.",
             write_file,
             {"type": "object", "required": ["path", "content"], "properties": {
                 "path": path_prop,
                 "content": {"type": "string", "description": "The complete text of the file"},
             }},
             read_only=False),
        Tool("edit_file",
             "Change part of a shared text file: replace old_text, an exact piece of the "
             "current file (copy it from read_file, without the line numbers), with new_text. "
             "old_text must appear exactly once unless replace_all is true. The user "
             "approves every change.",
             edit_file,
             {"type": "object", "required": ["path", "old_text", "new_text"], "properties": {
                 "path": path_prop,
                 "old_text": {"type": "string", "description": "Exact text to replace"},
                 "new_text": {"type": "string", "description": "Replacement text"},
                 "replace_all": {"type": "boolean",
                                 "description": "Replace every occurrence (default false)"},
             }},
             read_only=False),
        Tool("write_spreadsheet",
             f"Create a spreadsheet file (.xlsx or .ods) in the shared folders ({names}), or "
             "replace a whole existing one. Give the sheets with their rows; a cell is text, "
             "a number or a formula starting with = (like =B2*C2 or =SUM(D2:D9)). Each sheet "
             "is a separate object in the sheets list. Write amounts as numbers (26.95), not as "
             "text, and name the currency in the column title. A formula that uses cells of another "
             "sheet names it, like =SUM('Expenses'!D2:D9). The first "
             "row is bold when header is true. To add rows to an existing .xlsx or correct "
             "its cells use edit_spreadsheet instead. The user approves every file.",
             write_spreadsheet,
             {"type": "object", "required": ["path", "sheets"], "properties": {
                 "path": {"type": "string",
                          "description": "Path ending in .xlsx or .ods, starting with a shared "
                                         f"name. Shared: {names}"},
                 "sheets": {"type": "array", "description": "The sheets, in order", "items": {
                     "type": "object", "required": ["name", "rows"], "properties": {
                         "name": {"type": "string", "description": "Sheet name"},
                         "rows": {"type": "array",
                                  "description": "Rows, each a list of cells (text, number "
                                                 "or =formula)",
                                  "items": {"type": "array", "items": {
                                      "description": "Text, number or =formula"}}}}}},
                 "header": {"type": "boolean",
                            "description": "First row in bold (default true)"},
             }},
             read_only=False),
        Tool("edit_spreadsheet",
             f"Add rows to an existing .xlsx file in the shared folders ({names}) or correct "
             "some of its cells, leaving everything else as it is. Read the file first. Give "
             "only the new rows and the corrections, with the column names of the header row: "
             "never copy the rows that do not change. OllaDesk puts each new row next to the "
             "others of the same supplier (first column) and reports rows already present. "
             "Give all the rows in one call. The user approves the change."
             + (" Add a PayPal payment as a row too, with PayPal as the supplier and who was paid in "
                "the description: OllaDesk looks for its invoice in the sheet and, if it is there, "
                "writes the payment in its notes instead." if payments is not None else ""),
             edit_spreadsheet,
             {"type": "object", "required": ["path"], "properties": {
                 "path": {"type": "string",
                          "description": "Path of the .xlsx file, starting with a shared name. "
                                         f"Shared: {names}"},
                 "sheet": {"type": "string",
                           "description": "Sheet name; needed only if the file has several"},
                 "add": {"type": "array", "items": {"type": "object"},
                         "description": "New rows, each an object {column name: value}, like "
                                        "{\"Supplier\": \"Shop\", \"Date\": \"2026-03-10\", "
                                        "\"Amount\": 12.5}. Dates as YYYY-MM-DD, amounts as "
                                        "numbers. Leave out what you do not know."},
                 "change": {"type": "array", "items": {
                     "type": "object", "required": ["where", "set"], "properties": {
                         "where": {"type": "object",
                                   "description": "Current values that identify ONE row, "
                                                  "{column name: value}"},
                         "set": {"type": "object",
                                 "description": "New values, {column name: value}"}}},
                     "description": "Corrections to existing rows"},
             }},
             read_only=False),
        Tool("write_document",
             f"Create a document file (.pdf, .docx or .odt) in the shared folders ({names}), "
             "or replace a whole existing one, from Markdown text: headings, paragraphs, "
             "bold, italic, links, bullet and numbered lists, tables, quotes and code blocks. "
             "Images and page layout (headers, footers, columns) are not supported. Existing "
             "documents cannot be edited: write the whole file again. The user approves "
             "every file.",
             write_document,
             {"type": "object", "required": ["path", "content"], "properties": {
                 "path": {"type": "string",
                          "description": "Path ending in .pdf, .docx or .odt, starting with a "
                                         f"shared name. Shared: {names}"},
                 "content": {"type": "string",
                             "description": "The whole document in Markdown"},
                 "title": {"type": "string",
                           "description": "Document title in the file properties (optional)"},
             }},
             read_only=False),
        Tool("make_dir",
             f"Create a folder (and missing parent folders) inside a shared folder ({names}).",
             make_dir,
             {"type": "object", "required": ["path"], "properties": {"path": path_prop}},
             read_only=False),
    ]
    folders = ", ".join(s.label + "/" for s in shared if s.is_dir)
    if attachments is not None and folders:
        result.append(Tool(
            "save_mail_attachment",
            "Save the original file of an e-mail attachment (PDF, image, document, XML, P7M) "
            f"in a shared folder ({folders}), unchanged. Missing folders are created, existing "
            "files are never overwritten. One call per attachment. The user approves each file.",
            save_attachment,
            {"type": "object", "required": ["uid", "name", "path"], "properties": {
                "uid": {"type": "string", "description": "The uid of the message."},
                "name": {"type": "string",
                         "description": "The attachment name shown by search_mail or read_mail. "
                                        "\"message\" saves the text of the message itself as a PDF: "
                                        "only for a message without attachments, when the user asked "
                                        "for receipts or for the messages."},
                "path": {"type": "string", "description": (
                    "Where to save it, starting with a shared folder and ending with the "
                    "file name, same extension. If the user asked for something in the name "
                    "(the date, the supplier), write it here, like folder/Shop/2026-03-10 "
                    "invoice 12.pdf. Only to keep the attachment's own name, end with the "
                    f"folder and /. Shared: {folders}")},
                "folder": {"type": "string", "description": (
                    "Mail folder; not needed for a uid found with search_mail in this "
                    "answer.")},
            }},
            read_only=False))
    if full or task is None or "move" in task.allow:
        result += [
            Tool("move_file",
                 f"Move or rename a file or folder inside the shared folders ({names}). The "
                 "destination must not exist (nothing is overwritten); missing folders are "
                 "created. A folder moves with everything inside: one call is enough. A spreadsheet "
                 "that lists the old paths is not updated: after moving, tell the user or, if "
                 "asked, correct it. The user approves every move.",
                 move_file,
                 {"type": "object", "required": ["source", "destination"], "properties": {
                     "source": path_prop,
                     "destination": {"type": "string",
                                     "description": "New path, starting with a shared name"},
                 }},
                 read_only=False),
        ]
    if full:
        result += [
            Tool("delete_file",
                 "Move a file or folder from the shared folders to the system trash (it can "
                 "be restored from there: nothing is deleted permanently). Delete only what "
                 "the user asked for. The user approves every deletion.",
                 delete_file,
                 {"type": "object", "required": ["path"], "properties": {"path": path_prop}},
                 read_only=False),
        ]
    if task is not None:
        result = [replace(t, description=re.sub(r"\s*The user approves \w+ \w+\.", "", t.description))
                  for t in result]
    return result


def _one_line(text: str) -> str:
    return " ".join(str(text or "").split())


def similar_names(a: str, b: str) -> bool:
    """Due nomi di cartella che sembrano la stessa cosa: uguali senza badare a
    maiuscole, segni e numeri, con una sola lettera diversa («Prova fatture» e
    «Prove fatture»), o uno con parole in più in fondo («Prima» e «Prima
    Assicurazioni»). Con numeri diversi in entrambi («Fatture 2025» e
    «Fatture 2026») sono due cartelle."""
    def split(name: str) -> tuple[list[str], list[str]]:
        parts = re.findall(r"\d+|[^\W\d_]+", name.casefold())
        return [p for p in parts if not p.isdigit()], [p for p in parts if p.isdigit()]
    (wa, na), (wb, nb) = split(a), split(b)
    if not wa or not wb or (na and nb and na != nb):
        return False
    n = min(len(wa), len(wb))
    return _one_letter("".join(wa), "".join(wb)) or (len("".join(wa[:n])) >= 4 and wa[:n] == wb[:n])


def _one_letter(a: str, b: str) -> bool:
    """Uguali, o con una lettera cambiata, in più o in meno. In un nome corto una
    lettera basta a dire un'altra cosa («Casa» e «Cassa»)."""
    if a == b:
        return True
    if min(len(a), len(b)) < 6 or abs(len(a) - len(b)) > 1:
        return False
    i = next((k for k, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    return a[i + (len(a) >= len(b)):] == b[i + (len(b) >= len(a)):]


def attachment_name(name: str) -> str:
    """Nome di file da quello di un allegato, che sceglie il mittente: senza
    separatori né caratteri di controllo, mai nascosto, lungo al massimo 150
    byte (il limite del disco è 255), con la sua estensione."""
    name = "".join("_" if ch in '/\\:*?"<>|' else " " if bad_name(ch) else ch for ch in name)
    name = _one_line(name).lstrip(". ")
    stem, dot, ext = name.rpartition(".")
    if not stem:
        stem, dot = "allegato", "."
    stem = stem.encode("utf-8", "ignore")[:150].decode("utf-8", "ignore").rstrip(". ")
    return (stem or "allegato") + dot + ext


def _missing_dirs(path: Path, root: Path) -> list[Path]:
    """Cartelle da `path` in su che non esistono ancora (dentro `root`)."""
    out = []
    p = path
    while p != root and not p.is_dir():
        out.append(p)
        p = p.parent
    return out


def _crlf(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\n", "\r\n")


def _indent_match(text: str, old_text: str, new_text: str) -> tuple[int, int, str] | None:
    """(inizio, fine, new_text rientrato) se old_text corrisponde a righe
    intere del file a meno del rientro, in un punto solo; altrimenti None.

    Solo spazi o solo tab, come nel file: con rientri misti non si indovina.
    """
    want = old_text.split("\n")
    tail_nl = want[-1] == ""
    if tail_nl:
        want = want[:-1]
    if not any(w.strip() for w in want):
        return None
    lines = text.splitlines(keepends=True)
    bare = [ln.rstrip("\r\n") for ln in lines]
    n = len(want)
    hits = [i for i in range(len(bare) - n + 1)
            if all(bare[i + k].strip() == want[k].strip() for k in range(n))]
    if len(hits) != 1:
        return None
    i = hits[0]
    k0 = next(k for k in range(n) if want[k].strip())
    have_ind = bare[i + k0][:len(bare[i + k0]) - len(bare[i + k0].lstrip())]
    want_ind = want[k0][:len(want[k0]) - len(want[k0].lstrip())]
    chars = set(have_ind + want_ind)
    if len(chars) > 1:
        return None
    delta = len(have_ind) - len(want_ind)
    unit = chars.pop() if chars else " "

    def shift(line: str) -> str:
        if not line.strip():
            return line
        if delta >= 0:
            return unit * delta + line
        lead = len(line) - len(line.lstrip(unit))
        return line[min(-delta, lead):]

    new = "\n".join(shift(ln) for ln in new_text.split("\n"))
    begin = sum(len(ln) for ln in lines[:i])
    end = begin + sum(len(ln) for ln in lines[i:i + n])
    if not tail_nl:
        # old_text finiva senza a capo: l'a capo dell'ultima riga resta
        end -= len(lines[i + n - 1]) - len(bare[i + n - 1])
    return begin, end, new


def _not_found(label: str, text: str, old_text: str) -> str:
    """Errore di edit_file quando old_text non c'è, con un aiuto per il modello:
    i numeri di riga copiati da read_file, spazi diversi, la riga più simile."""
    msg = f"old_text was not found in {label}."
    first = next((ln for ln in old_text.splitlines() if ln.strip()), "")
    if first and first.lstrip()[:1].isdigit() and "  " in first:
        msg += " It seems to include line numbers from read_file: remove them."
    squash = " ".join(old_text.split())
    if squash and squash in " ".join(text.split()):
        msg += " The same words exist with different spaces or line breaks: copy them exactly."
    elif first.strip():
        lines = text.splitlines()
        close = difflib.get_close_matches(first.strip(), [ln.strip() for ln in lines], n=1,
                                          cutoff=0.6)
        if close:
            n = next(i for i, ln in enumerate(lines, 1) if ln.strip() == close[0])
            msg += f" The most similar line is {n}: {lines[n - 1].strip()[:200]!r}."
    return msg + " Read the file again with read_file and copy old_text exactly."
