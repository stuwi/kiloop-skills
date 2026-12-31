"""Kleine Nachbildung der APIs von GitHub und Forgejo für Tests.

Start: fake_git.py PORT [DOKU-ORDNER]
"""
import base64
import hashlib
import json
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ZEIT = "2026-12-28T08:00:00Z"


def sha(text):
    return hashlib.sha1(text.encode()).hexdigest()


def neuer_server(port=0):
    class H(BaseHTTPRequestHandler):
        labels, issues, comments = [], {}, {}
        privat, labels_erlaubt = True, True
        forgejo = False  # Labels nur mit Nummer, eigene Adresse dafür, kurze Seiten
        dateien = {}  # Pfad -> Text; None: Token ohne Leserecht auf Dateien
        commits = {}  # Nummer -> alle Dateien in diesem Stand
        meldungen = []
        dazwischen = None  # Wird einmal vor dem nächsten Speichern aufgerufen: jemand kommt zuvor
        schreiben_erlaubt = True
        nur_changes = False  # Token darf nur openspec/changes/ und den Zähler ändern

        @classmethod
        def stand(c):
            """Nummer des heutigen Standes."""
            nr = sha(json.dumps(c.dateien, sort_keys=True))
            c.commits[nr] = dict(c.dateien)
            return nr

        @classmethod
        def stoere(c):
            if c.dazwischen:
                stoerung, c.dazwischen = c.dazwischen, None
                stoerung()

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
            if c.dateien is None and pfad.startswith(("/git/", "/contents", "/branches/")):
                return self.antwort({"message": "Resource not accessible"}, 403)
            if m != "GET" and not c.schreiben_erlaubt and pfad.startswith(("/git/", "/contents")):
                return self.antwort({"message": "Resource not accessible"}, 403)
            if c.nur_changes and m != "GET" and any(
                    not x["path"].startswith(("openspec/changes/", "openspec/nummer.txt"))
                    for x in d.get("files", []) + (d["tree"] if isinstance(d.get("tree"), list) else [])):
                return self.antwort({"message": "branch is protected"}, 403)
            if pfad == "/branches/main":
                nr = c.stand()
                return self.antwort({"commit": {"id": nr} if c.forgejo else
                                     {"sha": nr, "commit": {"tree": {"sha": "baum-" + nr}}}})
            if pfad.startswith("/contents/") and m == "GET":
                da = pfad.removeprefix("/contents/") in c.dateien
                return self.antwort({"type": "file"} if da else {"message": "Not Found"}, 200 if da else 404)
            if pfad.startswith("/git/trees/"):
                if not c.dateien:
                    return self.antwort({"message": "Git Repository is empty."}, 409)
                nr = pfad.removeprefix("/git/trees/")
                dateien = c.dateien if nr == "main" else c.commits.get(nr)
                if dateien is None:
                    return self.antwort({"message": "Not Found"}, 404)
                baum = [{"path": p, "type": "blob", "sha": sha(t)} for p, t in dateien.items()]
                # So wenige pro Seite, dass Forgejo in den Tests immer mehrere Seiten hat.
                ab = (int(q["page"][0]) - 1) * 5 if c.forgejo else 0
                bis = ab + 5 if c.forgejo else len(baum)
                return self.antwort({"truncated": bis < len(baum), "tree": baum[ab:bis]})
            if pfad.startswith("/git/blobs/"):
                nr = pfad.rsplit("/", 1)[1]
                text = next(t for d in [c.dateien, *c.commits.values()] for t in d.values() if sha(t) == nr)
                return self.antwort({"content": base64.encodebytes(text.encode()).decode()})
            # GitHub: Baum, Commit und Verweis einzeln
            if pfad == "/git/trees" and not c.forgejo:
                neu = dict(c.commits[d["base_tree"].removeprefix("baum-")])
                for x in d["tree"]:
                    if x.get("sha", "") is None:
                        del neu[x["path"]]
                    else:
                        neu[x["path"]] = x["content"]
                nr = sha(json.dumps(neu, sort_keys=True))
                c.commits[nr] = neu
                return self.antwort({"sha": "baum-" + nr}, 201)
            if pfad == "/git/commits" and not c.forgejo:
                c.eltern = {d["tree"].removeprefix("baum-"): (d["parents"][0], d["message"])}
                return self.antwort({"sha": d["tree"].removeprefix("baum-")}, 201)
            if pfad == "/git/refs/heads/main" and not c.forgejo:
                c.stoere()
                eltern, meldung = c.eltern[d["sha"]]
                if d["force"] or eltern != c.stand():
                    return self.antwort({"message": "Update is not a fast forward"}, 422)
                c.dateien = dict(c.commits[d["sha"]])
                c.meldungen = [*c.meldungen, meldung]
                return self.antwort({"object": {"sha": d["sha"]}})
            # Forgejo: alles in einem Aufruf, jede Datei mit der Nummer ihres alten Inhalts
            if pfad == "/contents" and m == "POST" and c.forgejo:
                vorher = c.stand()
                c.stoere()
                if c.stand() != vorher:  # So meldet es ein echter Server, nicht etwa mit 409.
                    return self.antwort({"message": "cannot lock ref 'refs/heads/main'"}, 403)
                neu = dict(c.dateien)
                for x in d["files"]:
                    da = x["path"] in neu
                    if (x["operation"] == "create") == da:
                        return self.antwort({"message": "repository file"}, 422)
                    if da and x["sha"] != sha(neu[x["path"]]):
                        return self.antwort({"message": "sha does not match"}, 409)
                    if x["operation"] == "delete":
                        del neu[x["path"]]
                    else:
                        neu[x["path"]] = base64.b64decode(x["content"]).decode()
                c.dateien, c.meldungen = neu, [*c.meldungen, d["message"]]
                return self.antwort({"commit": {}}, 201)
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
