"""Kleine Nachbildung der GitHub-API für Tests. Start: fake_github.py PORT [DOKU-ORDNER]"""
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
            if self.headers.get("Authorization") != "Bearer geheim":
                return self.antwort({"message": "Bad credentials"}, 401)

            def seite(liste):
                p, pp = int(q["page"][0]), int(q["per_page"][0])
                self.antwort(liste[(p - 1) * pp:p * pp])

            if pfad == "":
                return self.antwort({"private": c.privat, "has_issues": True, "default_branch": "main"})
            if pfad == "/git/trees/main":
                if c.dateien is None:
                    return self.antwort({"message": "Resource not accessible"}, 403)
                if not c.dateien:
                    return self.antwort({"message": "Git Repository is empty."}, 409)
                return self.antwort({"truncated": False, "tree": [
                    {"path": p, "type": "blob", "sha": str(n)} for n, p in enumerate(c.dateien)]})
            if pfad.startswith("/git/blobs/"):
                text = list(c.dateien.values())[int(pfad.rsplit("/", 1)[1])]
                return self.antwort({"content": base64.encodebytes(text.encode()).decode()})
            if pfad == "/issues/comments":
                return seite([k for liste in c.comments.values() for k in liste])
            if pfad == "/labels":
                if m == "GET":
                    return seite(c.labels)
                c.labels.append(d)
                return self.antwort(d, 201)
            if pfad == "/issues":
                if m == "GET":
                    return seite(list(c.issues.values())[::-1])
                nr = len(c.issues) + 1
                namen = d["labels"] if c.labels_erlaubt else []
                c.issues[nr] = {
                    "number": nr, "title": d["title"], "body": d["body"], "state": "open",
                    "labels": [{"name": x} for x in namen], "created_at": ZEIT, "updated_at": ZEIT,
                    "html_url": f"https://github.com/test/doku/issues/{nr}"}
                c.comments[nr] = []
                return self.antwort(c.issues[nr], 201)
            t = re.fullmatch(r"/issues/(\d+)(/comments)?", pfad)
            nr = int(t[1]) if t else 0
            if nr not in c.issues:
                return self.antwort({"message": "Not Found"}, 404)
            if t[2]:
                if m == "GET":
                    return seite(c.comments[nr])
                k = {"body": d["body"], "user": {"login": "test"}, "created_at": ZEIT,
                     "issue_url": f"https://api.github.com/repos/test/doku/issues/{nr}"}
                c.comments[nr].append(k)
                c.issues[nr]["comments"] = len(c.comments[nr])
                return self.antwort(k, 201)
            if m == "PATCH":
                if "labels" in d:
                    if c.labels_erlaubt:
                        c.issues[nr]["labels"] = [{"name": x} for x in d.pop("labels")]
                    else:
                        d.pop("labels")
                c.issues[nr].update(d)
            self.antwort(c.issues[nr])

        do_GET = do_POST = do_PATCH = behandle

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
