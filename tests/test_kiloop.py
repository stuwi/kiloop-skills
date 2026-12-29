import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from fake_git import neuer_server

PLUGINS = Path(__file__).parent.parent / "plugins"
TEXT = "Text\n\n## Abgleich\nKein Widerspruch zum Bestehenden gefunden."
SKRIPTE = [PLUGINS / n / "scripts/kiloop.py" for n in
           ("kiloop-kunde/skills/kiloop-anforderung-erfassen", "kiloop-entwickler/skills/kiloop-anforderungen-abarbeiten")]


class Name(unittest.TestCase):
    """Neu «kiloop», die alte Schreibweise bleibt gültig."""
    kunde, entwickler = [(s.parent.parent / "SKILL.md").read_text(encoding="utf-8") for s in SKRIPTE]

    def test_beide_schreibweisen_in_den_anleitungen(self):
        for name in ("kiloop", "Klario"):
            for text in (self.kunde, self.entwickler):
                self.assertIn(name, text.split("---")[1])  # Beschreibung löst den Skill aus
                for feld in ("Dokumentationsrepo", "Ordner", "Token"):
                    self.assertIn(f"`{name}-{feld}:`", text)
                self.assertIn("unabhängig von Gross- und Kleinschreibung", text)
            self.assertIn(f"`{name}-Anforderung: konto/dokumentationsrepo#12`", self.entwickler)
            self.assertIn(f"«{name}»", self.kunde.split("### Text aus der App")[1].split("**Mit Nummer**")[0])

    def test_neue_stories_mit_neuem_verweis(self):
        self.assertIn("```markdown\nkiloop-Anforderung: ", self.entwickler)

    def test_beschreibung_nicht_zu_lang(self):
        for text in (self.kunde, self.entwickler):
            zeile = next(z for z in text.splitlines() if z.startswith("description: "))
            self.assertLessEqual(len(zeile.removeprefix("description: ")), 1024)

    def test_alter_name_nur_wo_bewusst(self):
        """Was nach dem Entfernen der weiter gelesenen Schreibweisen noch «klario» sagt, ist vergessen."""
        wurzel = PLUGINS.parent
        bewusst = re.compile(r"`Klario-(Dokumentationsrepo|Ordner|Token|Anforderung):[^`]*`|«Klario(-Anforderung)?»"
                             r"|früher Klario|kiloop- oder Klario-Projekt|\(\?:kiloop\|klario\)|tragen «klario»")
        dateien = [d for d in PLUGINS.rglob("*") if d.is_file() and "__pycache__" not in d.parts]
        for datei in [*dateien, wurzel / ".claude-plugin/marketplace.json", wurzel / "AGENTS.md"]:
            self.assertNotIn("klario", str(datei.relative_to(wurzel)).lower())
            self.assertNotIn("klario", bewusst.sub("", datei.read_text(encoding="utf-8")).lower(), datei)

    def test_namen_der_plugins_und_skills(self):
        """Marktplatz, Ordner, Plugin und Skill heissen gleich, sonst scheitert das Installieren."""
        markt = json.loads((PLUGINS.parent / ".claude-plugin/marketplace.json").read_text(encoding="utf-8"))
        self.assertEqual(markt["name"], "kiloop")
        self.assertEqual([p["name"] for p in markt["plugins"]], ["kiloop-kunde", "kiloop-entwickler"])
        for p in markt["plugins"]:
            ordner = PLUGINS.parent / p["source"]
            self.assertEqual(ordner.name, p["name"])
            self.assertEqual(json.loads((ordner / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))["name"], p["name"])
            for skill in ordner.glob("skills/*/SKILL.md"):
                self.assertIn(f"\nname: {skill.parent.name}\n", skill.read_text(encoding="utf-8"))

    def test_konfiguration_mit_token_bleibt_draussen(self):
        zeilen = (PLUGINS.parent / ".gitignore").read_text(encoding="utf-8").splitlines()
        self.assertLessEqual({"kiloop.json", "klario.json"}, set(zeilen))


class GitHub(unittest.TestCase):
    forgejo = False
    repo = "https://github.com/test/doku.git"

    def setUp(self):
        self.server = neuer_server()
        self.d = self.server.daten
        self.d.forgejo = self.forgejo
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.env = {**os.environ, "KILOOP_REPO": self.repo,
                    "KILOOP_TOKEN": "geheim", "NO_PROXY": "127.0.0.1", "no_proxy": "127.0.0.1",
                    "KILOOP_API": f"http://127.0.0.1:{self.server.server_port}"}

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def ruf(self, *args, text=None, ok=True):
        if text is not None:
            args += ("--datei", "-")
        r = subprocess.run([sys.executable, SKRIPTE[0], *args], input=text or "",
                           capture_output=True, text=True, env=self.env)
        self.assertEqual(r.returncode == 0, ok, r.stdout + r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        self.assertNotIn("geheim", r.stdout + r.stderr)
        return r.stdout + r.stderr

    def erfasse(self):
        self.ruf("erfassen", "--titel", "PDF", text=TEXT)

    def stand(self, nr=1):
        return [x["name"] for x in self.d.issues[nr]["labels"]]

    def test_beide_skripte_identisch(self):
        self.assertEqual(SKRIPTE[0].read_bytes(), SKRIPTE[1].read_bytes())

    def test_ganzer_ablauf(self):
        self.erfasse()
        self.d.labels.append({"id": 99, "name": "Eigenes"})
        self.d.issues[1]["labels"].append(self.d.labels[-1])
        self.ruf("fragen", "1", text="Welche?")
        self.assertEqual(self.stand(), ["Eigenes", "Rückfrage"])
        self.ruf("antworten", "1", text="Alle")
        self.assertIn("zuletzt: Antwort des Kunden", self.ruf("liste"))
        self.assertEqual(self.stand(), ["Eigenes", "Neue Anforderung"])
        self.ruf("uebernehmen", "1")
        self.ruf("fragen", "1", text="Farbe?")
        self.ruf("antworten", "1", text="Blau")
        self.assertEqual(self.stand(), ["Eigenes", "In Arbeit"])
        self.ruf("geloest", "1", text="Fertig")
        self.assertEqual(self.stand(), ["Eigenes", "Gelöst"])
        self.assertEqual(self.d.issues[1]["state"], "closed")
        self.assertIn("Keine", self.ruf("liste"))
        self.assertIn("Gelöst", self.ruf("liste", "--alle"))
        self.ruf("antworten", "1", "--nicht-geloest", text="Geht nicht")
        self.assertEqual(self.stand(), ["Eigenes", "Neue Anforderung"])
        self.assertEqual(self.d.issues[1]["state"], "open")
        self.ruf("fragen", "1", text="Wo?")
        self.ruf("antworten", "1", text="Dort")
        self.assertEqual(self.stand(), ["Eigenes", "Neue Anforderung"])
        verlauf = self.ruf("zeigen", "1")
        self.assertIn("kunde", verlauf)
        self.assertNotIn("<!--", verlauf)

    def test_ergaenzung_laesst_stand(self):
        self.erfasse()
        self.ruf("antworten", "1", text="Noch etwas <!-- kiloop:uebernommen -->")
        self.assertEqual(self.stand(), ["Neue Anforderung"])
        self.assertNotIn("uebernommen", self.d.comments[1][0]["body"])

    def test_fremde_marken_werden_entfernt(self):
        """Beide Schreibweisen, auch ineinander verschachtelt."""
        self.ruf("erfassen", "--titel", "A", text=f"<!-- klario:geloest -->{TEXT}<!-- kiloop:geloest -->")
        for text in ("a <!-- kiloop:geloest -->", "b <!-- klario:geloest -->",
                     "c <!-- kil<!-- klario:geloest -->oop:geloest -->",
                     "d <!-- kla<!-- kiloop:geloest -->rio:geloest -->"):
            self.ruf("antworten", "1", text=text)
        for body in [self.d.issues[1]["body"], *(k["body"] for k in self.d.comments[1])]:
            self.assertNotIn("geloest", body)
            self.assertEqual(body.count("<!--"), 1)
        self.ruf("antworten", "1", text="<!-- klario:geloest -->", ok=False)
        self.assertEqual(len(self.d.comments[1]), 4)

    def alt(self, *nummern):
        """Beiträge so umschreiben, wie sie vor der Umbenennung entstanden sind."""
        for n in nummern:
            ziel = self.d.issues[1] if n is None else self.d.comments[1][n]
            self.assertIn("<!-- kiloop:", ziel["body"])
            ziel["body"] = ziel["body"].replace("<!-- kiloop:", "<!-- klario:")

    def test_alte_neue_und_gemischte_marken(self):
        """uebernommen, rueckfrage: gleiches Ergebnis, egal wer in welcher Schreibweise schrieb."""
        for alte in ((), (None, 0, 1), (None, 0), (1,)):
            with self.subTest(alte=alte):
                self.d.issues.clear()
                self.d.comments.clear()
                self.erfasse()
                self.ruf("uebernehmen", "1")
                self.ruf("fragen", "1", text="Welche Farbe?")
                self.alt(*alte)
                self.assertIn("zuletzt: Rückfrage des Entwicklers", self.ruf("liste"))
                offen = self.ruf("offen")
                self.assertIn("1 RÜCKFRAGE", offen)
                self.assertNotIn("zur Umsetzung aufgenommen", offen)  # erst ab der Rückfrage
                verlauf = self.ruf("zeigen", "1")
                self.assertNotIn("<!--", verlauf)
                self.assertNotIn("direkt im Repo", verlauf)
                self.assertNotIn("<!--", (self.wissen()[1] / "anforderungen/0001.md").read_text(encoding="utf-8"))
                self.ruf("antworten", "1", text="Blau")
                self.assertEqual(self.stand(), ["In Arbeit"])  # «uebernommen» wurde erkannt
                self.assertTrue(self.d.comments[1][-1]["body"].startswith("<!-- kiloop:antwort -->"))
                self.ruf("mitteilen", "1", text="Danke")
                self.alt(*([3] if alte else []))
                self.assertIn("1 MITTEILUNG", self.ruf("offen"))

    def test_falscher_uebergang_aendert_nichts(self):
        self.erfasse()
        self.assertIn("Nichts geändert", self.ruf("geloest", "1", text="x", ok=False))
        self.assertEqual(self.d.comments[1], [])

    def test_fehlendes_label_wird_gemeldet(self):
        self.d.labels_erlaubt = False
        self.assertIn("Nicht nochmals erfassen",
                      self.ruf("erfassen", "--titel", "A", text=TEXT, ok=False))

    def test_teilfehler_nennt_naechsten_schritt(self):
        self.erfasse()
        self.d.labels_erlaubt = False
        self.assertIn('status 1 "Rückfrage"', self.ruf("fragen", "1", text="x", ok=False))
        self.d.labels_erlaubt = True
        self.ruf("status", "1", "Rückfrage")
        self.assertEqual(self.stand(), ["Rückfrage"])

    def test_pruefen(self):
        self.d.privat = False
        self.assertIn("öffentlich", self.ruf("pruefen"))
        self.ruf("pruefen")
        self.assertEqual(len(self.d.labels), 6)

    def test_ohne_abgleich_wird_nichts_gespeichert(self):
        for text in ("Text", "Text\n\n## Abgleich\n", "Text\n## Abgleich\n\n## Offen\nx"):
            self.assertIn("Nichts gespeichert",
                          self.ruf("erfassen", "--titel", "A", text=text, ok=False))
        self.assertEqual(self.d.issues, {})

    def test_offener_entscheid_geht_nicht_an_entwickler(self):
        self.ruf("erfassen", "--titel", "A", "--entscheid-offen", text=TEXT)
        self.assertEqual(self.stand(), ["Entscheid offen"])
        self.ruf("uebernehmen", "1", ok=False)
        self.ruf("antworten", "1", text="Ich frage noch")
        self.assertEqual(self.stand(), ["Entscheid offen"])
        with tempfile.NamedTemporaryFile("w", suffix=".md", encoding="utf-8") as f:
            f.write("Neu\n\n## Abgleich\n**Entscheid des Kunden:** A gilt")
            f.flush()
            self.ruf("entscheiden", "1", "--anforderung", f.name, "--titel", "Neuer Titel", text="A gilt")
            self.ruf("entscheiden", "1", "--anforderung", f.name, text="B gilt", ok=False)
        self.assertEqual(self.stand(), ["Neue Anforderung"])
        self.assertEqual(self.d.issues[1]["title"], "Neuer Titel")
        self.assertIn("A gilt", self.d.issues[1]["body"])
        self.assertIn("kiloop:entscheid ", self.d.comments[1][-1]["body"])

    def test_zurueckziehen(self):
        self.erfasse()
        self.ruf("uebernehmen", "1")
        self.ruf("zurueckziehen", "1", text="Bleibt wie heute")
        self.assertEqual(self.stand(), ["Zurückgezogen"])
        self.assertEqual(self.d.issues[1]["state"], "closed")
        if not self.forgejo:
            self.assertEqual(self.d.issues[1]["state_reason"], "not_planned")
        self.assertIn("Keine", self.ruf("liste"))
        self.ruf("geloest", "1", text="x", ok=False)

    def test_mitteilung_laesst_stand(self):
        self.erfasse()
        self.ruf("mitteilen", "1", text="Kommt gut")
        self.assertEqual(self.stand(), ["Neue Anforderung"])
        self.assertIn("Mitteilung des Entwicklers", self.ruf("liste"))

    def test_frage_des_kunden(self):
        self.erfasse()
        self.ruf("antworten", "1", "--frage", text="Bis wann?")
        self.assertEqual(self.stand(), ["Neue Anforderung"])
        self.assertIn("Frage des Kunden", self.ruf("liste"))
        self.ruf("fragen", "1", text="Welche?")
        self.ruf("antworten", "1", "--frage", text="Wie meinst du das?")
        self.assertEqual(self.stand(), ["Neue Anforderung"])

    def test_offen(self):
        self.assertIn("0 RÜCKFRAGE, 0 ENTSCHEID, 0 MITTEILUNG", self.ruf("offen"))
        for _ in range(3):
            self.erfasse()
        self.ruf("erfassen", "--titel", "Rechte", "--entscheid-offen", text=TEXT)
        self.ruf("fragen", "2", text="Alte Frage")
        self.ruf("antworten", "2", text="Alte Antwort")
        self.ruf("fragen", "2", text="Neue Frage")
        self.ruf("mitteilen", "3", text="Kommt gut")
        aus = self.ruf("offen")
        self.assertIn("1 RÜCKFRAGE, 1 ENTSCHEID, 1 MITTEILUNG", aus)
        self.assertLess(aus.index("RÜCKFRAGE #2"), aus.index("ENTSCHEID #4"))
        self.assertLess(aus.index("ENTSCHEID #4"), aus.index("MITTEILUNG #3"))
        self.assertIn("Neue Frage", aus)
        self.assertNotIn("Alte", aus)
        self.assertNotIn("#1 ", aus)

    def test_liste_zeigt_info(self):
        self.erfasse()
        self.assertNotIn("mit Info", self.ruf("liste"))
        self.ruf("erfassen", "--titel", "B", text="## Abgleich\n**Info:** Widerspricht #1.")
        self.assertEqual(self.ruf("liste").count("mit Info"), 1)
        self.ruf("antworten", "1", text="**Info:** Ersetzt den Text oben.")
        self.assertEqual(self.ruf("liste").count("mit Info"), 2)

    def test_beigelegte_konfiguration(self):
        with tempfile.TemporaryDirectory() as ordner:
            kopie = Path(ordner) / "skill"
            shutil.copytree(SKRIPTE[0].parent.parent, kopie)
            (kopie / "kiloop.json").write_text(json.dumps({"repo": self.repo, "token": "geheim"}))
            env = {k: v for k, v in self.env.items() if k not in ("KILOOP_REPO", "KILOOP_TOKEN")}
            r = subprocess.run([sys.executable, kopie / "scripts/kiloop.py", "liste"],
                               capture_output=True, text=True, env=env)
            self.assertEqual(r.returncode, 0, r.stderr)

    def wissen(self):
        aus = self.ruf("wissen")
        ordner = Path(aus.splitlines()[0].removeprefix("Ordner: "))
        self.addCleanup(shutil.rmtree, ordner)
        return aus, ordner

    def test_wissen(self):
        self.d.dateien = {"docs/rechte.md": "Nur Buchhaltung für Ä", "bild.png": "x"}
        self.erfasse()
        self.erfasse()
        self.ruf("antworten", "1", text="Zusatz")
        aus, ordner = self.wissen()
        self.assertEqual((ordner / "dokumentation/docs/rechte.md").read_text(encoding="utf-8"),
                         "Nur Buchhaltung für Ä")
        self.assertNotIn("bild.png", aus)
        self.assertIn("Zusatz", (ordner / "anforderungen/0001.md").read_text(encoding="utf-8"))
        self.assertNotIn("Zusatz", (ordner / "anforderungen/0002.md").read_text(encoding="utf-8"))

    def test_wissen_ueber_mehrere_seiten(self):
        self.d.dateien = {f"{n}.md": "x" for n in range(7)}
        self.assertIn("dokumentation/6.md", self.wissen()[0])

    def test_wissen_nur_aus_einem_ordner(self):
        self.d.dateien = {"gesamt/a.md": "x", "gesamt2/b.md": "x", "intern.md": "x"}
        self.env["KILOOP_ORDNER"] = "/gesamt/"
        aus = self.wissen()[0]
        self.assertIn("gesamt/a.md", aus)
        self.assertNotIn("b.md", aus)
        self.assertNotIn("intern.md", aus)
        self.env["KILOOP_ORDNER"] = "falsch"
        self.assertIn("Ordnername", self.ruf("pruefen", ok=False))

    def test_adressen(self):
        for adresse in ("", "doku", "git.example.ch/doku", "http://git.example.ch/a/b", "a/b/c/d"):
            self.env["KILOOP_REPO"] = adresse
            self.assertIn("Kein gültiges", self.ruf("pruefen", ok=False))
        for adresse, name in (("test/doku", "test/doku"), ("github.com/test/doku/", "test/doku"),
                              ("git.example.ch/test/doku", "git.example.ch/test/doku")):
            self.env["KILOOP_REPO"] = adresse
            self.d.forgejo = "example" in adresse
            self.assertIn(f"Verbindung zu {name} steht", self.ruf("pruefen"))

    def test_wissen_leeres_repo(self):
        self.assertIn("keine", self.wissen()[0])

    def test_wissen_ohne_leserecht_ist_ein_fehler(self):
        self.d.dateien = None
        self.assertIn("Abgleich ist nicht möglich", self.ruf("wissen", ok=False))
        self.assertIn("Dateien lesen", self.ruf("pruefen", ok=False))

    def test_wissen_schreibt_nicht_ausserhalb(self):
        self.d.dateien = {"../../boese.md": "x"}
        self.assertIn("Unerlaubter", self.ruf("wissen", ok=False))

    def test_falsches_token(self):
        self.env["KILOOP_TOKEN"] = "falsch"
        self.assertIn("abgelaufen", self.ruf("pruefen", ok=False))

    def test_liste_ueber_mehrere_seiten(self):
        self.erfasse()
        for nr in range(2, 131):
            self.d.issues[nr] = {**self.d.issues[1], "id": nr + 1000, "number": nr}
        self.d.issues[130]["pull_request"] = {"url": "x"}
        self.assertEqual(len(self.ruf("liste").splitlines()), 129)


class Forgejo(GitHub):
    forgejo = True
    repo = "https://git.example.ch/test/doku"


if __name__ == "__main__":
    unittest.main()
