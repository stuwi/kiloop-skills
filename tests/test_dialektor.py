"""Sitzungen über Dialektor, gegen eine nachgebildete Schnittstelle. Alle Gespräche sind erfunden."""
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from fake_dialektor import LESEN, SCHREIBEN, neuer_server
from fake_git import neuer_server as neues_git

SKILL = Path(__file__).parent.parent / "plugins/kiloop-kunde/skills/kiloop-anforderung-erfassen"
REF = "kiloop:git.example.ch/konto/doku:"


def weiter():
    """Platzhalter in «vorher»: Dieser Aufruf läuft normal."""


class Basis(unittest.TestCase):
    def laufe(self, server):
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server

    def setUp(self):
        self.server = self.laufe(neuer_server())
        self.d = self.server.daten
        ordner = tempfile.TemporaryDirectory()
        self.addCleanup(ordner.cleanup)
        self.tmp = Path(ordner.name)
        self.angaben = {"repo": "https://git.example.ch/Konto/doku", "token": "geheim", "dialektor_schluessel": SCHREIBEN,
                        "dialektor_adresse": f"http://127.0.0.1:{self.server.server_port}"}

    def ruf(self, *args, ok=True, skript="dialektor.py", **umgebung):
        config = self.tmp / "config.json"
        config.write_text(json.dumps(self.angaben), encoding="utf-8")
        env = {k: v for k, v in os.environ.items() if not k.startswith(("KILOOP_", "DIALEKTOR_"))}
        r = subprocess.run([sys.executable, SKILL / "scripts" / skript, "--config", config, *args],
                           capture_output=True, text=True,
                           env={**env, "NO_PROXY": "127.0.0.1", "no_proxy": "127.0.0.1", "TMPDIR": str(self.tmp), **umgebung})
        aus = r.stdout + r.stderr
        self.assertEqual(r.returncode == 0, ok, aus)
        self.assertNotIn("Traceback", aus)
        self.assertNotIn("erfunden", aus)  # Teil jedes Schlüssels
        return aus

    def starte(self, *args, **mehr):
        return self.ruf("starten", "--titel", "Besprechung", "--datum", "2027-01-02", *args, **mehr)

    def angelegt(self):
        return [d for m, _, d in self.d.aufrufe if m == "POST"]

    def ordner(self, aus):
        return Path(re.search(r"loeschen (\S+)", aus)[1])

    def text(self, aus):
        return "".join(p.read_text(encoding="utf-8") for p in sorted(self.ordner(aus).iterdir()))

    def nichts_abgelegt(self):
        self.assertEqual(list(self.tmp.glob("kiloop-sitzung-*")), [])


class Verbinden(Basis):
    def test_team_mit_schreibrecht(self):
        aus = self.ruf("pruefen")
        for teil in ("Team «Vorstand»", "starten geht", "2: Aula", "Festes Zimmer: keines"):
            self.assertIn(teil, aus)

    def test_konto_mit_leserecht(self):
        self.d.art, self.angaben["dialektor_schluessel"] = "personal", LESEN
        aus = self.ruf("pruefen")
        self.assertIn("privates Konto «Vorstand»", aus)
        self.assertIn("darf nur lesen", aus)
        self.assertNotIn("Zimmer", aus)

    def test_ohne_schluessel(self):
        del self.angaben["dialektor_schluessel"]
        self.assertIn("nicht eingerichtet", self.ruf("pruefen", ok=False))
        self.assertIn("Vorstand", self.ruf("pruefen", DIALEKTOR_SCHLUESSEL=SCHREIBEN))

    def test_schluessel_falsch_kopiert(self):
        for falsch in ("erfunden", SCHREIBEN + "\nX: 1", SCHREIBEN + " erfunden"):
            self.angaben["dialektor_schluessel"] = falsch
            self.assertIn("falsch kopiert", self.ruf("pruefen", ok=False))
        self.assertEqual(self.d.aufrufe, [])

    def test_schluessel_widerrufen(self):
        self.angaben["dialektor_schluessel"] = "dialektor_rw_alt_erfunden"
        self.assertIn("widerrufen", self.ruf("pruefen", ok=False))

    def test_adresse(self):
        for falsch in ("http://dialektor.example", "https://", "https://a:b@dialektor.example", "ftp://127.0.0.1"):
            self.angaben["dialektor_adresse"] = falsch
            self.assertIn("Adresse ist ungültig", self.ruf("pruefen", ok=False))
        sys.path.insert(0, str(SKILL / "scripts"))
        import dialektor
        config = self.tmp / "config.json"
        for angabe, basis in ((None, "https://dialektor.ch"), ("dialektor.example", "https://dialektor.example"),
                              ("https://dialektor.example/", "https://dialektor.example")):
            self.angaben["dialektor_adresse"] = angabe
            config.write_text(json.dumps(self.angaben), encoding="utf-8")
            self.assertEqual(dialektor.Dialektor(config).basis, basis + "/api/extern/v1")

    def test_in_claude_nicht_freigegeben(self):
        """So lehnt ein Proxy ab: mit eigener Antwort oder schon beim Verbinden."""
        self.d.vorher = [("Host not in allowlist", 403)]
        self.assertIn("Capabilities", self.ruf("pruefen", ok=False))

        class Nein(BaseHTTPRequestHandler):
            def do_CONNECT(self):
                self.send_error(403)

            def log_message(self, *a):
                pass
        proxy = self.laufe(ThreadingHTTPServer(("127.0.0.1", 0), Nein))
        self.angaben["dialektor_adresse"] = "https://dialektor.example"
        adresse = f"http://127.0.0.1:{proxy.server_port}"
        aus = self.ruf("pruefen", ok=False, HTTPS_PROXY=adresse, https_proxy=adresse, NO_PROXY="", no_proxy="")
        self.assertIn("Claude darf dialektor.example nicht erreichen", aus)

    def test_nicht_erreichbar(self):
        self.angaben["dialektor_adresse"] = "http://127.0.0.1:1"
        aus = self.ruf("pruefen", ok=False)
        self.assertIn("nicht erreichbar", aus)
        self.assertIn("Capabilities", aus)

    def test_zugang_gibt_es_dort_nicht(self):
        for antwort in (("<html>App</html>", 200), ("<html>", 404), ("[]", 200), ({"code": "adresse_unbekannt"}, 404)):
            self.d.vorher = [antwort]
            self.assertIn("gibt es den Zugang für andere Anwendungen nicht", self.ruf("pruefen", ok=False))

    def test_schluessel_geht_nicht_an_eine_umleitung(self):
        fremd = self.laufe(neuer_server())
        self.d.vorher = [("", 302, {"Location": f"http://127.0.0.1:{fremd.server_port}/api/extern/v1/access"})]
        self.ruf("pruefen", ok=False)
        self.assertEqual(fremd.daten.aufrufe, [])


class Starten(Basis):
    def test_eine_sitzung_mit_bezug_und_link(self):
        aus = self.starte("--person", "Anna", "--person", " ")
        for teil in ("Angelegt. Team «Vorstand»", "Zimmer Aula", "https://dialektor.example/aufnehmen/17?kontext=3"):
            self.assertIn(teil, aus)
        d, = self.angelegt()
        self.assertEqual({k: d[k] for k in d if k != "reference"},
                         {"title": "Besprechung", "date": "2027-01-02", "room_id": 2, "participants": ["Anna"]})
        self.assertRegex(d["reference"], f"^{re.escape(REF)}2027-01-02-[0-9a-f]{{8}}$")

    def test_ohne_teilnehmende_nur_das_noetige(self):
        self.d.art = "personal"
        self.ruf("starten", "--titel", "Besprechung")
        self.assertEqual(set(self.angelegt()[0]), {"title", "date", "reference"})

    def test_wiederholen_ergibt_keine_zweite(self):
        self.starte()
        aus = self.starte()
        self.assertIn("gibt es schon", aus)
        self.assertIn("--weitere 2", aus)
        self.assertEqual(len(self.d.sitzungen), 1)
        self.assertIn("Angelegt", self.starte("--weitere", "2"))
        self.assertIn("Angelegt", self.ruf("starten", "--titel", "Anderes", "--datum", "2027-01-02"))
        self.assertEqual(len({s["reference"] for s in self.d.sitzungen}), 3)

    def test_abbruch_nach_dem_anlegen(self):
        """Dialektor hat angelegt, die Antwort ging aber verloren, auch bei der eigenen Wiederholung."""
        self.d.vorher = [weiter, weiter, ("kaputt", 502), ("kaputt", 502)]
        aus = self.starte(ok=False)
        self.assertIn("gerade gestört", aus)
        self.assertIn("--datum 2027-01-02 angeben, dann entsteht keine zweite Sitzung", aus)
        self.d.neue(reference=self.angelegt()[-1]["reference"])
        self.assertIn("gibt es schon", self.starte())
        self.assertEqual(len(self.d.sitzungen), 1)

    def test_nur_lesen(self):
        self.angaben["dialektor_schluessel"] = LESEN
        self.assertIn("«Lesen und schreiben»", self.starte(ok=False))
        self.assertEqual(self.angelegt(), [])

    def test_zimmer(self):
        self.d.zimmer = [{"id": 2, "name": "Aula"}, {"id": 5, "name": "Büro"}]
        self.assertIn("2: Aula\n  5: Büro", self.starte(ok=False))
        self.assertIn("«Keller» gibt es nicht", self.starte("--zimmer", "Keller", ok=False))
        self.assertEqual(self.angelegt(), [])
        self.angaben["dialektor_zimmer"] = "büro"
        self.starte()
        self.starte("--zimmer", "2", "--weitere", "2")
        self.assertEqual([d["room_id"] for d in self.angelegt()], [5, 2])
        self.d.zimmer = [{"id": 2, "name": "Aula"}, {"id": 5, "name": "Aula"}]
        self.assertIn("mehrmals", self.starte("--zimmer", "Aula", ok=False))
        self.d.zimmer = []
        self.assertIn("noch kein Zimmer", self.starte(ok=False))

    def test_angaben_abgelehnt(self):
        self.assertIn("1 bis 200", self.ruf("starten", "--titel", "x" * 201, ok=False))
        self.d.vorher = [weiter, weiter, ({"detail": "Ungültig.", "code": "angaben_ungueltig", "fields": {"date": "zu alt"}}, 422)]
        self.assertIn('Ungültig. Betroffen: {"date": "zu alt"}', self.starte(ok=False))


class Auswerten(Basis):
    def freigegeben(self, **felder):
        return self.d.neue(reference=REF + "a", state="released", **felder)["id"]

    def test_liste_nur_aus_diesem_projekt(self):
        self.d.neue(title="Erste", reference=REF + "a")
        self.d.neue(title="Fremd von Hand")
        self.d.neue(title="Fremd ähnlich", reference="kiloop:git.example.ch/konto/doku-zwei:a")
        self.d.neue(title="Zweite\nFEHLER: x", reference=REF + "b", state="released")
        aus = self.ruf("sitzungen")
        self.assertNotIn("Fremd", aus)
        self.assertLess(aus.index("Zweite FEHLER: x"), aus.index("Erste"))
        self.d.sitzungen = []
        self.assertIn("noch keine Sitzung", self.ruf("sitzungen"))

    def test_fremde_sitzung_bleibt_zu(self):
        self.d.neue(title="Fremd", state="released")
        for befehl in ("stand", "transkript"):
            aus = self.ruf(befehl, "team-3-17-abc", ok=False)
            self.assertIn("nicht aus diesem Projekt", aus)
            self.assertNotIn("Fremd", aus)

    def test_jeder_stand(self):
        s = self.d.neue(reference=REF + "a")
        grund = {"code": "ganz_neu", "message": "Zu wenig Credits"}
        for stand, teil in (("waiting_for_recording", "/aufnehmen/17"), ("recording", "Läuft noch"), ("transcribing", "Läuft noch"),
                            ("assign_names", "Namen zuordnen und das Transkript freigeben: https://dialektor.example/#/"),
                            ("waiting_for_release", "Transkript freigeben: https://dialektor.example/#/"),
                            ("paused", "Zu wenig Credits: https://"), ("failed", "Zu wenig Credits: https://"),
                            ("ganz_neu", "Satz zum nächsten Schritt: https://")):
            s.update(state=stand, reason=grund if stand in ("paused", "failed") else None)
            self.assertIn(teil, self.ruf("stand", s["id"]))
            aus = self.ruf("transkript", s["id"], ok=False)
            self.assertIn(teil, aus)
            self.assertIn("Nichts geholt", aus)
        self.assertFalse([p for _, p, _ in self.d.aufrufe if "/transcript" in p])
        self.nichts_abgelegt()

    def test_transkript_und_loeschen(self):
        aus = self.ruf("transkript", self.freigegeben(title="Rechnungen [neu]"))
        self.assertIn(r"[Sitzung «Rechnungen \[neu\]» vom 2. Januar 2027](https://dialektor.example/#/sitzungen/17?kontext=3)", aus)
        self.assertIn("Teilnehmende: Anna, Beat", aus)
        self.assertNotIn("ACHTUNG", aus)
        self.assertNotIn("Hallo", aus)
        self.assertEqual(self.text(aus), "[00:00] Anna: Hallo.\n")
        self.assertEqual(self.ordner(aus).stat().st_mode & 0o77, 0)
        self.angaben = {}  # geht auch ohne Verbindung
        self.ruf("loeschen", str(self.ordner(aus)))
        self.nichts_abgelegt()

    def test_loeschen_laesst_anderes_stehen(self):
        anderer = self.tmp / "anderes"
        anderer.mkdir()
        (anderer / "01.txt").write_text("bleibt")
        self.assertIn("nur Ordner", self.ruf("loeschen", str(anderer), ok=False))
        self.assertTrue((anderer / "01.txt").exists())
        eigener = self.tmp / "kiloop-sitzung-x"
        eigener.mkdir()
        (eigener / "fremd.md").write_text("bleibt")
        self.assertIn("nicht ganz löschen", self.ruf("loeschen", str(eigener), ok=False))
        self.assertTrue((eigener / "fremd.md").exists())

    def test_nur_lesen_genuegt(self):
        self.angaben["dialektor_schluessel"] = LESEN
        self.assertIn("Hallo", self.text(self.ruf("transkript", self.freigegeben())))

    def test_namen_fehlen(self):
        self.d.alle_namen = False
        self.assertIn("ACHTUNG: Nicht alle Namen", self.ruf("transkript", self.freigegeben()))

    def test_mehrere_teile_ganz(self):
        ganz = "".join(f"[{n // 60:02}:{n % 60:02}] Beat: Satz {n} über Rechnungen.\n" for n in range(1500)) + "x" * 30_000
        # Die Grenze liegt mitten in einer Zeile und darf keine Spur hinterlassen.
        self.d.teile = [ganz[:40_000], ganz[40_000:80_000], ganz[80_000:]]
        aus = self.ruf("transkript", self.freigegeben())
        self.assertEqual(self.text(aus), ganz)
        self.assertLessEqual(max(len(p.read_text(encoding="utf-8")) for p in self.ordner(aus).iterdir()), 12_000)
        self.assertIn(f"{len(ganz)} Zeichen", aus)

    def test_aenderung_waehrend_des_holens(self):
        self.d.teile = ["alt 1\n", "alt 2\n"]

        def aendern():
            self.d.version, self.d.teile = "v2", ["neu 1\n", "neu 2\n"]
        self.d.vorher = [weiter, weiter, aendern]  # Sitzung, Teil 1, vor Teil 2
        self.assertEqual(self.text(self.ruf("transkript", self.freigegeben())), "neu 1\nneu 2\n")

    def test_freigabe_waehrend_des_holens_zurueckgezogen(self):
        self.d.teile = ["eins\n", "zwei\n"]
        id_ = self.freigegeben()
        self.d.vorher = [weiter, weiter, lambda: self.d.sitzungen[0].update(state="assign_names")]
        aus = self.ruf("transkript", id_, ok=False)
        self.assertIn("inzwischen zurückgezogen", aus)
        self.assertIn("Namen zuordnen", aus)
        self.nichts_abgelegt()

    def test_unvollstaendig(self):
        self.d.teile = ["[00:10] Anna: eins\n", "zwei\n", "drei\n"]
        self.d.vorher = [weiter, weiter, ("kaputt", 503), ("kaputt", 503)]
        aus = self.ruf("transkript", self.freigegeben(), ok=False)
        self.assertIn("UNVOLLSTÄNDIG: Ab Teil 2 von 3", aus)
        self.assertIn("bis etwa [00:10]", aus)
        self.assertEqual(self.text(aus), self.d.teile[0])

    def test_geloescht_und_gebremst(self):
        self.assertIn("nicht mehr", self.ruf("stand", "team-3-99-abc", ok=False))
        self.d.vorher = [({"code": "zu_viele_anfragen"}, 429, {"Retry-After": "1"})]
        self.assertIn("Vorstand", self.ruf("pruefen"))  # wartet und wiederholt selbst
        self.d.vorher = [({"code": "zu_viele_anfragen"}, 429, {"Retry-After": "55"})]
        self.assertIn("in 55 Sekunden", self.ruf("pruefen", ok=False))
        self.d.vorher = [({"code": "zu_viele_versuche_bitte_in"}, 429, {"Retry-After": "9"})]
        self.assertIn("falscher Schlüssel", self.ruf("pruefen", ok=False))
        self.d.vorher = [({"code": "ganz_neu", "detail": "Neuer Satz"}, 409)]
        self.assertIn("Dialektor meldet: Neuer Satz", self.ruf("pruefen", ok=False))


class SchonAusgewertet(Basis):
    """Von der Sitzung bis zur gespeicherten Anforderung, mit beiden Verfahren."""

    def pruefe(self, openspec):
        git = neues_git()
        git.daten.forgejo = True
        git.daten.dateien = {"README.md": "# Doku"}
        self.laufe(git)

        def kiloop(*args):
            return self.ruf(*args, skript="kiloop.py", KILOOP_API=f"http://127.0.0.1:{git.server_port}")
        if openspec:
            kiloop("einrichten")
        for nr in range(154):  # Die Nummern 17 und 170 dürfen sich nicht vermischen.
            self.d.neue(reference=REF + str(nr), state="released")
        quelle = re.search(r"Quelle für die Anforderung: (.+)", self.ruf("transkript", "team-3-170-abc"))[1]
        text = self.tmp / "text.md"
        text.write_text("## Worum es geht\nAnna braucht PDF.\n\n## Gewünscht\nEin PDF.\n\n"
                        f"## Herkunft\n{quelle}, gewünscht von Anna.\n\n"
                        "## Abgleich\nKein Widerspruch zum Bestehenden gefunden.", encoding="utf-8")
        kiloop("erfassen", "--titel", "Rechnungen als PDF", "--datei", str(text), *(["--ohne-regeln"] if openspec else []))
        antwort = self.tmp / "antwort.md"
        antwort.write_text(f"Auch nach Kunde filtern.\n\n{quelle.replace('/170?', '/169?')}", encoding="utf-8")
        kiloop("antworten", "1", "--datei", str(antwort))
        wissen = re.search(r"Ordner: (\S+)", kiloop("wissen"))[1]
        for nr in (170, 169):
            self.assertIn("Schon ausgewertet, Anforderungen daraus: #1 Rechnungen als PDF",
                          self.ruf("transkript", f"team-3-{nr}-abc", "--wissen", wissen))
        self.assertNotIn("Schon", self.ruf("stand", "team-3-17-abc", "--wissen", wissen))
        self.assertEqual(self.ruf("sitzungen", "--wissen", wissen).count("Schon ausgewertet"), 2)
        self.assertIn("kein Ordner", self.ruf("sitzungen", "--wissen", str(self.tmp), ok=False))

    def test_openspec(self):
        self.pruefe(True)

    def test_issues(self):
        self.pruefe(False)


class Anleitung(unittest.TestCase):
    def test_skill_fuehrt_zum_ablauf(self):
        skill, ablauf = [(SKILL / n).read_text(encoding="utf-8") for n in ("SKILL.md", "references/dialektor-sitzungen.md")]
        for wort in ("Sitzung aufnehmen", "wir haben gleich eine Besprechung", "Sitzung ist fertig"):
            self.assertIn(wort, skill.split("---")[1])
        self.assertIn("(references/dialektor-sitzungen.md)", skill)
        hilfe = subprocess.run([sys.executable, SKILL / "scripts/dialektor.py", "--help"], capture_output=True, text=True).stdout
        for befehl in re.findall(r"dialektor\.py (?:--config \S+ )?([a-z]+)", ablauf):
            self.assertIn(befehl, hilfe)

    def test_kein_echter_schluessel_im_repo(self):
        for d in SKILL.parents[3].rglob("*"):
            if d.is_file() and d.suffix in (".md", ".py", ".json"):
                self.assertNotRegex(d.read_text(encoding="utf-8"), r"dialektor_r[ow]_(?!erfunden|alt_erfunden)[A-Za-z0-9]{6,}", d)


if __name__ == "__main__":
    unittest.main()
