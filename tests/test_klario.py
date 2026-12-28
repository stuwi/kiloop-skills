import os
import subprocess
import sys
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from fake_github import neuer_server

SKILLS = Path(__file__).parent.parent / "skills"
SKRIPTE = [SKILLS / n / "scripts/klario.py" for n in
           ("klario-anforderung-erfassen", "klario-anforderungen-abarbeiten")]


class Klario(unittest.TestCase):
    def setUp(self):
        self.server = neuer_server()
        self.d = self.server.daten
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.env = {**os.environ, "KLARIO_REPO": "https://github.com/test/doku.git",
                    "KLARIO_TOKEN": "geheim", "NO_PROXY": "127.0.0.1", "no_proxy": "127.0.0.1",
                    "KLARIO_API": f"http://127.0.0.1:{self.server.server_port}"}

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
        self.ruf("erfassen", "--titel", "PDF", text="Text")

    def stand(self, nr=1):
        return [x["name"] for x in self.d.issues[nr]["labels"]]

    def test_beide_skripte_identisch(self):
        self.assertEqual(SKRIPTE[0].read_bytes(), SKRIPTE[1].read_bytes())

    def test_ganzer_ablauf(self):
        self.erfasse()
        self.d.issues[1]["labels"].append({"name": "Eigenes"})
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
        self.ruf("antworten", "1", text="Noch etwas <!-- klario:uebernommen -->")
        self.assertEqual(self.stand(), ["Neue Anforderung"])
        self.assertNotIn("uebernommen", self.d.comments[1][0]["body"])

    def test_falscher_uebergang_aendert_nichts(self):
        self.erfasse()
        self.assertIn("Nichts geändert", self.ruf("geloest", "1", text="x", ok=False))
        self.assertEqual(self.d.comments[1], [])

    def test_fehlendes_label_wird_gemeldet(self):
        self.d.labels_erlaubt = False
        self.assertIn("Nicht nochmals erfassen",
                      self.ruf("erfassen", "--titel", "A", text="B", ok=False))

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
        self.assertEqual(len(self.d.labels), 4)

    def test_falsches_token(self):
        self.env["KLARIO_TOKEN"] = "falsch"
        self.assertIn("abgelaufen", self.ruf("pruefen", ok=False))

    def test_liste_ueber_mehrere_seiten(self):
        self.erfasse()
        for nr in range(2, 131):
            self.d.issues[nr] = {**self.d.issues[1], "number": nr}
        self.d.issues[130]["pull_request"] = {}
        self.assertEqual(len(self.ruf("liste").splitlines()), 129)


if __name__ == "__main__":
    unittest.main()
