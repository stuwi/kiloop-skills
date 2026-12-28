"""Kleine Nachbildung der APIs von GitHub und Forgejo für Tests.

Start: fake_git.py PORT [DOKU-ORDNER]
"""
import base64
import json
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ZEIT = "2026-12-28T08:00:00Z"


def neuer_server(port=0):
    class H(BaseHTTPRequestHandler):
        labels, issues, comments = [], {}, {}
        privat, labels_erlaubt = True, True
        forgejo = False  # Labels nur mit Nummer, eigene Adresse dafür, kurze Seiten
        dateien = {}  # Pfad -> Text; None: Token ohne Leserecht auf Dateien

        def log_message(self, *a):
            pass

        def antwort(self, daten, code=200):
            inhalt = json.dumps(daten).encode()
            self.send_response(code)
            self.send_header("Content-Length", str(len(inhalt)))
            self.end_headers()
            self.wfile.write(inhalt)

        def behandle(self):
            c, m = type(self), self.command
            url = urlparse(self.path)
            q = parse_qs(url.query)
            pfad = re.sub(r"^/repos/[^/]+/[^/]+", "", url.path)
            n = int(self.headers.get("Content-Length") or 0)
            d = json.loads(self.rfile.read(n)) if n else {}
            if self.headers.get("Authorization") != "token geheim":
                return self.antwort({"message": "Bad credentials"}, 401)

            def seite(liste):
                p = int(q["page"][0])
                pp = min(30, int(q["limit"][0])) if c.forgejo else int(q["per_page"][0])
                self.antwort(liste[(p - 1) * pp:p * pp])

            def zu_labels(werte):
                """GitHub nimmt Namen, Forgejo beim Anlegen nur Nummern."""
                if not c.labels_erlaubt:
                    return []
                feld = "id" if c.forgejo else "name"
                return [x for w in werte for x in c.labels if x[feld] == w]

            if pfad == "":
                return self.antwort({"private": c.privat, "has_issues": True, "default_branch": "main"})
            if pfad == "/git/trees/main":
                if c.dateien is None:
                    return self.antwort({"message": "Resource not accessible"}, 403)
                if not c.dateien:
                    return self.antwort({"message": "Git Repository is empty."}, 409)
                baum = [{"path": p, "type": "blob", "sha": str(n)} for n, p in enumerate(c.dateien)]
                ab = (int(q["page"][0]) - 1) * 2 if c.forgejo else 0
                bis = ab + 2 if c.forgejo else len(baum)
                return self.antwort({"truncated": bis < len(baum), "tree": baum[ab:bis]})
            if pfad.startswith("/git/blobs/"):
                text = list(c.dateien.values())[int(pfad.rsplit("/", 1)[1])]
                return self.antwort({"content": base64.encodebytes(text.encode()).decode()})
            if pfad == "/issues/comments":
                return seite([k for liste in c.comments.values() for k in liste])
            if pfad == "/labels":
                if m == "GET":
                    return seite(c.labels)
                d["id"] = len(c.labels) + 1
                c.labels.append(d)
                return self.antwort(d, 201)
            if pfad == "/issues":
                if m == "GET":
                    return seite(list(c.issues.values())[::-1])
                nr = len(c.issues) + 1
                c.issues[nr] = {
                    "id": nr + 1000, "number": nr, "title": d["title"], "body": d["body"], "state": "open",
                    "labels": zu_labels(d["labels"]), "created_at": ZEIT, "updated_at": ZEIT,
                    "html_url": f"https://github.com/test/doku/issues/{nr}"}
                c.comments[nr] = []
                return self.antwort(c.issues[nr], 201)
            t = re.fullmatch(r"/issues/(\d+)(/comments|/labels)?", pfad)
            nr = int(t[1]) if t else 0
            if nr not in c.issues:
                return self.antwort({"message": "Not Found"}, 404)
            if t[2] == "/labels" and c.forgejo and m == "PUT":
                if c.labels_erlaubt:
                    c.issues[nr]["labels"] = zu_labels(d["labels"])
                return self.antwort(c.issues[nr]["labels"])
            if t[2] == "/comments":
                if m == "GET":  # Forgejo liefert hier immer alles, auch auf Seite 2.
                    return self.antwort(c.comments[nr]) if c.forgejo else seite(c.comments[nr])
                k = {"id": sum(map(len, c.comments.values())) + 1, "body": d["body"], "user": {"login": "test"}, "created_at": ZEIT,
                     "issue_url": f"https://api.github.com/repos/test/doku/issues/{nr}"}
                c.comments[nr].append(k)
                c.issues[nr]["comments"] = len(c.comments[nr])
                return self.antwort(k, 201)
            if m == "PATCH":
                labels = d.pop("labels", None)
                if labels is not None and not c.forgejo and c.labels_erlaubt:
                    c.issues[nr]["labels"] = zu_labels(labels)
                c.issues[nr].update(d)
            self.antwort(c.issues[nr])

        do_GET = do_POST = do_PATCH = do_PUT = behandle

    s = ThreadingHTTPServer(("127.0.0.1", port), H)
    s.daten = H
    return s


if __name__ == "__main__":
    server = neuer_server(int(sys.argv[1]))
    if len(sys.argv) > 2:
        ordner = Path(sys.argv[2])
        server.daten.dateien = {str(p.relative_to(ordner)): p.read_text(encoding="utf-8")
                                for p in sorted(ordner.rglob("*")) if p.is_file()}
    server.serve_forever()
