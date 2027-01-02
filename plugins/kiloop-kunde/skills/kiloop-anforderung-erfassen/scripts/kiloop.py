#!/usr/bin/env python3
"""Zugriff auf die Anforderungen im kiloop-Dokumentationsrepo auf GitHub oder Forgejo.

Jede Anforderung ist eine OpenSpec-Change, also ein Ordner unter openspec/changes/. Repos ohne
openspec/kiloop.json laufen weiter mit Issues, die Befehle sind dieselben.

Diese Datei liegt identisch in beiden kiloop-Skills. Sie braucht nur Python 3, einzig der Befehl
«doku» auch das Programm openspec.

Verbindung, in dieser Reihenfolge:
  1. --config DATEI, eine JSON-Datei mit {"repo": "...", "token": "...", "ordner": "..."}
  2. Umgebungsvariablen KILOOP_REPO, KILOOP_TOKEN und KILOOP_ORDNER
  3. kiloop.json im Ordner des Skills, gleicher Aufbau wie bei --config
repo ist die Adresse, zum Beispiel https://git.example.ch/konto/name. Ohne Server ist
GitHub gemeint, jeder andere Server gilt als Forgejo (auch Gitea). ordner ist freiwillig
und beschränkt die Dokumentation auf einen Ordner im Repo.
Fehlt bei GitHub das Token, wird ein angemeldetes GitHub-Programm `gh` verwendet.
arbeitskopie (KILOOP_ARBEITSKOPIE) ist freiwillig: der Ordner eines Klons des Repos. Dateien
laufen dann über git statt über die API, die Dateien im Klon selbst bleiben unberührt.
"""
import argparse
import base64
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

ENTSCHEID, NEU, RUECKFRAGE, IN_ARBEIT, GELOEST, ZURUECK = (
    "Entscheid offen", "Neue Anforderung", "Rückfrage", "In Arbeit", "Gelöst", "Zurückgezogen")
FREIGEGEBEN = "Freigegeben"  # nur mit OpenSpec
STAENDE = (ENTSCHEID, NEU, RUECKFRAGE, FREIGEGEBEN, IN_ARBEIT, GELOEST, ZURUECK)
ERLEDIGT = {GELOEST: "completed", ZURUECK: "not_planned"}
LABELS = {
    ENTSCHEID: ("d93f0b", "Widerspruch zu Bestehendem, der Kunde muss entscheiden"),
    NEU: ("1d76db", "Erfasst, noch nicht geprüft"),
    RUECKFRAGE: ("fbca04", "Der Entwickler braucht eine Antwort vom Kunden"),
    IN_ARBEIT: ("8250df", "Als Story aufgenommen"),
    GELOEST: ("0e8a16", "Umgesetzt und zurückgemeldet"),
    ZURUECK: ("8c959f", "Vom Kunden zurückgezogen, wird nicht umgesetzt"),
}
# Typ -> (Absender, Überschrift). Die Überschrift ist nötig, weil Kunde und
# Entwickler auf GitHub unter demselben Konto erscheinen können.
TYPEN = {
    "anforderung": ("kunde", None),
    "entscheid": ("kunde", "Entscheid des Kunden"),
    "antwort": ("kunde", "Antwort des Kunden"),
    "frage": ("kunde", "Frage des Kunden"),
    "ergaenzung": ("kunde", "Ergänzung des Kunden"),
    "nicht-geloest": ("kunde", "Der Kunde meldet: noch nicht gelöst"),
    "zurueckgezogen": ("kunde", "Der Kunde zieht die Anforderung zurück"),
    "mitteilung": ("entwickler", "Mitteilung des Entwicklers"),
    "rueckfrage": ("entwickler", "Rückfrage des Entwicklers"),
    "freigegeben": ("entwickler", "Freigegeben"),
    "uebernommen": ("entwickler", "In Arbeit"),
    "geloest": ("entwickler", "Gelöst"),
}
# Geschrieben wird «kiloop». Beiträge von vor der Umbenennung tragen «klario» und gelten gleich.
# In verlauf.md steht dahinter noch der Zeitpunkt.
MARKE = re.compile(r"<!-- (?:kiloop|klario):([a-z-]+)(?: [\dTZ:-]+)? -->")


# Dateien, die als Wissen gelten.
WISSEN = (".md", ".mdx", ".txt", ".adoc", ".rst")


class Fehler(Exception):
    def __init__(self, text, code=None):
        super().__init__(text)
        self.code = code


class Konflikt(Fehler):
    """Jemand hat gleichzeitig gespeichert. Der Befehl beginnt mit dem neuen Stand von vorn."""


class Git:
    def __init__(self, config=None):
        daten = {}
        beigelegt = Path(__file__).resolve().parent.parent / "kiloop.json"
        if not config and not os.environ.get("KILOOP_REPO") and beigelegt.exists():
            config = beigelegt
        if config:
            try:
                with open(config, encoding="utf-8") as f:
                    daten = json.load(f)
            except (OSError, ValueError) as e:
                raise Fehler(f"Konfiguration {config} ist nicht lesbar: {e}")
        self.daten = daten  # dialektor.py im Skill für Kunden liest daraus seine eigenen Angaben
        adresse = (daten.get("repo") or os.environ.get("KILOOP_REPO", "")).strip()
        self.token = daten.get("token") or os.environ.get("KILOOP_TOKEN", "")
        self.ordner = (daten.get("ordner") or os.environ.get("KILOOP_ORDNER", "")).strip().strip("/")

        teile = adresse.removeprefix("https://").rstrip("/").removesuffix(".git").split("/")
        if len(teile) == 2 and "." not in teile[0]:
            teile.insert(0, "github.com")
        if len(teile) != 3 or not all(re.fullmatch(r"[\w.-]+(:\d+)?", x) for x in teile):
            raise Fehler("Kein gültiges Dokumentationsrepo angegeben. Erwartet wird eine Adresse "
                         "wie https://github.com/konto/name oder https://git.example.ch/konto/name.")
        self.host, self.repo = teile[0], f"{teile[1]}/{teile[2]}"
        self.github = self.host == "github.com"
        self.name = self.repo if self.github else f"{self.host}/{self.repo}"
        self.api = os.environ.get("KILOOP_API") or (
            "https://api.github.com" if self.github else f"https://{self.host}/api/v1")
        if self.github and not self.token and not shutil.which("gh"):
            raise Fehler("Kein Zugangstoken für das Dokumentationsrepo hinterlegt.")

        self.klon = daten.get("arbeitskopie") or os.environ.get("KILOOP_ARBEITSKOPIE", "")

    def ruf(self, methode, pfad, daten=None):
        pfad = f"repos/{self.repo}{pfad}"
        if self.github and not self.token:
            return self._ruf_gh(methode, pfad, daten)
        kopf = {"Accept": "application/json", "Content-Type": "application/json",
                "User-Agent": "kiloop-skill"}
        if self.token:
            kopf["Authorization"] = f"token {self.token}"
        anfrage = urllib.request.Request(
            f"{self.api}/{pfad}", method=methode, headers=kopf,
            data=None if daten is None else json.dumps(daten).encode())
        try:
            with urllib.request.urlopen(anfrage, timeout=30) as antwort:
                return json.load(antwort)
        except urllib.error.HTTPError as e:
            text = e.read().decode(errors="replace")
            try:
                text = json.loads(text)["message"]
            except (ValueError, KeyError, TypeError):
                text = text[:200]
            raise Fehler(f"{self.host} meldet {e.code}: {text}{hinweis(e.code)}", e.code)
        except OSError as e:
            server = "api.github.com" if self.github else self.host
            raise Fehler(
                f"{server} ist nicht erreichbar ({getattr(e, 'reason', e)}). Möglicherweise ist "
                f"{server} in den Netzwerkeinstellungen von Claude nicht freigegeben.")

    @staticmethod
    def _ruf_gh(methode, pfad, daten):
        befehl = ["gh", "api", "-X", methode, pfad]
        if daten is not None:
            befehl += ["--input", "-"]
        r = subprocess.run(befehl, capture_output=True, text=True,
                           input=None if daten is None else json.dumps(daten))
        if r.returncode:
            code = re.search(r"HTTP (\d+)", r.stderr)
            raise Fehler(f"GitHub meldet: {r.stderr.strip()[:300]}", int(code[1]) if code else None)
        return json.loads(r.stdout)

    def alle(self, pfad):
        trenner, ergebnis, seite = "&" if "?" in pfad else "?", {}, 1
        menge = "per_page=100" if self.github else "limit=50"
        while True:
            teil = self.ruf("GET", f"{pfad}{trenner}{menge}&page={seite}")
            neu = {x["id"]: x for x in teil if x["id"] not in ergebnis}
            ergebnis.update(neu)
            # Forgejo kürzt Seiten je nach Einstellung und liefert manche Listen immer ganz.
            # Fertig ist darum erst, wer nichts Neues mehr bekommt.
            if not neu or (self.github and len(teil) < 100):
                return list(ergebnis.values())
            seite += 1

    def zweig(self):
        """Repo, Commit und Baum des Hauptzweigs. Der Commit ist der Stand, auf dem gespeichert wird."""
        name = self.ruf("GET", "")["default_branch"]
        c = self.ruf("GET", f"/branches/{urllib.parse.quote(name, safe='')}")["commit"]
        return name, c.get("sha") or c["id"], c.get("commit", {}).get("tree", {}).get("sha")

    def hat(self, pfad):
        try:
            self.ruf("GET", f"/contents/{pfad}")
        except Fehler as e:
            if e.code == 404:
                return False
            raise
        return True

    def dateien(self, commit):
        """Alle Dateien eines Standes: Pfad -> Nummer des Inhalts."""
        eintraege, seite = [], 1
        while True:
            baum = self.ruf("GET", f"/git/trees/{commit}?recursive=1&page={seite}")
            eintraege += baum["tree"]
            if not baum.get("truncated"):
                break
            if self.github or not baum["tree"]:
                raise Fehler("Die Dokumentation ist zu gross, der Server liefert sie nicht vollständig.")
            seite += 1
        return {x["path"]: x["sha"] for x in eintraege if x["type"] == "blob"}

    def inhalt(self, sha):
        return base64.b64decode(self.ruf("GET", f"/git/blobs/{sha}")["content"])

    def schreibe(self, meldung, dateien, basis):
        """Alle Dateien in einem Commit ablegen, None löscht. basis ist das Ergebnis von zweig()
        und dateien(). Hat sich dort seither etwas geändert, folgt ein Konflikt."""
        (zweig, commit, baum), alt = basis
        dateien = {p: t for p, t in dateien.items() if t is not None or p in alt}
        try:
            if self.github:
                neu = self.ruf("POST", "/git/trees", {"base_tree": baum, "tree": [
                    {"path": p, "mode": "100644", "type": "blob",
                     **({"sha": None} if t is None else {"content": t})} for p, t in dateien.items()]})
                c = self.ruf("POST", "/git/commits",
                             {"message": meldung, "tree": neu["sha"], "parents": [commit]})
                self.ruf("PATCH", f"/git/refs/heads/{zweig}", {"sha": c["sha"], "force": False})
                return
            # Forgejo vergleicht bei jeder geänderten Datei die Nummer des alten Inhalts.
            self.ruf("POST", "/contents", {"message": meldung, "branch": zweig, "files": [
                {"path": p, "operation": "delete" if t is None else "update" if p in alt else "create",
                 **({"sha": alt[p]} if p in alt else {}),
                 **({} if t is None else {"content": base64.b64encode(t.encode()).decode()})}
                for p, t in dateien.items()]})
        except Fehler as e:
            # Die Server melden es verschieden (409, 422, Gitea auch 403). Sicher ist nur der Vergleich.
            if self.zweig()[1] != commit:
                raise Konflikt(f"Nicht gespeichert, das Repo hat sich gleichzeitig geändert. {e}", e.code)
            raise


class Klon(Git):
    """Dateien über einen Klon lesen und schreiben, für Umgebungen, in denen nur git schreiben darf."""

    def git(self, *args, eingabe=None, **umgebung):
        r = subprocess.run(["git", "-C", self.klon, *args], capture_output=True, input=eingabe,
                           env={**os.environ, **umgebung})
        if r.returncode:
            raise Fehler(f"git {args[0]} meldet: {r.stderr.decode(errors='replace').strip()[:300]}")
        return r.stdout

    def zweig(self):
        adresse = self.git("remote", "get-url", "origin").decode().strip().removesuffix(".git").rstrip("/")
        if not re.search(rf"[/:]{re.escape(self.repo)}$", adresse):
            raise Fehler(f"{self.klon} ist kein Klon von {self.repo}.")
        kopf = re.search(r"^ref: refs/heads/(\S+)\tHEAD$", self.git("ls-remote", "--symref", "origin", "HEAD").decode(), re.M)
        if not kopf:
            raise Fehler("Das Repo ist noch leer.", 404)
        self.git("fetch", "-q", "origin", f"refs/heads/{kopf[1]}")
        return kopf[1], self.git("rev-parse", "FETCH_HEAD").decode().strip(), None

    def hat(self, pfad):
        return pfad in self.dateien(self.zweig()[1])

    def dateien(self, commit):
        zeilen = self.git("ls-tree", "-r", "-z", commit).decode().split("\0")
        teile = [(kopf.split(), pfad) for kopf, _, pfad in (z.partition("\t") for z in zeilen if z)]
        return {pfad: k[2] for k, pfad in teile if k[1] == "blob"}

    def inhalt(self, sha):
        return self.git("cat-file", "blob", sha)

    def schreibe(self, meldung, dateien, basis):
        (zweig, commit, _), alt = basis
        with tempfile.TemporaryDirectory() as t:
            index = {"GIT_INDEX_FILE": f"{t}/index"}
            self.git("read-tree", commit, **index)
            for p, inhalt in dateien.items():
                if inhalt is not None:
                    sha = self.git("hash-object", "-w", "--stdin", eingabe=inhalt.encode()).decode().strip()
                    self.git("update-index", "--add", "--cacheinfo", f"100644,{sha},{p}", **index)
                elif p in alt:
                    self.git("update-index", "--force-remove", "--", p, **index)
            baum = self.git("write-tree", **index).decode().strip()
        neu = self.git("commit-tree", baum, "-p", commit, "-F", "-", eingabe=meldung.encode()).decode().strip()
        try:
            self.git("push", "-q", "origin", f"{neu}:refs/heads/{zweig}")
        except Fehler as e:
            if self.zweig()[1] != commit:
                raise Konflikt(f"Nicht gespeichert, das Repo hat sich gleichzeitig geändert. {e}")
            raise


class Issues:
    """Das frühere Verfahren: Jede Anforderung ist ein Issue mit genau einem kiloop-Label."""
    openspec = False

    def __init__(self, git):
        self.git = git

    def alle(self):
        alle = self.git.alle("/issues?state=all" + ("" if self.git.github else "&type=issues"))
        return [i for i in alle if not i.get("pull_request") and set(namen(i)) & set(LABELS)]

    def hole(self, nr):
        issue = self.git.ruf("GET", f"/issues/{nr}")
        if issue.get("pull_request"):
            raise Fehler(f"#{nr} ist ein Pull Request, keine Anforderung.")
        if not set(namen(issue)) & set(LABELS):
            raise Fehler(f"#{nr} trägt kein kiloop-Label und ist darum keine Anforderung.")
        return issue

    def verlauf(self, issue):
        return self.git.alle(f"/issues/{issue['number']}/comments")

    def verlaeufe(self, issues):
        ergebnis = {}
        for k in self.git.alle("/issues/comments") if issues else []:
            if k["issue_url"]:  # Leer bei Forgejo: Kommentar zu einem Pull Request
                ergebnis.setdefault(int(k["issue_url"].rsplit("/", 1)[1]), []).append(k)
        return ergebnis

    def wissen(self):
        repo = self.git.ruf("GET", "")
        try:
            dateien = self.git.dateien(repo["default_branch"])
        except Fehler as e:
            if e.code == 409 or repo.get("empty"):  # Das Repo enthält noch keine Dateien.
                return {}
            raise Fehler(f"{UNLESBAR} {e}", e.code)
        return nur_wissen(dateien, self.git.ordner)

    def pruefen(self):
        if not self.git.ruf("GET", "").get("has_issues", True):
            raise Fehler("Im Dokumentationsrepo sind Issues ausgeschaltet.")
        self.sichere_labels()
        return ["Verfahren: Issues. Dieses Repo ist noch nicht auf OpenSpec umgestellt."]

    def erfasse(self, titel, text, stand_neu, **_):
        ids = self.sichere_labels()
        i = self.git.ruf("POST", "/issues", {
            "title": titel, "body": f"<!-- kiloop:anforderung -->\n{text}",
            "labels": [stand_neu if self.git.github else ids[stand_neu]]})
        if stand(i) != stand_neu:
            raise Fehler(f"#{i['number']} ist gespeichert, aber ohne Label. Nicht nochmals erfassen. "
                         "Dem Token fehlen vermutlich Schreibrechte.")
        return i

    def melde(self, issue, art, text, neu=None, anforderung=None, titel=None, **_):
        """Kommentar schreiben und danach, falls nötig, den Stand wechseln."""
        nr = issue["number"]
        # Zuerst der Text: Bricht es danach ab, bleibt der Entscheid offen und wiederholbar.
        if anforderung:
            daten = {"body": f"<!-- kiloop:anforderung -->\n{anforderung}"}
            if titel:
                daten["title"] = issue["title"] = titel
            self.git.ruf("PATCH", f"/issues/{nr}", daten)
        self.git.ruf("POST", f"/issues/{nr}/comments", {"body": vermerk(art, text)})
        if neu and stand(issue) != neu:
            try:
                self.setze_stand(issue, neu)
            except Fehler as e:
                raise Fehler(f"Der Kommentar in #{nr} ist gespeichert, der Stand aber nicht geändert: {e}\n"
                             f"Den Kommentar nicht nochmals senden, sondern: status {nr} \"{neu}\"")

    def setze_stand(self, issue, neu):
        if neu not in LABELS:
            raise Fehler(f"Den Stand «{neu}» gibt es nur mit OpenSpec.")
        if stand(self.setze_labels(issue, neu, offen=neu not in ERLEDIGT)) != neu:
            raise Fehler(f"{self.git.host} hat das Label «{neu}» nicht gesetzt. "
                         "Dem Token fehlen vermutlich Schreibrechte.")

    def setze_labels(self, issue, label, offen):
        """Genau ein kiloop-Label setzen, andere Labels behalten. Liefert das Issue danach."""
        ids = self.sichere_labels()
        nr, andere = issue["number"], [x for x in issue["labels"] if x["name"] not in LABELS]
        daten = {} if offen == (issue["state"] == "open") else {"state": "open" if offen else "closed"}
        if self.git.github:
            if not offen:
                daten["state_reason"] = ERLEDIGT[label]
            daten["labels"] = [x["name"] for x in andere] + [label]
            return self.git.ruf("PATCH", f"/issues/{nr}", daten)
        # Forgejo ändert Labels nur über eine eigene Adresse und mit ihren Nummern.
        labels = self.git.ruf("PUT", f"/issues/{nr}/labels",
                              {"labels": [x["id"] for x in andere] + [ids[label]]})
        if daten:
            self.git.ruf("PATCH", f"/issues/{nr}", daten)
        return {**issue, "labels": labels}

    def sichere_labels(self):
        """Fehlende Labels anlegen. Liefert die Nummern nach Name."""
        ids = {x["name"]: x["id"] for x in self.git.alle("/labels")}
        for name, (farbe, text) in LABELS.items():
            if name not in ids:
                farbe = farbe if self.git.github else f"#{farbe}"
                ids[name] = self.git.ruf("POST", "/labels", {
                    "name": name, "color": farbe, "description": text})["id"]
        return ids


KONFIG, NUMMER, CHANGES = "openspec/kiloop.json", "openspec/nummer.txt", "openspec/changes/"
UNLESBAR = "Die Dokumentation ist nicht lesbar, ein Abgleich ist nicht möglich."
# OpenSpec verlangt diese beiden Überschriften auf Englisch. Skills und Kunde sehen nur die deutschen.
KAPITEL = {"Worum es geht": "Why", "Gewünscht": "What Changes"}
FREIGABE = {"klein": "nur kleine Änderungen", "alles": "alles ohne offene Frage", "nichts": "nichts"}


class OpenSpec:
    """Jede Anforderung ist eine OpenSpec-Change. Der Stand steht in .openspec.yaml, das Gespräch in
    verlauf.md. Nach aussen sieht eine Anforderung gleich aus wie bei Issues."""
    openspec = True

    def __init__(self, git):
        self.git = git
        self.zweig = git.zweig()
        self.baum = git.dateien(self.zweig[1])
        self.speicher = {}
        try:
            self.konfig = json.loads(self.text(KONFIG))
            if self.konfig["freigabe"] not in FREIGABE:
                raise ValueError(f"«freigabe» muss eines davon sein: {', '.join(FREIGABE)}")
            self.stufen = self.konfig.get("stufen", [])
            for s in self.stufen:
                if not re.fullmatch(r"[a-z0-9-]+", s["name"]) or not s["titel"]:
                    raise ValueError(f"Ungültige Stufe {s}")
        except (ValueError, KeyError, TypeError) as e:
            raise Fehler(f"{KONFIG} ist nicht gültig: {e}")

    # Lesen

    def lade(self, pfade):
        """Gleichzeitig laden, denn ein Baum aus Modulen und Epics hat schnell Hunderte Dateien."""
        offen = sorted({self.baum[p] for p in pfade if p in self.baum} - set(self.speicher))
        with ThreadPoolExecutor(8) as pool:
            self.speicher.update(zip(offen, pool.map(self.git.inhalt, offen)))

    def text(self, pfad):
        if pfad not in self.baum:
            return ""
        self.lade([pfad])
        return self.speicher[self.baum[pfad]].decode("utf-8", "replace")

    def alle(self):
        ordner = [m[1] for p in self.baum if (m := re.fullmatch(
            CHANGES + r"((?:archive/\d{4}-\d\d-\d\d-)?\d{3,}-[a-z0-9-]+)/\.openspec\.yaml", p))]
        namen_ = (".openspec.yaml", "proposal.md", "verlauf.md", "tasks.md")
        self.lade(f"{CHANGES}{o}/{n}" for o in ordner for n in namen_)
        return [i for o in ordner if (i := self.anforderung(o))]

    def anforderung(self, ordner):
        pfad = f"{CHANGES}{ordner}"
        kopfdaten = self.text(f"{pfad}/.openspec.yaml")
        try:
            meta = {m[1]: json.loads(m[2])
                    for m in re.finditer(r"^x-kiloop-([a-z]+): (.+)$", kopfdaten, re.M)}
        except ValueError as e:
            raise Fehler(f"{pfad}/.openspec.yaml ist nicht gültig: {e}")
        if "nummer" not in meta:  # Eine gewöhnliche Change ohne kiloop
            return None
        titel, _, text = self.text(f"{pfad}/proposal.md").partition("\n")
        for deutsch, englisch in KAPITEL.items():
            text = re.sub(rf"^## {englisch}\s*$", f"## {deutsch}", text, flags=re.M)
        id_ = re.sub(r"^archive/\d{4}-\d\d-\d\d-", "", ordner)
        zeit = meta.get("erfasst", "")
        art = "tree" if self.git.github else "src/branch"
        i = {"number": meta["nummer"], "title": titel.removeprefix("#").strip(), "body": text.strip(),
             "labels": [{"name": meta.get("stand", "")}], "created_at": zeit,
             "updated_at": meta.get("geaendert", zeit), "id": id_, "pfad": pfad, "meta": meta,
             "archiviert": ordner.startswith("archive/"),
             "html_url": f"https://{self.git.host}/{self.git.repo}/{art}/{self.zweig[0]}/{pfad}",
             "aufgaben": re.findall(r"^- \[[ x]\] 1\.\d+ (\S+#\d+)$", self.text(f"{pfad}/tasks.md"), re.M)}
        i["comments"] = len(self.verlauf(i))
        return i

    def hole(self, nr):
        gefunden = [i for i in self.alle() if i["number"] == nr]
        if not gefunden:
            raise Fehler(f"Die Anforderung #{nr} gibt es nicht.")
        if len(gefunden) > 1:
            raise Fehler(f"Die Nummer {nr} ist doppelt vergeben: {', '.join(i['id'] for i in gefunden)}.")
        return gefunden[0]

    def verlauf(self, i):
        teile = re.split(r"^<!-- kiloop:([a-z-]+) ([\dTZ:-]+) -->$", self.text(f"{i['pfad']}/verlauf.md"), flags=re.M)
        return [{"body": f"<!-- kiloop:{art} -->\n{text.strip()}", "created_at": zeit}
                for art, zeit, text in zip(teile[1::3], teile[2::3], teile[3::3])]

    def verlaeufe(self, alle):
        return {i["number"]: self.verlauf(i) for i in alle}

    def regeln(self, i):
        """Was die Anforderung an den Regeln ändert: Bereich -> Text."""
        vorne = f"{i['pfad']}/specs/"
        pfade = [p for p in self.baum if p.startswith(vorne) and p.endswith("/spec.md")]
        self.lade(pfade)
        return {p[len(vorne):-len("/spec.md")]: self.text(p) for p in sorted(pfade)}

    def wissen(self):
        return {**nur_wissen({p: s for p, s in self.baum.items() if not p.startswith(CHANGES)}, self.git.ordner),
                # Die gültigen Regeln zählen immer, auch wenn nur ein anderer Ordner eingestellt ist.
                **{p: s for p, s in self.baum.items() if p.startswith("openspec/specs/") and p.endswith(".md")}}

    def pruefen(self):
        stufen = ", ".join(s["titel"] for s in self.stufen) or "keine"
        return ["Verfahren: OpenSpec.",
                f"Ohne Freigabe des Entwicklers: {FREIGABE[self.konfig['freigabe']]} "
                f"(«{self.konfig['freigabe']}» in {KONFIG}).", f"Stufen: {stufen}."]

    # Schreiben

    def speichere(self, meldung, dateien):
        self.git.schreibe(f"{meldung}\n\nMit kiloop gespeichert", dateien, (self.zweig, self.baum))

    def erfasse(self, titel, text, stand_neu, regeln=None, ohne_regeln=False, freigabe=""):
        zaehler = self.text(NUMMER).strip()
        nr = max([int(zaehler or 0)] + [i["number"] for i in self.alle()]) + 1
        id_ = f"{nr:03}-{kurzname(titel)}"
        pfad, zeit = f"{CHANGES}{id_}", jetzt()
        i = {"number": nr, "title": titel, "id": id_, "pfad": pfad, "labels": [{"name": stand_neu}],
             "html_url": id_}
        self.speichere(f"Anforderung {nr} erfasst: {titel}", {
            # Der Zähler ändert sich bei jedem Erfassen. So fällt auf, wenn zwei gleichzeitig speichern.
            NUMMER: f"{nr}\n",
            f"{pfad}/.openspec.yaml": setze_kopfdaten(
                f"schema: spec-driven\ncreated: {zeit[:10]}\n",
                {"nummer": nr, "stand": stand_neu, "freigabe": freigabe, "erfasst": zeit, "geaendert": zeit},
                ohne_regeln),
            f"{pfad}/verlauf.md": "# Verlauf\n",
            **self.inhalt(i, titel, text, regeln or {})})
        return i

    def inhalt(self, i, titel=None, text=None, regeln=None):
        """Dateien für einen neuen Text oder neue Regeln. Neue Regeln ersetzen alle bisherigen."""
        dateien = {}
        if text:
            for deutsch, englisch in KAPITEL.items():
                text, n = re.subn(rf"^## {deutsch}\s*$", f"## {englisch}\n", text, flags=re.M)
                if n != 1:
                    raise Fehler(f"Der Abschnitt «## {deutsch}» muss genau einmal vorkommen. Nichts gespeichert.")
        elif titel:
            text = self.text(f"{i['pfad']}/proposal.md").partition("\n")[2]
        if text:
            dateien[f"{i['pfad']}/proposal.md"] = f"# {titel or i['title']}\n\n{text.strip()}\n"
        if regeln:
            dateien.update({p: None for p in self.baum if p.startswith(f"{i['pfad']}/specs/")})
            for bereich, neu in regeln.items():
                pruefe_regeln(bereich, neu, self.text(f"openspec/specs/{bereich}/spec.md"))
                dateien[f"{i['pfad']}/specs/{bereich}/spec.md"] = neu.strip() + "\n"
        return dateien

    def melde(self, i, art, text, neu=None, anforderung=None, titel=None, regeln=None, ohne_regeln=None,
              meta=None, weitere=None):
        """Beitrag, Stand und alles Weitere in einem Commit."""
        if i["archiviert"]:
            raise Fehler(f"#{i['number']} ist abgeschlossen und archiviert. Erfass eine neue Anforderung, "
                         f"die auf #{i['number']} verweist.")
        zeit, pfad = jetzt(), i["pfad"]
        verlauf = self.text(f"{pfad}/verlauf.md").rstrip() or "# Verlauf"
        dateien = {
            **self.inhalt(i, titel, anforderung, regeln),
            f"{pfad}/verlauf.md": f"{verlauf}\n\n{vermerk(art, text, zeit)}\n",
            f"{pfad}/.openspec.yaml": setze_kopfdaten(
                self.text(f"{pfad}/.openspec.yaml"),
                {**(meta or {}), "stand": neu or stand(i), "geaendert": zeit},
                False if regeln else ohne_regeln),
            **(weitere or {})}
        if neu == ZURUECK:  # Nichts davon gilt je, darum ohne Umweg ins Archiv.
            ziel = f"{CHANGES}archive/{zeit[:10]}-{i['id']}"
            alte = [p for p in self.baum if p.startswith(f"{pfad}/")]
            self.lade(alte)
            inhalte = {p: dateien.pop(p, self.text(p)) for p in {*alte, *dateien} if p.startswith(f"{pfad}/")}
            dateien.update({ziel + p[len(pfad):]: t for p, t in inhalte.items() if t is not None})
            dateien.update({p: None for p in alte})
        self.speichere(f"Anforderung {i['number']}: {TYPEN[art][1]}", dateien)

    def setze_stand(self, i, neu):
        pfad = f"{i['pfad']}/.openspec.yaml"
        self.speichere(f"Anforderung {i['number']}: Stand berichtigt auf {neu}",
                       {pfad: setze_kopfdaten(self.text(pfad), {"stand": neu, "geaendert": jetzt()})})

    # Stufen und Feature-Flags

    def stufe(self, name):
        for s in self.stufen:
            if s["name"] == name:
                return s
        raise Fehler(f"Die Stufe «{name}» gibt es nicht. Eingerichtet: "
                     f"{', '.join(s['name'] for s in self.stufen) or 'keine'}.")

    def flags(self, name, text=None):
        """Geplante Auswahl einer Stufe: Flag -> an oder aus."""
        try:
            daten = json.loads(text if text is not None else self.text(f"stufen/{name}.json") or '{"flags": {}}')
            return {f: d["state"] == "ENABLED" and d["variants"][d["defaultVariant"]] is True
                    for f, d in daten["flags"].items()}
        except (ValueError, KeyError, TypeError) as e:
            raise Fehler(f"stufen/{name}.json ist nicht gültig: {e}")

    def ausgerollt(self, name):
        """Was wirklich läuft, pro Code-Repo."""
        try:
            return json.loads(self.text(f"stufen/ausgerollt/{name}.json") or '{"repos": {}}')["repos"]
        except (ValueError, KeyError) as e:
            raise Fehler(f"stufen/ausgerollt/{name}.json ist nicht gültig: {e}")

    def laeuft(self, i, name):
        """Läuft die Anforderung auf dieser Stufe wirklich, in allen betroffenen Code-Repos?"""
        repos = {a.rsplit("#", 1)[0] for a in i["aufgaben"]}
        dort = self.ausgerollt(name)
        return bool(repos) and all(i["id"] in dort.get(r, {}).get("an", []) for r in repos)

    def abwaehlen(self, i):
        """Dateien der Stufen, auf denen das Flag noch an ist, mit dem Flag auf aus."""
        return {f"stufen/{s['name']}.json": flagdatei({**flags, i["id"]: False})
                for s in self.stufen if (flags := self.flags(s["name"])).get(i["id"])}

    def stufenzeile(self, i):
        if not self.stufen or not i["meta"].get("flag"):
            return ""
        teile = []
        for s in self.stufen:
            an, laeuft = self.flags(s["name"]).get(i["id"], False), self.laeuft(i, s["name"])
            wort = ("läuft" if an else "läuft noch, abgewählt") if laeuft else ("ausgewählt, noch nicht ausgerollt" if an else "aus")
            teile.append(f"{s['titel']}: {wort}")
        return "Stufen: " + " | ".join(teile)


def oeffne(git):
    """OpenSpec, sobald openspec/kiloop.json im Repo liegt, sonst Issues."""
    try:
        neu = git.hat(KONFIG)
    except Fehler as e:
        raise Fehler(f"{UNLESBAR} {e}", e.code)
    return OpenSpec(git) if neu else Issues(git)


def nur_wissen(dateien, ordner):
    dateien = {p: s for p, s in dateien.items() if p.lower().endswith(WISSEN)}
    if ordner:
        dateien = {p: s for p, s in dateien.items() if p.startswith(ordner + "/")}
        if not dateien:
            raise Fehler(f"Im Ordner «{ordner}» liegt keine Dokumentation. Stimmt der Ordnername?")
    return dateien


def jetzt():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def kurzname(titel):
    text = titel.lower()
    for von, zu in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        text = text.replace(von, zu)
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    if len(text) > 40:
        text = text[:41].rpartition("-")[0] or text[:40]
    return text or "anforderung"


def vermerk(art, text, zeit=""):
    return f"<!-- kiloop:{art}{' ' + zeit if zeit else ''} -->\n**{TYPEN[art][1]}**\n\n{text.strip()}"


def setze_kopfdaten(text, werte, ohne_regeln=None):
    """Eigene Felder in .openspec.yaml setzen, alles andere bleibt. JSON-Werte sind gültiges YAML."""
    zeilen = {f"x-kiloop-{k}": json.dumps(v, ensure_ascii=False) for k, v in werte.items()}
    if ohne_regeln is not None:
        text = re.sub(r"^skip_specs:.*\n?", "", text, flags=re.M)
        if ohne_regeln:
            zeilen = {"skip_specs": "true", **zeilen}
    for feld, wert in zeilen.items():
        zeile = f"{feld}: {wert}"
        text, n = re.subn(rf"^{feld}:.*$", lambda _: zeile, text, flags=re.M)
        if not n:
            text = f"{text.rstrip()}\n{zeile}\n"
    return text


def anforderungen_in(text):
    """Name -> Szenarien, für einen Abschnitt oder eine gültige Spec."""
    return {t.partition("\n")[0].strip(): re.findall(r"^#### Scenario:\s*(.+?)\s*$", t, re.M)
            for t in re.split(r"^### Requirement:", text, flags=re.M)[1:]}


def pruefe_regeln(bereich, text, bisher):
    """Dieselben Bedingungen wie bei OpenSpec, damit das Archivieren später nicht scheitert."""
    def falsch(grund):
        raise Fehler(f"Regeln für «{bereich}»: {grund} Nichts gespeichert.")
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*(/[a-z0-9]+(-[a-z0-9]+)*)*", bereich):
        falsch("Der Bereich darf nur Kleinbuchstaben, Zahlen, Bindestriche und / enthalten.")
    alt, gesehen = anforderungen_in(bisher), set()
    teile = re.split(r"^## (ADDED|MODIFIED|REMOVED|RENAMED) Requirements[ \t]*$", text, flags=re.M)
    if len(teile) == 1:
        falsch("Es fehlt eine Überschrift wie «## ADDED Requirements».")
    for art, inhalt in zip(teile[1::2], teile[2::2]):
        if art == "RENAMED":
            for name in re.findall(r"FROM:\s*`?### Requirement:\s*(.+?)`?\s*$", inhalt, re.M):
                if name not in alt:
                    falsch(f"«{name}» gibt es heute nicht, umbenennen geht nicht.")
                alt[(re.search(r"TO:\s*`?### Requirement:\s*(.+?)`?\s*$", inhalt, re.M) or [0, ""])[1]] = alt[name]
            continue
        neue = anforderungen_in(inhalt)
        if not neue:
            falsch(f"Unter «{art}» steht kein «### Requirement: …».")
        for name, szenarien in neue.items():
            if name in gesehen:
                falsch(f"«{name}» kommt mehrfach vor.")
            gesehen.add(name)
            if art == "ADDED" and name in alt:
                falsch(f"«{name}» gibt es schon, dafür braucht es «MODIFIED».")
            if art != "ADDED" and name not in alt:
                falsch(f"«{name}» gibt es heute nicht, dafür braucht es «ADDED».")
            if art == "REMOVED":
                continue
            block = re.split(rf"^### Requirement:\s*{re.escape(name)}\s*$", inhalt, flags=re.M)[1]
            satz = re.split(r"^#{3,4} ", block, flags=re.M)[0]
            if not re.search(r"\b(MUST|SHALL)\b", satz):
                falsch(f"In «{name}» fehlt MUST im Satz unter der Überschrift.")
            if not szenarien:
                falsch(f"«{name}» braucht mindestens ein «#### Scenario: …».")
            fehlt = set(alt.get(name, [])) - set(szenarien)
            if fehlt:
                falsch(f"In «{name}» fehlen bestehende Szenarien: {', '.join(sorted(fehlt))}. "
                       "MODIFIED ersetzt die ganze Anforderung.")


def hinweis(code):
    return {
        401: " Das Token ist ungültig oder abgelaufen.",
        403: " Dem Token fehlt eine Berechtigung (nötig: Dateien lesen und schreiben, beim Verfahren mit "
             "Issues Dateien lesen und Issues schreiben), oder das Netzwerk sperrt den Zugriff.",
        404: " Repo oder Anforderung gibt es nicht, oder das Token hat keinen Zugriff.",
        410: " Im Dokumentationsrepo sind Issues ausgeschaltet.",
    }.get(code, "")


def namen(issue):
    return [x["name"] for x in issue["labels"]]


def stand(issue):
    gefunden = [n for n in STAENDE if n in namen(issue)]
    return gefunden[0] if len(gefunden) == 1 else "unklar: " + (", ".join(gefunden) or "kein Label")


def typ(text):
    m = MARKE.search(text or "")
    return m.group(1) if m and m.group(1) in TYPEN else None


def ohne_marke(text):
    return MARKE.sub("", text or "").strip()


GELESEN = {}


def lies(datei):
    try:
        if datei not in GELESEN:  # Bei einem Konflikt beginnt der Befehl nochmals von vorn.
            GELESEN[datei] = (sys.stdin.read() if datei == "-" else Path(datei).read_text(encoding="utf-8"))
        text = GELESEN[datei].strip()
    except (OSError, UnicodeDecodeError) as e:
        raise Fehler(f"Datei nicht lesbar: {e}")
    if not text:
        raise Fehler("Der Text ist leer.")
    # Fremde Marken im Text dürfen den Verlauf nicht verfälschen. Wiederholt, weil aus
    # verschachtelten Marken beim Entfernen eine neue entstehen kann.
    while MARKE.search(text):
        text = MARKE.sub("", text)
    if not text.strip():
        raise Fehler("Der Text ist leer.")
    return text


def erwarte(issue, *erlaubt):
    if stand(issue) not in erlaubt:
        raise Fehler(f"#{issue['number']} hat den Stand «{stand(issue)}». "
                     f"Möglich ist das nur bei: {', '.join(erlaubt)}. Nichts geändert.")


def gespeichert(i, neu=None):
    print(f"#{i['number']} {i['title']}: Beitrag gespeichert, Stand «{neu or stand(i)}».")


def nachzuarbeiten(i):
    """Zurückgezogen, als es schon Stories gab: Code und Flag können noch bestehen."""
    return (stand(i) == ZURUECK and bool(i.get("archiviert")) and not i["meta"].get("aufgeraeumt")
            and bool(i["aufgaben"] or i["meta"].get("flag")))


def nur_openspec(ablage):
    if not ablage.openspec:
        raise Fehler("Dieses Dokumentationsrepo läuft noch mit Issues. Der Befehl braucht OpenSpec, "
                     "siehe «einrichten».")


def cmd_wissen(ablage, a):
    """Dokumentation und alle Anforderungen als Dateien zum Durchsuchen ablegen."""
    dateien, alle = ablage.wissen(), ablage.alle()
    verlaeufe = ablage.verlaeufe(alle)
    ziel = Path(tempfile.mkdtemp(prefix="kiloop-wissen-")).resolve()
    print(f"Ordner: {ziel}\n\nDokumentation:")
    pfade = {p: (ziel / "dokumentation" / p).resolve() for p in dateien}
    for p, datei in pfade.items():
        if ziel not in datei.parents:
            raise Fehler(f"Unerlaubter Dateipfad im Repo: {p}")
    with ThreadPoolExecutor(8) as pool:
        inhalte = list(pool.map(ablage.git.inhalt, dateien.values()))
    for (p, datei), inhalt in zip(pfade.items(), inhalte):
        datei.parent.mkdir(parents=True, exist_ok=True)
        datei.write_bytes(inhalt)
        print(f"  dokumentation/{p} ({len(inhalt)} Zeichen)")
    if not dateien:
        print("  keine")

    print("\nAnforderungen, neueste zuerst:")
    (ziel / "anforderungen").mkdir()
    for i in sorted(alle, key=lambda i: -i["number"]):
        name = f"anforderungen/{i['number']:04}.md"
        verlauf = "\n".join(beitrag(k) for k in verlaeufe.get(i["number"], []))
        (ziel / name).write_text(f"{kopf(ablage, i)}\n{verlauf}\n", encoding="utf-8")
        print(f"  {name} | {stand(i)} | {i['created_at'][:10]} | {i['title']}")
    if not alle:
        print("  keine")


def cmd_pruefen(ablage, a):
    zeilen, dateien = ablage.pruefen(), ablage.wissen()
    print(f"Verbindung zu {ablage.git.name} steht.")
    print("\n".join(zeilen))
    print(f"Dokumentation: {len(dateien)} Textdateien lesbar.")
    if not ablage.git.ruf("GET", "").get("private"):
        print("WARNUNG: Dieses Repo ist öffentlich. Alle können die Anforderungen lesen.")


def cmd_liste(ablage, a):
    issues = alle = ablage.alle()
    if a.stand:
        issues = [i for i in alle if a.stand in namen(i)]
    elif not a.alle:
        issues = [i for i in alle if stand(i) not in ERLEDIGT]
    for i in sorted(issues, key=lambda i: -i["number"]):
        zeile = f"#{i['number']} | {stand(i)} | {i['title']} | geändert {i['updated_at'][:10]}"
        verlauf = (ablage.verlauf(i)
                   if stand(i) not in ERLEDIGT and i.get("comments") else [])
        if any("**Info:**" in (x["body"] or "") for x in [i, *verlauf]):
            zeile += " | mit Info zu Widerspruch"
        if verlauf:
            t = typ(verlauf[-1]["body"])
            zeile += f" | zuletzt: {TYPEN[t][1] if t else 'Kommentar direkt im Repo'}"
        print(zeile)
    if not issues:
        print("Keine Anforderungen gefunden.")
    if ablage.openspec and a.stand in (None, ZURUECK):
        for i in sorted(filter(nachzuarbeiten, alle), key=lambda i: i["number"]):
            print(f"FÜR DEN ENTWICKLER: #{i['number']} {i['title']} ist zurückgezogen, dazu kann es schon Code geben "
                  f"({', '.join(i['aufgaben']) or 'keine Story vermerkt'})."
                  + (" Das Flag ist noch ausgewählt." if ablage.abwaehlen(i) else "")
                  + f" Nächster Schritt: aufraeumen {i['number']}")


def kopf(ablage, i):
    zeilen = [f"#{i['number']} {i['title']}", f"Stand: {stand(i)}", f"Erfasst: {i['created_at'][:10]}",
              f"Link: {i['html_url']}"]
    text = ohne_marke(i["body"])
    if ablage.openspec:
        zeilen.insert(1, f"Change und Flag: {i['id']}")
        zeilen += [f"Umsetzung: {', '.join(i['aufgaben'])}"] if i["aufgaben"] else []
        zeilen += [z] if (z := ablage.stufenzeile(i)) else []
        text += "".join(f"\n\n### Regeln im Bereich «{b}»\n\n{r.strip()}" for b, r in ablage.regeln(i).items())
    return "\n".join(zeilen) + f"\n\n{text}"


def beitrag(k):
    t = typ(k["body"])
    wer = TYPEN[t][0] if t else f"direkt im Repo, Konto {k.get('user', {}).get('login', 'unbekannt')}"
    return f"\n--- {k['created_at'][:10]}, {wer}\n{ohne_marke(k['body'])}"


def cmd_offen(ablage, a):
    """Alles, was auf den Kunden wartet, mit dem Text der offenen Frage."""
    gruppen = {"RÜCKFRAGE": [], "ENTSCHEID": [], "MITTEILUNG": []}
    for i in ablage.alle():
        s = stand(i)
        if s not in (RUECKFRAGE, ENTSCHEID) and not i.get("comments"):
            continue
        verlauf = ablage.verlauf(i)
        if s == RUECKFRAGE:
            # Alles ab der letzten Rückfrage. Fehlt sie, wurde direkt im Repo gefragt.
            ab = max((n for n, k in enumerate(verlauf) if typ(k["body"]) == "rueckfrage"), default=0)
            gruppen["RÜCKFRAGE"].append((i, verlauf[ab:]))
        elif s == ENTSCHEID:
            gruppen["ENTSCHEID"].append((i, verlauf))
        elif typ(verlauf[-1]["body"]) == "mitteilung" and not i.get("archiviert"):
            gruppen["MITTEILUNG"].append((i, verlauf[-1:]))
    for art, eintraege in gruppen.items():
        for i, verlauf in sorted(eintraege, key=lambda e: e[0]["number"]):
            print(f"=== {art} #{i['number']} {i['title']}")
            if art == "ENTSCHEID":
                print(ohne_marke(i["body"]))
            print("\n".join(beitrag(k).strip() for k in verlauf) + "\n")
    print("Offen: " + ", ".join(f"{len(e)} {art}" for art, e in gruppen.items()))


def cmd_zeigen(ablage, a):
    i = ablage.hole(a.nr)
    print(kopf(ablage, i))
    for k in ablage.verlauf(i):
        print(beitrag(k))


def braucht_abgleich(text):
    """Ohne Abgleich mit dem bestehenden Wissen geht nichts an den Entwickler."""
    if not re.search(r"^## Abgleich\s*\n+\s*[^#\s]", text, re.M):
        raise Fehler("Der Abschnitt «## Abgleich» fehlt oder ist leer. Prüfe die Anforderung zuerst "
                     "mit «wissen» gegen das Bestehende. Nichts gespeichert.")


def lies_inhalt(ablage, a):
    """Neue Regeln und neuer Text aus den Angaben beim Aufruf."""
    regeln = {}
    for angabe in getattr(a, "regeln", None) or []:
        bereich, _, datei = angabe.partition("=")
        if not datei or bereich in regeln:
            raise Fehler("Regeln brauchen die Form BEREICH=DATEI, jeder Bereich nur einmal.")
        regeln[bereich] = lies(datei)
    ohne = getattr(a, "ohne_regeln", False)
    if (regeln or ohne) and not ablage.openspec:
        nur_openspec(ablage)
    if regeln and ohne:
        raise Fehler("Entweder --regeln oder --ohne-regeln.")
    text = lies(a.anforderung) if getattr(a, "anforderung", None) else None
    if text:
        braucht_abgleich(text)
    titel = " ".join((getattr(a, "titel", None) or "").split()) or None
    return {"anforderung": text, "titel": titel, "regeln": regeln or None, "ohne_regeln": ohne or None}


def naechster_stand(ablage, a, text, regeln, ohne_regeln):
    """Geht die Anforderung direkt in die Umsetzung oder zuerst zum Entwickler?"""
    if not ablage.openspec:
        if a.direkt:
            nur_openspec(ablage)
        return NEU
    if not regeln and not ohne_regeln:
        raise Fehler("Es fehlen die Regeln (--regeln BEREICH=DATEI). Ändert sich an den Regeln wirklich "
                     "nichts, zum Beispiel bei einem Fehler, dann --ohne-regeln. Nichts gespeichert.")
    if not a.direkt:
        return NEU
    grenze, gruende = ablage.konfig["freigabe"], []
    if grenze == "nichts":
        gruende.append("in diesem Projekt sieht der Entwickler jede Anforderung zuerst")
    if re.search(r"^## Offen\s*\n+\s*[^#\s]", text, re.M):
        gruende.append("es ist noch etwas offen")
    if grenze == "klein" and "**Info:**" in text:
        gruende.append("sie widerspricht etwas Früherem")
    if grenze == "klein" and len(regeln or {}) > 1:
        gruende.append("sie betrifft mehrere Bereiche")
    if gruende:
        print(f"Nicht direkt freigegeben, der Entwickler sieht sie zuerst: {', '.join(gruende)}.")
        return NEU
    return FREIGEGEBEN


def cmd_erfassen(ablage, a):
    text, neu = lies(a.datei), lies_inhalt(ablage, a)
    braucht_abgleich(text)
    if a.entscheid_offen and a.direkt:
        raise Fehler("Ein offener Entscheid kann nicht direkt in die Umsetzung.")
    s = ENTSCHEID if a.entscheid_offen else naechster_stand(ablage, a, text, neu["regeln"], neu["ohne_regeln"])
    i = ablage.erfasse(neu["titel"], text, s, regeln=neu["regeln"], ohne_regeln=neu["ohne_regeln"],
                       freigabe="Kunde" if s == FREIGEGEBEN else "")
    print(f"Erfasst als #{i['number']}, Stand «{s}»: {i['title']}\n{i['html_url']}")


def cmd_entscheiden(ablage, a):
    i, text, neu = ablage.hole(a.nr), lies(a.datei), lies_inhalt(ablage, a)
    erwarte(i, ENTSCHEID)
    s = naechster_stand(ablage, a, neu["anforderung"], neu["regeln"], neu["ohne_regeln"])
    ablage.melde(i, "entscheid", text, s, **neu, meta={"freigabe": "Kunde"} if s == FREIGEGEBEN else None)
    gespeichert(i, s)


def cmd_antworten(ablage, a):
    i, text, neu = ablage.hole(a.nr), lies(a.datei), lies_inhalt(ablage, a)
    geaendert = any(neu.values())
    if geaendert and not ablage.openspec:
        nur_openspec(ablage)
    if a.nicht_geloest:
        erwarte(i, GELOEST)
        art, s = "nicht-geloest", NEU
    elif stand(i) == RUECKFRAGE:
        # Besteht schon eine Story, geht es mit «In Arbeit» weiter.
        relevant = [t for t in (typ(k["body"]) for k in ablage.verlauf(i)) if t in ("uebernommen", "nicht-geloest")]
        art, s = "frage" if a.frage else "antwort", IN_ARBEIT if relevant and relevant[-1] == "uebernommen" else NEU
    else:
        art, s = "frage" if a.frage else "ergaenzung", None
        # Freigegeben war der alte Inhalt, nicht der neue.
        if geaendert and stand(i) == FREIGEGEBEN:
            s = NEU
    ablage.melde(i, art, text, s, **neu, meta={"freigabe": ""} if s == NEU else None)
    gespeichert(i, s)


def cmd_zurueckziehen(ablage, a):
    i, text = ablage.hole(a.nr), lies(a.datei)
    erwarte(i, ENTSCHEID, NEU, RUECKFRAGE, FREIGEGEBEN, IN_ARBEIT)
    try:
        # Kein Code soll sich mehr einschalten, der zu nichts mehr gehört.
        weitere = ablage.abwaehlen(i) if ablage.openspec else {}
    except Fehler:  # Eine fehlerhafte Datei einer Stufe ist Sache des Entwicklers.
        weitere = {}
    try:
        ablage.melde(i, "zurueckgezogen", text, ZURUECK, weitere=weitere)
    except Konflikt:
        raise
    except Fehler:
        if not weitere:
            raise
        # Das Token des Kunden darf die Stufen vielleicht nicht ändern. Dann wählt «aufraeumen» ab.
        ablage.melde(i, "zurueckgezogen", text, ZURUECK)
    gespeichert(i, ZURUECK)
    if ablage.openspec and i["aufgaben"]:
        print("Dazu gibt es schon Stories. Der Entwickler sieht das in seiner Übersicht.")


def cmd_mitteilen(ablage, a):
    i = ablage.hole(a.nr)
    ablage.melde(i, "mitteilung", lies(a.datei))
    gespeichert(i)


def cmd_fragen(ablage, a):
    i, text = ablage.hole(a.nr), lies(a.datei)
    erwarte(i, NEU, FREIGEGEBEN, IN_ARBEIT, RUECKFRAGE)
    ablage.melde(i, "rueckfrage", text, RUECKFRAGE)
    gespeichert(i, RUECKFRAGE)


def cmd_freigeben(ablage, a):
    nur_openspec(ablage)
    i, neu = ablage.hole(a.nr), lies_inhalt(ablage, a)
    erwarte(i, NEU)
    ohne = re.search(r"^skip_specs: true$", ablage.text(f"{i['pfad']}/.openspec.yaml"), re.M)
    if not (neu["regeln"] or neu["ohne_regeln"] or ohne or ablage.regeln(i)):
        raise Fehler("Die Anforderung hat noch keine Regeln. Gib sie mit --regeln BEREICH=DATEI mit. Nichts geändert.")
    text = lies(a.datei) if a.datei else "Die Anforderung ist geprüft und zur Umsetzung freigegeben."
    ablage.melde(i, "freigegeben", text, FREIGEGEBEN, **neu, meta={"freigabe": "Entwickler"})
    gespeichert(i, FREIGEGEBEN)


def aufgaben_text(i, refs, flag, fertig=()):
    """tasks.md: ein Punkt pro Issue im Code-Repo, danach das Entfernen des Flags."""
    haken = lambda name: "x" if name in fertig else " "
    text = "# Tasks\n\n## 1. Umsetzung\n\n" + "".join(
        f"- [{haken('issues')}] 1.{n} {r}\n" for n, r in enumerate(refs, 1))
    if flag:
        text += ("\n## 2. Aufräumen\n\n"
                 f"- [{haken('flag')}] 2.1 Flag `{i['id']}` aus dem Code entfernen, sobald es überall läuft\n")
    return text


def flagdatei(flags):
    """Format von flagd, damit jede Umsetzung von OpenFeature es lesen kann."""
    return json.dumps({"$schema": "https://flagd.dev/schema/v0/flags.json", "flags": {
        f: {"state": "ENABLED", "variants": {"an": True, "aus": False}, "defaultVariant": "an" if an else "aus"}
        for f, an in sorted(flags.items())}}, indent=2, ensure_ascii=False) + "\n"


def cmd_uebernehmen(ablage, a):
    i = ablage.hole(a.nr)
    text = lies(a.datei) if a.datei else "Die Anforderung ist geprüft und zur Umsetzung aufgenommen."
    if not ablage.openspec:
        erwarte(i, NEU)
        ablage.melde(i, "uebernommen", text, IN_ARBEIT)
        return gespeichert(i, IN_ARBEIT)
    erwarte(i, FREIGEGEBEN)
    if not a.aufgabe:
        raise Fehler("Es fehlt --aufgabe konto/repo#NUMMER, eine pro Issue in den Code-Repos. Nichts geändert.")
    for r in a.aufgabe:
        if not re.fullmatch(r"[\w.-]+(/[\w.-]+)+#\d+", r):
            raise Fehler(f"«{r}» ist kein Verweis wie konto/repo#12. Nichts geändert.")
    # Nach «noch nicht gelöst» kommen neue Issues zu den alten, und das Flag bleibt.
    refs = list(dict.fromkeys(i["aufgaben"] + a.aufgabe))
    flag = bool(i["meta"].get("flag")) or bool(ablage.stufen and not a.ohne_flag)
    weitere = {f"{i['pfad']}/tasks.md": aufgaben_text(i, refs, flag)}
    if flag:
        for s in ablage.stufen:
            flags = ablage.flags(s["name"])
            flags.setdefault(i["id"], bool(s.get("automatisch")))
            weitere[f"stufen/{s['name']}.json"] = flagdatei(flags)
    ablage.melde(i, "uebernommen", text, IN_ARBEIT, meta={"flag": flag}, weitere=weitere)
    gespeichert(i, IN_ARBEIT)
    print(f"Flag: {i['id']}" if flag else "Ohne Flag.")


def cmd_geloest(ablage, a):
    i, text = ablage.hole(a.nr), lies(a.datei)
    erwarte(i, IN_ARBEIT)
    weitere = {}
    if ablage.openspec:
        flag = bool(i["meta"].get("flag"))
        for s in ablage.stufen if flag else []:
            if s.get("produktiv") and not ablage.laeuft(i, s["name"]) and not a.bestaetigt:
                raise Fehler(f"Laut stufen/ausgerollt/{s['name']}.json läuft #{a.nr} noch nicht auf {s['titel']}. "
                             "Hat der Entwickler geprüft, dass es dort doch läuft: --bestaetigt. Nichts geändert.")
        weitere[f"{i['pfad']}/tasks.md"] = aufgaben_text(i, i["aufgaben"], flag, ("issues",))
    ablage.melde(i, "geloest", text, GELOEST, weitere=weitere)
    gespeichert(i, GELOEST)
    if ablage.openspec:
        print("Nächster Schritt: " + (f"Flag aus dem Code entfernen, sobald es überall läuft, dann «aufraeumen {a.nr}»."
                                      if flag else f"openspec archive {i['id']} --yes"))


def cmd_status(ablage, a):
    i = ablage.hole(a.nr)
    if i.get("archiviert"):
        raise Fehler(f"#{a.nr} ist archiviert.")
    ablage.setze_stand(i, a.stand)
    print(f"#{a.nr} {i['title']}: Stand «{a.stand}».")


def cmd_stufen(ablage, a):
    """Pro Anforderung mit Flag: was läuft, was ist ausgewählt?"""
    nur_openspec(ablage)
    if not ablage.stufen:
        return print("In diesem Projekt sind keine Stufen eingerichtet.")
    alle = [i for i in ablage.alle() if i["meta"].get("flag") and (not i["archiviert"] or nachzuarbeiten(i))]
    for i in sorted(alle, key=lambda i: i["number"]):
        print(f"#{i['number']} {i['title']} | {stand(i)} | {ablage.stufenzeile(i).removeprefix('Stufen: ')}"
              + (f" | noch aufzuräumen: aufraeumen {i['number']}" if i["archiviert"] else ""))
    if not alle:
        print("Keine Anforderung hat gerade ein Flag.")
    for s in ablage.stufen:
        for repo, d in sorted(ablage.ausgerollt(s["name"]).items()):
            print(f"{s['titel']}: {repo} ausgerollt am {d['zeit'][:10]}, Code {d['code'][:10]}")
        fremd = set(ablage.flags(s["name"])) - {i["id"] for i in alle}
        if fremd:
            print(f"ACHTUNG: stufen/{s['name']}.json enthält Flags ohne laufende Anforderung: {', '.join(sorted(fremd))}")


def cmd_auswahl(ablage, a):
    """Die Auswahl für das nächste Ausrollen ändern. Es ändert sich dadurch noch nichts auf der Stufe."""
    nur_openspec(ablage)
    s, flags = ablage.stufe(a.stufe), ablage.flags(a.stufe)
    if set(a.an) & set(a.aus) or not a.an + a.aus:
        raise Fehler("Gib mit --an und --aus an, was sich ändert, jede Nummer nur einmal.")
    alle, zeilen = {i["number"]: i for i in ablage.alle()}, []
    for nr in a.an + a.aus:
        i = alle.get(nr)
        if i and nachzuarbeiten(i):
            raise Fehler(f"#{nr} ist zurückgezogen. Abwählen und entfernen geht mit «aufraeumen {nr}». Nichts geändert.")
        if not i or i["archiviert"] or not i["meta"].get("flag"):
            raise Fehler(f"#{nr} hat kein Flag und lässt sich nicht einzeln auswählen. Nichts geändert.")
        an = nr in a.an
        if flags.get(i["id"], False) != an:
            zeilen.append(f"#{nr} {i['title']}: {'an' if an else 'aus'}")
        flags[i["id"]] = an
    if not zeilen:
        return print(f"Die Auswahl für {s['titel']} ist schon so.")
    ablage.speichere(f"Auswahl für {s['titel']}: " + ", ".join(f"{'an' if n in a.an else 'aus'} {n}" for n in a.an + a.aus),
                     {f"stufen/{a.stufe}.json": flagdatei(flags)})
    print(f"Auswahl für {s['titel']} gespeichert, wirksam ab dem nächsten Ausrollen:\n  " + "\n  ".join(zeilen))


def cmd_ausgerollt(ablage, a):
    """Nach dem Ausrollen festhalten, was wirklich läuft."""
    nur_openspec(ablage)
    s, commit = ablage.stufe(a.stufe), a.auswahl or ablage.zweig[1]
    if not re.fullmatch(r"[\w.-]+(/[\w.-]+)+", a.repo):
        raise Fehler(f"«{a.repo}» ist kein Repo wie konto/repo.")
    text = None
    if a.auswahl:  # Es zählt die Auswahl, die ausgerollt wurde, nicht die von heute.
        sha = ablage.git.dateien(a.auswahl).get(f"stufen/{a.stufe}.json")
        if not sha:
            raise Fehler(f"Im Stand {a.auswahl} gibt es stufen/{a.stufe}.json nicht.")
        text = ablage.git.inhalt(sha).decode()
    repos = ablage.ausgerollt(a.stufe)
    repos[a.repo] = {"zeit": jetzt(), "code": a.code, "auswahl": commit,
                     "an": sorted(f for f, an in ablage.flags(a.stufe, text).items() if an)}
    ablage.speichere(f"Ausgerollt auf {s['titel']}: {a.repo}", {f"stufen/ausgerollt/{a.stufe}.json": json.dumps(
        {"stufe": a.stufe, "repos": dict(sorted(repos.items()))}, indent=2, ensure_ascii=False) + "\n"})
    print(f"Festgehalten: {a.repo} läuft auf {s['titel']} mit {len(repos[a.repo]['an'])} Flags.")


def raeume_zurueckgezogenes_auf(ablage, i, code_entfernt):
    """Zurückgezogenes darf überall sofort aus sein. Der Eintrag fällt erst weg, wenn der Code weg ist."""
    nr, pfad = i["number"], i["pfad"]
    if not nachzuarbeiten(i):
        raise Fehler(f"#{nr} ist zurückgezogen, und es gibt nichts aufzuräumen. Nichts geändert.")
    if not code_entfernt:
        if weitere := ablage.abwaehlen(i):
            ablage.speichere(f"Anforderung {nr}: zurückgezogen, auf allen Stufen abgewählt", weitere)
            print(f"#{nr} ist auf allen Stufen abgewählt, wirksam ab dem nächsten Ausrollen.")
        print(f"ACHTUNG: #{nr} ist zurückgezogen, der Code dazu kann aber noch bestehen"
              f"{': ' + ', '.join(i['aufgaben']) if i['aufgaben'] else ''}. Der Eintrag bleibt, bis er entfernt ist. "
              f"Ist das geschehen: aufraeumen {nr} --code-entfernt")
        return
    weitere = {f"{pfad}/.openspec.yaml": setze_kopfdaten(
        ablage.text(f"{pfad}/.openspec.yaml"), {"flag": False, "aufgeraeumt": True, "geaendert": jetzt()})}
    if aufgaben := ablage.text(f"{pfad}/tasks.md"):
        weitere[f"{pfad}/tasks.md"] = aufgaben.replace("- [ ] 2.1 ", "- [x] 2.1 ")
    for s in ablage.stufen:
        flags = ablage.flags(s["name"])
        if flags.pop(i["id"], None) is not None:
            weitere[f"stufen/{s['name']}.json"] = flagdatei(flags)
    ablage.speichere(f"Anforderung {nr}: Zurückgezogenes aufgeräumt", weitere)
    print(f"#{nr} ist aufgeräumt, auf keiner Stufe steht noch ein Flag dazu. Archiviert ist sie schon.")


def cmd_aufraeumen(ablage, a):
    """Das Flag aus den Stufen nehmen, nachdem es aus dem Code entfernt ist."""
    nur_openspec(ablage)
    i = ablage.hole(a.nr)
    if stand(i) == ZURUECK:
        return raeume_zurueckgezogenes_auf(ablage, i, a.code_entfernt)
    erwarte(i, GELOEST)
    if i["archiviert"] or not i["meta"].get("flag"):
        raise Fehler(f"#{a.nr} hat kein Flag mehr. Nichts geändert.")
    if not a.code_entfernt:
        raise Fehler("Zuerst muss das Flag aus dem Code entfernt und das auf allen Stufen ausgerollt sein, "
                     "sonst schaltet sich die Funktion ab. Ist das geschehen: --code-entfernt. Nichts geändert.")
    aus = [s["titel"] for s in ablage.stufen if not ablage.flags(s["name"]).get(i["id"])]
    if aus:
        raise Fehler(f"Auf {', '.join(aus)} ist #{a.nr} nicht ausgewählt. Nichts geändert.")
    weitere = {f"{i['pfad']}/tasks.md": aufgaben_text(i, i["aufgaben"], True, ("issues", "flag")),
               f"{i['pfad']}/.openspec.yaml": setze_kopfdaten(
                   ablage.text(f"{i['pfad']}/.openspec.yaml"), {"flag": False, "geaendert": jetzt()})}
    for s in ablage.stufen:
        flags = ablage.flags(s["name"])
        del flags[i["id"]]
        weitere[f"stufen/{s['name']}.json"] = flagdatei(flags)
    ablage.speichere(f"Anforderung {a.nr}: Flag entfernt", weitere)
    print(f"Flag {i['id']} entfernt. Nächster Schritt: openspec archive {i['id']} --yes")


def cmd_doku(ablage, a):
    """Die Regeln, wie sie auf einer Stufe gelten: gültige Specs plus alles, was dort läuft."""
    nur_openspec(ablage)
    s, programm = ablage.stufe(a.stufe), shutil.which("openspec")
    if not programm:
        raise Fehler("Dafür braucht es das Programm openspec: npm install -g @fission-ai/openspec")
    ziel = Path(a.ziel).resolve()
    if ziel.exists() and any(ziel.iterdir()):
        raise Fehler(f"Der Ordner {ziel} ist nicht leer.")
    dabei = []
    for i in sorted(ablage.alle(), key=lambda i: i["number"]):
        if i["archiviert"] or stand(i) not in (IN_ARBEIT, GELOEST) or not ablage.regeln(i):
            continue
        if i["meta"].get("flag"):
            an = ablage.flags(a.stufe).get(i["id"], False) if a.geplant else ablage.laeuft(i, a.stufe)
        else:  # Ohne Flag gilt, was gelöst ist, überall.
            an = stand(i) == GELOEST
        if an:
            dabei.append(i)
    with tempfile.TemporaryDirectory() as t:
        vorne = ("openspec/specs/", "openspec/config.yaml", *(f"{i['pfad']}/" for i in dabei))
        pfade = [p for p in ablage.baum if p.startswith(vorne)]
        ablage.lade(pfade)
        wurzel = Path(t).resolve()
        (wurzel / "openspec/specs").mkdir(parents=True)
        for p in pfade:
            datei = (wurzel / p).resolve()
            if wurzel not in datei.parents:
                raise Fehler(f"Unerlaubter Dateipfad im Repo: {p}")
            datei.parent.mkdir(parents=True, exist_ok=True)
            datei.write_text(ablage.text(p), encoding="utf-8")
        for i in dabei:
            r = subprocess.run([programm, "archive", i["id"], "--yes"], cwd=wurzel, capture_output=True, text=True,
                               env={**os.environ, "OPENSPEC_TELEMETRY": "0", "DO_NOT_TRACK": "1"})
            if (wurzel / i["pfad"]).exists():
                raise Fehler(f"#{i['number']} lässt sich nicht einfügen:\n{(r.stdout + r.stderr).strip()}")
        shutil.copytree(wurzel / "openspec/specs", ziel, dirs_exist_ok=True)
    print(f"Regeln für {s['titel']} in {ziel}. Zusätzlich zu den gültigen Regeln enthalten: "
          + (", ".join(f"#{i['number']} {i['title']}" for i in dabei) or "nichts"))


VORLAGE = """schema: spec-driven

context: |
  Sprache: Deutsch (Schweiz), «ss» statt Eszett.
  Alle Texte sind auf Deutsch. Englisch bleiben nur die Überschriften von OpenSpec
  (Why, What Changes, ADDED/MODIFIED/REMOVED Requirements, Requirement, Scenario)
  und die Wörter MUST, SHALL, WHEN, THEN und AND.
  Eine Change entspricht einer Anforderung des Kunden. Was einzeln ausgerollt werden soll,
  ist eine eigene Change.
  Stand, Verlauf, Aufgaben und Stufen schreibt nur kiloop.py aus den kiloop-Skills.
"""


def cmd_einrichten(ablage, a):
    """Ein Dokumentationsrepo auf OpenSpec umstellen."""
    if ablage.openspec:
        raise Fehler("Dieses Dokumentationsrepo ist schon eingerichtet. Nichts geändert.")
    git = ablage.git
    offen = [i for i in ablage.alle() if stand(i) not in ERLEDIGT]
    if offen:
        raise Fehler(f"Es gibt noch offene Anforderungen als Issues: {', '.join('#' + str(i['number']) for i in offen)}. "
                     "Schliess sie zuerst ab. Nichts geändert.")
    namen_ = [] if a.ohne_stufen else [x.strip() for x in a.stufen.split(",")]
    if any(not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", n) for n in namen_) or len(set(namen_)) != len(namen_):
        raise Fehler("Stufen brauchen eindeutige Namen aus Kleinbuchstaben, Zahlen und Bindestrichen.")
    stufen = [{"name": n, "titel": n.replace("-", " ").capitalize()} for n in namen_]
    if stufen:
        stufen[0]["automatisch"] = stufen[-1]["produktiv"] = True
    try:
        zweig = git.zweig()
        baum = git.dateien(zweig[1])
    except Fehler as e:
        if e.code in (404, 409):
            raise Fehler("Das Repo ist noch leer. Leg zuerst eine README.md an. Nichts geändert.")
        raise
    # Nummern gehen nach den alten Issues weiter, damit keine doppelt vorkommt.
    nummer = max([i["number"] for i in ablage.alle()], default=0)
    dateien = {KONFIG: json.dumps({"freigabe": a.freigabe, "stufen": stufen}, indent=2, ensure_ascii=False) + "\n",
               NUMMER: f"{nummer}\n", "openspec/config.yaml": VORLAGE,
               "openspec/specs/.gitkeep": "", "openspec/changes/archive/.gitkeep": "",
               **{f"stufen/{n}.json": flagdatei({}) for n in namen_}}
    neu = {p: t for p, t in dateien.items() if p not in baum}
    git.schreibe("OpenSpec für kiloop einrichten", neu, (zweig, baum))
    print("Eingerichtet:\n  " + "\n  ".join(neu))


def main():
    p = argparse.ArgumentParser(description="kiloop-Anforderungen lesen und bearbeiten")
    p.add_argument("--config", help="JSON-Datei mit repo und token")
    u = p.add_subparsers(dest="befehl", required=True)

    def befehl(name, funktion, hilfe, nr=True, datei=None):
        b = u.add_parser(name, help=hilfe)
        b.set_defaults(funktion=funktion)
        if nr:
            b.add_argument("nr", type=int, help="Nummer der Anforderung")
        if datei is not None:
            b.add_argument("--datei", required=datei, help="Textdatei, oder - für die Standardeingabe")
        return b

    def inhalt(b, anforderung=True):
        b.add_argument("--regeln", action="append", metavar="BEREICH=DATEI",
                       help="was sich an den Regeln ändert, im Format von OpenSpec, pro Bereich einmal")
        b.add_argument("--ohne-regeln", action="store_true", help="die Regeln bleiben, wie sie sind")
        if anforderung:
            b.add_argument("--anforderung", help="Datei mit dem angepassten Text der Anforderung")
            b.add_argument("--titel", help="neuer Titel, falls der alte nicht mehr stimmt")

    direkt = "kleine Änderung, geht ohne Freigabe des Entwicklers in die Umsetzung"

    befehl("pruefen", cmd_pruefen, "Verbindung prüfen", nr=False)
    b = befehl("einrichten", cmd_einrichten, "Entwickler: Repo auf OpenSpec umstellen", nr=False)
    b.add_argument("--freigabe", choices=list(FREIGABE), default="klein",
                   help="was ohne Freigabe des Entwicklers in die Umsetzung darf")
    b.add_argument("--stufen", default="dev,test-1,test-2,prod",
                   help="die erste schaltet Neues automatisch ein, die letzte ist produktiv")
    b.add_argument("--ohne-stufen", action="store_true", help="ohne Stufen und Feature-Flags")
    befehl("wissen", cmd_wissen, "Dokumentation und Anforderungen herunterladen", nr=False)
    b = befehl("liste", cmd_liste, "Offene Anforderungen auflisten", nr=False)
    b.add_argument("--stand", choices=STAENDE)
    b.add_argument("--alle", action="store_true", help="auch gelöste und zurückgezogene")
    befehl("offen", cmd_offen, "Kunde: alles, was auf ihn wartet", nr=False)
    befehl("zeigen", cmd_zeigen, "Anforderung mit Verlauf zeigen")
    b = befehl("erfassen", cmd_erfassen, "Kunde: neue Anforderung", nr=False, datei=True)
    b.add_argument("--titel", required=True)
    b.add_argument("--entscheid-offen", action="store_true",
                   help="Widerspruch noch nicht entschieden, geht noch nicht an den Entwickler")
    b.add_argument("--direkt", action="store_true", help=direkt)
    inhalt(b, anforderung=False)
    b = befehl("entscheiden", cmd_entscheiden, "Kunde: offenen Widerspruch entscheiden", datei=True)
    b.add_argument("--anforderung", required=True, help="Datei mit dem angepassten Text der Anforderung")
    b.add_argument("--titel", help="neuer Titel, falls der alte nicht mehr stimmt")
    b.add_argument("--direkt", action="store_true", help=direkt)
    inhalt(b, anforderung=False)
    b = befehl("antworten", cmd_antworten, "Kunde: antworten oder ergänzen", datei=True)
    art = b.add_mutually_exclusive_group()
    art.add_argument("--nicht-geloest", action="store_true", help="gelöste Anforderung wieder öffnen")
    art.add_argument("--frage", action="store_true", help="der Kunde fragt den Entwickler etwas")
    inhalt(b)
    befehl("zurueckziehen", cmd_zurueckziehen, "Kunde: Anforderung zurückziehen", datei=True)
    befehl("mitteilen", cmd_mitteilen, "Entwickler: Mitteilung ohne neuen Stand", datei=True)
    befehl("fragen", cmd_fragen, "Entwickler: Rückfrage stellen", datei=True)
    inhalt(befehl("freigeben", cmd_freigeben, "Entwickler: zur Umsetzung freigeben", datei=False))
    b = befehl("uebernehmen", cmd_uebernehmen, "Entwickler: Issues in den Code-Repos bestehen", datei=False)
    b.add_argument("--aufgabe", action="append", metavar="KONTO/REPO#NR", help="Issue im Code-Repo, mehrfach möglich")
    b.add_argument("--ohne-flag", action="store_true", help="lässt sich nicht einzeln ausrollen")
    b = befehl("geloest", cmd_geloest, "Entwickler: gelöst melden", datei=True)
    b.add_argument("--bestaetigt", action="store_true", help="läuft produktiv, obwohl es nicht festgehalten ist")
    befehl("stufen", cmd_stufen, "Entwickler: was läuft auf welcher Stufe?", nr=False)
    b = befehl("auswahl", cmd_auswahl, "Entwickler: Auswahl für das nächste Ausrollen ändern", nr=False)
    b.add_argument("stufe")
    b.add_argument("--an", type=int, nargs="+", default=[], metavar="NR")
    b.add_argument("--aus", type=int, nargs="+", default=[], metavar="NR")
    b = befehl("ausgerollt", cmd_ausgerollt, "Nach dem Ausrollen: festhalten, was läuft", nr=False)
    b.add_argument("stufe")
    b.add_argument("--repo", required=True, help="Code-Repo, konto/repo")
    b.add_argument("--code", required=True, help="Commit des Codes")
    b.add_argument("--auswahl", help="Commit des Dokumentationsrepos, aus dem die Auswahl stammt")
    b = befehl("aufraeumen", cmd_aufraeumen, "Entwickler: Flag entfernen, wenn es überall läuft oder zurückgezogen ist")
    b.add_argument("--code-entfernt", action="store_true", help="der Code fragt das Flag nicht mehr ab")
    b = befehl("doku", cmd_doku, "Regeln, wie sie auf einer Stufe gelten", nr=False)
    b.add_argument("stufe")
    b.add_argument("--ziel", required=True, help="leerer Ordner")
    b.add_argument("--geplant", action="store_true", help="die Auswahl statt dem, was ausgerollt ist")
    b = befehl("status", cmd_status, "Nur den Stand korrigieren")
    b.add_argument("stand", choices=STAENDE)
    a = p.parse_args()
    try:
        git = Git(a.config)
        if git.klon:
            git = Klon(a.config)
        for versuch in range(5):
            try:
                a.funktion(oeffne(git), a)
                break
            except Konflikt:
                if versuch == 4:
                    raise
                time.sleep(random.uniform(0.2, 1) * (versuch + 1))
    except Fehler as e:
        print(f"FEHLER: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
