"""Calendario via CalDAV, per i tool del calendario.

Solo libreria standard. Si leggono gli eventi di un intervallo di date, si
creano eventi nuovi e se ne cancella uno alla volta; nessuno si modifica:
- le letture passano da `_Session.read`, che accetta solo PROPFIND e REPORT;
- `Calendars.add` è un PUT sempre con ``If-None-Match: *``: se l'evento
  esiste già il server rifiuta;
- `Calendars.delete` è un DELETE sempre con ``If-Match``: se l'evento è
  cambiato da quando l'utente l'ha visto il server rifiuta. Solo il file di
  un evento dentro il suo calendario, mai il calendario; mai un evento che si
  ripete (sparirebbero tutte le ripetizioni) né uno con degli invitati (il
  server manderebbe loro una disdetta).

La password viaggia solo su HTTPS (in chiaro solo verso questo computer) e
solo verso il server configurato: un rinvio verso un altro host si rifiuta.
Un rinvio a ``http://`` dello stesso host (Nextcloud dietro un proxy) resta
su HTTPS.

Le ricorrenze le espande il server (``expand``); se non lo fa, `recur`.
Una regola che `recur` non conosce finisce fra gli eventi saltati, col
titolo: mai un appuntamento perso in silenzio.

Il testo degli eventi può venire da terzi (inviti): chi lo usa lo passa al
modello come dato non fidato, come per la posta.
"""
from __future__ import annotations

import base64
import bisect
import calendar
import datetime as dt
import http.client
import os
import re
import socket
import ssl
import threading
import time
import uuid
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field, replace
from urllib.parse import quote, unquote, urljoin, urlsplit
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

from .mail import LOOPBACK, clean

TIMEOUT = 20                  # secondi di silenzio del server, poi si rinuncia
MAX_REQUEST_SECONDS = 60      # e in tutto per una richiesta
MAX_BODY = 8_000_000          # byte di una risposta
MAX_REDIRECTS = 4
MAX_CALENDARS = 50
MAX_HOMES = 10                # raccolte di calendari di un account
MAX_DAYS = 400                # ampiezza dell'intervallo richiesto
MAX_EVENTS = 2000             # eventi letti da un calendario
EXPAND_SECONDS = 10.0         # per interpretare la risposta
MAX_STEPS = 50_000            # passi di una ricorrenza con COUNT
TITLE_CHARS = 200
PLACE_CHARS = 200
NOTE_CHARS = 2000             # nota di un evento letto
MAX_TITLE = 200               # di un evento nuovo
MAX_PLACE = 300
MAX_NOTE = 5000
MAX_REMINDER = 4 * 7 * 24 * 60    # minuti prima dell'inizio
MIN_REMINDER = -24 * 60           # dopo l'inizio: «alle 9 del giorno stesso»

# presa in carico, o un proxy che non ha sentito la fine: l'esito non si sa
UNSURE_STATUS = frozenset({202, 502, 504})
MAYBE_SAVED = "The event may or may not have been saved: the user should check the calendar"
MAYBE_DELETED = "The event may or may not have been deleted: the user should check the calendar"

READ_METHODS = frozenset({"PROPFIND", "REPORT"})
UTC = dt.timezone.utc
_CAL_NS = "urn:ietf:params:xml:ns:caldav"
_D, _C = "{DAV:}", "{" + _CAL_NS + "}"


class CalendarError(Exception):
    """Errore del calendario, con un testo in inglese che il modello legge."""


class Uncertain(CalendarError):
    """La richiesta è partita, ma non si sa se il server l'ha eseguita."""


class AlreadyThere(CalendarError):
    """Un file con lo stesso nome c'è già: niente è stato scritto."""


class LoginRefused(CalendarError):
    """Il server ha risposto, ma non accetta questo utente con questa password."""


@dataclass(frozen=True)
class Account:
    """Un account CalDAV. La password arriva dal portachiavi."""

    url: str
    username: str
    password: str = field(repr=False, default="")


@dataclass(frozen=True)
class Calendar:
    url: str
    name: str
    writable: bool


@dataclass(frozen=True)
class Event:
    """Un evento, con gli orari nel fuso richiesto. Se `all_day`, `end` è la
    mezzanotte che chiude l'ultimo giorno."""

    start: dt.datetime
    end: dt.datetime
    all_day: bool
    title: str
    place: str = ""
    note: str = ""
    status: str = ""
    uid: str = ""
    url: str = ""       # il file dell'evento; "" se non è dentro il calendario
    reminders: tuple[dt.datetime, ...] = ()     # quando avvisa, in ordine
    odd_reminder: bool = False      # ha un promemoria che non si è potuto leggere


@dataclass(frozen=True)
class Stored:
    """Un evento com'è ora sul server, con la versione da cancellare."""

    url: str
    etag: str
    event: Event
    cut: bool = False       # titolo, luogo o nota sono più lunghi di così


def local_zone() -> dt.tzinfo:
    """Il fuso di questo computer, con le sue regole.

    Non lo scostamento di oggi (``astimezone().tzinfo``): un appuntamento
    dopo il cambio dell'ora sarebbe sbagliato di un'ora."""
    names = [os.environ.get("TZ", "").lstrip(":")]
    names.append(os.path.realpath("/etc/localtime").partition("zoneinfo/")[2])
    for name in names:
        try:
            if name:
                return ZoneInfo(name)
        except (KeyError, ValueError, OSError):
            pass
    try:
        with open("/etc/localtime", "rb") as f:
            return ZoneInfo.from_file(f)
    except (ValueError, OSError):
        return dt.datetime.now().astimezone().tzinfo


def server_url(text: str) -> str:
    """L'indirizzo scritto dall'utente, completo. Basta il nome del server."""
    text = (text or "").strip()
    if "://" not in text:
        text = "https://" + text
    try:
        u = urlsplit(text)
        host, _ = u.hostname, u.port
    except ValueError:
        host = None
    if not host or re.search(r"\s", text):
        raise CalendarError("the calendar server address is not valid")
    if u.username is not None or u.password is not None:
        raise CalendarError("the calendar server address must not contain a user name or password")
    _check_scheme(u)
    return u._replace(path=u.path or "/", query="", fragment="").geturl()


def _check_scheme(u):
    if u.scheme != "https" and not (u.scheme == "http" and u.hostname in LOOPBACK):
        raise CalendarError("the calendar server address must start with https://")


def _origin(u) -> tuple[str, int]:
    return (u.hostname or "").lower(), u.port or (443 if u.scheme == "https" else 80)


# ---------------------------------------------------------------- iCalendar

def _property(line: str):
    """«NOME;PAR=val;PAR="v:v":valore» → (nome, parametri, valore), o None.

    Un passaggio solo, senza espressioni regolari: il testo è di terzi e una
    riga costruita apposta non deve bloccare la lettura."""
    parts, begin, quoted = [], 0, False
    for i, ch in enumerate(line):
        if ch == '"':
            quoted = not quoted
        elif quoted:
            continue
        elif ch in ";:":
            parts.append(line[begin:i])
            begin = i + 1
            if ch == ":":
                break
    else:
        return None
    params = {}
    for p in parts[1:]:
        key, _, value = p.partition("=")
        params[key.strip().upper()] = value.strip().strip('"')
    return parts[0].strip().upper(), params, line[begin:]


class _Component:
    def __init__(self, name: str = ""):
        self.name, self.props, self.sub = name, [], []

    def get(self, name: str):
        return next((p for p in self.props if p[0] == name), None)

    def all(self, name: str) -> list:
        return [p for p in self.props if p[0] == name]

    def text(self, name: str, limit: int) -> str:
        p = self.get(name)
        if not p:
            return ""
        s = clean(re.sub(r"\\(.)", lambda m: "\n" if m[1] in "nN" else m[1], p[2])).strip()
        return s if len(s) <= limit else s[:limit].rstrip() + "…"


def _parse(text: str) -> _Component:
    root = _Component()
    stack = [root]
    # non splitlines: per lui anche U+2028 dentro una nota è un a capo, e il
    # testo che segue diventerebbe un'altra proprietà
    for line in re.split(r"\r\n|\n|\r", re.sub(r"\r?\n[ \t]", "", text)):
        p = _property(line)
        if not p:
            continue
        if p[0] == "BEGIN":
            c = _Component(p[2].strip().upper())
            stack[-1].sub.append(c)
            stack.append(c)
        elif p[0] == "END":
            if len(stack) > 1:
                stack.pop()
        else:
            stack[-1].props.append(p)
    return root


def note_text(text: str) -> str:
    """La nota di un evento nuovo, con a capo di un solo tipo."""
    return clean(re.sub("\r\n|[\r\x85\u2028\u2029]", "\n", text)).strip()


def _escape(s: str) -> str:
    return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _fold(line: str) -> str:
    """Righe di al più 75 byte, senza spezzare un carattere UTF-8."""
    out, cur, size = [], "", 0
    for ch in line:
        n = len(ch.encode("utf-8"))
        if size + n > 75:
            out.append(cur)
            cur, size = " ", 1
        cur += ch
        size += n
    return "\r\n".join([*out, cur])


def _stamp(value: str) -> dt.datetime:
    return dt.datetime.strptime(value[:15], "%Y%m%dT%H%M%S")


def _when(p, value: str = ""):
    """(ora senza fuso, TZID | "UTC" | None, giorno intero)."""
    v = (value or p[2]).strip()
    if p[1].get("VALUE", "").upper() == "DATE" or re.fullmatch(r"\d{8}", v):
        return dt.datetime.strptime(v[:8], "%Y%m%d"), None, True
    return _stamp(v), ("UTC" if v.split("/")[0].endswith("Z") else p[1].get("TZID")), False


_DURATION = re.compile(r"([+-]?)P(?:(\d{1,6})W)?(?:(\d{1,6})D)?"
                       r"(?:T(?:(\d{1,8})H)?(?:(\d{1,8})M)?(?:(\d{1,9})S)?)?")


def _duration(s: str) -> tuple[dt.timedelta, dt.timedelta]:
    """(settimane e giorni, ore minuti e secondi). RFC 5545: i primi contano
    sul calendario, gli altri sono tempo esatto, e nella notte del cambio
    dell'ora fa differenza."""
    m = _DURATION.fullmatch(s.strip())
    if not m:
        raise CalendarError("invalid duration")
    w, d, h, mi, se = (int(x or 0) for x in m.groups()[1:])
    days, rest = dt.timedelta(weeks=w, days=d), dt.timedelta(hours=h, minutes=mi, seconds=se)
    return (-days, -rest) if m[1] == "-" else (days, rest)


def _offset(s: str) -> dt.timedelta:
    m = re.fullmatch(r"([+-])(\d\d)(\d\d)(\d\d)?", s.strip())
    if not m:
        raise CalendarError("invalid time zone offset")
    d = dt.timedelta(hours=int(m[2]), minutes=int(m[3]), seconds=int(m[4] or 0))
    return -d if m[1] == "-" else d


def _exists(t: dt.datetime) -> bool:
    """False per un'ora che il cambio dell'ora salta (le 2:30 di fine marzo)."""
    back = t.astimezone(UTC).astimezone(t.tzinfo)
    return back.replace(tzinfo=None) == t.replace(tzinfo=None)


class _DescribedZone(dt.tzinfo):
    """Un fuso descritto nel file (VTIMEZONE), con i suoi cambi dell'ora."""

    LAST_YEAR = 2100        # dopo vale l'ultimo cambio

    def __init__(self, tzid: str, z: _Component):
        self._name = tzid
        steps = []
        for o in z.sub:
            if not (o.get("DTSTART") and o.get("TZOFFSETTO")):
                continue
            to = _offset(o.get("TZOFFSETTO")[2])
            before = _offset((o.get("TZOFFSETFROM") or o.get("TZOFFSETTO"))[2])
            begin = _stamp(o.get("DTSTART")[2])
            times = {begin}
            for p in o.all("RRULE"):
                times.update(recur(begin, p[2], begin, dt.datetime(self.LAST_YEAR, 12, 31),
                                   dt.timezone(before)))
            for p in o.all("RDATE"):
                times.update(_stamp(v) for v in p[2].split(","))
            steps += [(t - before, before, to) for t in times]
        if not steps:
            raise CalendarError("unknown time zone")
        steps.sort()
        self._first = steps[0][1]           # prima del primo cambio
        self._after = [to for _at, _before, to in steps]
        self._utc = [at for at, _before, _to in steps]
        # l'ora locale da cui vale ogni cambio, per fold=0 e fold=1 (PEP 495)
        self._wall = ([at + max(b, to) for at, b, to in steps],
                      [at + min(b, to) for at, b, to in steps])

    def _pick(self, times: list, t: dt.datetime) -> dt.timedelta:
        i = bisect.bisect_right(times, t.replace(tzinfo=None, fold=0))
        return self._after[i - 1] if i else self._first

    def utcoffset(self, t):
        return None if t is None else self._pick(self._wall[t.fold], t)

    def dst(self, t):
        return None

    def tzname(self, t):
        return self._name

    def fromutc(self, t):
        off = self._pick(self._utc, t)
        out = (t + off).replace(fold=0)
        return out if self.utcoffset(out) == off else out.replace(fold=1)


class _Zones:
    """Fusi orari di un file. I nomi IANA li risolve zoneinfo; per gli altri
    («W. Europe Standard Time» di Outlook) si usa la descrizione nel file."""

    def __init__(self, root: _Component, local: dt.tzinfo):
        self.local = local
        self.described = {z.get("TZID")[2]: z for cal in root.sub for z in cal.sub
                          if z.name == "VTIMEZONE" and z.get("TZID")}
        self.known: dict = {}       # None: fuso che non si può interpretare

    def _named(self, tzid: str):
        # anche «/mozilla.org/20050126_1/Europe/Rome»
        for name in (tzid, "/".join(tzid.split("/")[-2:])):
            try:
                return ZoneInfo(name)
            except (KeyError, ValueError, OSError):
                pass
        try:
            return _DescribedZone(tzid, self.described[tzid])
        except _BROKEN:
            return None

    def attach(self, naive: dt.datetime, tzid) -> dt.datetime:
        if tzid == "UTC":
            return naive.replace(tzinfo=UTC)
        if not tzid:
            return naive.replace(tzinfo=self.local)     # giorno intero o ora «fluttuante»
        if tzid not in self.known:
            self.known[tzid] = self._named(tzid)
        if self.known[tzid] is None:
            raise CalendarError("unknown time zone")
        return naive.replace(tzinfo=self.known[tzid])


# --------------------------------------------------------------- ricorrenze

_DAYS = {"MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6}
_RULE_PARTS = {"FREQ", "INTERVAL", "COUNT", "UNTIL", "BYDAY", "BYMONTHDAY", "BYMONTH",
               "BYSETPOS", "WKST"}


def _month_days(y: int, m: int, monthdays, bydays, default: int) -> list[int]:
    last = calendar.monthrange(y, m)[1]
    days = None
    if monthdays:
        days = {n if n > 0 else last + 1 + n for n in monthdays}
    if bydays:
        pick = set()
        first = calendar.weekday(y, m, 1)
        for n, wd in bydays:
            same = list(range(1 + (wd - first) % 7, last + 1, 7))
            if n == 0:
                pick.update(same)
            elif abs(n) <= len(same):
                pick.add(same[n - 1 if n > 0 else n])
        days = pick if days is None else days & pick
    if days is None:
        days = {default}
    return sorted(d for d in days if 1 <= d <= last)


def recur(start: dt.datetime, text: str, lo: dt.datetime, hi: dt.datetime,
          zone: dt.tzinfo | None = None, all_day: bool = False) -> list[dt.datetime]:
    """Le occorrenze della regola fra `lo` e `hi`, estremi compresi.

    Ore senza fuso, quelle dell'evento; `zone` serve a un UNTIL in UTC e a
    saltare le ore che quel giorno non esistono (non contano per COUNT).
    CalendarError se la regola usa parti che non conosciamo."""
    rule = dict(x.split("=", 1) for x in text.upper().replace(" ", "").split(";") if "=" in x)
    freq = rule.get("FREQ")
    step = int(rule.get("INTERVAL", 1))
    numbers = {k: [int(x) for x in rule.get(k, "").split(",") if x]
               for k in ("BYMONTHDAY", "BYMONTH", "BYSETPOS")}
    monthdays, months, setpos = numbers["BYMONTHDAY"], set(numbers["BYMONTH"]), numbers["BYSETPOS"]
    bydays = [(int(x[:-2] or 0), _DAYS[x[-2:]]) for x in rule.get("BYDAY", "").split(",") if x]
    weekdays = {wd for _, wd in bydays}
    if (set(rule) - _RULE_PARTS or freq not in ("DAILY", "WEEKLY", "MONTHLY", "YEARLY") or step < 1
            or freq == "YEARLY" and bydays and not months
            or freq == "WEEKLY" and monthdays
            or freq in ("DAILY", "WEEKLY") and any(n for n, _ in bydays)
            # valori che non esistono: senza dirlo l'evento sparirebbe
            or "COUNT" in rule and int(rule["COUNT"]) < 1
            or not all(1 <= n <= 12 for n in months)
            or not all(1 <= abs(n) <= 31 for n in monthdays)
            or not all(1 <= abs(n) <= 366 for n in setpos)
            or not all(abs(n) <= 53 for n, _ in bydays)):
        raise CalendarError("unsupported recurrence rule")
    count = int(rule["COUNT"]) if "COUNT" in rule else 0
    until = until_utc = None
    if "UNTIL" in rule:
        u = rule["UNTIL"]
        if len(u) == 8:
            until = dt.datetime.strptime(u, "%Y%m%d") + dt.timedelta(days=1, seconds=-1)
        else:
            until = _stamp(u)
            if u.endswith("Z") and zone:
                # si confrontano gli istanti: le 2:45 di fine ottobre sono due.
                # `until` resta solo per fermare il giro, con margine
                until_utc = until.replace(tzinfo=UTC)
                until += dt.timedelta(days=2)
    wkst = _DAYS[rule.get("WKST", "MO")]
    week = start - dt.timedelta(days=(start.weekday() - wkst) % 7)

    i = 0
    if not count and lo > start:    # senza COUNT si parte vicino a `lo`
        gap = {"DAILY": (lo - start).days, "WEEKLY": (lo - week).days // 7,
               "MONTHLY": (lo.year - start.year) * 12 + lo.month - start.month,
               "YEARLY": lo.year - start.year}[freq]
        i = max(0, gap // step - 1)
    out, seen, limit = [], 0, i + MAX_STEPS
    while True:
        if i >= limit:
            raise CalendarError("recurrence rule too long")
        try:
            if freq == "DAILY":
                first = start + dt.timedelta(days=i * step)
                group = [first] if (
                    (not months or first.month in months) and (not weekdays or first.weekday() in weekdays)
                    and (not monthdays or first.day in _month_days(first.year, first.month, monthdays, None, 0))
                ) else []
            elif freq == "WEEKLY":
                first = week + dt.timedelta(weeks=i * step)
                group = [t for t in (first + dt.timedelta(days=k) for k in range(7))
                         if t.weekday() in (weekdays or {start.weekday()})
                         and (not months or t.month in months)]
            else:
                if freq == "MONTHLY":
                    n = start.month - 1 + i * step
                    pairs = [(start.year + n // 12, n % 12 + 1)]
                else:
                    pairs = [(start.year + i * step, m) for m in
                             sorted(months) or (range(1, 13) if monthdays else [start.month])]
                first = start.replace(year=pairs[0][0], month=pairs[0][1], day=1)
                group = [start.replace(year=y, month=m, day=d) for y, m in pairs
                         if not months or m in months
                         for d in _month_days(y, m, monthdays, bydays, start.day)]
        except (OverflowError, ValueError):     # oltre l'anno 9999
            return out
        i += 1
        if setpos:
            group = sorted({group[p - 1 if p > 0 else p] for p in setpos if p and abs(p) <= len(group)})
        for t in group:
            if t < start or t != start and zone and not all_day and not _exists(t.replace(tzinfo=zone)):
                continue
            seen += 1
            if until_utc and t.replace(tzinfo=zone).astimezone(UTC) > until_utc:
                return out
            if until and t > until or count and seen > count or t > hi:
                return out
            if t >= lo:
                out.append(t)
        if first > hi or until and first > until:
            return out


_BROKEN = (CalendarError, ValueError, KeyError, IndexError, OverflowError, TypeError)


def parse_events(text: str, lo: dt.datetime, hi: dt.datetime, local: dt.tzinfo,
                 limit: int = MAX_EVENTS, deadline: float | None = None):
    """Gli eventi di un file iCalendar fra `lo` e `hi` (con fuso), ricorrenze
    comprese → (eventi, titoli di quelli che non si sono potuti leggere).
    CalendarError oltre `limit` eventi o dopo `deadline` (time.monotonic)."""
    root = _parse(text)
    zones = _Zones(root, local)
    found = [e for cal in root.sub for e in cal.sub if e.name == "VEVENT"]
    moved: dict[str, set] = {}      # occorrenze spostate: hanno un VEVENT loro
    onward: dict[str, str] = {}     # serie cambiate «da qui in poi»: non si calcolano
    for e in found:
        try:
            if e.get("RECURRENCE-ID"):
                if e.get("RECURRENCE-ID")[1].get("RANGE"):
                    onward[e.text("UID", 300)] = _title(e)
                t, tz, _ = _when(e.get("RECURRENCE-ID"))
                moved.setdefault(e.text("UID", 300), set()).add(zones.attach(t, tz).astimezone(UTC))
        except _BROKEN:
            pass
    out, skipped = [], list(onward.values())
    for e in found:
        if e.text("UID", 300) in onward:
            continue
        try:
            out += _occurrences(e, zones, lo, hi, moved)
        except _BROKEN:
            skipped.append(_title(e))
        if len(out) > limit or deadline is not None and time.monotonic() > deadline:
            raise CalendarError("too many events: ask for a shorter period")
    return out, skipped


def _title(e: _Component) -> str:
    return " ".join(e.text("SUMMARY", TITLE_CHARS).split()) or "(no title)"


MAX_REPEAT = 10        # ripetizioni di un promemoria che si elencano


def _reminders(e: _Component, zones: _Zones, start: dt.datetime, end: dt.datetime
               ) -> tuple[tuple[dt.datetime, ...], bool]:
    """(quando avvisa, ce n'è uno illeggibile) dai VALARM di un evento che va
    da `start` a `end`. Un promemoria strano non deve far sparire l'evento."""
    out, odd = set(), False
    for a in e.sub:
        # ACTION:NONE: i calendari Apple lo scrivono per dire «nessun avviso»
        if a.name != "VALARM" or a.text("ACTION", 20).upper() == "NONE":
            continue
        try:
            p = a.get("TRIGGER")
            if p[1].get("VALUE", "").upper() == "DATE-TIME":
                t, tz, _ = _when(p)
                at = zones.attach(t, tz)
            else:
                days, exact = _duration(p[2])
                at = end if p[1].get("RELATED", "").upper() == "END" else start
                if days:        # i giorni contano sul calendario, come in `_duration`
                    at = (at.replace(tzinfo=None) + days).replace(tzinfo=at.tzinfo)
                at = at.astimezone(UTC) + exact
            out.add(at.astimezone(UTC))
            if a.get("REPEAT") and (times := int(a.get("REPEAT")[2])):     # si ripete ogni DURATION
                days, exact = _duration(a.get("DURATION")[2])
                odd = odd or times > MAX_REPEAT
                out |= {at.astimezone(UTC) + n * (days + exact)
                        for n in range(1, min(times, MAX_REPEAT) + 1)}
        except _BROKEN:         # anche senza TRIGGER
            odd = True
    return tuple(t.astimezone(zones.local) for t in sorted(out)), odd


def _occurrences(e: _Component, zones: _Zones, lo, hi, moved) -> list[Event]:
    if not e.get("DTSTART"):
        raise CalendarError("event without a start")
    naive, tz, all_day = _when(e.get("DTSTART"))
    begin = zones.attach(naive, tz)
    # la durata: `days` sul calendario, `exact` in tempo vero (RFC 5545, 3.8.5.3)
    days = exact = dt.timedelta(0)
    if e.get("DTEND"):
        end, end_tz, _ = _when(e.get("DTEND"))
        if all_day:
            days = end - naive
        else:
            exact = zones.attach(end, end_tz).astimezone(UTC) - begin.astimezone(UTC)
    elif e.get("DURATION"):
        days, exact = _duration(e.get("DURATION")[2])
        if all_day:
            days, exact = days + exact, dt.timedelta(0)
    elif all_day:
        days = dt.timedelta(days=1)
    if days + exact < dt.timedelta(0):
        days = exact = dt.timedelta(0)
    uid = e.text("UID", 300)
    starts, skip = [naive], set()
    if not e.get("RECURRENCE-ID"):
        if e.get("RRULE"):
            a = lo.astimezone(begin.tzinfo).replace(tzinfo=None) - days - exact - dt.timedelta(days=1)
            b = hi.astimezone(begin.tzinfo).replace(tzinfo=None) + dt.timedelta(days=1)
            starts = [t for p in e.all("RRULE") for t in recur(naive, p[2], a, b, begin.tzinfo, all_day)]
        if e.get("RRULE") or e.get("RDATE"):
            skip |= moved.get(uid, set())
        for p in e.all("RDATE"):
            for v in p[2].split(","):
                if "/" in v:        # PERIOD: una durata sua, che qui non si calcola
                    raise CalendarError("unsupported repetition")
                t, other, _ = _when(p, v)
                starts.append(t if other == tz else
                              zones.attach(t, other).astimezone(begin.tzinfo).replace(tzinfo=None))
        for p in e.all("EXDATE"):
            for v in p[2].split(","):
                t, other, _ = _when(p, v)
                skip.add(zones.attach(t, other).astimezone(UTC))
    out = []
    for t in sorted(set(starts)):
        s = zones.attach(t, tz)
        f = zones.attach(t + days, tz) if days else s
        # confronti e somme sugli istanti: fra due ore dello stesso fuso Python
        # ignora il cambio dell'ora
        su, fu = s.astimezone(UTC), f.astimezone(UTC) + exact
        if su in skip or not (su < hi.astimezone(UTC) and (fu > lo.astimezone(UTC)
                                                           or su >= lo.astimezone(UTC))):
            continue
        reminders, odd = _reminders(e, zones, s, f if all_day else fu.astimezone(s.tzinfo))
        out.append(Event(
            reminders=reminders, odd_reminder=odd,
            start=s if all_day else su.astimezone(zones.local),
            end=f if all_day else fu.astimezone(zones.local), all_day=all_day,
            title=" ".join(e.text("SUMMARY", TITLE_CHARS).split()),
            place=" ".join(e.text("LOCATION", PLACE_CHARS).split()),
            note=e.text("DESCRIPTION", NOTE_CHARS), status=e.text("STATUS", 20).upper(), uid=uid))
    return out


def new_event(title: str, start, end=None, place: str = "", note: str = "",
              reminder: int | None = None) -> tuple[str, str]:
    """Un evento nuovo → (uid, iCalendar).

    `start` una data = giorno intero, e `end` è l'ultimo giorno compreso.
    Con un orario serve il fuso, e senza `end` dura un'ora. `reminder`:
    minuti prima dell'inizio (negativi = dopo).

    Gli orari si scrivono in UTC: un evento singolo non ha bisogno della
    descrizione del fuso (VTIMEZONE). Niente ATTENDEE: nessun invito parte."""
    title = " ".join(clean(title).split())
    place = " ".join(clean(place).split())
    note = note_text(note or "")
    if not title:
        raise CalendarError("the event needs a title")
    for value, limit, what in ((title, MAX_TITLE, "title"), (place, MAX_PLACE, "place"),
                               (note, MAX_NOTE, "note")):
        if len(value) > limit:
            raise CalendarError(f"the {what} is too long (max {limit} characters)")
    all_day = not isinstance(start, dt.datetime)
    if end is not None and isinstance(end, dt.datetime) == all_day:
        raise CalendarError("start and end must be both dates or both times")
    if all_day:
        last = end or start
        if last < start:
            raise CalendarError("the event ends before it starts")
        # in iCalendar la fine di un giorno intero è esclusa
        times = [f"DTSTART;VALUE=DATE:{start:%Y%m%d}",
                 f"DTEND;VALUE=DATE:{last + dt.timedelta(days=1):%Y%m%d}"]
    else:
        if start.tzinfo is None or end is not None and end.tzinfo is None:
            raise CalendarError("the time zone is missing")
        start = start.astimezone(UTC)
        end = end.astimezone(UTC) if end else start + dt.timedelta(hours=1)
        if end <= start:
            raise CalendarError("the event ends before it starts")
        times = [f"DTSTART:{start:%Y%m%dT%H%M%SZ}", f"DTEND:{end:%Y%m%dT%H%M%SZ}"]
    uid = f"{uuid.uuid4()}@olladesk"
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//OllaDesk//OllaDesk//EN", "BEGIN:VEVENT",
             f"UID:{uid}", f"DTSTAMP:{dt.datetime.now(UTC):%Y%m%dT%H%M%SZ}", *times,
             "SUMMARY:" + _escape(title)]
    if place:
        lines.append("LOCATION:" + _escape(place))
    if note:
        lines.append("DESCRIPTION:" + _escape(note))
    if reminder is not None:
        if not MIN_REMINDER <= reminder <= MAX_REMINDER:
            raise CalendarError("the reminder is too far from the event")
        lines += ["BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:" + _escape(title),
                  f"TRIGGER:{'-' if reminder >= 0 else ''}PT{abs(reminder)}M", "END:VALARM"]
    lines += ["END:VEVENT", "END:VCALENDAR"]
    return uid, "\r\n".join(map(_fold, lines)) + "\r\n"


# ------------------------------------------------------------------- CalDAV

class _Session:
    """Richieste HTTP verso il solo server dell'account."""

    def __init__(self, account: Account):
        self.url = server_url(account.url)
        self._origin = _origin(urlsplit(self.url))
        token = f"{account.username}:{account.password}".encode("utf-8")
        self._auth = "Basic " + base64.b64encode(token).decode("ascii")
        self._lock = threading.Lock()
        self._sock = None
        self._stopped = False
        self.sent = False       # la richiesta è partita: l'esito può essere ignoto

    def abort(self):
        """Interrompe la richiesta in corso, da un altro thread (Stop)."""
        with self._lock:
            self._stopped = True
            self._shut()

    def _shut(self):
        if self._sock is not None:
            try:
                # direttamente sul socket: SSLSocket.shutdown toglierebbe lo
                # strato TLS mentre l'altro thread lo sta usando
                socket.socket.shutdown(self._sock, socket.SHUT_RDWR)
            except OSError:
                pass

    def _register(self, sock):
        with self._lock:
            self._sock = sock
            if self._stopped and sock is not None:
                self._shut()

    def _connect(self, u):
        host, port = _origin(u)
        sock = socket.create_connection((host, port), timeout=TIMEOUT)
        self._register(sock)
        if u.scheme == "https":
            ctx = ssl.create_default_context()
            ctx.minimum_version = ssl.TLSVersion.TLSv1_2    # il predefinito cambia col sistema
            # handshake a parte: così Stop trova già il socket e lo chiude
            sock = ctx.wrap_socket(
                sock, server_hostname=host, do_handshake_on_connect=False)
            self._register(sock)
            sock.do_handshake()
        conn = http.client.HTTPConnection(host, port)
        conn.default_port = 443 if u.scheme == "https" else 80      # per l'intestazione Host
        conn.sock = sock
        return conn

    def _once(self, method: str, u, body: bytes, headers: dict):
        late = threading.Event()

        def expire():
            late.set()
            with self._lock:
                self._shut()
        timer = threading.Timer(MAX_REQUEST_SECONDS, expire)
        timer.daemon = True
        timer.start()
        conn = None
        path = quote(unquote(u.path or "/"), safe="/@:+~!$&'()*,;=")
        try:
            if self._stopped:
                raise OSError
            conn = self._connect(u)
            self.sent = True
            conn.request(method, path, body, {"Authorization": self._auth,
                                              "User-Agent": "OllaDesk", **headers})
            r = conn.getresponse()
            data = r.read(MAX_BODY + 1)
            if late.is_set() or self._stopped:      # chiuso a metà: dati monchi
                raise OSError
            return r.status, r.getheader("Location") or "", data
        except ssl.SSLCertVerificationError as e:
            raise CalendarError("the certificate of the calendar server is not valid") from e
        except (OSError, http.client.HTTPException, UnicodeError) as e:
            if self._stopped:
                raise CalendarError("stopped") from e
            if late.is_set() or isinstance(e, TimeoutError):
                raise CalendarError("the calendar server did not answer in time") from e
            raise CalendarError("could not connect to the calendar server") from e
        finally:
            timer.cancel()
            sock, _ = self._sock, self._register(None)
            for c in (conn, sock):
                if c is not None:
                    c.close()

    def _request(self, method: str, url: str, body: str, headers: dict):
        for _ in range(MAX_REDIRECTS + 1):
            u = urlsplit(url)
            _check_scheme(u)
            if _origin(u) != self._origin:
                raise CalendarError(f"the calendar server points to another address ({clean(u.netloc)[:100]}): "
                                    "the password was not sent there")
            status, location, data = self._once(method, u, body.encode("utf-8"), headers)
            if status in (301, 302, 307, 308) and location:
                if method == "DELETE":      # si cancella solo l'indirizzo chiesto
                    raise CalendarError("the calendar server points to another address")
                url = self._join(url, location)
                continue
            if status == 401:
                raise LoginRefused("the calendar server refused the user name or password")
            if len(data) > MAX_BODY:
                raise CalendarError("the answer of the calendar server is too large")
            return status, data, url
        raise CalendarError("the calendar server redirects too many times")

    @staticmethod
    def _join(url: str, target: str) -> str:
        """`target` rispetto a `url`. Da HTTPS non si scende a HTTP: Nextcloud
        dietro un proxy scrive http:// nei rinvii verso sé stesso."""
        try:
            old, new = urlsplit(url), urlsplit(urljoin(url, target.strip()))
            _ = new.port
        except ValueError as e:
            raise CalendarError("the calendar server sent an invalid address") from e
        if old.scheme == "https" and new.scheme == "http" and new.hostname == old.hostname:
            new = new._replace(scheme="https", netloc=old.netloc)
        return new.geturl()

    def read(self, method: str, url: str, body: str, depth: str):
        """Una lettura → (XML, indirizzo finale)."""
        if method not in READ_METHODS:
            raise CalendarError(f"method not allowed: {method}")
        status, data, final = self._request(method, url, body, {
            "Depth": depth, "Content-Type": "application/xml; charset=utf-8"})
        if status != 207:
            raise CalendarError(f"the calendar server answered {method} with HTTP {status}")
        # espansioni a catena. Uno zero c'è solo in UTF-16 e UTF-32, dove la
        # ricerca non le vedrebbe: CalDAV è in UTF-8
        if b"<!DOCTYPE" in data or b"<!ENTITY" in data or b"\0" in data:
            raise CalendarError("the calendar server sent an invalid answer")
        try:
            return ET.fromstring(data), final
        except (ET.ParseError, ValueError, LookupError) as e:
            raise CalendarError("the calendar server sent an invalid answer") from e

    def create(self, url: str, body: str) -> int:
        """Un file che non esiste ancora."""
        self.sent = False
        return self._request("PUT", url, body, {
            "Content-Type": "text/calendar; charset=utf-8", "If-None-Match": "*"})[0]

    def remove(self, url: str, etag: str) -> int:
        """Cancella un file, solo se è ancora nella versione `etag`."""
        self.sent = False
        if not strong(etag):
            raise CalendarError(NO_VERSION)
        return self._request("DELETE", url, "", {"If-Match": etag})[0]


NO_VERSION = ("the calendar server does not say exactly which version of the event it has, so it "
              "can only be deleted in the calendar program")


def strong(etag: str) -> bool:
    """Con un ETag debole («W/…») ``If-Match`` fallisce sempre."""
    return bool(etag) and not etag.startswith("W/")


def _propfind(*names: str) -> str:
    return (f'<d:propfind xmlns:d="DAV:" xmlns:c="{_CAL_NS}"><d:prop>'
            + "".join(f"<{n}/>" for n in names) + "</d:prop></d:propfind>")


def _props(response) -> dict:
    """Le proprietà trovate di una risposta. Quelle mancanti arrivano vuote in
    un blocco a parte con stato 404, e non contano."""
    out = {}
    for ps in response.iter(_D + "propstat"):
        if " 200" in (ps.findtext(_D + "status") or " 200"):
            for prop in ps.findall(_D + "prop"):
                out.update({p.tag: p for p in prop})
    return out


class Calendars:
    """I calendari di un account."""

    def __init__(self, account: Account):
        self._s = _Session(account)
        self._found: list[Calendar] | None = None
        self.missing: list[str] = []    # raccolte che `list` non ha potuto leggere

    def abort(self):
        self._s.abort()

    def _hrefs(self, url: str, name: str) -> list[str]:
        """Gli indirizzi di una proprietà: calendar-home-set può averne tanti."""
        root, final = self._s.read("PROPFIND", url, _propfind(name), "0")
        prefix, tag = name.split(":")
        for r in root.iter(_D + "response"):
            p = _props(r).get((_D if prefix == "d" else _C) + tag)
            found = [h.text for h in p.iter(_D + "href") if h.text] if p is not None else []
            if found:
                return list(dict.fromkeys(self._s._join(final, h) for h in found))
        return []

    def list(self) -> list[Calendar]:
        """I calendari che contengono eventi (non le liste di attività)."""
        if self._found is not None:
            return self._found
        base = self._s.url
        tries = [base, urljoin(base, "/.well-known/caldav")]
        if urlsplit(base).path == "/":
            # solo il nome del server: prima l'indirizzo standard. Nextcloud
            # risponde 401 su «/» anche con una password per app giusta
            tries.reverse()
        principal, error = [], None
        for url in tries:
            try:
                principal = self._hrefs(url, "d:current-user-principal")
            except LoginRefused:
                raise
            except CalendarError as e:
                if self._s._stopped:
                    raise
                error = error or e
            if principal:
                break
        if not principal:
            raise error or CalendarError("no CalDAV calendar at this address")
        homes = self._hrefs(principal[0], "c:calendar-home-set") or principal[:1]
        out: dict[str, Calendar] = {}
        errors, read = [], 0
        for home in homes[:MAX_HOMES]:
            try:
                for c in self._home(home):
                    out.setdefault(c.url, c)
                read += 1
            except LoginRefused:
                raise
            except CalendarError as e:
                if self._s._stopped:
                    raise
                errors.append(e)
        if not read:
            raise errors[0]
        self.missing = [f"some calendars could not be read ({e})" for e in errors]
        if len(homes) > MAX_HOMES or len(out) > MAX_CALENDARS:
            self.missing.append("too many calendars: some were left out")
        self._found = list(out.values())[:MAX_CALENDARS]
        return self._found

    def _home(self, home: str) -> list[Calendar]:
        """I calendari di una raccolta."""
        root, final = self._s.read("PROPFIND", home, _propfind(
            "d:resourcetype", "d:displayname", "c:supported-calendar-component-set",
            "d:current-user-privilege-set"), "1")
        out = []
        for r in root.iter(_D + "response"):
            props = _props(r)
            kind, href = props.get(_D + "resourcetype"), r.findtext(_D + "href")
            if kind is None or kind.find(_C + "calendar") is None or not href:
                continue
            comps = props.get(_C + "supported-calendar-component-set")
            names = [c.get("name", "").upper() for c in comps] if comps is not None else []
            if names and "VEVENT" not in names:
                continue
            rights = props.get(_D + "current-user-privilege-set")
            tags = {p.tag for p in rights.iter()} if rights is not None else {_D + "write"}
            url = self._s._join(final, href)
            name = props.get(_D + "displayname")
            name = " ".join(clean((name.text if name is not None else "") or "").split())
            out.append(Calendar(url, name[:100] or clean(unquote(url.rstrip("/").rsplit("/", 1)[-1])),
                                bool(tags & {_D + "write", _D + "bind", _D + "all"})))
        return out

    def events(self, cal: Calendar, lo: dt.datetime, hi: dt.datetime,
               local: dt.tzinfo | None = None) -> tuple[list[Event], list[str]]:
        """Gli eventi fra `lo` e `hi` (con fuso), in ordine → (eventi, titoli
        di quelli che non si sono potuti leggere)."""
        if lo.tzinfo is None or hi.tzinfo is None:
            raise CalendarError("the time zone is missing")
        if not dt.timedelta(0) < hi - lo <= dt.timedelta(days=MAX_DAYS):
            raise CalendarError(f"the period must be between 1 and {MAX_DAYS} days")
        local = local or local_zone()
        try:
            data, unread = self._query(cal, lo, hi, expand=True)
        except LoginRefused:
            raise
        except CalendarError:
            if self._s._stopped:
                raise
            data, unread = self._query(cal, lo, hi, expand=False)    # server senza `expand`
        else:
            if unread:      # forse è `expand` che il server non sa fare
                try:
                    again = self._query(cal, lo, hi, expand=False)
                    if again[1] < unread:
                        data, unread = again
                except CalendarError:
                    if self._s._stopped:
                        raise
        if unread and not data:
            raise CalendarError("the calendar server did not let OllaDesk read the events")
        out, skipped = [], []
        deadline = time.monotonic() + EXPAND_SECONDS
        for url, text in data:
            found, bad = parse_events(text, lo, hi, local, MAX_EVENTS - len(out), deadline)
            out += [replace(e, url=url) for e in found]
            skipped += bad
        if unread:
            skipped.append(f"({unread} events that the server did not send)")
        return sorted(out, key=lambda e: (e.start.astimezone(UTC), e.title)), skipped

    def _query(self, cal: Calendar, lo, hi, expand: bool) -> tuple[list[tuple[str, str]], int]:
        """(indirizzo, testo) dei file ricevuti, e quanti il server non ha
        dato: un evento negato non deve sembrare un giorno libero."""
        a, b = (f"{t.astimezone(UTC):%Y%m%dT%H%M%SZ}" for t in (lo, hi))
        data = f'<c:calendar-data><c:expand start="{a}" end="{b}"/></c:calendar-data>' if expand \
            else "<c:calendar-data/>"
        body = (f'<c:calendar-query xmlns:d="DAV:" xmlns:c="{_CAL_NS}"><d:prop>{data}</d:prop>'
                '<c:filter><c:comp-filter name="VCALENDAR"><c:comp-filter name="VEVENT">'
                f'<c:time-range start="{a}" end="{b}"/>'
                "</c:comp-filter></c:comp-filter></c:filter></c:calendar-query>")
        root, final = self._s.read("REPORT", cal.url, body, "1")
        out, unread = [], 0
        for r in root.iter(_D + "response"):
            url = self._event_url(cal, final, r.findtext(_D + "href") or "")
            node = _props(r).get(_C + "calendar-data")
            status = r.findtext(_D + "status") or ""        # della risorsa intera
            if node is not None and (node.text or "").strip():
                out.append((url, node.text))
            elif " 404" in status or not url and " 507" not in status:
                pass        # sparito nel frattempo, o il calendario stesso
            else:           # 507: l'elenco è tagliato
                unread += 1
        return out, unread

    def _event_url(self, cal: Calendar, base: str, href: str) -> str:
        """L'indirizzo del file di un evento, "" se non è un file dentro
        `cal`: quello del calendario stesso non deve mai arrivare a `delete`."""
        try:
            url = self._s._join(base, href) if href.strip() else ""
        except CalendarError:
            return ""
        home, u = urlsplit(cal.url), urlsplit(url)
        folder = unquote(home.path).rstrip("/") + "/"
        path = unquote(u.path)
        name = path[len(folder):]
        inside = (_origin(u) == _origin(home) and path.startswith(folder) and name.strip()
                  and "/" not in name and name not in (".", ".."))
        return u._replace(query="", fragment="").geturl() if inside else ""

    def stored(self, cal: Calendar, url: str, local: dt.tzinfo | None = None) -> Stored:
        """L'evento di un file, riletto adesso, se si può cancellare da solo."""
        url = self._event_url(cal, cal.url, url)
        if not url:
            raise CalendarError("this is not an event of the calendar")
        body = (f'<c:calendar-multiget xmlns:d="DAV:" xmlns:c="{_CAL_NS}"><d:prop><d:getetag/>'
                f"<c:calendar-data/></d:prop><d:href>{escape(urlsplit(url).path)}</d:href>"
                "</c:calendar-multiget>")
        root, final = self._s.read("REPORT", cal.url, body, "1")
        for r in root.iter(_D + "response"):
            props = _props(r)
            data, tag = props.get(_C + "calendar-data"), props.get(_D + "getetag")
            here = self._event_url(cal, final, r.findtext(_D + "href") or "")
            if data is None or unquote(here) != unquote(url):
                continue
            parts = [e for c in _parse(data.text or "").sub for e in c.sub if e.name != "VTIMEZONE"]
            found = [e for e in parts if e.name == "VEVENT"]
            if len(parts) != len(found):        # un'attività (VTODO) sparirebbe con l'evento
                raise CalendarError("the file of this event also holds something else, such as a "
                                    "task, that would be deleted with it: it can only be deleted in "
                                    "the calendar program")
            if len(found) != 1 or any(found[0].get(n) for n in ("RRULE", "RDATE", "RECURRENCE-ID")):
                raise CalendarError("this event repeats: deleting it would delete every repetition, "
                                    "so it can only be done in the calendar program")
            if found[0].get("ATTENDEE"):
                raise CalendarError("this event has invited people, who could receive a "
                                    "cancellation: it can only be deleted in the calendar program")
            events, _ = parse_events(data.text or "", dt.datetime(2, 1, 1, tzinfo=UTC),
                                     dt.datetime(9998, 1, 1, tzinfo=UTC), local or local_zone())
            if len(events) != 1:
                raise CalendarError("this event cannot be read, so it was not deleted")
            etag = (tag.text or "").strip() if tag is not None else ""
            if not strong(etag):        # prima di chiedere una conferma inutile
                raise CalendarError(NO_VERSION)
            cut = any(len(found[0].text(name, MAX_BODY)) > limit for name, limit in (
                ("SUMMARY", TITLE_CHARS), ("LOCATION", PLACE_CHARS), ("DESCRIPTION", NOTE_CHARS)))
            return Stored(url, etag, replace(events[0], url=url), cut)
        raise CalendarError("this event is no longer in the calendar")

    def delete(self, item: Stored):
        """Cancella un evento letto con `stored`. Da chiamare solo dopo la
        conferma dell'utente."""
        try:
            status = self._s.remove(item.url, item.etag)
        except LoginRefused:
            raise
        except CalendarError as e:
            if not self._s.sent:
                raise CalendarError(f"{e}. The event was not deleted") from e
            raise Uncertain(f"{e}. {MAYBE_DELETED}") from e
        if status == 412:
            raise CalendarError("the event was changed in the meantime, so it was not deleted")
        if status in (404, 410):
            raise CalendarError("this event is no longer in the calendar")
        if status == 403:
            raise CalendarError("the calendar is read-only: the event was not deleted")
        if status in UNSURE_STATUS:
            raise Uncertain(f"the server answered HTTP {status}. {MAYBE_DELETED}")
        if status not in (200, 204):
            raise CalendarError(f"the event was not deleted: the server answered HTTP {status}")

    @staticmethod
    def new_url(cal: Calendar, uid: str) -> str:
        return cal.url.rstrip("/") + "/" + quote(uid.split("@")[0], safe="") + ".ics"

    def add(self, cal: Calendar, uid: str, text: str):
        """Salva un evento di `new_event`. Da chiamare solo dopo la conferma
        dell'utente. Non sovrascrive mai un evento esistente."""
        url = self.new_url(cal, uid)
        try:
            status = self._s.create(url, text)
        except LoginRefused:
            raise
        except CalendarError as e:
            if not self._s.sent:
                raise CalendarError(f"{e}. The event was not saved") from e
            raise Uncertain(f"{e}. {MAYBE_SAVED}") from e
        if status in UNSURE_STATUS:
            raise Uncertain(f"the server answered HTTP {status}. {MAYBE_SAVED}")
        if status == 412:
            raise AlreadyThere("this event is already in the calendar")
        if status == 403:
            raise CalendarError("the calendar is read-only: the event was not saved")
        if status not in (200, 201, 204):
            raise CalendarError(f"the event was not saved: the server answered HTTP {status}")
