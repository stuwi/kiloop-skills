"""Kleine Nachbildung der GitHub-API für Tests. Start: fake_github.py PORT"""
import json
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

ZEIT = "2026-12-28T08:00:00Z"


def neuer_server(port=0):
    class H(BaseHTTPRequestHandler):
        labels, issues, comments = [], {}, {}
        privat, labels_erlaubt = True, True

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
                return self.antwort({"private": c.privat, "has_issues": True})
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
                k = {"body": d["body"], "user": {"login": "test"}, "created_at": ZEIT}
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
    neuer_server(int(sys.argv[1])).serve_forever()
