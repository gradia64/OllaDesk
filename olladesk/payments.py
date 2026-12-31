"""Pagamenti PayPal e fatture nello stesso foglio (F8).

Lo stesso acquisto arriva due volte: la fattura del negozio e la ricevuta di
PayPal. Se vanno tutte e due nel foglio la spesa si conta doppia. Le regole
sono dell'utente (roadmap 0.11 e 0.12) e le applica il codice, non il modello:

- il pagamento di una fattura che c'è va nelle sue note, non in un'altra riga;
- importo uguale al centesimo e stessa data bastano, anche se il nome è
  diverso; fino a WINDOW giorni serve anche riconoscere il fornitore;
- le rate non sono altre spese; i rimborsi restano righe loro; una valuta
  estera non si confronta con gli euro;
- un caso dubbio resta nel foglio, segnato: mai tolto in silenzio.

Quale riga è un pagamento lo dice il fornitore («PayPal») oppure la mail da
cui vengono importo e data. Senza la fattura la riga del pagamento resta, e
quando la fattura arriva la completa.
"""
from __future__ import annotations

import datetime
import re
from dataclasses import dataclass, field
from email.utils import parseaddr

from . import mail_jobs
from .i18n import _, language
from .task_checks import _Doc

WINDOW = 7                  # giorni tra pagamento e fattura (casi veri: da 0 a 4)
RATES_WINDOW = 100          # le rate arrivano anche mesi dopo
NAME = re.compile(r"\bpaypal\b", re.I)
_SENDER = re.compile(r"@(?:[\w-]+\.)*paypal\.[a-z]{2,3}(?:\.[a-z]{2})?", re.I)
_RATES = re.compile(r"(?<![\d.,])(\d{1,2})\s+(?:comode\s+)?(?:rate|installments?|instalments?|payments|raten|"
                    r"plazos|cuotas|fois|[ée]ch[ée]ances|mensualit[ée]s)\b", re.I)
# parole che non dicono chi è il fornitore
_COMMON = frozenset("""paypal gmbh sarl shop store online italia italy europe europa group gruppo
societa società servizi service services company limited with della delle degli para para from
pagamento fattura ricevuta ordine invoice order payment rata rate rates totale total importo
amount pagato paid""".split())


@dataclass(eq=False)
class Line:
    """Una riga del foglio, come serve al confronto."""

    who: str                                  # la prima colonna
    text: str                                 # tutta la riga
    amounts: set[int] = field(default_factory=set)      # centesimi, con il segno
    days: set[datetime.date] = field(default_factory=set)
    note: str = ""
    source: object = None                     # la riga di chi chiama
    vague: bool = False                       # «1,789»: in `amounts` ci sono le due letture


@dataclass
class Receipt:
    """Una mail vista in questa risposta."""

    where: tuple[str, str]
    subject: str
    paypal: bool
    doc: _Doc


@dataclass
class Verdict:
    """`kind`: "paid" (va nelle note di `line`), "same" (c'è già), "doubt" e
    "price" (riga aggiunta e segnata), "currency" (ricevuta in un'altra valuta,
    senza `line`), "" (riga come le altre)."""

    kind: str
    line: Line | None = None
    note: str = ""
    where: tuple[str, str] | None = None


def money(cents: int, currency: str = "") -> str:
    text = f"{abs(cents) / 100:.2f}"
    return (text if language() == "en" else text.replace(".", ",")) + " " + (currency or "€")


def from_paypal(sender: object) -> bool:
    """La mail è di PayPal: conta l'indirizzo, non il nome mostrato."""
    return bool(_SENDER.fullmatch("@" + parseaddr(str(sender or ""))[1].rpartition("@")[2]))


def _currency(cents: set[int], text: str) -> str:
    """La valuta estera di quell'importo nel testo; "" se sono euro o non si sa."""
    found = {mail_jobs._currency(m["c1"] or m["c2"] or "") for m in mail_jobs._AMOUNT.finditer(text)
             if mail_jobs.cents(m["n"]) in cents} - {mail_jobs._currency("")}
    return "" if not found or "EUR" in found else sorted(found)[0]


def _units(cents: set[int], text: str) -> set[str]:
    """Le valute scritte accanto a quell'importo nel testo."""
    return {mail_jobs._currency(m["c1"] or m["c2"] or "") for m in mail_jobs._AMOUNT.finditer(text)
            if mail_jobs.cents(m["n"]) in cents} - {mail_jobs._currency("")}


def _row_currency(cents: set[int], text: str) -> str:
    """Lo stesso per una riga, dove la valuta può stare in una colonna sua."""
    if found := _currency(cents, text):
        return found
    return next((c for c, _names in mail_jobs._CURRENCIES
                 if c != "EUR" and re.search(rf"\b{c}\b", text, re.I)), "")


def _distance(a: Line, b: Line) -> int | None:
    return min((abs((x - y).days) for x in a.days for y in b.days), default=None)


class Payments:
    def __init__(self):
        self._mails: dict[tuple[str, str], Receipt] = {}
        # ricevute sistemate: mail → foglio (le legge il registro delle attività)
        self.settled: dict[tuple[str, str], str] = {}
        self.job = None                      # mail_jobs.MailJob della risposta

    def record(self, wheres: list[tuple[str, str]], label: str) -> None:
        """Il foglio è scritto: queste ricevute non aspettano più una riga."""
        for where in wheres:
            self.settled[where] = label
            if self.job is not None:
                self.job.paid.add(where)

    # -- per `sheet_edit`, che non può importare questo modulo

    @staticmethod
    def line(who: str, cells, amounts, days: set, note: str = "", source: object = None,
             vague: bool = False) -> Line:
        return Line(who, " | ".join(str(x) for x in cells if str(x).strip()),
                    {round(v * 100) for v in amounts if v}, set(days), note, source, vague)

    @staticmethod
    def _sure(p: Line, v: Verdict | None) -> Verdict | None:
        """Una cifra che si legge in due modi non basta per togliere una riga."""
        if v is not None and v.line and v.kind in ("paid", "same") and (p.vague or v.line.vague):
            return Verdict("doubt", v.line, where=v.where)
        return v

    @staticmethod
    def same_currency(a: Line, b: Line) -> bool:
        return _row_currency(a.amounts, a.text) == _row_currency(b.amounts, b.text)

    @staticmethod
    def names_itself(p: Line) -> bool:
        return bool(NAME.search(p.who))

    @staticmethod
    def doubt_note(v: Verdict, row: str) -> str:
        text = (_("importo diverso, stesso fornitore e data di: {row}") if v.kind == "price"
                else _("forse stesso acquisto di: {row}")).format(row=row[:80])
        return "; ".join(x for x in (_("da controllare") + ", " + text, v.note) if x)

    # -- che cosa ha visto il modello

    def mail(self, folder: str, r: dict) -> None:
        where = folder, str(r["uid"])
        got = self._mails.get(where)
        if got is None:
            got = self._mails[where] = Receipt(
                where, str(r.get("subject") or ""),
                from_paypal(r.get("from")),
                _Doc(""))
        got.doc.add("\n".join(str(r.get(k) or "") for k in ("date", "subject", "snippet", "text")))

    def text(self, folder: str, uid: object, text: str) -> None:
        if (got := self._mails.get((folder, str(uid)))) is not None:
            got.doc.add(text)

    # -- confronto

    def _hits(self, p: Line) -> list[Receipt]:
        """Le mail che contengono importo e data della riga."""
        cents = {abs(c) for c in p.amounts}
        return [m for m in self._mails.values() if cents
                and (cents & set(m.doc.amounts()) if p.vague else cents <= set(m.doc.amounts()))
                and (not p.days or m.doc.has_date(p.days))]

    def _free(self, p: Line, rest: list[Line]) -> list[Receipt]:
        """Le ricevute PayPal con importo e data di `p`, tolte quelle che hanno
        già la loro riga «PayPal»: una ricevuta vale per una riga sola."""
        ours = [m for m in self._hits(p) if m.paypal]
        taken = sum(any(m in ours for m in self._hits(x)) for x in rest if NAME.search(x.who))
        return ours[taken:]

    def _claim(self, p: Line, others: list[Line], rest: list[Line] = ()) -> tuple[Line, bool] | None:
        """La riga può venire dalla ricevuta PayPal o dalla mail del negozio, e
        il modello ci ha scritto il nome del negozio (prova dell'utente del
        2026-12-31). Conta l'altra riga dello stesso acquisto: se `p` è quella
        che somiglia di più al pagamento restituisce l'altra e se è sicuro:
        le righe sono più delle mail del negozio, e qualcosa le distingue. Una
        mail può avere due fatture uguali: senza un indizio resta un dubbio."""
        shops = [m for m in self._hits(p) if not m.paypal]
        free = self._free(p, rest or others)
        ours = " ".join(m.doc.text for m in free)
        if not ours or not shops:
            return None

        def taken(x: Line) -> bool:
            """La nota dice che la fattura ha un altro pagamento. «Pagamento
            PayPal» scritto dal modello non lo dice: può essere questo (prova
            dell'utente del 2026-12-31, 59,31 € contati due volte)."""
            uids = set(re.findall(r"\bUID (\d+)", x.note)) if NAME.search(x.note) else set()
            return bool(uids) and not uids & {m.where[1] for m in free}
        twins = [x for x in others if x.amounts & p.amounts and not NAME.search(x.who)
                 and not taken(x) and (d := _distance(p, x)) is not None and d <= WINDOW
                 and (d == 0 or self.named(p, x.text) or self.named(x, p.text))]
        if not twins:
            return None
        theirs = " ".join(m.doc.text for m in shops)

        def score(x: Line) -> tuple:
            codes = set(re.findall(r"\d{6,}", x.text))
            pay, shop = {c for c in codes if c in ours}, {c for c in codes if c in theirs}
            return (any(m.paypal for m in self._hits(x)), bool(NAME.search(x.text)),
                    len(pay - shop) - len(shop - pay), len(pay))
        mine, best = score(p), max(map(score, twins))
        if best > mine:
            return None
        twin, more = min(twins, key=lambda x: _distance(p, x)), len(twins) + 1 > len(shops)
        if NAME.search(twin.note) and not more:
            return None                   # una mail del negozio per ogni riga: sono acquisti diversi
        return twin, mine > best and more

    def receipt(self, p: Line, others: list[Line] = (), rest: list[Line] = ()) -> Receipt | None | bool:
        """La ricevuta PayPal da cui viene la riga; True se è un pagamento ma la
        mail non si è vista, None se non è un pagamento. `others`: le altre
        righe, per quando la stessa cifra sta anche nella mail del negozio;
        `rest`: anche quelle nuove non ancora guardate."""
        hits = self._hits(p)
        ours = [m for m in hits if m.paypal]
        if NAME.search(p.who):
            named = [m for m in ours if self.named(Line(m.subject, ""), p.text)]
            return (named or ours or [True])[0]
        ours = self._free(p, rest or others)
        if ours and any(not m.paypal for m in hits):
            claim = self._claim(p, others, rest)
            if claim is None or not claim[1]:
                return None
        return ours[0] if ours else None

    @staticmethod
    def named(line: Line, text: str) -> bool:
        """Il fornitore di `line` si riconosce in `text`, o hanno lo stesso
        numero d'ordine («Codice ordine» del negozio nella ricevuta)."""
        low = text.casefold()
        words = set(re.findall(r"[^\W_]+", low))
        names = {w for w in re.findall(r"[^\W\d_]{4,}", line.who.casefold())} - _COMMON
        if any(w in words or (len(w) >= 6 and w in low) for w in names):
            return True
        return bool({w for w in re.findall(r"\d{6,}", line.text)} & {w for w in words if w.isdigit()})

    def settle(self, p: Line, lines: list[Line], rest: list[Line] = ()) -> Verdict | None:
        """Che cosa fare della riga nuova `p`; None se non è un pagamento."""
        return self._sure(p, self._settle(p, lines, rest))

    def _settle(self, p: Line, lines: list[Line], rest: list[Line]) -> Verdict | None:
        got = self.receipt(p, lines, rest)
        if got is None and (claim := self._claim(p, lines, rest)):
            return Verdict("doubt", claim[0])
        if got is None or not p.amounts:
            return None
        mail = got if isinstance(got, Receipt) else None
        where = mail.where if mail else None
        text = p.text + ("\n" + mail.doc.text if mail else "")
        if min(p.amounts) < 0 or mail_jobs._REFUND.search(p.text) or (
                mail and mail_jobs._REFUND.search(mail.subject)):
            return Verdict("", note="" if mail_jobs._REFUND.search(p.text) else _("rimborso"), where=where)
        cents = set(p.amounts)
        mine, its = _units(cents, p.text), _units(cents, mail.doc.text) if mail else set()
        if mine and its and not mine & its:
            # il modello ha scritto in euro una ricevuta in dollari: unita alla
            # fattura da 25 € la spesa sparirebbe
            return Verdict("currency", note=_("da controllare, la ricevuta è in {currency}").format(
                currency=sorted(its)[0]), where=where)
        foreign = _row_currency(cents, p.text) or _currency(cents, text)
        extra = foreign if foreign and foreign.casefold() not in p.text.casefold() else ""
        # una rata: il totale del piano sta nella stessa mail
        total, plan = 0, _RATES.search(mail.doc.text) if mail else None
        if plan and (n := int(plan[1])) > 1:
            total = next((t for t in mail.doc.amounts() for c in cents
                          if t != c and abs(t - n * c) <= n), 0)
        wanted = {total} if total else cents
        shops = [x for x in lines if not NAME.search(x.who)]
        if mail:
            for x in lines:
                # il numero da solo non basta: un'altra cartella può avere lo stesso
                if NAME.search(x.note) and x.amounts & (cents | wanted) and re.search(
                        rf"\bUID {mail.where[1]}\b", x.note) and (
                        not p.days or p.days & set(mail_jobs.dates_in(x.note))) and (
                        # 25 USD non sono i 25 € scritti nella nota
                        _currency(cents | wanted, x.note) == foreign):
                    return Verdict("same", x, where=where)
        near = {id(x): d for x in lines if (d := _distance(p, x)) is not None}
        pool = [x for x in shops if x.amounts & wanted
                and near.get(id(x), 999) <= (RATES_WINDOW if total else WINDOW)
                and _row_currency(wanted, x.text) == foreign]
        named = [x for x in pool if self.named(x, text)]
        free = [x for x in pool if not NAME.search(x.note)]
        best = sorted((x for x in free if x in named), key=lambda x: near[id(x)])
        note = ", ".join(x for x in ("PayPal", min(p.days).isoformat() if len(p.days) == 1 else "",
                                     money(total or max(cents), foreign),
                                     f"UID {mail.where[1]}" if mail else "") if x)
        if best and (len(best) == 1 or near[id(best[0])] < near[id(best[1])]):
            return Verdict("paid", best[0], note, where)
        if len(free) == 1 and near[id(free[0])] == 0 and not total:
            return Verdict("paid", free[0], note, where)
        # l'autorizzazione dopo la ricevuta, o un'altra rata. Con un'altra data può
        # essere un secondo acquisto uguale: resta un dubbio
        done = [x for x in named if x not in free and (
            total or near[id(x)] == 0 or p.days & set(mail_jobs.dates_in(x.note)))]
        if done and not free:
            return Verdict("same", done[0], where=where)
        if total:
            # il totale del piano può essere già in una riga «PayPal»
            same = [x for x in lines if NAME.search(x.who) and x.amounts & wanted
                    and near.get(id(x), 999) <= RATES_WINDOW and _row_currency(wanted, x.text) == foreign]
            if sure := [x for x in same if self.named(Line(p.text, p.text), x.text)]:
                return Verdict("same", sure[0], where=where)
            extra = "; ".join(x for x in (extra, _("rata, il totale è {amount}").format(
                amount=money(total, foreign))) if x)
            if same:
                return Verdict("doubt", same[0], extra, where)
        if free or pool:
            x = min(free or pool, key=lambda x: near[id(x)])
            return Verdict("doubt", x, extra, where)
        other = [x for x in shops if near.get(id(x)) == 0 and x.amounts and min(x.amounts) > 0
                 and not NAME.search(x.note) and self.named(x, text)]
        return Verdict("price", other[0], extra, where) if other else Verdict("", note=extra, where=where)

    def late(self, invoice: Line, lines: list[Line], rest: list[Line] = ()) -> Verdict | None:
        """La fattura arriva dopo il suo pagamento: la riga «PayPal» da completare."""
        return self._sure(invoice, self._late(invoice, lines, rest))

    def _late(self, invoice: Line, lines: list[Line], rest: list[Line]) -> Verdict | None:
        if self.receipt(invoice, lines, rest) is not None or not invoice.amounts or min(invoice.amounts) < 0:
            return None
        if any(not NAME.search(x.who) and x.amounts & invoice.amounts and x.days & invoice.days
               for x in lines):
            return None                      # la fattura c'è già
        foreign = _row_currency(invoice.amounts, invoice.text)

        def fits(x: Line) -> bool:
            # la nota di una rata dice il totale del piano
            whole = {n for n, _p in mail_jobs.amounts_in(x.note)} & invoice.amounts
            d = _distance(invoice, x)
            return (d is not None and d <= (WINDOW if x.amounts & invoice.amounts else RATES_WINDOW)
                    and bool(whole or x.amounts & invoice.amounts)
                    and _row_currency(x.amounts, x.text) == foreign)
        pool = [x for x in lines if NAME.search(x.who) and x.amounts and min(x.amounts) > 0
                and not mail_jobs._REFUND.search(x.text) and fits(x)]
        named = [x for x in pool if self.named(invoice, x.text)]
        exact = [x for x in pool if _distance(invoice, x) == 0]
        pick = named if len(named) == 1 else exact if len(exact) == 1 and len(pool) == 1 else []
        if pick:
            x = pick[0]
            return Verdict("paid", x, ", ".join((
                "PayPal", *(d.isoformat() for d in sorted(x.days)[:1]),
                money(max(x.amounts), foreign))))
        return Verdict("doubt", pool[0]) if pool else None

