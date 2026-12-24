"""Finto server CalDAV per i test offline del calendario (HTTP su 127.0.0.1).

Imita quel che serve a `olladesk.calendar_dav`: PROPFIND di scoperta, REPORT
calendar-query, PUT con If-None-Match. Si comporta come Nextcloud con il solo
nome del server: 401 su «/» e rinvio da /.well-known/caldav.

Registra ogni richiesta in `requests` e applica anche quelle che modificano o
cancellano (PUT su un file esistente, DELETE), così un test vede se il client
ne manda una. Il REPORT restituisce tutti gli eventi senza filtrarli né
espanderli: il client deve cavarsela da solo.
"""
from __future__ import annotations

import base64
import hashlib
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote
from xml.sax.saxutils import escape

USER, PASSWORD = "anna", "app-pw"
HOME = "/remote.php/dav/calendars/anna/"


def ics(*body: str) -> str:
    return "\r\n".join(["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:test", *body, "END:VCALENDAR", ""])


def vevent(uid: str, *props: str) -> list[str]:
    return ["BEGIN:VEVENT", f"UID:{uid}", "DTSTAMP:20260101T000000Z", *props, "END:VEVENT"]


def etag(text: str) -> str:
    return '"' + hashlib.md5(text.encode()).hexdigest() + '"'


class FakeCalDav:
    def __init__(self):
        self.requests: list[tuple[str, str, dict]] = []
        self.files: dict[str, str] = {}
        self.redirect = "/remote.php/dav/"      # dove manda /.well-known/caldav
        self.refuse_expand = False
        self.put_status = 0                     # diverso da 0: risposta forzata al PUT
        self.drop_delete = False                # cancella e chiude senza rispondere
        self.delete_status = 0
        self.drop_put = False                   # salva e chiude senza rispondere
        self.etag = etag                        # versione dichiarata di un file
        self.body = b""                         # risposta forzata al REPORT
        self.privileges = "<d:privilege><d:read/></d:privilege><d:privilege><d:write/></d:privilege>"
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _any(self):
                fake._handle(self)
            do_GET = do_PROPFIND = do_REPORT = do_PUT = do_DELETE = do_POST = _any
            do_PROPPATCH = do_MOVE = do_COPY = do_MKCALENDAR = _any

        self._srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._srv.daemon_threads = True
        self.port = self._srv.server_address[1]
        self.url = f"http://127.0.0.1:{self.port}/"
        threading.Thread(target=self._srv.serve_forever, args=(0.05,), daemon=True).start()

    def close(self):
        self._srv.shutdown()
        self._srv.server_close()

    def methods(self) -> list[str]:
        return [m for m, *_ in self.requests]

    def _handle(self, h):
        body = h.rfile.read(int(h.headers.get("Content-Length") or 0)).decode()
        self.requests.append((h.command, h.path, {**h.headers, "body": body}))

        def send(status: int, data: str | bytes = "", **headers):
            data = data.encode() if isinstance(data, str) else data
            h.send_response(status)
            for k, v in headers.items():
                h.send_header(k, v)
            h.send_header("Content-Length", str(len(data)))
            h.end_headers()
            h.wfile.write(data)

        def multi(*responses: str):
            send(207, '<?xml version="1.0"?><d:multistatus xmlns:d="DAV:" '
                      'xmlns:c="urn:ietf:params:xml:ns:caldav">' + "".join(responses) + "</d:multistatus>")

        def response(href: str, props: str, missing: str = ""):
            out = (f"<d:response><d:href>{href}</d:href><d:propstat><d:prop>{props}</d:prop>"
                   "<d:status>HTTP/1.1 200 OK</d:status></d:propstat>")
            if missing:
                out += (f"<d:propstat><d:prop>{missing}</d:prop>"
                        "<d:status>HTTP/1.1 404 Not Found</d:status></d:propstat>")
            return out + "</d:response>"

        if h.path == "/.well-known/caldav":
            return send(301, Location=self.redirect)
        want = "Basic " + base64.b64encode(f"{USER}:{PASSWORD}".encode()).decode()
        if h.headers.get("Authorization") != want or h.path == "/":
            return send(401, "<s:message>password sbagliata: app-pw</s:message>")
        if h.command == "PROPFIND" and "current-user-principal" in body:
            return multi(response(h.path, "<d:current-user-principal><d:href>/remote.php/dav/principals/anna/"
                                          "</d:href></d:current-user-principal>"))
        if h.command == "PROPFIND" and "calendar-home-set" in body:
            return multi(response(h.path, f"<c:calendar-home-set><d:href>{HOME}</d:href></c:calendar-home-set>"))
        if h.command == "PROPFIND":
            cal = "<d:resourcetype><d:collection/><c:calendar/></d:resourcetype>"
            events = '<c:supported-calendar-component-set><c:comp name="VEVENT"/></c:supported-calendar-component-set>'
            todo = events.replace("VEVENT", "VTODO")
            rights = f"<d:current-user-privilege-set>{self.privileges}</d:current-user-privilege-set>"
            only_read = "<d:current-user-privilege-set><d:privilege><d:read/></d:privilege></d:current-user-privilege-set>"
            return multi(
                response(HOME, "<d:resourcetype><d:collection/></d:resourcetype>"),
                response(HOME + "personale/", cal + events + rights + "<d:displayname>Città\u202e e\n casa</d:displayname>"),
                response(HOME + "festivi/", cal + events + only_read, "<d:displayname/>"),
                # niente permessi né componenti dichiarati: non è «sola lettura»
                response(HOME + "semplice/", cal + "<d:displayname>Semplice</d:displayname>",
                         "<d:current-user-privilege-set/><c:supported-calendar-component-set/>"),
                response(HOME + "attivita/", cal + todo + rights + "<d:displayname>Attività</d:displayname>"))
        if h.command == "REPORT":
            if self.refuse_expand and "expand" in body:
                return send(400)
            if self.body:
                return send(207, self.body)
            wanted = re.findall(r"<d:href>([^<]*)</d:href>", body) if "multiget" in body else None
            return multi(*(response(p, f"<d:getetag>{self.etag(t)}</d:getetag><c:calendar-data>{escape(t)}</c:calendar-data>")
                           for p, t in list(self.files.items()) if p.startswith(h.path)
                           and (wanted is None or p in map(unquote, wanted))))
        if h.command == "PUT":
            if self.put_status:
                return send(self.put_status)
            if h.path in self.files and h.headers.get("If-None-Match") == "*":
                return send(412)
            self.files[h.path] = body
            if self.drop_put:
                h.close_connection = True
                return None
            return send(201)
        if h.command == "DELETE":
            if self.delete_status:
                return send(self.delete_status, Location=HOME)
            path = unquote(h.path)
            if path not in self.files:
                return send(404)
            if h.headers.get("If-Match") not in (None, etag(self.files[path])):
                return send(412)
            del self.files[path]
            if self.drop_delete:
                h.close_connection = True
                return None
            return send(204)
        return send(405)
