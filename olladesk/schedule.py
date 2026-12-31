"""Orari delle attività programmate: quando tocca a una, e il file che le tiene.

Senza Qt e senza orologio: «adesso» (secondi, come `time.time()`) lo passa chi
chiama, che controlla ogni 30 secondi. Un timer puntato sull'orario
sbaglierebbe dopo una sospensione o un cambio dell'ora.

Un orario (`when`) è uno di questi:

    {"kind": "once", "date": "2027-01-15", "time": "08:00"}
    {"kind": "daily", "time": "08:00"}
    {"kind": "weekly", "days": [0, 4], "time": "08:00"}          0 = lunedì
    {"kind": "monthly", "day": 31, "time": "08:00"}              31 = ultimo nei mesi corti
    {"kind": "hours", "hours": 6, "date": "2027-01-15", "time": "08:00"}   da quel momento

Gli orari sono quelli dell'orologio di casa: «alle 8» resta alle 8 anche dopo
il cambio dell'ora. Un orario che quel giorno non esiste (02:30 a marzo) vale
un'ora dopo; uno che capita due volte (02:30 a ottobre) vale la prima.
Fa eccezione «ogni N ore», che conta le ore passate davvero.
"""

from __future__ import annotations

import calendar
import datetime
import re
import uuid
from pathlib import Path

from . import config, task_checks, task_writes

KINDS = ("once", "daily", "weekly", "monthly", "hours")
MAX_HOURS = 168
PERIODS = ("month", "days", "last")      # mese precedente, ultimi N giorni, dall'ultima riuscita
MAX_DAYS = 366
MAX_NAME = 80
MAX_PROMPT = 20_000
GRACE = 120.0                # secondi di ritardo entro cui un orario non è «saltato»
CLOCK_JUMP = 86_400.0        # oltre, un'esecuzione segnata nel futuro è un orologio sbagliato
_LOOK_DAYS = 32              # un giorno del mese torna entro 31 giorni

_TIME_RE = re.compile(r"([01]\d|2[0-3]):([0-5]\d)")


# ------------------------------------------------------------------- orari

def _date(value: object) -> datetime.date | None:
    try:
        day = datetime.date.fromisoformat(value) if isinstance(value, str) else None
    except ValueError:
        return None
    return day if day and 2000 <= day.year <= 9000 else None


def _whole(value: object, low: int, high: int) -> bool:
    return type(value) is int and low <= value <= high


def clean_when(raw: object) -> dict | None:
    """L'orario con i soli campi del suo tipo, o None se non è valido."""
    if not isinstance(raw, dict) or raw.get("kind") not in KINDS:
        return None
    kind, time = raw["kind"], raw.get("time")
    if not isinstance(time, str) or not _TIME_RE.fullmatch(time):
        return None
    out = {"kind": kind, "time": time}
    if kind in ("once", "hours"):
        day = _date(raw.get("date"))
        if day is None:
            return None
        out["date"] = day.isoformat()
    if kind == "hours":
        if not _whole(raw.get("hours"), 1, MAX_HOURS):
            return None
        out["hours"] = raw["hours"]
    elif kind == "weekly":
        days = raw.get("days")
        if not isinstance(days, list) or not days or not all(_whole(d, 0, 6) for d in days):
            return None
        out["days"] = sorted(set(days))
    elif kind == "monthly":
        if not _whole(raw.get("day"), 1, 31):
            return None
        out["day"] = raw["day"]
    return out


def _moment(day: datetime.date, time: str, tz: datetime.tzinfo | None) -> float:
    """L'istante di un'ora dell'orologio. `tz` None = il fuso del PC."""
    hour, minute = map(int, time.split(":"))
    # fold=0: la prima delle due 02:30 di ottobre; le 02:30 di marzo si
    # leggono con lo scarto di prima del cambio e diventano le 03:30
    return datetime.datetime(day.year, day.month, day.day, hour, minute, tzinfo=tz).timestamp()


def _on_day(when: dict, day: datetime.date, tz: datetime.tzinfo | None) -> float | None:
    """L'istante previsto in quel giorno, se c'è (non per «hours»)."""
    kind = when["kind"]
    if kind == "once" and day.isoformat() != when["date"]:
        return None
    if kind == "weekly" and day.weekday() not in when["days"]:
        return None
    if kind == "monthly" and \
            day.day != min(when["day"], calendar.monthrange(day.year, day.month)[1]):
        return None
    return _moment(day, when["time"], tz)


def _around(when: dict, now: float, tz: datetime.tzinfo | None) -> tuple[float | None, float | None]:
    """L'ultimo istante previsto fino a `now` compreso e il primo dopo."""
    if when["kind"] in ("once", "hours"):
        start = _moment(_date(when["date"]), when["time"], tz)
        if when["kind"] == "once":
            return (start, None) if start <= now else (None, start)
        step = when["hours"] * 3600
        if start > now:
            return None, start
        last = start + (now - start) // step * step
        return last, last + step
    today = datetime.datetime.fromtimestamp(now, tz).date()
    before = after = None
    for n in range(_LOOK_DAYS + 1):
        if before is None:
            at = _on_day(when, today - datetime.timedelta(days=n), tz)
            before = at if at is not None and at <= now else None
        if after is None:
            at = _on_day(when, today + datetime.timedelta(days=n), tz)
            after = at if at is not None and at > now else None
    return before, after


def next_run(when: dict | None, now: float, tz: datetime.tzinfo | None = None) -> float | None:
    """Prossimo istante previsto dopo `now`, None se non ce ne sono più."""
    return _around(when, now, tz)[1] if when else None


def due(task: dict, now: float, tz: datetime.tzinfo | None = None) -> float | None:
    """L'istante previsto da eseguire adesso, o None.

    Di più orari passati con OllaDesk chiusa o il PC sospeso conta solo
    l'ultimo: si recupera una volta. Con `catch_up` spento un orario passato da
    più di `GRACE` si lascia perdere. Contano gli orari dopo l'ultima
    esecuzione (`last`) e dopo che l'attività è nata, è stata riaccesa o ha
    cambiato orario (`since`): sospenderla non accumula arretrati.
    """
    if not task["enabled"] or not task["when"]:
        return None
    planned = _around(task["when"], now, tz)[0]
    if planned is None:
        return None
    # un orologio corretto di poco non deve ripetere l'esecuzione; un segno
    # lontano nel futuro (l'orologio era sbagliato) fermerebbe l'attività fino
    # a quel giorno: si riparte dal primo orario che arriva, senza recuperi
    marks = [m if m <= now + CLOCK_JUMP else now - GRACE for m in (task["since"], task["last"])]
    if planned <= max(marks):
        return None
    if not task["catch_up"] and now - planned > GRACE:
        return None
    return planned


# ----------------------------------------------------------------- periodo

def clean_period(raw: object) -> dict | None:
    """Il periodo di cui si occupa l'attività, None se non ne ha uno."""
    if not isinstance(raw, dict) or raw.get("kind") not in PERIODS:
        return None
    if raw["kind"] != "days":
        return {"kind": raw["kind"]}
    return {"kind": "days", "days": raw["days"]} if _whole(raw.get("days"), 1, MAX_DAYS) else None


def period_range(task: dict, planned: float, tz: datetime.tzinfo | None = None) -> dict | None:
    """Le date del periodo per l'esecuzione prevista a `planned`, None senza.

    {"since": primo giorno, "before": giorno dopo l'ultimo ("" = fino ad
    adesso), "from": l'istante dell'ultima riuscita, 0 se non conta}. Si parte
    dall'orario previsto e non da quello reale: il lavoro del 1° gennaio
    recuperato a febbraio riguarda comunque dicembre.
    """
    period = task.get("period")
    if not period:
        return None
    day = datetime.datetime.fromtimestamp(planned, tz).date()
    if period["kind"] == "month":
        first = day.replace(day=1)
        since = (first - datetime.timedelta(days=1)).replace(day=1)
        return {"since": since.isoformat(), "before": first.isoformat(), "from": 0.0}
    if period["kind"] == "days":
        since = day - datetime.timedelta(days=period["days"])
        return {"since": since.isoformat(), "before": "", "from": 0.0}
    start = task.get("last_ok") or 0.0
    if not 0 < start <= planned + CLOCK_JUMP:
        # mai riuscita: si riparte dal primo tentativo, o un errore farebbe
        # scorrere il periodo e lascerebbe fuori dei giorni
        first = _date(task.get("open_since"))
        if first is not None and first <= day:
            return {"since": first.isoformat(), "before": "", "from": 0.0}
        # la prima volta vale la distanza tra due orari (un giorno, una settimana…)
        last = _around(task["when"], planned, tz)[0] if task.get("when") else None
        prev = _around(task["when"], last - 1, tz)[0] if last is not None else None
        start = planned - (last - prev if prev is not None else 86_400.0)
        return {"since": datetime.datetime.fromtimestamp(start, tz).date().isoformat(),
                "before": "", "from": 0.0}
    return {"since": datetime.datetime.fromtimestamp(start, tz).date().isoformat(),
            "before": "", "from": start}


def missed(task: dict, planned: float, period: dict, tz: datetime.tzinfo | None = None) -> str:
    """Il primo giorno rimasto scoperto prima di `period`, "" se non ce ne sono.

    Il mese precedente e gli ultimi N giorni hanno date fisse: se una volta il
    PC era spento, o qualcosa non è riuscito, quei giorni non li riprende più
    nessuno e l'utente deve saperlo. Un periodo più corto della distanza tra
    due esecuzioni riuscite è una sua scelta, e non si segnala.
    """
    kind = (task.get("period") or {}).get("kind")
    if kind not in ("month", "days") or not task.get("when"):
        return ""
    ok = task.get("last_ok") or 0.0
    last = _around(task["when"], planned, tz)[0]
    prev = _around(task["when"], last - 1, tz)[0] if last is not None else None
    if ok:
        if prev is None or ok >= prev or ok > planned:
            return ""
        done = datetime.datetime.fromtimestamp(ok, tz).date()
        done = done.replace(day=1) if kind == "month" else done
    else:
        done = _date(task.get("open_since"))
    return done.isoformat() if done is not None and done.isoformat() < period["since"] else ""


# ---------------------------------------------------------------- attività

def new_task(name: str, prompt: str, when: dict, now: float, **more) -> dict:
    """Attività nuova, accesa. ValueError se nome, richiesta o orario mancano."""
    task = clean_task({**more, "id": uuid.uuid4().hex, "name": name, "prompt": prompt,
                       "when": when, "enabled": True, "since": now, "last": 0})
    if task is None or not task["prompt"] or not task["when"]:
        raise ValueError("name, prompt and a valid schedule are required")
    return task


def clean_task(raw: object) -> dict | None:
    """L'attività con i campi del tipo giusto, None se non è recuperabile.

    I campi che non si conoscono restano: possono venire da una versione più
    nuova. Con un orario non valido l'attività resta, spenta e con `when`
    None: la richiesta scritta dall'utente non va persa.
    """
    if not isinstance(raw, dict) or not isinstance(raw.get("id"), str) or \
            not re.fullmatch(config.CHAT_ID_PATTERN, raw["id"]):
        return None
    name = config.project_name(raw.get("name"))[:MAX_NAME]
    if not name:
        return None

    def text(key: str, limit: int) -> str:
        value = raw.get(key)
        return value.strip()[:limit].strip() if isinstance(value, str) else ""

    def moment(key: str) -> float:
        value = raw.get(key)
        # il confronto scarta anche NaN e infinito
        return float(value) if type(value) in (int, float) and 0 <= value < 1e12 else 0.0
    when = clean_when(raw.get("when"))
    # stessi campi e stesse regole di un progetto
    access = config.project_settings(raw)
    chat = raw.get("chat")
    result = _clean_result(raw.get("result"))
    last_ok = moment("last_ok")
    if "last_ok" not in raw and result.get("outcome") == "done" and not result.get("cut"):
        last_ok = result.get("started", 0.0)          # attività nate prima di questo campo
    open_since = _date(raw.get("open_since"))
    return {
        **raw,
        "name": name,
        "prompt": text("prompt", MAX_PROMPT),
        "model": text("model", 200),
        "when": when,
        "enabled": raw.get("enabled") is True and when is not None,
        "catch_up": raw.get("catch_up") is not False,
        "paths": access["paths"],
        "mail": access["mail"],
        "mail_account": access["mail_account"],          # "" = la predefinita
        "calendar": access["calendar"],
        "web": raw.get("web") is True,
        "check_queries": raw.get("check_queries") is not False,
        "think": raw.get("think") is not False,
        "notify": raw.get("notify") is not False,
        "telegram": raw.get("telegram") is True,
        # la sua conversazione ("" = nasce alla prima esecuzione)
        "chat": chat if isinstance(chat, str) and re.fullmatch(config.CHAT_ID_PATTERN, chat) else "",
        # esito dell'ultima esecuzione (vedi task_runner), {} se non ce n'è
        "result": result,
        "period": clean_period(raw.get("period")),
        # scrivere nelle cartelle scelte (task_writes): vale per queste `paths`
        "write": raw.get("write") is True and bool(access["paths"]),
        "keep_rows": raw.get("keep_rows") is not False,
        "doubles": raw["doubles"] if raw.get("doubles") in task_writes.DOUBLES else "report",
        "unsure": raw["unsure"] if raw.get("unsure") in task_checks.UNSURE else "blank",
        # pagamenti PayPal nelle note della loro fattura (payments)
        "payments": raw.get("payments") is not False,
        # azioni con un permesso loro (task_writes.ACTIONS), se c'è ciò che toccano
        "allow": [k for k, on in (("move", raw.get("write") is True and access["paths"]),
                                  ("draft", access["mail"]), ("event", access["calendar"]))
                  if on and isinstance(raw.get("allow"), list) and k in raw["allow"]],
        # non riprendere le mail già trattate (task_mails)
        "skip_done": raw.get("skip_done") is not False,
        "last_ok": last_ok,                              # inizio dell'ultima riuscita
        # mai riuscita: da che giorno partiva il primo tentativo
        "open_since": open_since.isoformat() if open_since is not None else "",
        "since": moment("since"),
        "last": moment("last"),
    }


def _clean_result(raw: object) -> dict:
    """L'esito senza le parti scritte male, che manderebbero in errore la
    finestra delle attività. Un campo che non si conosce resta."""
    if not isinstance(raw, dict) or not isinstance(raw.get("outcome", ""), str):
        return {}

    def count(v) -> bool:
        return type(v) in (int, bool) and v >= 0

    def instant(v) -> bool:
        try:
            return type(v) in (int, float) and v >= 0 and bool(datetime.datetime.fromtimestamp(v))
        except (ValueError, OverflowError, OSError):
            return False

    def period(v) -> bool:
        return isinstance(v, dict) and bool(_date(v.get("since"))) and (
            v.get("before") == "" or bool(_date(v.get("before"))))
    tests = {
        **dict.fromkeys(("planned", "started", "ended", "retry"), instant),
        **dict.fromkeys(("reason", "error", "notice", "telegram"), lambda v: isinstance(v, str)),
        **dict.fromkeys(("known", "known_skipped", "doubles", "unsure", "paid", "pay_doubts", "formulas",
                         "errors", "blocked", "unsaved"), count),
        **dict.fromkeys(("wrote", "held"), lambda v: isinstance(v, dict) and all(map(count, v.values()))),
        "missing": lambda v: isinstance(v, list) and all(isinstance(x, str) for x in v),
        "cut": lambda v: isinstance(v, (bool, str)),
        "period": period,
        "gap": lambda v: bool(_date(v)),
    }
    out = {k: v for k, v in raw.items() if k not in tests or tests[k](v)}
    if "period" not in out:
        out.pop("gap", None)            # i giorni scoperti finiscono dove comincia il periodo
    return out


def changed(task: dict, now: float, **fields) -> dict:
    """L'attività modificata. Riaccesa o con un altro orario riparte da
    `now`: gli orari passati nel frattempo non si recuperano."""
    out = clean_task({**task, **fields})
    if out is None:
        raise ValueError("invalid task")
    if out["when"] != task["when"] or (out["enabled"] and not task["enabled"]):
        out["since"] = now
    return out


def started(task: dict, planned: float, now: float) -> dict:
    """L'attività con l'esecuzione segnata. Va salvata **prima** di partire:
    un arresto a metà la farebbe ripetere a ogni avvio. Un segno lontano nel
    futuro (l'orologio era sbagliato) si lascia cadere: tenendolo, `due`
    ridarebbe lo stesso orario a ogni controllo."""
    last = task["last"] if task["last"] <= now + CLOCK_JUMP else 0.0
    return {**task, "last": float(max(last, planned))}


# -------------------------------------------------------------------- file

def _path() -> Path:
    # non in settings.json: le versioni precedenti ne cancellano le chiavi
    # che non conoscono
    return config.config_dir() / "schedules.json"


def load() -> list[dict]:
    """Le attività salvate; le voci non recuperabili si saltano."""
    data = config._read_json(_path(), [])
    out, seen = [], set()
    for raw in data if isinstance(data, list) else []:
        task = clean_task(raw)
        if task is not None and task["id"] not in seen:
            seen.add(task["id"])
            out.append(task)
    return out


def save(tasks: list[dict]) -> bool:
    """False se non riesce: chi sta per eseguire un'attività non deve partire."""
    path = _path()
    if path.exists() and not isinstance(config._read_json(path, None), list):
        # file rovinato: le richieste che contiene non vanno perse del tutto
        try:
            path.replace(path.with_suffix(".json.bak"))
        except OSError:
            return False
    return config._write_json(path, tasks)
