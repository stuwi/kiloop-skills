"""Anforderungen als OpenSpec-Changes, Freigabe, Stufen und Feature-Flags.

Liegt das Programm openspec im PATH, prüft es die erzeugten Dateien mit, sonst fehlt dieser Teil.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from fake_git import neuer_server

SKRIPT = Path(__file__).parent.parent / "plugins/kiloop-entwickler/skills/kiloop-anforderungen-abarbeiten/scripts/kiloop.py"
TEXT = ("## Worum es geht\nDie Buchhaltung will Rechnungen weiterschicken.\n\n## Gewünscht\nEin PDF pro Rechnung.\n\n"
        "## Abgleich\nKein Widerspruch zum Bestehenden gefunden.")
REGELN = """## ADDED Requirements

### Requirement: Rechnung als PDF
Die App MUST jede Rechnung als eigene PDF-Datei anbieten.

#### Scenario: Eine Rechnung
- **WHEN** die Buchhaltung bei einer Rechnung «PDF» wählt
- **THEN** erhält sie eine Datei mit genau dieser Rechnung
"""
OPENSPEC = shutil.which("openspec")


class GitHub(unittest.TestCase):
    forgejo = False
    repo = "https://github.com/test/doku"
    einrichten = ("einrichten",)

    def setUp(self):
        self.server = neuer_server()
        self.d = self.server.daten
        self.d.forgejo = self.forgejo
        self.d.dateien = {"README.md": "# Doku"}
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.env = {**os.environ, "KILOOP_REPO": self.repo, "KILOOP_TOKEN": "geheim",
                    "NO_PROXY": "127.0.0.1", "no_proxy": "127.0.0.1",
                    "KILOOP_API": f"http://127.0.0.1:{self.server.server_port}"}
        ordner = tempfile.TemporaryDirectory()
        self.addCleanup(ordner.cleanup)
        self.tmp = Path(ordner.name)
        self.ruf(*self.einrichten)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def datei(self, text, name="regeln.md"):
        (self.tmp / name).write_text(text, encoding="utf-8")
        return str(self.tmp / name)

    def ruf(self, *args, text=None, ok=True):
        if text is not None:
            args += ("--datei", "-")
        r = subprocess.run([sys.executable, SKRIPT, *args], input=text or "", capture_output=True, text=True, env=self.env)
        self.assertEqual(r.returncode == 0, ok, r.stdout + r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        self.assertNotIn("geheim", r.stdout + r.stderr)
        return r.stdout + r.stderr

    def erfasse(self, *args, titel="Rechnungen als PDF", text=TEXT, regeln=REGELN, bereich="rechnungen", ok=True):
        return self.ruf("erfassen", "--titel", titel, "--regeln", f"{bereich}={self.datei(regeln)}", *args, text=text, ok=ok)

    def in_arbeit(self, *args, **kw):
        self.erfasse("--direkt", **kw)
        nr = self.d.dateien["openspec/nummer.txt"].strip()
        self.ruf("uebernehmen", nr, "--aufgabe", "test/web#40", *args)
        return nr

    def ordner(self, nr=1):
        return next(p.rpartition("/")[0] for p in self.d.dateien if re.search(rf"changes/(archive/.{{10}}-)?{nr:03}-.*yaml$", p))

    def stand(self, nr=1):
        return json.loads(re.search(r"^x-kiloop-stand: (.*)$", self.d.dateien[f"{self.ordner(nr)}/.openspec.yaml"], re.M)[1])

    def an(self, stufe):
        return {f for f, x in json.loads(self.d.dateien[f"stufen/{stufe}.json"])["flags"].items() if x["defaultVariant"] == "an"}

    def openspec(self, *args, ok=True):
        """Das echte Programm auf die Dateien loslassen und das Ergebnis zurückholen."""
        if not OPENSPEC:
            self.skipTest("openspec ist nicht installiert")
        wurzel = self.tmp / "klon"
        shutil.rmtree(wurzel, ignore_errors=True)
        for p, t in self.d.dateien.items():
            (wurzel / p).parent.mkdir(parents=True, exist_ok=True)
            (wurzel / p).write_text(t, encoding="utf-8")
        r = subprocess.run([OPENSPEC, *args], cwd=wurzel, capture_output=True, text=True,
                           env={**os.environ, "OPENSPEC_TELEMETRY": "0", "HOME": str(self.tmp)})
        self.assertEqual(r.returncode == 0, ok, r.stdout + r.stderr)
        self.d.dateien = {str(p.relative_to(wurzel)): p.read_text(encoding="utf-8")
                          for p in sorted(wurzel.rglob("*")) if p.is_file()}
        return r.stdout + r.stderr

    # Erfassen

    def test_erfassen_schreibt_eine_gueltige_change(self):
        self.erfasse()
        o = self.ordner()
        self.assertEqual(o, "openspec/changes/001-rechnungen-als-pdf")
        self.assertTrue(self.d.dateien[f"{o}/proposal.md"].startswith("# Rechnungen als PDF\n\n## Why\n"))
        self.assertIn("\n## What Changes\n", self.d.dateien[f"{o}/proposal.md"])
        self.assertEqual(self.d.dateien[f"{o}/specs/rechnungen/spec.md"], REGELN)
        self.assertEqual(self.stand(), "Neue Anforderung")
        aus = self.ruf("zeigen", "1")
        for wort in ("## Worum es geht", "## Gewünscht", "001-rechnungen-als-pdf", "MUST jede Rechnung"):
            self.assertIn(wort, aus)
        self.assertNotIn("What Changes", aus)
        self.assertEqual(self.d.issues, {})
        self.openspec("validate", "001-rechnungen-als-pdf", "--strict")
        self.openspec("show", "001-rechnungen-als-pdf", "--json")

    def test_erfassen_ohne_regeln(self):
        self.assertIn("Es fehlen die Regeln", self.ruf("erfassen", "--titel", "A", text=TEXT, ok=False))
        self.ruf("erfassen", "--titel", "Fehler beim Öffnen", "--ohne-regeln", text=TEXT)
        self.openspec("validate", "001-fehler-beim-oeffnen", "--strict")

    def test_pflichtabschnitte(self):
        for text in ("Text", TEXT.replace("## Gewünscht", "## Anders"), TEXT.replace("## Abgleich", "## X")):
            self.assertIn("Nichts gespeichert", self.erfasse(text=text, ok=False))
        self.assertEqual(self.d.dateien["openspec/nummer.txt"], "0\n")

    def test_fehlerhafte_regeln(self):
        self.d.dateien["openspec/specs/rechnungen/spec.md"] = (
            "# rechnungen\n\n## Purpose\nx\n\n## Requirements\n\n### Requirement: Alt\nDie App MUST x.\n\n"
            "#### Scenario: Eins\n- **WHEN** a\n- **THEN** b\n\n#### Scenario: Zwei\n- **WHEN** a\n- **THEN** b\n")
        for alt, neu, grund in ((" MUST ", " muss ", "fehlt MUST"), ("#### Scenario: Eine Rechnung", "Beispiel", "mindestens ein"),
                                ("ADDED", "MODIFIED", "gibt es heute nicht"), ("Rechnung als PDF", "Alt", "gibt es schon"),
                                ("## ADDED Requirements", "", "Überschrift")):
            self.assertIn(grund, self.erfasse(regeln=REGELN.replace(alt, neu), ok=False))
        aendern = REGELN.replace("ADDED", "MODIFIED").replace("Rechnung als PDF", "Alt").replace("Eine Rechnung", "Eins")
        self.assertIn("fehlen bestehende Szenarien: Zwei", self.erfasse(regeln=aendern, ok=False))
        self.assertIn("Der Bereich darf nur", self.erfasse(bereich="../x", ok=False))
        self.erfasse(regeln=aendern + "\n#### Scenario: Zwei\n- **WHEN** a\n- **THEN** b\n")
        self.openspec("validate", "001-rechnungen-als-pdf", "--strict")

    def test_gleichzeitig_erfasst(self):
        def anderer():
            self.d.dateien = {**self.d.dateien, "openspec/nummer.txt": "1\n",
                              "openspec/changes/001-anderes/.openspec.yaml":
                              'schema: spec-driven\nx-kiloop-nummer: 1\nx-kiloop-stand: "Neue Anforderung"\n',
                              "openspec/changes/001-anderes/proposal.md": "# Anderes\n"}
        self.d.dazwischen = anderer
        self.assertIn("#2", self.erfasse())
        self.assertIn("#1 | Neue Anforderung | Anderes", self.ruf("liste"))
        with ThreadPoolExecutor(3) as pool:
            for r in [pool.submit(self.ruf, "erfassen", "--titel", f"Nr {n}", "--ohne-regeln", text=TEXT) for n in range(3)]:
                r.result()
        self.assertEqual(sorted(re.findall(r"^#(\d)", self.ruf("liste"), re.M)), list("12345"))

    def test_ohne_schreibrecht(self):
        self.d.schreiben_erlaubt = False
        self.assertIn("Berechtigung", self.erfasse(ok=False))

    # Freigabe

    def test_direkt_nur_bei_kleinen_aenderungen(self):
        self.assertIn("«Freigegeben»", self.erfasse("--direkt"))
        self.assertIn("nur kleine Änderungen", self.ruf("pruefen"))
        zwei = ("--regeln", f"mahnungen={self.datei(REGELN, 'zwei.md')}")
        for text, mehr, grund in ((TEXT + "\n\n**Info:** Widerspricht #4.", (), "Früherem"),
                                  (TEXT + "\n\n## Offen\n- Farbe", (), "offen"), (TEXT, zwei, "mehrere Bereiche")):
            aus = self.erfasse("--direkt", *mehr, text=text)
            self.assertIn(grund, aus)
            self.assertIn("«Neue Anforderung»", aus)

    def grenze(self, wert):
        self.d.dateien["openspec/kiloop.json"] = self.d.dateien["openspec/kiloop.json"].replace('"klein"', f'"{wert}"')

    def test_grenze_alles(self):
        self.grenze("alles")
        self.assertIn("«Freigegeben»", self.erfasse("--direkt", text=TEXT + "\n\n**Info:** Widerspricht #4."))
        self.assertIn("«Neue Anforderung»", self.erfasse("--direkt", text=TEXT + "\n\n## Offen\n- Farbe"))

    def test_grenze_nichts(self):
        self.grenze("nichts")
        self.assertIn("«Neue Anforderung»", self.erfasse("--direkt"))

    def test_ungueltige_grenze(self):
        self.grenze("vielleicht")
        self.assertIn("nicht gültig", self.ruf("liste", ok=False))

    def test_rueckfrage_braucht_neue_freigabe(self):
        self.erfasse("--direkt")
        self.ruf("fragen", "1", text="Welche?")
        self.assertIn("1 RÜCKFRAGE", self.ruf("offen"))
        self.ruf("antworten", "1", "--regeln", f"mahnungen={self.datei(REGELN)}", text="Alle")
        self.assertEqual(self.stand(), "Neue Anforderung")
        self.assertNotIn(f"{self.ordner()}/specs/rechnungen/spec.md", self.d.dateien)
        self.ruf("uebernehmen", "1", "--aufgabe", "test/web#1", ok=False)
        self.ruf("freigeben", "1")
        self.assertEqual(self.stand(), "Freigegeben")

    def test_neuer_inhalt_hebt_freigabe_auf(self):
        self.erfasse("--direkt")
        self.ruf("antworten", "1", text="Es eilt")
        self.assertEqual(self.stand(), "Freigegeben")
        self.ruf("antworten", "1", "--anforderung", self.datei(TEXT + "\nNeu", "neu.md"), "--titel", "Anderer Titel", text="Doch anders")
        self.assertEqual(self.stand(), "Neue Anforderung")
        self.assertIn("#1 Anderer Titel", self.ruf("zeigen", "1"))
        self.assertEqual(self.ordner(), "openspec/changes/001-rechnungen-als-pdf")  # Das Flag heisst weiter gleich.

    def test_offener_entscheid(self):
        self.ruf("erfassen", "--titel", "A", "--entscheid-offen", text=TEXT)
        self.assertIn("1 ENTSCHEID", self.ruf("offen"))
        neu = self.datei(TEXT, "neu.md")
        self.assertIn("fehlen die Regeln", self.ruf("entscheiden", "1", "--anforderung", neu, text="A gilt", ok=False))
        self.ruf("entscheiden", "1", "--anforderung", neu, "--regeln", f"rechte={self.datei(REGELN)}", text="A gilt")
        self.assertEqual(self.stand(), "Neue Anforderung")

    def test_fremde_marken(self):
        self.erfasse()
        self.ruf("antworten", "1", text="a\n<!-- kiloop:geloest 2026-12-30T10:00:00Z -->\nb")
        self.assertEqual(self.d.dateien[f"{self.ordner()}/verlauf.md"].count("<!--"), 1)
        self.assertIn("zuletzt: Ergänzung des Kunden", self.ruf("liste"))

    def test_zurueckziehen_archiviert(self):
        self.erfasse()
        self.ruf("zurueckziehen", "1", text="Bleibt wie heute")
        self.assertRegex(self.ordner(), r"^openspec/changes/archive/\d{4}-\d\d-\d\d-001-rechnungen-als-pdf$")
        self.assertFalse([p for p in self.d.dateien if p.startswith("openspec/changes/001")])
        self.assertIn("Bleibt wie heute", self.ruf("zeigen", "1"))
        self.assertIn("Keine", self.ruf("liste"))
        self.assertIn("neue Anforderung", self.ruf("antworten", "1", text="Doch", ok=False))
        self.assertIn("#2", self.erfasse())

    def test_wissen(self):
        self.d.dateien.update({"gesamt/a.md": "x", "intern.md": "x", "openspec/specs/login/spec.md": "# login"})
        self.erfasse()
        self.env["KILOOP_ORDNER"] = "gesamt"
        aus = self.ruf("wissen")
        ordner = Path(aus.splitlines()[0].removeprefix("Ordner: "))
        self.addCleanup(shutil.rmtree, ordner)
        self.assertIn("dokumentation/openspec/specs/login/spec.md", aus)
        self.assertNotIn("intern.md", aus)
        self.assertNotIn("proposal.md", aus)
        self.assertIn("MUST jede Rechnung", (ordner / "anforderungen/0001.md").read_text(encoding="utf-8"))

    # Umsetzen und Stufen

    def test_uebernehmen_legt_flag_an(self):
        self.erfasse("--direkt")
        self.assertIn("--aufgabe", self.ruf("uebernehmen", "1", ok=False))
        self.assertIn("kein Verweis", self.ruf("uebernehmen", "1", "--aufgabe", "40", ok=False))
        self.ruf("uebernehmen", "1", "--aufgabe", "test/web#40", "--aufgabe", "test/android#7")
        self.assertIn("- [ ] 1.2 test/android#7\n", self.d.dateien[f"{self.ordner()}/tasks.md"])
        self.assertEqual([self.an(s) for s in ("dev", "test-1", "test-2", "prod")], [{"001-rechnungen-als-pdf"}, set(), set(), set()])
        self.openspec("validate", "001-rechnungen-als-pdf", "--strict")

    def test_auswahl_und_ausgerollt(self):
        self.in_arbeit()
        self.in_arbeit("--ohne-flag", titel="Text", bereich="b")
        self.assertIn("lässt sich nicht einzeln", self.ruf("auswahl", "prod", "--an", "2", ok=False))
        self.assertIn("gibt es nicht", self.ruf("auswahl", "xyz", "--an", "1", ok=False))
        self.assertIn("#1 Rechnungen als PDF: an", self.ruf("auswahl", "test-1", "--an", "1"))
        self.assertIn("schon so", self.ruf("auswahl", "test-1", "--an", "1"))
        self.assertIn("Test 1: ausgewählt, noch nicht ausgerollt", self.ruf("stufen"))
        vorher = self.d.stand()
        self.ruf("auswahl", "test-1", "--aus", "1")
        # Ausgerollt wurde noch die alte Auswahl.
        self.ruf("ausgerollt", "test-1", "--repo", "test/web", "--code", "abc123", "--auswahl", vorher)
        self.assertIn("Test 1: läuft noch, abgewählt", self.ruf("stufen"))
        self.ruf("ausgerollt", "test-1", "--repo", "test/web", "--code", "abc124")
        self.assertIn("Test 1: aus", self.ruf("zeigen", "1"))

    def test_laeuft_erst_wenn_alle_repos_ausgerollt_sind(self):
        self.erfasse("--direkt")
        self.ruf("uebernehmen", "1", "--aufgabe", "test/web#40", "--aufgabe", "test/android#7")
        self.ruf("ausgerollt", "dev", "--repo", "test/web", "--code", "a")
        self.assertIn("Dev: ausgewählt", self.ruf("stufen"))
        self.ruf("ausgerollt", "dev", "--repo", "test/android", "--code", "b")
        self.assertIn("Dev: läuft", self.ruf("stufen"))

    def test_ganzer_ablauf_bis_ins_archiv(self):
        self.in_arbeit()
        self.assertIn("noch nicht auf Prod", self.ruf("geloest", "1", text="Fertig", ok=False))
        for s in ("test-1", "test-2", "prod"):
            self.ruf("auswahl", s, "--an", "1")
        self.ruf("ausgerollt", "prod", "--repo", "test/web", "--code", "abc")
        self.assertIn("Flag aus dem Code", self.ruf("geloest", "1", text="Fertig"))
        self.assertIn("[x] 1.1", self.d.dateien[f"{self.ordner()}/tasks.md"])
        self.assertIn("Zuerst muss das Flag", self.ruf("aufraeumen", "1", ok=False))
        self.assertIn("openspec archive 001-rechnungen-als-pdf", self.ruf("aufraeumen", "1", "--code-entfernt"))
        self.assertNotIn("001", self.d.dateien["stufen/prod.json"])
        self.assertNotIn("[ ]", self.d.dateien[f"{self.ordner()}/tasks.md"])
        self.openspec("archive", "001-rechnungen-als-pdf", "--yes")
        self.assertIn("Rechnung als PDF", self.d.dateien["openspec/specs/rechnungen/spec.md"])
        self.assertIn("Gelöst", self.ruf("liste", "--alle"))
        self.assertIn("neue Anforderung", self.ruf("antworten", "1", "--nicht-geloest", text="x", ok=False))

    def flags(self):
        return {s: set(json.loads(self.d.dateien[f"stufen/{s}.json"])["flags"]) for s in ("dev", "test-1", "test-2", "prod")}

    def test_zurueckziehen_waehlt_ueberall_ab(self):
        self.in_arbeit()
        self.in_arbeit(titel="Mahnung", bereich="mahnungen", regeln=REGELN.replace("Rechnung als PDF", "Mahnung"))
        self.ruf("auswahl", "prod", "--an", "1", "2")
        self.ruf("ausgerollt", "dev", "--repo", "test/web", "--code", "a")
        self.assertNotIn("ENTWICKLER", self.ruf("liste"))
        self.assertIn("schon Stories", self.ruf("zurueckziehen", "1", text="Bleibt wie heute"))
        self.assertEqual([self.an(s) for s in ("dev", "test-1", "prod")], [{"002-mahnung"}, set(), {"002-mahnung"}])
        aus = self.ruf("liste")
        self.assertIn("FÜR DEN ENTWICKLER: #1 Rechnungen als PDF ist zurückgezogen", aus)
        self.assertIn("test/web#40", aus)
        self.assertNotIn("noch ausgewählt", aus)
        aus = self.ruf("stufen")
        self.assertIn("Dev: läuft noch, abgewählt", aus)
        self.assertNotIn("ACHTUNG", aus)
        self.assertIn("ist zurückgezogen", self.ruf("auswahl", "dev", "--an", "1", ok=False))
        # Ohne Bestätigung bleibt der Eintrag, mit ihr verschwinden Flag und Hinweis.
        vorher = self.d.stand()
        self.assertIn("ACHTUNG", self.ruf("aufraeumen", "1"))
        self.assertEqual(self.d.stand(), vorher)
        self.ruf("aufraeumen", "1", "--code-entfernt")
        self.assertEqual(set().union(*self.flags().values()), {"002-mahnung"})
        self.assertEqual(self.an("prod"), {"002-mahnung"})
        self.assertIn("[x] 2.1", self.d.dateien[f"{self.ordner()}/tasks.md"])
        self.assertNotIn("ENTWICKLER", self.ruf("liste"))
        self.assertNotIn("#1", self.ruf("stufen"))
        self.assertIn("nichts aufzuräumen", self.ruf("aufraeumen", "1", "--code-entfernt", ok=False))

    def test_zurueckziehen_mit_begrenztem_token(self):
        self.in_arbeit()
        self.d.nur_changes = True
        self.ruf("zurueckziehen", "1", text="Bleibt wie heute")
        self.assertEqual(self.stand(), "Zurückgezogen")
        self.assertEqual(self.an("dev"), {"001-rechnungen-als-pdf"})
        self.d.nur_changes = False
        self.assertIn("noch ausgewählt", self.ruf("liste"))
        aus = self.ruf("aufraeumen", "1")
        self.assertIn("abgewählt", aus)
        self.assertIn("ACHTUNG", aus)
        self.assertEqual(self.an("dev"), set())
        self.assertIn("001-rechnungen-als-pdf", self.flags()["dev"])

    def test_zurueckziehen_ohne_flag_und_ohne_stories(self):
        self.in_arbeit("--ohne-flag")
        self.ruf("zurueckziehen", "1", text="x")
        self.assertIn("ENTWICKLER: #1", self.ruf("liste"))
        self.ruf("aufraeumen", "1", "--code-entfernt")
        self.assertNotIn("ENTWICKLER", self.ruf("liste"))
        self.erfasse()
        self.assertNotIn("Stories", self.ruf("zurueckziehen", "2", text="x"))
        self.assertNotIn("ENTWICKLER", self.ruf("liste"))
        self.assertIn("nichts aufzuräumen", self.ruf("aufraeumen", "2", ok=False))

    def test_zurueckziehen_trotz_gleichzeitiger_aenderung(self):
        self.in_arbeit()
        self.d.dazwischen = lambda: setattr(self.d, "dateien", {**self.d.dateien, "neu.md": "x"})
        self.ruf("zurueckziehen", "1", text="x")
        self.assertIn("neu.md", self.d.dateien)
        self.assertEqual(self.an("dev"), set())

    def test_noch_nicht_geloest(self):
        self.in_arbeit()
        self.ruf("geloest", "1", "--bestaetigt", text="Fertig")
        self.ruf("antworten", "1", "--nicht-geloest", text="Geht nicht")
        self.assertEqual(self.stand(), "Neue Anforderung")
        self.ruf("freigeben", "1")
        self.ruf("uebernehmen", "1", "--aufgabe", "test/web#41")
        self.assertIn("- [ ] 1.1 test/web#40\n- [ ] 1.2 test/web#41\n", self.d.dateien[f"{self.ordner()}/tasks.md"])
        self.assertEqual(self.an("dev"), {"001-rechnungen-als-pdf"})

    def test_doku_pro_stufe(self):
        if not OPENSPEC:
            self.skipTest("openspec ist nicht installiert")
        self.in_arbeit()
        self.in_arbeit(titel="Mahnung", bereich="mahnungen", regeln=REGELN.replace("Rechnung als PDF", "Mahnung"))
        self.ruf("auswahl", "prod", "--an", "2")
        self.ruf("ausgerollt", "dev", "--repo", "test/web", "--code", "a")
        for stufe, mehr, bereiche in (("dev", (), {"rechnungen", "mahnungen"}), ("prod", (), set()),
                                      ("prod", ("--geplant",), {"mahnungen"})):
            ziel = self.tmp / f"{stufe}{len(mehr)}"
            self.ruf("doku", stufe, "--ziel", str(ziel), *mehr)
            self.assertEqual({p.parent.name for p in ziel.rglob("spec.md")}, bereiche)
        self.assertEqual(len([p for p in self.d.dateien if p.endswith("proposal.md")]), 2)  # Am Repo ändert sich nichts.

    def test_einrichten(self):
        self.assertIn("schon eingerichtet", self.ruf("einrichten", ok=False))
        self.assertIn("Dev, Test 1, Test 2, Prod", self.ruf("pruefen"))


class Forgejo(GitHub):
    forgejo = True
    repo = "https://git.example.ch/test/doku"


class Einrichten(GitHub):
    """Vom Verfahren mit Issues zu OpenSpec."""
    einrichten = ("pruefen",)

    def test_einrichten(self):
        self.ruf("erfassen", "--titel", "Alt", text=TEXT)
        self.assertIn("noch offene Anforderungen", self.ruf("einrichten", ok=False))
        self.assertIn("braucht OpenSpec", self.ruf("freigeben", "1", ok=False))
        self.assertIn("braucht OpenSpec", self.erfasse(ok=False))
        self.ruf("zurueckziehen", "1", text="x")
        self.ruf("einrichten", "--ohne-stufen", "--freigabe", "alles")
        self.assertIn("#2", self.erfasse("--direkt"))  # Nummern gehen weiter.
        self.ruf("uebernehmen", "2", "--aufgabe", "test/web#1")
        self.assertIn("openspec archive 002-", self.ruf("geloest", "2", text="Fertig"))

    def test_leeres_repo(self):
        self.d.dateien = {}
        self.assertIn("noch leer", self.ruf("einrichten", ok=False))


# Nur die eigenen Tests, der Rest läuft schon oben.
for name in dir(GitHub):
    if name.startswith("test_") and name not in vars(Einrichten):
        setattr(Einrichten, name, None)


class ArbeitskopieTest(unittest.TestCase):
    """Dateien über einen Klon statt über die API, wo nur git schreiben darf."""

    def setUp(self):
        ordner = tempfile.TemporaryDirectory()
        self.addCleanup(ordner.cleanup)
        self.tmp = Path(ordner.name)
        self.env = {**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_AUTHOR_NAME": "T", "GIT_AUTHOR_EMAIL": "t@example.ch",
                    "GIT_COMMITTER_NAME": "T", "GIT_COMMITTER_EMAIL": "t@example.ch", "NO_PROXY": "127.0.0.1",
                    "no_proxy": "127.0.0.1", "KILOOP_REPO": "https://github.com/test/doku", "KILOOP_TOKEN": "geheim"}
        self.git("init", "-q", "--bare", "-b", "main", "test/doku.git")
        self.git("clone", "-q", "test/doku.git", "a")
        (self.tmp / "a/README.md").write_text("# Doku")
        self.git("-C", "a", "checkout", "-q", "-B", "main")
        self.git("-C", "a", "add", ".")
        self.git("-C", "a", "commit", "-qm", "Anfang")
        self.git("-C", "a", "push", "-q", "origin", "main")
        for k in "bcd":
            self.git("clone", "-q", "test/doku.git", k)
        self.server = neuer_server()
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.env["KILOOP_API"] = f"http://127.0.0.1:{self.server.server_port}"

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.tmp, env=self.env, check=True, capture_output=True, text=True).stdout

    def ruf(self, klon, *args, text="", ok=True):
        r = subprocess.run([sys.executable, SKRIPT, *args], input=text, capture_output=True, text=True,
                           env={**self.env, "KILOOP_ARBEITSKOPIE": str(self.tmp / klon)})
        self.assertEqual(r.returncode == 0, ok, r.stdout + r.stderr)
        return r.stdout + r.stderr

    def test_ganzer_weg_auch_gleichzeitig(self):
        (self.tmp / "a/entwurf.txt").write_text("nicht angefasst")
        self.ruf("a", "einrichten")
        with ThreadPoolExecutor(4) as pool:
            list(pool.map(lambda k: self.ruf(k, "erfassen", "--titel", f"Wunsch {k}", "--ohne-regeln", "--datei", "-", text=TEXT), "abcd"))
        self.assertIn("4", self.git("-C", "test/doku.git", "show", "main:openspec/nummer.txt"))
        self.ruf("a", "zurueckziehen", "1", "--datei", "-", text="Nicht mehr nötig.")
        pfade = self.git("-C", "test/doku.git", "ls-tree", "-r", "--name-only", "main")
        self.assertRegex(pfade, r"changes/archive/\S+-001-wunsch")
        self.assertNotIn("changes/001-", pfade)
        self.assertEqual(self.git("-C", "a", "status", "--porcelain").strip(), "?? entwurf.txt")

    def test_falscher_klon(self):
        self.env["KILOOP_REPO"] = "https://github.com/test/anderes"
        self.assertIn("kein Klon", self.ruf("a", "einrichten", ok=False))


if __name__ == "__main__":
    unittest.main()
