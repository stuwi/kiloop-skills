"""Gerüst für die Dokumentation und Prüfung der Links."""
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

SKILL = Path(__file__).parent.parent / "plugins/kiloop-entwickler/skills/kiloop-anforderungen-abarbeiten"
MUSTER = SKILL / "geruest/muster"
OPENSPEC = shutil.which("openspec")


class Doku(unittest.TestCase):
    def setUp(self):
        ordner = tempfile.TemporaryDirectory()
        self.addCleanup(ordner.cleanup)
        self.tmp = Path(ordner.name)
        self.klon = self.tmp / "klon"
        self.env = {**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_AUTHOR_NAME": "T", "GIT_AUTHOR_EMAIL": "t@example.ch",
                    "GIT_COMMITTER_NAME": "T", "GIT_COMMITTER_EMAIL": "t@example.ch", "OPENSPEC_TELEMETRY": "0", "HOME": str(self.tmp),
                    "KILOOP_REPO": "https://github.com/test/doku", "KILOOP_TOKEN": "geheim", "KILOOP_ARBEITSKOPIE": str(self.klon)}
        self.lauf("git", "init", "-q", "--bare", "-b", "main", "test/doku.git", ort=self.tmp)
        self.lauf("git", "clone", "-q", "test/doku.git", "klon", ort=self.tmp)
        self.lauf("git", "checkout", "-q", "-B", "main")
        self.schreibe("README.md", "# Schon da\n")
        self.speichere()

    def lauf(self, *args, ort=None, ok=True):
        r = subprocess.run(args, cwd=ort or self.klon, env=self.env, capture_output=True, text=True)
        self.assertEqual(r.returncode == 0, ok, r.stdout + r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        return r.stdout + r.stderr

    def doku(self, *args, ok=True):
        return self.lauf(sys.executable, str(SKILL / "scripts/doku.py"), *args, ok=ok)

    def geruest(self, *args, ok=True):
        return self.doku("geruest", ".", "--projekt", "Velowerkstatt", *args, ok=ok)

    def schreibe(self, pfad, text):
        (self.klon / pfad).parent.mkdir(parents=True, exist_ok=True)
        (self.klon / pfad).write_text(text, encoding="utf-8")

    def lies(self, pfad):
        return (self.klon / pfad).read_text(encoding="utf-8")

    def speichere(self):
        self.lauf("git", "add", "-A")
        self.lauf("git", "commit", "-qm", "Stand")
        self.lauf("git", "push", "-q", "origin", "main")

    def bestand(self):
        return {p.relative_to(self.klon).as_posix(): p.read_bytes()
                for p in self.klon.rglob("*") if p.is_file() and ".git" not in p.relative_to(self.klon).parts}

    def pruefe(self):
        self.doku("links", ".")
        if OPENSPEC:
            self.lauf(OPENSPEC, "validate", "--all", "--strict")

    def muster(self, name, ziel):
        self.schreibe(ziel, re.sub(r"\{\{(.*?)\}\}", r"\1", (MUSTER / name).read_text(encoding="utf-8")))

    def test_legt_an_und_ueberschreibt_nichts(self):
        aus = self.geruest()
        self.assertEqual(self.lies("README.md"), "# Schon da\n")
        self.assertIn("nicht geändert, bei Bedarf von Hand ergänzen:\n  README.md", aus)
        for text in (self.lies("AGENTS.md"), self.lies("gesamtdoku/README.md")):
            self.assertIn("Velowerkstatt", text)
            self.assertNotRegex(text, r"\{\{(PROJEKT|nur )")
        self.pruefe()
        vorher = self.bestand()
        self.assertIn("Nichts angelegt", self.geruest())
        self.assertEqual(self.bestand(), vorher)

    def test_verweis_ins_leere_wird_nicht_beschrieben(self):
        (self.klon / "AGENTS.md").symlink_to(self.tmp / "fremd.md")
        self.geruest()
        self.assertFalse((self.tmp / "fremd.md").exists())

    def test_mit_einrichten_in_beiden_reihenfolgen(self):
        server = neuer_server()  # nur für die Frage nach alten Issues, Dateien laufen über git
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.env.update(KILOOP_API=f"http://127.0.0.1:{server.server_port}", NO_PROXY="127.0.0.1", no_proxy="127.0.0.1")
        ergebnis = []
        for zuerst in ("geruest", "einrichten"):
            self.lauf("git", "rm", "-rq", "--ignore-unmatch", "AGENTS.md", "gesamtdoku", "architektur", "openspec", "stufen")
            self.lauf("git", "commit", "-qm", "leer", "--allow-empty")
            self.lauf("git", "push", "-q", "origin", "main")
            for schritt in (zuerst, {"geruest": "einrichten", "einrichten": "geruest"}[zuerst]):
                if schritt == "geruest":
                    self.geruest()
                    self.speichere()
                else:
                    self.lauf(sys.executable, str(SKILL / "scripts/kiloop.py"), "einrichten")
                    self.lauf("git", "pull", "-q", "origin", "main")
            self.pruefe()
            ergebnis.append(self.bestand())
        self.assertIn("openspec/kiloop.json", ergebnis[0])
        self.assertEqual(*ergebnis)

    def test_muster_ergeben_gueltige_seiten(self):
        self.geruest()
        self.muster("spec.md", "openspec/specs/reparaturen/spec.md")
        for p in sorted(MUSTER.rglob("*.md")):
            teil = p.relative_to(MUSTER).as_posix()
            if teil != "spec.md":
                self.muster(teil, teil if teil.startswith("architektur/") else f"gesamtdoku/{teil}")
        self.pruefe()

    def test_verfahren_issues(self):
        (self.klon / "README.md").unlink()
        self.geruest("--ohne-openspec")
        self.assertFalse((self.klon / "openspec").exists())
        self.assertIn("nur Kundenanforderungen aus kiloop", self.lies("AGENTS.md"))
        for p in self.bestand():
            self.assertNotIn("](openspec/", self.lies(p))
        self.doku("links", ".")
        self.schreibe("openspec/kiloop.json", "{}")
        self.assertIn("schon mit OpenSpec", self.geruest("--ohne-openspec", ok=False))

    def test_eigene_gliederung_bleibt(self):
        self.schreibe("docs/start.md", "# Start\n")
        vorher = self.bestand()
        self.assertIn("docs/start.md", self.geruest(ok=False))
        self.assertEqual(self.bestand(), vorher)
        self.geruest("--dazu")
        self.assertEqual(self.lies("docs/start.md"), "# Start\n")

    def test_links(self):
        self.schreibe("a/mit leer.md", "x")
        self.schreibe("a/b (1).md", "x")
        self.schreibe("a/gut.md", "[a](mit%20leer.md) [b](<mit leer.md#x>) [c](../README.md) [d](https://x.ch/y) [e](#hier) [k](b%20(1).md)\n"
                                  "`[f](weg.md)` <!-- [g](weg.md) -->\n```\n[h](weg.md)\n```\n[i]: ../README.md\n")
        self.doku("links", ".")
        self.schreibe("a/schlecht.md", "<!--\n\n-->\n[a](weg.md) ![b](bild.png \"T\")\n\n[r]: fehlt.md\n")
        aus = self.doku("links", ".", ok=False)
        for zeile in ("a/schlecht.md:4: weg.md", "a/schlecht.md:4: bild.png", "a/schlecht.md:6: fehlt.md"):
            self.assertIn(zeile, aus)
        self.assertEqual(aus.count(".md:"), 3)

    def test_nichts_ueber_einzelne_projekte(self):
        """Das Repo ist öffentlich. Erlaubt ist nur die Adresse der Skills selbst."""
        for p in [*(SKILL / "geruest").rglob("*.md"), SKILL / "references/dokumentation.md"]:
            text = p.read_text(encoding="utf-8").replace("github.com/stuwi/kiloop-skills", "")
            self.assertNotRegex(text, r"(?i)stuwi|dialektor|kiloop-doc|ß", p.name)


if __name__ == "__main__":
    unittest.main()
