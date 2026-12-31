"""Testi delle attività programmate: orario, prossima esecuzione, esito.

`task_runner` salva dei codici; qui diventano frasi per la finestra (e per
la notifica). Senza Qt.
"""
from __future__ import annotations

import datetime

from . import telegram
from .i18n import N_, _

MAX_NOTIFICATION = 300
NOT_STARTED = ("offline", "model", "tools", "mail", "calendar", "locked", "paths", "save")

WEEKDAYS = (N_("lunedì"), N_("martedì"), N_("mercoledì"), N_("giovedì"), N_("venerdì"),
            N_("sabato"), N_("domenica"))


def moment(ts: float, now: float) -> str:
    """«oggi, 08:00», «domani, 08:00» o la data."""
    at = datetime.datetime.fromtimestamp(ts)
    days = (at.date() - datetime.datetime.fromtimestamp(now).date()).days
    day = {-1: _("ieri"), 0: _("oggi"), 1: _("domani")}.get(days) or at.strftime("%Y-%m-%d")
    return f"{day}, {at:%H:%M}"


def when_text(when: dict | None) -> str:
    if when is None:
        return _("orario non valido")
    kind, time = when["kind"], when["time"]
    if kind == "once":
        return _("una volta, {date} alle {time}").format(date=when["date"], time=time)
    if kind == "daily":
        return _("ogni giorno alle {time}").format(time=time)
    if kind == "weekly":
        if when["days"] == [0, 1, 2, 3, 4]:
            return _("dal lunedì al venerdì alle {time}").format(time=time)
        return _("{days} alle {time}").format(
            days=", ".join(_(WEEKDAYS[d]) for d in when["days"]), time=time)
    if kind == "monthly":
        if when["day"] == 31:
            return _("l'ultimo giorno del mese alle {time}").format(time=time)
        return _("il giorno {day} del mese alle {time}").format(day=when["day"], time=time)
    if when["hours"] == 1:
        return _("ogni ora")
    return _("ogni {hours} ore").format(hours=when["hours"])


def period_text(period: dict) -> str:
    """Le date di `schedule.period_range` in parole."""
    if not period["before"]:
        return _("dal {since} in poi").format(since=period["since"])
    last = datetime.date.fromisoformat(period["before"]) - datetime.timedelta(days=1)
    return _("dal {since} al {last} compresi").format(since=period["since"], last=last.isoformat())


def gap(result: dict) -> str:
    """I giorni che nessuna esecuzione ha coperto (`schedule.missed`)."""
    last = datetime.date.fromisoformat(result["period"]["since"]) - datetime.timedelta(days=1)
    return "⚠ " + _("Giorni non coperti da nessuna esecuzione riuscita: dal {since} al {last}.").format(
        since=result["gap"], last=last.isoformat())


def unsaved() -> str:
    return "⚠ " + _("L'esito non si è potuto salvare sul disco: controlla lo spazio libero. Le mail "
                    "trattate potrebbero ripresentarsi.")


def outcome(result: dict) -> str:
    """Esito in poche parole, "" se non è mai partita."""
    if result.get("outcome") == "done" and result.get("cut"):
        return "⚠ " + (_("finita a metà, limite di strumenti raggiunto") if result["cut"] == "rounds"
                       else _("finita a metà, restano delle mail") if result["cut"] == "mails"
                       else _("finita a metà, la posta non ha risposto") if result["cut"] == "server"
                       else _("finita a metà, contesto pieno"))
    return {
        "running": _("in corso…"),
        "done": "✓ " + _("riuscita"),
        "failed": "✗ " + _("non riuscita"),
        "stopped": _("fermata"),
        "interrupted": _("interrotta"),
    }.get(result.get("outcome"), "")


def reason(result: dict) -> str:
    return {
        "offline": _("Il server dei modelli non risponde."),
        "model": _("Il modello scelto non c'è su questo server, o non è adatto alla chat. "
                   "OllaDesk non ne usa un altro al suo posto."),
        "tools": _("Il modello scelto non usa gli strumenti: non può leggere posta e calendario "
                   "né scrivere file."),
        "mail": _("La casella scelta non è disponibile: controlla l'account e la password in "
                  "Impostazioni → Posta."),
        "calendar": _("Il calendario non è disponibile: controlla l'account e la password in "
                      "Impostazioni → Calendario."),
        "locked": _("Il portachiavi di sistema è chiuso o non risponde: la password di posta o "
                    "calendario non si può leggere. Sbloccalo e riprova."),
        "paths": _("Nessuna delle cartelle e dei file scelti si trova più."),
        "empty": _("Il modello ha finito senza scrivere una risposta."),
        "save": _("L'attività non si può salvare sul disco, quindi non è partita."),
    }.get(result.get("reason"), "")


def details(result: dict, now: float) -> str:
    """Che cosa è successo nell'ultima esecuzione, una frase per riga."""
    if not result.get("outcome"):
        return _("Mai eseguita.")
    # senza l'inizio (file rovinato) niente data: sarebbe il 1970
    at = moment(result["started"], now) + ", " if result.get("started") else ""
    return "\n".join([_("Ultima esecuzione: {when}").format(when=at + outcome_line(result)),
                      *_more(result, now)])


def notification(result: dict, now: float) -> str:
    """Corpo della notifica: com'è andata, mai la risposta del modello, che si
    leggerebbe anche a schermo bloccato."""
    text = "\n".join([outcome_line(result), *_more(result, now)])
    # alcuni desktop leggono il corpo come HTML: nomi di file ed errori no
    text = text.replace("<", "‹").replace(">", "›")
    return text if len(text) <= MAX_NOTIFICATION else text[:MAX_NOTIFICATION - 1].rstrip() + "…"


def outcome_line(result: dict) -> str:
    started, ended = result.get("started") or 0, result.get("ended") or 0
    head = outcome(result)
    if result["outcome"] in ("done", "failed", "stopped") and started and ended - started >= 1:
        secs = round(ended - started)
        head += " " + (_("in {n} secondi").format(n=secs) if secs < 90
                       else _("in {n} minuti").format(n=round(secs / 60)))
    return head + ("" if head.endswith("…") else ".")


def _writes(result: dict) -> list[str]:
    """Che cosa ha scritto e che cosa no, senza nomi: quelli stanno nella chat."""
    lines, wrote, held = [], result.get("wrote") or {}, result.get("held") or {}
    parts = [text.format(n=wrote[k]) for k, text in (
        ("created", _("file creati: {n}")), ("changed", _("file cambiati: {n}")),
        ("attachments", _("allegati salvati: {n}")),
        ("messages", _("mail salvate in PDF: {n}")), ("folders", _("cartelle create: {n}")),
        ("moved", _("spostati o rinominati: {n}")), ("drafts", _("bozze preparate: {n}")),
        ("events", _("eventi aggiunti: {n}")),
        ("copies", _("copie fatte prima: {n}"))) if wrote.get(k)]
    if parts:
        lines.append(_("Scritto: {what}.").format(what=", ".join(parts)))
    lines += [text.format(n=held[k]) for k, text in (
        ("rows", _("File non cambiati perché sarebbero sparite delle righe: {n}.")),
        ("unread", _("File non cambiati perché il contenuto non si può confrontare: {n}.")),
        ("open", _("File non cambiati perché aperti in LibreOffice: {n}.")),
        ("values", _("File non scritti perché importi o date non sono nei testi letti: {n}.")),
        ("denied", _("Azioni non permesse in questa attività: {n}."))) if held.get(k)]
    if result.get("formulas"):
        lines.append(_("Formule che aprono link, rete o altri file, salvate come testo: {n}.").format(
            n=result["formulas"]))
    if result.get("unsure"):
        lines.append(_("Righe da controllare, con importi o date non trovati nei testi letti: "
                       "{n}.").format(n=result["unsure"]))
    if result.get("paid"):
        lines.append(_("Pagamenti PayPal di una fattura del foglio, non contati come altre spese: "
                       "{n}.").format(n=result["paid"]))
    if result.get("pay_doubts"):
        lines.append(_("Pagamenti PayPal da controllare, aggiunti con una nota: {n}.").format(
            n=result["pay_doubts"]))
    if result.get("doubles"):
        text = (_("Righe probabilmente doppie, aggiunte con una nota: {n}.")
                if result.get("doubles_added") else
                _("Righe probabilmente doppie, non aggiunte: {n}."))
        lines.append(text.format(n=result["doubles"]))
    return lines


def _more(result: dict, now: float) -> list[str]:
    lines = []
    if result["outcome"] == "interrupted":
        lines.append(_("OllaDesk si è chiusa prima della fine: non si ripete da sola."))
    if result["outcome"] == "failed":
        lines.append(reason(result) or result.get("error") or _("Errore non riconosciuto."))
        if result.get("retry"):
            lines.append(_("Nuovo tentativo: {when}.").format(when=moment(result["retry"], now)))
    if result.get("period"):
        lines.append(_("Periodo: {dates}.").format(dates=period_text(result["period"])))
    if result.get("gap") and result.get("period"):
        lines.append(gap(result))
    if result.get("unsaved"):
        lines.append(unsaved())
    lines += _writes(result)
    if result.get("known"):
        line = _("Mail già trattate, non riprese: {n}").format(n=result["known"])
        if result.get("known_skipped"):
            line += " (" + _("saltate: {n}").format(n=result["known_skipped"]) + ")"
        lines.append(line + ".")
    if result.get("missing"):
        lines.append(_("Non trovati: {names}.").format(names=", ".join(result["missing"])))
    if result.get("blocked"):
        lines.append(_("Ricerche web fermate perché ripetevano testi letti: {n}.").format(
            n=result["blocked"]))
    if result.get("errors"):
        lines.append(_("Altre chiamate agli strumenti non riuscite: {n}. Le trovi nella "
                       "chat.").format(n=result["errors"]))
    if result.get("cut") == "rounds":
        lines.append(_("Il modello ha usato tutti i giri di strumenti prima di finire. Guarda nella "
                       "chat che cosa manca, oppure dividi la richiesta in più attività."))
    elif result.get("cut") == "mails":
        lines.append(_("Alcune mail non sono state finite: le riprende la prossima esecuzione, o "
                       "«Esegui ora»."))
    elif result.get("cut") == "server":
        lines.append(_("Il server di posta ha rifiutato una ricerca o una mail: può mancare "
                       "qualcosa. La prossima esecuzione riprende da qui, o usa «Esegui ora»."))
    elif result.get("cut"):
        lines.append(_("Il modello non aveva più spazio per lavorare. Prova con un periodo più corto, "
                       "senza ragionamento o con «num_ctx» più alto in Impostazioni → Parametri "
                       "modelli."))
    elif result.get("notice") and result.get("reason") != "empty":
        lines.append(result["notice"])
    if result.get("telegram") == "sent":
        lines.append(_("Avviso mandato su Telegram."))
    elif result.get("telegram"):
        lines.append(_("Avviso su Telegram non mandato.") + " " + telegram.explain(result["telegram"]))
    return lines
