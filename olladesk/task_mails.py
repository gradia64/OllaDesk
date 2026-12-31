"""Registro delle mail già trattate da un'attività (F1).

Un'attività che scrive gira ogni giorno sulle stesse mail: senza un registro
rileggerebbe tutte quelle del periodo. Lo tiene OllaDesk, non il modello. Le
mail già trattate non compaiono più nelle ricerche, e non occupano il
contesto; quante sono lo dicono l'esito e la chat.

Conta ciò che è successo, non ciò che il modello dichiara: gli allegati
salvati e la riga che c'è davvero nel foglio. Vale anche senza un lavoro di
`mail_jobs`: sulla posta vera Inkling salva le fatture una per una. Nel dubbio
la mail non si segna, e la volta dopo ricompare: file uguali e righe doppie
non si ripetono comunque.

Una riga del foglio vale per una mail sola: due soste da 0,85 € nello stesso
giorno sono due spese. Se le mail uguali sono più delle righe restano tutte da
fare, perché una mail nascosta e mai registrata non la ritrova nessuno.

Nel file niente testo delle mail: mittente, data, oggetto e Message-ID sono
un'impronta, e così importo e data della riga trovata. Restano la casella, i percorsi dei file e il motivo di chi è
stata saltata.
"""
from __future__ import annotations

import hashlib
import re
import time
from pathlib import Path

from . import config, context, mail_jobs, office, payments, sheet_edit
from .task_checks import _LINE_NO, _Doc

DONE, SKIPPED = mail_jobs.DONE, mail_jobs.SKIPPED
PART = "part"           # non finita, ma ha già una bozza o un evento: compare ancora
MAX_ENTRIES = 5000
READ_SECONDS = 10       # per leggere un allegato salvato
# la richiesta parla di un foglio, o di allegati: senza la riga, o il file, la
# mail non è finita
_ROWS = re.compile(r"\.(?:xlsx|xlsm|ods|csv)\b|\bfoglio?\b|tabell|spreadsheet|\bsheet|hoja|feuille|"
                   r"riepilog|\belenc|\bindice\b|\bregistr|\bexcel\b|\bcalc\b|\blista\b|\blist\b|\bliste\b|"
                   r"summary|\btables?\b|prospett|\bindex\b|\bledger\b|overview|r[eé]capitul|[üu]bersicht|zusammenfass|resumen|"
                   r"tableau|\brig(?:a|he)\b|\brows?\b|zeile|\bfilas?\b|\blignes?\b", re.I)
# «salva le fatture» parla di allegati quanto «salva gli allegati»; «salva le bozze» no
_FILES = re.compile(r"allegat|attachment|anh[aä]ng|adjunt|pi[eè]ces?\s+jointe|\bpdf\b|"
                    r"(?:\bsalv|\bscaric|\barchivi|\bsav(?:e|ing)\b|\bdownload|\bspeicher|\bherunterlad|"
                    r"\bguard[ae]|\bdescarg|\benregistr|\bt[eé]l[eé]charg|\bsauvegard)"
                    r"(?!\w*\s+(?:\w+\s+){0,2}(?:bozz|draft|entw|borrador|brouillon))", re.I)

# la richiesta riguarda dei documenti di spesa: comunque sia scritta, la bozza da
# sola non basta («metti le fatture in un report e prepara le bozze», DeepSeek
# sulla 0.12). «Le mail ricevute ieri» non sono ricevute
_DOCS = re.compile(r"fattur|bollett|scontrin|\bspes[ae]\b|(?<!mail )(?<!posta )(?<!messaggi )\bricevut[ae]\b|"
                   r"invoice|receipt|\bbills?\b|expense|\bcosts?\b|rechnung|quittung|\bbelege?n?\b|\bausgaben\b|"
                   r"factur|(?<!mail )(?<!mails )(?<!message )(?<!messages )\bre[çc]us?\b|d[ée]pense|"
                   r"\brecibos?\b|\bgastos?\b", re.I)


def _path(task_id: str) -> Path:
    if not re.fullmatch(config.CHAT_ID_PATTERN, task_id):
        raise ValueError("invalid task id")
    return config.config_dir() / "task_mails" / f"{task_id}.json"


def _load(task_id: str) -> dict[str, dict]:
    data = config._read_json(_path(task_id), {})
    mails = data.get("mails") if isinstance(data, dict) else None
    return {str(k): v for k, v in mails.items()
            if isinstance(v, dict) and v.get("state") in (DONE, SKIPPED, PART)} \
        if isinstance(mails, dict) else {}


def _save(task_id: str, mails: dict[str, dict]) -> bool:
    path = _path(task_id)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if len(mails) > MAX_ENTRIES:
        mails = dict(list(mails.items())[-MAX_ENTRIES:])
    return config._write_json(path, {"version": 1, "mails": mails})


def counts(task_id: str) -> tuple[int, int]:
    """(mail nel registro, di cui saltate)."""
    mails = {k: m for k, m in _load(task_id).items() if m["state"] != PART}
    return len(mails), sum(m["state"] == SKIPPED for m in mails.values())


def clear(task_id: str) -> bool:
    """«Ricomincia da capo», e quando l'attività si elimina."""
    try:
        _path(task_id).unlink(missing_ok=True)
        return True
    except OSError:
        return False


def undone(task_id: str, run: float, labels: set[str]) -> None:
    """Dopo «Annulla le modifiche» le mail che stavano nei file `labels` sono di
    nuovo da trattare: quelle dell'esecuzione `run` e delle successive, che
    possono averle trovate già a posto in quei file."""
    mails = _load(task_id)
    left = {}
    for k, m in mails.items():
        if not _since(m, run) or not labels & {*_texts(m.get("saved")), *_texts(m.get("sheets"))}:
            left[k] = m
        elif m.get("draft") or m.get("events"):      # la bozza c'è ancora: non se ne fa un'altra
            left[k] = {**m, "state": PART, "saved": [], "sheets": []}
    if left != mails:
        _save(task_id, left)


def _since(m: dict, run: float) -> bool:
    return isinstance(m.get("run"), (int, float)) and m["run"] >= run


def _texts(value) -> list[str]:
    return [str(x) for x in value] if isinstance(value, list) else []


class Ledger:
    """Il registro durante un'esecuzione."""

    def __init__(self, task_id: str, run: float, prompt: str = "", writes: bool = True,
                 hide: bool = True):
        self.task_id, self.run = task_id, run
        self.wants_rows = writes and bool(_ROWS.search(prompt))
        self.wants_files = writes and bool(_FILES.search(prompt))
        self.wants_docs = writes and bool(_DOCS.search(prompt))
        self.hide = hide                    # le mail già trattate non compaiono nelle ricerche
        self.box = ""                       # indirizzo della casella
        self.resolve = None                 # percorso del modello → file vero, None se non c'è
        self.roots: dict[str, Path] = {}    # cartelle condivise: nome → percorso
        self.payments = None                # payments.Payments della risposta
        self.job = None                     # mail_jobs.MailJob della risposta
        self.hidden: set[str] = set()       # già trattate, incontrate in questa esecuzione
        self._mails = _load(task_id)
        self._at: dict[tuple, str] = {}
        for key, m in self._mails.items():
            for folder, at in (m.get("at") or {}).items() if isinstance(m.get("at"), dict) else ():
                if isinstance(at, list) and len(at) == 2:
                    self._at[m.get("box"), folder, str(at[0]), str(at[1])] = key
        self._listed: dict[tuple[str, str], dict] = {}
        self._docs: dict[tuple[str, str], _Doc] = {}
        self._files: dict[tuple[str, str], dict[str, str]] = {}      # allegato → percorso
        self._pdf: set[tuple[str, str]] = set()      # da salvare in PDF, riuscito o no
        self._drafts: set[tuple[str, str]] = set()
        self._events: dict[tuple[str, str], list[str]] = {}          # giorni di inizio
        self._sheets: dict[str, mail_jobs.Sheet] = {}      # scritti in questa esecuzione
        self._read: dict[str, list] = {}                   # soltanto letti: le loro righe
        self._found: dict[tuple[str, str], list[str]] = {}         # fogli con la riga di ogni mail
        self.refused: list[tuple[str, str]] = []     # righe doppie, non aggiunte (TaskWrites.refused)

    def _key(self, r: dict) -> str:
        who = [str(r.get("from") or "")]
        # senza Message-ID: data, mittente e oggetto, e l'inizio del testo, perché
        # due avvisi dello stesso minuto non sono la stessa mail
        who += [str(r["msgid"])] if r.get("msgid") else [
            *(str(r.get(k) or "") for k in ("date", "subject", "snippet")),
            *map(str, r.get("attachments") or ())]
        return hashlib.sha256("\n".join((self.box, *who)).encode("utf-8", "replace")).hexdigest()

    # -- per la ricerca (mail.Mailbox.search)

    def at(self, folder: str, validity: str, uid: str) -> bool:
        """Già trattata, riconosciuta senza scaricarla. Un uid vale solo finché
        il server non cambia UIDVALIDITY."""
        key = self._at.get((self.box, folder, validity, uid)) if validity else None
        if key is None or not self._hides(self._mails.get(key)):
            return False
        self.hidden.add(key)
        return True

    def known(self, folder: str, validity: str, r: dict) -> bool:
        """Già trattata: la stessa mail, anche in un'altra cartella."""
        if not str(r.get("from") or "").strip():
            return False                # arrivata senza intestazioni: non si sa chi è
        key = self._key(r)
        m = self._mails.get(key)
        if not self._hides(m):
            return False
        self.hidden.add(key)
        if validity:
            m["at"] = {**(m["at"] if isinstance(m.get("at"), dict) else {}),
                       folder: [validity, str(r["uid"])]}
        return True

    def _hides(self, m: dict | None) -> bool:
        return self.hide and m is not None and m["state"] != PART

    # -- bozze ed eventi (F9)

    def _before(self, where: tuple[str, str]) -> dict:
        mail = self._listed.get(where)
        return self._mails.get(self._key(mail), {}) if mail is not None else {}

    def knows(self, where: tuple[str, str]) -> bool:
        return where in self._listed

    def has_draft(self, where: tuple[str, str]) -> bool:
        if where in self._drafts or self._before(where).get("draft") is True:
            return True
        # la copia della stessa mail in un'altra cartella
        mail = self._listed.get(where)
        return mail is not None and any(w in self._listed and self._key(self._listed[w]) == self._key(mail)
                                        for w in self._drafts)

    def drafted(self, where: tuple[str, str]) -> None:
        self._drafts.add(where)

    def has_event(self, where: tuple[str, str], day: str) -> bool:
        """Un'esecuzione di prima ha già preso da questa mail un evento per quel
        giorno. Nella stessa risposta una mail può averne due."""
        return day in _texts(self._before(where).get("events"))

    def event(self, where: tuple[str, str], day: str) -> None:
        self._events.setdefault(where, []).append(day)

    # -- che cosa succede (mail_tools)

    def listed(self, folder: str, r: dict, validity: str = "") -> None:
        self._listed[folder, str(r["uid"])] = {**r, "validity": validity}

    def saw(self, folder: str, uid: object, text: str) -> None:
        self._docs.setdefault((folder, str(uid)), _Doc("")).add(text)

    def wanted_pdf(self, folder: str, uid: object) -> None:
        self._pdf.add((folder, str(uid)))

    def saved(self, folder: str, uid: object, name: str, label: str) -> None:
        self._files.setdefault((folder, str(uid)), {})[name] = label
        # importo e data possono stare solo nell'allegato, che il modello ha
        # salvato senza aprirlo: si legge il file, senza usare il contesto
        root, _sep, rest = label.partition("/")
        if root not in self.roots or not rest:
            return
        path = self.roots[root] / rest
        try:
            if context.classify(path) not in ("image", "unknown"):
                text, _note = context.extract_text(path, deadline=time.monotonic() + READ_SECONDS)
                self.saw(folder, uid, text or "")
        except Exception:  # noqa: BLE001 — un file illeggibile non ferma il salvataggio
            pass

    def sheet(self, label: str, text: str) -> None:
        self._sheets[label] = mail_jobs.Sheet(text)

    def _with_currency(self, path: str, out: str) -> str:
        """Le righe lette dal modello con la valuta che sta solo nel formato:
        25 in dollari non è la fattura da 25 €."""
        real = self.resolve(path) if self.resolve is not None else None
        if real is None:
            return _LINE_NO.sub("", out)
        text, _note = office.office_text(real, context.MAX_TEXT_CHARS, money=sheet_edit.code)
        full = text.splitlines()
        lines = []
        for x in out.splitlines():
            m = re.match(r"\s*(\d+)  ", x)
            n = int(m[1]) - 1 if m else -1
            plain = _LINE_NO.sub("", x)
            same = 0 <= n < len(full) and full[n].count("\t") == plain.count("\t")
            lines.append(full[n] if same else plain)
        return "\n".join(lines)

    def reading(self, run):
        """`read_file` che ricorda le righe dei fogli. Se ci sono già tutte il
        modello legge e non scrive niente: le mail sono trattate lo stesso
        (prova dell'utente del 2026-12-31)."""
        def read(args: dict) -> str:
            out = run(args)
            path = str(args.get("path") or "").strip("/")
            if path.lower().endswith((".xlsx", ".xlsm", ".xls", ".ods")):
                have, new = self._read.setdefault(path, []), mail_jobs.Sheet(self._with_currency(path, out)).rows
                # riletto, il foglio non ha il doppio delle righe
                for row in new:
                    if have.count(row) < new.count(row):
                        have.append(row)
            return out
        return read

    # -- alla fine

    def _files_ok(self, where: tuple[str, str], mail: dict) -> bool:
        files, need = self._files.get(where, {}), mail_jobs.documents(mail)
        if mail_jobs.MESSAGE in files:
            # ricevuta nel testo e condizioni allegate in HTML (Google Play): il
            # modello ha salvato la mail in PDF, le condizioni non servono
            need = [n for n in need if not n.lower().endswith((".html", ".htm"))]
        if not need and (where in self._pdf
                         or any(mail_jobs.MESSAGE in f for f in self._files.values())):
            # le mail senza allegato qui si salvano in PDF: senza il suo non è
            # finita, anche se la riga c'è (salvataggio fallito, 2026-12-31)
            return bool(files)
        return all(n in files for n in need) or not (self.wants_files or self._files)

    def _match(self) -> None:
        """I fogli in cui c'è la riga di ogni mail: importo e data insieme.

        Ogni riga, presente o scartata perché doppia, vale per una mail. Si
        assegnano prima quelle che dicono il loro uid, poi quelle con il nome
        del fornitore, poi le altre; dove le mail sono più delle righe nessuna
        è trovata."""
        self._found = {}
        settled = self.payments.settled if self.payments is not None else {}
        # le copie della stessa mail sono una mail
        groups: dict[str, list[tuple[str, str]]] = {}
        for where, mail in self._listed.items():
            if where in settled:        # il pagamento di una fattura che c'è non ha una riga sua
                self._found[where] = [settled[where]]
                continue
            item = self.job.get(*where) if self.job is not None else None
            # chi resta da fare comunque non toglie la riga a un'altra
            if where in self._docs and (item["state"] == DONE if item is not None
                                        else self._files_ok(where, mail)):
                groups.setdefault(self._key(mail), []).append(where)
        # di un foglio scritto vale com'è adesso, non com'era quando si è letto
        sheets = {**self._read, **{label: s.rows for label, s in self._sheets.items()}}
        for label in dict.fromkeys([*sheets, *(x for x, _t in self.refused)]):
            rows = [*sheets.get(label, []),
                    *(r for x, text in self.refused if x == label for r in mail_jobs.Sheet(text).rows)]
            fits = {k: {n for n, r in enumerate(rows) if any(self._mine(w, r) for w in ws)}
                    for k, ws in groups.items()}
            fits = {k: ns for k, ns in fits.items() if ns}
            for key in self._assign(label, rows, fits, groups):
                for where in groups[key]:
                    self._found.setdefault(where, []).append(label)

    def _assign(self, label: str, rows: list, fits: dict[str, set[int]], groups: dict) -> list[str]:
        """Le mail che hanno una riga tutta loro."""
        # la riga di una fattura pagata con PayPal vale per la fattura e per la ricevuta
        pay = {k: payments.from_paypal(self._listed[groups[k][0]].get("from")) for k in fits}
        used: set[tuple[int, bool]] = set()

        def slot(n: int, paypal: bool) -> tuple[int, bool]:
            return n, paypal and bool(payments.NAME.search(rows[n][3]))
        # le righe di mail trattate in un'altra esecuzione, che qui non si vedono
        for key, m in self._mails.items():
            sigs = set(_texts(m.get("rows")))
            if key in fits or m["state"] != DONE or not sigs or label not in _texts(m.get("sheets")):
                continue
            uids = {str(at[1]) for at in (m.get("at") or {}).values() if isinstance(at, list) and len(at) == 2} \
                if isinstance(m.get("at"), dict) else set()
            free = [n for n in sorted(set().union(*fits.values()))
                    if (s := slot(n, m.get("paypal") is True)) not in used and sigs & self._signs(label, rows[n])
                    and (not rows[n][0] or rows[n][0] & uids)]
            if free:
                used.add(slot(min(free, key=lambda n: not rows[n][0]), m.get("paypal") is True))
        texts = {k: "\n".join([str(self._listed[w].get(x) or "") for w in groups[k] for x in ("from", "subject")]
                              + [self._docs[w].text for w in groups[k]]) for k in fits}

        def by_uid(key: str, n: int) -> bool:
            return bool(rows[n][0])

        def by_name(key: str, n: int) -> bool:
            return payments.Payments.named(payments.Line(rows[n][3], rows[n][3]), texts[key])
        done: list[str] = []
        for test in (by_uid, by_name, lambda _k, _n: True):
            left = {k: free for k, ns in fits.items() if k not in done
                    and (free := {s for n in ns if (s := slot(n, pay[k])) not in used and test(k, n)})}
            for key, free in left.items():
                if sum(bool(free & x) for x in left.values()) <= len(free):
                    done.append(key)
            for key in done:
                if key in left and (free := sorted(left[key] - used)):
                    used.add(free[0])
        return done

    def _signs(self, label: str, row, doc: _Doc | None = None) -> set[str]:
        """Impronte di importo e data di una riga (quelli che stanno anche in `doc`)."""
        return {hashlib.sha256(f"{self.task_id}\n{label}\n{c}\n{d}".encode()).hexdigest()[:16]
                for c in row[1] if doc is None or doc.has_amount(c / 100)
                for d in row[2] if doc is None or doc.has_date({d})}

    def _mine(self, where: tuple[str, str], row) -> bool:
        """La riga ha importo, valuta e data di questa mail, e non dice di essere di un'altra."""
        uids, cents, days, _line = row
        doc = self._docs.get(where)
        return doc is not None and (not uids or where[1] in uids) and doc.has_date(days) \
            and any(doc.has_amount(c / 100, mail_jobs.row_currency(_line, c)) for c in cents)

    def _outcome(self, where: tuple[str, str], mail: dict, clean: bool) -> tuple[str, str, list, list]:
        """(stato o "", motivo, file, fogli) di una mail vista."""
        item = self.job.get(*where) if self.job is not None else None
        files, sheets = self._files.get(where, {}), self._found.get(where, [])
        wants_rows = self.wants_rows or bool(self._sheets)
        if item is not None:
            if item["state"] == SKIPPED:
                return SKIPPED, item["why"], [], []
            saved = [mail_jobs._plain(x) for x in item["saved"]]
            # letta e senza importo, come certe condizioni di contratto: non ha una riga
            no_row = item["marked"] and not item["data"].get("amount")
            ok = item["state"] == DONE and (bool(sheets) or no_row or (clean and not wants_rows))
            return DONE if ok else "", "", saved, sheets
        files_ok = self._files_ok(where, mail)
        rows_ok = bool(sheets) or (clean and not wants_rows)
        # anche in un'esecuzione prima, rimasta a metà: qui non si rifà
        acted = self.has_draft(where) or where in self._events or bool(self._before(where).get("events"))
        ok = files_ok and rows_ok and bool(files or sheets or (acted and clean and not self.wants_docs))
        return DONE if ok else "", "", list(files.values()), sheets

    def commit(self, clean: bool) -> dict[str, int]:
        """Segna le mail trattate. `clean`: l'esecuzione è arrivata in fondo.
        Se no conta solo ciò che è completo di suo. Restituisce i numeri per
        l'esito."""
        self._match()
        for where, mail in list(self._listed.items()):
            if not str(mail.get("from") or "").strip():
                continue
            state, why, files, sheets = self._outcome(where, mail, clean)
            key = self._key(mail)
            before = self._mails.get(key, {})
            acts = {}
            if self.has_draft(where):
                acts["draft"] = True
            if events := [*_texts(before.get("events")), *self._events.get(where, [])]:
                acts["events"] = list(dict.fromkeys(events))
            if not state and not (where in self._drafts or where in self._events):
                continue
            state = state or PART
            if state == DONE and sheets and where in self._docs:
                have = {**self._read, **{label: s.rows for label, s in self._sheets.items()}}
                acts["rows"] = sorted({x for label in sheets for r in have.get(label, [])
                                       if self._mine(where, r) for x in self._signs(label, r, self._docs[where])})[:20]
                if payments.from_paypal(mail.get("from")):
                    acts["paypal"] = True
            self._mails.pop(key, None)          # in fondo: le più vecchie escono per prime
            self._mails[key] = {
                "state": state, "box": self.box, "saved": files, "sheets": sheets, "run": self.run,
                "date": time.strftime("%Y-%m-%d"), "at": {where[0]: [mail["validity"], where[1]]}
                if mail["validity"] else {}, **({"why": why} if why else {}), **acts}
        try:
            saved = not self._mails or _save(self.task_id, self._mails)
        except OSError:
            saved = False
        out = {"unsaved": int(not saved), "known": len(self.hidden), "known_skipped": sum(
            self._mails[k]["state"] == SKIPPED for k in self.hidden if k in self._mails)}
        return {k: n for k, n in out.items() if n}
