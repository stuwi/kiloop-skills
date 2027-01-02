"""Kleine Nachbildung der Schnittstelle von Dialektor für Tests. Alle Namen und Texte sind erfunden."""
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

LESEN, SCHREIBEN = "dialektor_ro_erfunden", "dialektor_rw_erfunden"
FELDER = {"title", "date", "room_id", "participants", "context", "reference"}


def neuer_server():
    class H(BaseHTTPRequestHandler):
        art = "team"
        zimmer = [{"id": 2, "name": "Aula"}]
        sitzungen = []  # die neuste zuletzt
        teile = ["[00:00] Anna: Hallo.\n"]
        version = "v1"
        alle_namen = True
        aufrufe = []
        vorher = []  # Je Aufruf einmal: (Inhalt, Status, Kopf) oder eine Funktion, die den Stand ändert

        def log_message(self, *a):
            pass

        def antwort(self, daten, status=200, kopf=None):
            inhalt = daten.encode() if isinstance(daten, str) else json.dumps(daten).encode()
            self.send_response(status)
            for k, v in {"Content-Length": str(len(inhalt)), **(kopf or {})}.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(inhalt)

        def fehler(self, status, code, **mehr):
            self.antwort({"detail": "Satz von Dialektor", "code": code, **mehr}, status)

        @classmethod
        def neue(c, **felder):
            nr = len(c.sitzungen) + 17
            s = {"id": f"team-3-{nr}-abc", "title": "Besprechung", "date": "2027-01-02",
                 "room": c.zimmer[0] if c.zimmer else None, "reference": None, "state": "waiting_for_recording",
                 "reason": None, "next_step": "Satz zum nächsten Schritt", "released_at": None,
                 "record_url": f"https://dialektor.example/aufnehmen/{nr}?kontext=3",
                 "session_url": f"https://dialektor.example/#/sitzungen/{nr}?kontext=3", "neues_feld": 1, **felder}
            c.sitzungen = [*c.sitzungen, s]
            return s

        def behandle(self):
            c, url = type(self), urlparse(self.path)
            q = {k: v[0] for k, v in parse_qs(url.query).items()}
            daten = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or "{}")
            c.aufrufe = [*c.aufrufe, (self.command, self.path, daten)]
            if c.vorher:
                schritt, c.vorher = c.vorher[0], c.vorher[1:]
                if not callable(schritt):
                    return self.antwort(*schritt)
                schritt()
            schluessel = self.headers.get("Authorization", "").removeprefix("Bearer ")
            if schluessel not in (LESEN, SCHREIBEN):
                return self.fehler(401, "zugangsschluessel_ungueltig")
            pfad = url.path.removeprefix("/api/extern/v1")
            if pfad == "/access":
                return self.antwort({"name": "Vorstand", "kind": c.art, "permission": "read" if schluessel == LESEN else "write"})
            if pfad == "/rooms":
                return self.antwort({"rooms": c.zimmer})
            if pfad == "/sessions" and self.command == "POST":
                if schluessel == LESEN:
                    return self.fehler(403, "zugangsschluessel_nur_lesen")
                if set(daten) - FELDER:
                    return self.fehler(422, "angaben_ungueltig", fields={"x": "unbekannt"})
                for s in c.sitzungen:
                    if s["reference"] == daten.get("reference"):
                        return self.antwort({**s, "created": False})
                raum = next((z for z in c.zimmer if z["id"] == daten.get("room_id")), None)
                if c.art == "team" and not raum:
                    return self.fehler(422, "zimmer_erforderlich", rooms=c.zimmer)
                s = c.neue(title=daten["title"], date=daten["date"], reference=daten["reference"], room=raum)
                return self.antwort({**s, "created": True}, 201)
            if pfad == "/sessions":  # Zwei pro Seite, damit es in den Tests immer mehrere gibt.
                ab, liste = int(q.get("cursor", 0)), c.sitzungen[::-1]
                weiter = str(ab + 2) if ab + 2 < len(liste) else None
                return self.antwort({"sessions": liste[ab:ab + 2], "next_cursor": weiter})
            t = re.fullmatch(r"/sessions/([^/]+)(/transcript)?", pfad)
            s = next((s for s in c.sitzungen if t and s["id"] == t[1]), None)
            if not s:
                return self.fehler(404, "sitzung_nicht_gefunden" if t else "adresse_unbekannt")
            if not t[2]:
                return self.antwort(s)
            if s["state"] != "released":
                return self.fehler(409, "transkript_nicht_freigegeben", **{k: s[k] for k in ("state", "reason", "next_step")})
            nr = int(q.get("part", 1))
            if nr > 1 and q.get("version") != c.version:
                return self.fehler(409, "transkript_geaendert")
            return self.antwort({
                "id": s["id"], "title": s["title"], "date": s["date"], "participants": ["Anna", "Beat"],
                "all_names_assigned": c.alle_namen, "session_url": s["session_url"], "version": c.version,
                "part": nr, "parts": len(c.teile), "has_more": nr < len(c.teile), "text": c.teile[nr - 1]})

        do_GET = do_POST = behandle

    s = ThreadingHTTPServer(("127.0.0.1", 0), H)
    s.daten = H
    return s
