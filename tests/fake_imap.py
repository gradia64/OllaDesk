"""Finto server IMAP per i test offline della posta (senza TLS, su 127.0.0.1).

Imita quel che serve a `olladesk.mail`: CAPABILITY, LOGIN, ENABLE, LIST,
EXAMINE/SELECT, UID SEARCH, UID FETCH, LOGOUT. Con ``gmail=True`` dichiara
X-GM-EXT-1, ha la cartella con ``\\All`` e risponde a X-GM-RAW e X-GM-LABELS.

Registra ogni comando in `commands` e accetta anche quelli che scrivono
(STORE, COPY, MOVE, EXPUNGE, APPEND…), applicandoli: così un test vede se
il client ne manda uno. Un FETCH di BODY[] senza PEEK segna il messaggio
come letto, come un server vero.
"""
from __future__ import annotations

import base64
import datetime as dt
import email
import email.policy
import re
import socket
import threading
from dataclasses import dataclass, field
from email.utils import parsedate_to_datetime


@dataclass
class Msg:
    uid: int
    raw: bytes
    folder: str
    flags: set = field(default_factory=set)
    labels: list = field(default_factory=list)
    all_uid: int = 0          # uid nella cartella con \All (Gmail)

    @property
    def parsed(self):
        return email.message_from_bytes(self.raw, policy=email.policy.default)

    @property
    def day(self) -> dt.date:
        return parsedate_to_datetime(self.parsed["Date"]).date()


WRITE_COMMANDS = {"STORE", "COPY", "MOVE", "EXPUNGE", "APPEND", "CREATE", "DELETE",
                  "RENAME", "SUBSCRIBE", "UNSUBSCRIBE"}


def utf7(name: str) -> str:
    out, buf = [], []

    def flush():
        if buf:
            raw = "".join(buf).encode("utf-16-be")
            out.append("&" + base64.b64encode(raw).decode().rstrip("=").replace("/", ",") + "-")
            buf.clear()
    for ch in name:
        if 0x20 <= ord(ch) <= 0x7e:
            flush()
            out.append("&-" if ch == "&" else ch)
        else:
            buf.append(ch)
    flush()
    return "".join(out)


def _tokens(s: str) -> list[str]:
    """Argomenti di un comando: stringhe tra virgolette, gruppi tra
    parentesi (interi), atomi."""
    out, i = [], 0
    while i < len(s):
        c = s[i]
        if c == " ":
            i += 1
        elif c == '"':
            j, buf = i + 1, []
            while s[j] != '"':
                if s[j] == "\\":
                    j += 1
                buf.append(s[j])
                j += 1
            out.append("".join(buf))
            i = j + 1
        elif c == "(":
            depth, j = 0, i
            while True:
                depth += s[j] == "("
                depth -= s[j] == ")"
                if depth == 0:
                    break
                j += 1
            out.append(s[i:j + 1])
            i = j + 1
        else:
            j = s.find(" ", i)
            j = len(s) if j < 0 else j
            out.append(s[i:j])
            i = j
    return out


class FakeImap:
    USER = "utente@example.com"
    PASSWORD = "password-di-prova"

    def __init__(self, gmail: bool = True, all_name: str = "[Gmail]/Tutti i messaggi",
                 utf8: bool = True, drafts: str | None = "[Gmail]/Bozze",
                 drafts_attr: bool = True):
        self.gmail = gmail
        self.utf8 = utf8
        self.all_name = all_name
        self.folders: list[str] = ["INBOX"]
        # cartella Bozze (0.8): con l'attributo \\Drafts o solo per nome;
        # None = nessuna. Le bozze salvate con APPEND finiscono in `appended`
        self.drafts = drafts
        self.drafts_attr = drafts_attr
        self.appended: list[tuple[str, str, bytes]] = []   # cartella, flag, messaggio
        self.messages: list[Msg] = []
        self.commands: list[str] = []
        self._next_uid: dict[str, int] = {}
        self._srv = socket.socket()
        self._srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._srv.bind(("127.0.0.1", 0))
        self._srv.listen(5)
        self.port = self._srv.getsockname()[1]
        self.connections = 0
        self.validity = 7           # None: il server non dice UIDVALIDITY
        self.refuse_fetch = False   # True: ogni UID FETCH riceve NO, come un server che lo rifiuta
        threading.Thread(target=self._accept, daemon=True).start()

    # ------------------------------------------------------------ dati

    text_first = False

    def add(self, raw: bytes, folder: str = "INBOX", seen: bool = False,
            labels: list[str] | None = None) -> Msg:
        if folder not in self.folders:
            self.folders.append(folder)
        # come in Gmail ogni cartella ha i suoi uid; la cartella con \All ne
        # ha altri ancora (partono da 1001 per non coincidere mai)
        uid = self._next_uid.get(folder, 1)
        self._next_uid[folder] = uid + 1
        m = Msg(uid, raw, folder, {"\\Seen"} if seen else set(), labels or [],
                all_uid=1000 + len(self.messages) + 1)
        self.messages.append(m)
        return m

    def in_folder(self, folder: str) -> list[tuple[int, Msg]]:
        """(uid in quella cartella, messaggio)."""
        if self.gmail and folder == self.all_name:
            return [(m.all_uid, m) for m in self.messages]
        return [(m.uid, m) for m in self.messages if m.folder == folder]

    def written(self) -> list[str]:
        """Comandi che avrebbero cambiato la casella."""
        return [c for c in self.commands
                if c.split()[0] in WRITE_COMMANDS or c.startswith("SELECT")
                or (c.startswith("UID ") and c.split()[1] in WRITE_COMMANDS)
                or ("FETCH" in c and re.search(r"BODY\[|RFC822(?![.]SIZE)", c))]

    # ------------------------------------------------------------ rete

    def _accept(self):
        while True:
            try:
                conn, _ = self._srv.accept()
            except OSError:
                return
            self.connections += 1
            threading.Thread(target=self._serve, args=(conn,), daemon=True).start()

    def close(self):
        self._srv.close()

    def _serve(self, conn):
        f = conn.makefile("rwb")
        state = {"folder": None, "utf8": False, "auth": False}

        def send(line):
            f.write(line if isinstance(line, bytes) else line.encode())
            f.write(b"\r\n")

        send("* OK finto IMAP pronto")
        f.flush()
        try:
            while True:
                line = f.readline()
                if not line:
                    return
                text = line.rstrip(b"\r\n").decode("utf-8", "replace")
                tag, _, rest = text.partition(" ")
                cmd, _, args = rest.partition(" ")
                cmd = cmd.upper()
                self.commands.append(f"{cmd} {args}".strip() if cmd != "LOGIN" else "LOGIN ***")
                # literal semplice «{N}» o, con UTF8=ACCEPT, «UTF8 (~{N}» + «)»
                lit = re.search(r"(?:UTF8 \(~)?\{(\d+)\}$", text)
                if cmd == "APPEND" and lit:
                    send("+ pronto")
                    f.flush()
                    data = f.read(int(lit.group(1)))
                    f.readline()                    # CRLF dopo il literal
                    send(self._append(tag, re.sub(r"\s*(?:UTF8 \(~)?\{\d+\}$", "", args), data))
                    f.flush()
                    continue
                if not self._handle(tag, cmd, args, state, send):
                    f.flush()
                    return
                f.flush()
        except (OSError, ValueError):
            return
        finally:
            try:
                conn.close()
            except OSError:
                pass

    def _append(self, tag, args, data: bytes) -> str:
        toks = _tokens(args)
        folder = toks[0] if toks else ""
        if not self.utf8:   # nome in UTF-7 modificato, come in EXAMINE
            folder = re.sub(r"&([A-Za-z0-9+,]*)-", lambda m: "&" if not m.group(1) else
                            base64.b64decode(m.group(1).replace(",", "/") + "=" * (-len(m.group(1)) % 4))
                            .decode("utf-16-be"), folder)
        flags = next((t for t in toks if t.startswith("(")), "")
        if folder not in self.folders and folder != self.drafts:
            return f"{tag} NO [TRYCREATE] Unknown mailbox"
        self.appended.append((folder, flags, data))
        if folder not in self.folders:
            self.folders.append(folder)
        m = self.add(data, folder)
        m.flags.update(f for f in flags.strip("()").split() if f)
        return f"{tag} OK [APPENDUID 1 {m.uid}] done"

    def _caps(self) -> str:
        caps = "IMAP4rev1 UIDPLUS ENABLE" + (" UTF8=ACCEPT" if self.utf8 else "")
        return caps + (" X-GM-EXT-1" if self.gmail else "")

    def _name(self, folder: str, state) -> str:
        return folder if state["utf8"] else utf7(folder)

    def _handle(self, tag, cmd, args, state, send) -> bool:
        if cmd == "CAPABILITY":
            send(f"* CAPABILITY {self._caps()}")
        elif cmd == "LOGIN":
            user, pw = _tokens(args)[:2]
            if (user, pw) != (self.USER, self.PASSWORD):
                send(f"{tag} NO [AUTHENTICATIONFAILED] Invalid credentials")
                return True
            state["auth"] = True
        elif cmd == "ENABLE":
            state["utf8"] = "UTF8=ACCEPT" in args.upper()
            send("* ENABLED UTF8=ACCEPT" if state["utf8"] else "* ENABLED")
        elif cmd == "LIST":
            send('* LIST (\\HasNoChildren) "/" "INBOX"')
            for name in self.folders[1:]:
                if name != self.drafts:
                    send(f'* LIST (\\HasNoChildren) "/" "{self._name(name, state)}"')
            if self.drafts:
                attr = "\\Drafts \\HasNoChildren" if self.drafts_attr else "\\HasNoChildren"
                send(f'* LIST ({attr}) "/" "{self._name(self.drafts, state)}"')
            if self.gmail:
                send('* LIST (\\Noselect \\HasChildren) "/" "[Gmail]"')
                send(f'* LIST (\\All \\HasNoChildren) "/" "{self._name(self.all_name, state)}"')
        elif cmd in ("EXAMINE", "SELECT"):
            name = _tokens(args)[0]
            if not state["utf8"]:
                name = re.sub(r"&([A-Za-z0-9+,]*)-", lambda m: "&" if not m.group(1) else
                              base64.b64decode(m.group(1).replace(",", "/") + "=" * (-len(m.group(1)) % 4))
                              .decode("utf-16-be"), name)
            if name not in self.folders and not (self.gmail and name == self.all_name):
                send(f"{tag} NO [NONEXISTENT] Unknown mailbox")
                return True
            state["folder"] = name
            send(f"* {len(self.in_folder(name))} EXISTS")
            if self.validity:
                send(f"* OK [UIDVALIDITY {self.validity}] UIDs valid")
            send(f"{tag} OK [{'READ-ONLY' if cmd == 'EXAMINE' else 'READ-WRITE'}] done")
            return True
        elif cmd == "UID":
            sub, _, rest = args.partition(" ")
            sub = sub.upper()
            msgs = self.in_folder(state["folder"] or "INBOX")
            if sub == "SEARCH":
                found = self._search([m for _u, m in msgs], _tokens(rest))
                send("* SEARCH " + " ".join(str(u) for u, m in msgs if m in found))
            elif sub == "FETCH" and self.refuse_fetch:
                send(f"{tag} NO [UNAVAILABLE] Fetch refused")
                return True
            elif sub == "FETCH":
                uid_set, items = rest.split(" ", 1)
                wanted = {int(u) for u in uid_set.split(",")}
                for n, (u, m) in enumerate(msgs, 1):
                    if u in wanted:
                        self._fetch(n, u, m, items.upper(), send)
            elif sub in WRITE_COMMANDS:
                if sub == "STORE":
                    wanted = {int(u) for u in rest.split(" ", 1)[0].split(",") if u.isdigit()}
                    for u, m in msgs:
                        if u in wanted and "\\Seen" in rest:
                            m.flags.add("\\Seen")
        elif cmd in WRITE_COMMANDS:
            pass
        elif cmd == "LOGOUT":
            send("* BYE")
            send(f"{tag} OK bye")
            return False
        send(f"{tag} OK done")
        return True

    @staticmethod
    def _day(val: str) -> dt.date:
        """01-Dec-2026 senza %b: dipende dal locale del processo, e un altro
        test può averlo messo in italiano («dic»)."""
        d, mon, y = val.split("-")
        months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
        return dt.date(int(y), months.index(mon.title()) + 1, int(d))

    def _search(self, msgs, toks) -> list[Msg]:
        out = list(msgs)
        i = 0
        while i < len(toks):
            key = toks[i].upper()
            val = toks[i + 1] if i + 1 < len(toks) else ""
            if key == "ALL":
                i += 1
                continue
            if key == "UNSEEN":
                out = [m for m in out if "\\Seen" not in m.flags]
                i += 1
                continue
            if key == "SINCE":
                d = self._day(val)
                out = [m for m in out if m.day >= d]
            elif key == "BEFORE":
                d = self._day(val)
                out = [m for m in out if m.day < d]
            elif key == "FROM":
                out = [m for m in out if val.lower() in str(m.parsed["From"]).lower()]
            elif key == "TEXT":
                out = [m for m in out if val.lower() in m.raw.decode("utf-8", "replace").lower()]
            elif key == "X-GM-RAW":
                # basta per i test: parole in OR, from:xxx, is:unread, is:read
                alts = [a.strip() for a in val.split(" OR ")]

                def hit(m, a):
                    body = (str(m.parsed["Subject"]) + " " + str(m.parsed["From"]) + " "
                            + m.raw.decode("utf-8", "replace")).lower()
                    for w in a.lower().split():
                        if w == "is:unread":
                            ok = "\\Seen" not in m.flags
                        elif w == "is:read":
                            ok = "\\Seen" in m.flags
                        elif w.startswith("from:"):
                            ok = w[5:] in str(m.parsed["From"]).lower()
                        else:
                            ok = w.strip('"') in body
                        if not ok:
                            return False
                    return True
                out = [m for m in out if any(hit(m, a) for a in alts)]
            i += 2
        return out

    def _fetch(self, n, uid, m, items, send):
        parts = [f"UID {uid}"]
        if "RFC822.SIZE" in items:
            parts.append(f"RFC822.SIZE {len(m.raw)}")
        if "FLAGS" in items:
            parts.append(f"FLAGS ({' '.join(sorted(m.flags))})")
        if "X-GM-LABELS" in items and self.gmail:
            parts.append("X-GM-LABELS (" + " ".join(f'"{lab}"' for lab in m.labels) + ")")
        literals = []
        if "BODY.PEEK[HEADER]" in items:
            head, _, _ = m.raw.partition(b"\n\n")
            literals.append(("BODY[HEADER]", head + b"\n\n"))
        if "BODY.PEEK[HEADER.FIELDS" in items:
            head, _, _ = m.raw.partition(b"\n\n")
            literals.append(("BODY[HEADER.FIELDS (FROM SUBJECT DATE)]", head + b"\n\n"))
        if "BODY.PEEK[TEXT]" in items:
            _, _, body = m.raw.partition(b"\n\n")
            lim = re.search(r"BODY\.PEEK\[TEXT\]<0\.(\d+)>", items)
            body = body[:int(lim.group(1))] if lim else body
            literals.append(("BODY[TEXT]<0>" if lim else "BODY[TEXT]", body))
        if self.text_first:          # l'ordine dei pezzi lo decide il server
            literals.reverse()
        if "BODY.PEEK[]" in items:
            literals.append(("BODY[]", m.raw))
        elif re.search(r"(?<!PEEK)BODY\[\]|RFC822(?![.]SIZE)", items):
            m.flags.add("\\Seen")
            literals.append(("BODY[]", m.raw))
        blob = f"* {n} FETCH ({' '.join(parts)}".encode()
        for name, data in literals:
            # literal: {n} a fine riga, poi i byte, poi il resto della risposta
            blob += f" {name} {{{len(data)}}}\r\n".encode() + data
        send(blob + b")")
