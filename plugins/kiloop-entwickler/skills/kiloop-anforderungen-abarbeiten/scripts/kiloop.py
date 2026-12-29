#!/usr/bin/env python3
"""Zugriff auf die Anforderungen im kiloop-Dokumentationsrepo (Issues auf GitHub oder Forgejo).

Diese Datei liegt identisch in beiden kiloop-Skills. Sie braucht nur Python 3.

Verbindung, in dieser Reihenfolge:
  1. --config DATEI, eine JSON-Datei mit {"repo": "...", "token": "...", "ordner": "..."}
  2. Umgebungsvariablen KILOOP_REPO, KILOOP_TOKEN und KILOOP_ORDNER
  3. kiloop.json im Ordner des Skills, gleicher Aufbau wie bei --config
repo ist die Adresse, zum Beispiel https://git.example.ch/konto/name. Ohne Server ist
GitHub gemeint, jeder andere Server gilt als Forgejo (auch Gitea). ordner ist freiwillig
und beschränkt die Dokumentation auf einen Ordner im Repo.
Fehlt bei GitHub das Token, wird ein angemeldetes GitHub-Programm `gh` verwendet.
"""
import argparse
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ENTSCHEID, NEU, RUECKFRAGE, IN_ARBEIT, GELOEST, ZURUECK = (
    "Entscheid offen", "Neue Anforderung", "Rückfrage", "In Arbeit", "Gelöst", "Zurückgezogen")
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
    "uebernommen": ("entwickler", "In Arbeit"),
    "geloest": ("entwickler", "Gelöst"),
}
# Geschrieben wird «kiloop». Beiträge von vor der Umbenennung tragen «klario» und gelten gleich.
MARKE = re.compile(r"<!-- (?:kiloop|klario):([a-z-]+) -->")


# Dateien, die als Wissen gelten.
WISSEN = (".md", ".mdx", ".txt", ".adoc", ".rst")


class Fehler(Exception):
    def __init__(self, text, code=None):
        super().__init__(text)
        self.code = code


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

    def issues(self):
        alle = self.alle("/issues?state=all" + ("" if self.github else "&type=issues"))
        return [i for i in alle if not i.get("pull_request") and set(namen(i)) & set(LABELS)]

    def neues_issue(self, titel, text, label):
        ids = sichere_labels(self)
        return self.ruf("POST", "/issues", {
            "title": titel, "body": text, "labels": [label if self.github else ids[label]]})

    def setze_labels(self, issue, label, offen):
        """Genau ein kiloop-Label setzen, andere Labels behalten. Liefert das Issue danach."""
        ids = sichere_labels(self)
        nr, andere = issue["number"], [x for x in issue["labels"] if x["name"] not in LABELS]
        daten = {} if offen == (issue["state"] == "open") else {"state": "open" if offen else "closed"}
        if self.github:
            if not offen:
                daten["state_reason"] = ERLEDIGT[label]
            daten["labels"] = [x["name"] for x in andere] + [label]
            return self.ruf("PATCH", f"/issues/{nr}", daten)
        # Forgejo ändert Labels nur über eine eigene Adresse und mit ihren Nummern.
        labels = self.ruf("PUT", f"/issues/{nr}/labels",
                          {"labels": [x["id"] for x in andere] + [ids[label]]})
        if daten:
            self.ruf("PATCH", f"/issues/{nr}", daten)
        return {**issue, "labels": labels}


def hinweis(code):
    return {
        401: " Das Token ist ungültig oder abgelaufen.",
        403: " Dem Token fehlt eine Berechtigung (nötig: Issues lesen und schreiben, Dateien lesen), "
             "oder das Netzwerk sperrt den Zugriff.",
        404: " Repo oder Anforderung gibt es nicht, oder das Token hat keinen Zugriff.",
        410: " Im Dokumentationsrepo sind Issues ausgeschaltet.",
    }.get(code, "")


def namen(issue):
    return [x["name"] for x in issue["labels"]]


def stand(issue):
    gefunden = [n for n in LABELS if n in namen(issue)]
    return gefunden[0] if len(gefunden) == 1 else "unklar: " + (", ".join(gefunden) or "kein Label")


def typ(text):
    m = MARKE.search(text or "")
    return m.group(1) if m and m.group(1) in TYPEN else None


def ohne_marke(text):
    return MARKE.sub("", text or "").strip()


def lies(datei):
    try:
        text = (sys.stdin.read() if datei == "-" else
                open(datei, encoding="utf-8").read()).strip()
    except OSError as e:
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


def hole(gh, nr):
    issue = gh.ruf("GET", f"/issues/{nr}")
    if issue.get("pull_request"):
        raise Fehler(f"#{nr} ist ein Pull Request, keine Anforderung.")
    if not set(namen(issue)) & set(LABELS):
        raise Fehler(f"#{nr} trägt kein kiloop-Label und ist darum keine Anforderung.")
    return issue


def erwarte(issue, *erlaubt):
    if stand(issue) not in erlaubt:
        raise Fehler(f"#{issue['number']} hat den Stand «{stand(issue)}». "
                     f"Möglich ist das nur bei: {', '.join(erlaubt)}. Nichts geändert.")


def sichere_labels(gh):
    """Fehlende Labels anlegen. Liefert die Nummern nach Name."""
    ids = {x["name"]: x["id"] for x in gh.alle("/labels")}
    for name, (farbe, text) in LABELS.items():
        if name not in ids:
            farbe = farbe if gh.github else f"#{farbe}"
            ids[name] = gh.ruf("POST", "/labels", {
                "name": name, "color": farbe, "description": text})["id"]
    return ids


def setze_stand(gh, issue, neu):
    if stand(gh.setze_labels(issue, neu, offen=neu not in ERLEDIGT)) != neu:
        raise Fehler(f"{gh.host} hat das Label «{neu}» nicht gesetzt. "
                     "Dem Token fehlen vermutlich Schreibrechte.")


def melde(gh, issue, art, text, neu=None):
    """Kommentar schreiben und danach, falls nötig, den Stand wechseln."""
    nr = issue["number"]
    gh.ruf("POST", f"/issues/{nr}/comments",
           {"body": f"<!-- kiloop:{art} -->\n**{TYPEN[art][1]}**\n\n{text}"})
    if neu and (stand(issue) != neu):
        try:
            setze_stand(gh, issue, neu)
        except Fehler as e:
            raise Fehler(f"Der Kommentar in #{nr} ist gespeichert, der Stand aber nicht geändert: {e}\n"
                         f"Den Kommentar nicht nochmals senden, sondern: status {nr} \"{neu}\"")
    print(f"#{nr} {issue['title']}: Kommentar gespeichert, Stand «{neu or stand(issue)}».")


def wissensdateien(gh, repo):
    eintraege, seite = [], 1
    while True:
        try:
            baum = gh.ruf("GET", f"/git/trees/{repo['default_branch']}?recursive=1&page={seite}")
        except Fehler as e:
            if e.code == 409 or repo.get("empty"):  # Das Repo enthält noch keine Dateien.
                return []
            raise Fehler(f"Die Dokumentation ist nicht lesbar, ein Abgleich ist nicht möglich. {e}", e.code)
        eintraege += baum["tree"]
        if not baum.get("truncated"):
            break
        if gh.github or not baum["tree"]:
            raise Fehler("Die Dokumentation ist zu gross, der Server liefert sie nicht vollständig.")
        seite += 1
    dateien = [x for x in eintraege if x["type"] == "blob" and x["path"].lower().endswith(WISSEN)]
    if gh.ordner:
        dateien = [x for x in dateien if x["path"].startswith(gh.ordner + "/")]
        if not dateien:
            raise Fehler(f"Im Ordner «{gh.ordner}» liegt keine Dokumentation. Stimmt der Ordnername?")
    return dateien


def cmd_wissen(gh, a):
    """Dokumentation und alle Anforderungen als Dateien zum Durchsuchen ablegen."""
    dateien = wissensdateien(gh, gh.ruf("GET", ""))
    issues = gh.issues()
    kommentare = {}
    for k in gh.alle("/issues/comments") if issues else []:
        if not k["issue_url"]:  # Forgejo: Kommentar zu einem Pull Request
            continue
        kommentare.setdefault(int(k["issue_url"].rsplit("/", 1)[1]), []).append(k)

    ziel = Path(tempfile.mkdtemp(prefix="kiloop-wissen-")).resolve()
    print(f"Ordner: {ziel}\n\nDokumentation:")
    pfade = [(ziel / "dokumentation" / x["path"]).resolve() for x in dateien]
    for x, datei in zip(dateien, pfade):
        if ziel not in datei.parents:
            raise Fehler(f"Unerlaubter Dateipfad im Repo: {x['path']}")
    # Gleichzeitig laden, denn ein Baum aus Modulen und Epics hat schnell Hunderte Dateien.
    with ThreadPoolExecutor(8) as pool:
        inhalte = list(pool.map(
            lambda x: base64.b64decode(gh.ruf("GET", f"/git/blobs/{x['sha']}")["content"]), dateien))
    for x, datei, inhalt in zip(dateien, pfade, inhalte):
        datei.parent.mkdir(parents=True, exist_ok=True)
        datei.write_bytes(inhalt)
        print(f"  dokumentation/{x['path']} ({len(inhalt)} Zeichen)")
    if not dateien:
        print("  keine")

    print("\nAnforderungen, neueste zuerst:")
    (ziel / "anforderungen").mkdir()
    for i in sorted(issues, key=lambda i: -i["number"]):
        name = f"anforderungen/{i['number']:04}.md"
        verlauf = "\n".join(beitrag(k) for k in kommentare.get(i["number"], []))
        (ziel / name).write_text(f"{kopf(i)}\n{verlauf}\n", encoding="utf-8")
        print(f"  {name} | {stand(i)} | {i['created_at'][:10]} | {i['title']}")
    if not issues:
        print("  keine")


def cmd_pruefen(gh, a):
    repo = gh.ruf("GET", "")
    if not repo.get("has_issues", True):
        raise Fehler("Im Dokumentationsrepo sind Issues ausgeschaltet.")
    sichere_labels(gh)
    dateien = wissensdateien(gh, repo)
    print(f"Verbindung zu {gh.name} steht, die Labels sind vorhanden.")
    print(f"Dokumentation: {len(dateien)} Textdateien lesbar.")
    if not repo.get("private"):
        print("WARNUNG: Dieses Repo ist öffentlich. Alle können die Anforderungen lesen.")


def cmd_liste(gh, a):
    issues = gh.issues()
    if a.stand:
        issues = [i for i in issues if a.stand in namen(i)]
    elif not a.alle:
        issues = [i for i in issues if stand(i) not in ERLEDIGT]
    for i in issues:
        zeile = f"#{i['number']} | {stand(i)} | {i['title']} | geändert {i['updated_at'][:10]}"
        verlauf = (gh.alle(f"/issues/{i['number']}/comments")
                   if stand(i) not in ERLEDIGT and i.get("comments") else [])
        if any("**Info:**" in (x["body"] or "") for x in [i, *verlauf]):
            zeile += " | mit Info zu Widerspruch"
        if verlauf:
            t = typ(verlauf[-1]["body"])
            zeile += f" | zuletzt: {TYPEN[t][1] if t else 'Kommentar direkt im Repo'}"
        print(zeile)
    if not issues:
        print("Keine Anforderungen gefunden.")


def kopf(i):
    return (f"#{i['number']} {i['title']}\nStand: {stand(i)}\nErfasst: {i['created_at'][:10]}\n"
            f"Link: {i['html_url']}\n\n{ohne_marke(i['body'])}")


def beitrag(k):
    t = typ(k["body"])
    wer = TYPEN[t][0] if t else f"direkt im Repo, Konto {k['user']['login']}"
    return f"\n--- {k['created_at'][:10]}, {wer}\n{ohne_marke(k['body'])}"


def cmd_offen(gh, a):
    """Alles, was auf den Kunden wartet, mit dem Text der offenen Frage."""
    gruppen = {"RÜCKFRAGE": [], "ENTSCHEID": [], "MITTEILUNG": []}
    for i in gh.issues():
        s = stand(i)
        if s not in (RUECKFRAGE, ENTSCHEID) and not i.get("comments"):
            continue
        verlauf = gh.alle(f"/issues/{i['number']}/comments")
        if s == RUECKFRAGE:
            # Alles ab der letzten Rückfrage. Fehlt sie, wurde direkt im Repo gefragt.
            ab = max((n for n, k in enumerate(verlauf) if typ(k["body"]) == "rueckfrage"), default=0)
            gruppen["RÜCKFRAGE"].append((i, verlauf[ab:]))
        elif s == ENTSCHEID:
            gruppen["ENTSCHEID"].append((i, verlauf))
        elif typ(verlauf[-1]["body"]) == "mitteilung":
            gruppen["MITTEILUNG"].append((i, verlauf[-1:]))
    for art, eintraege in gruppen.items():
        for i, verlauf in sorted(eintraege, key=lambda e: e[0]["number"]):
            print(f"=== {art} #{i['number']} {i['title']}")
            if art == "ENTSCHEID":
                print(ohne_marke(i["body"]))
            print("\n".join(beitrag(k).strip() for k in verlauf) + "\n")
    print("Offen: " + ", ".join(f"{len(e)} {art}" for art, e in gruppen.items()))


def cmd_zeigen(gh, a):
    print(kopf(hole(gh, a.nr)))
    for k in gh.alle(f"/issues/{a.nr}/comments"):
        print(beitrag(k))


def braucht_abgleich(text):
    """Ohne Abgleich mit dem bestehenden Wissen geht nichts an den Entwickler."""
    if not re.search(r"^## Abgleich\s*\n+\s*[^#\s]", text, re.M):
        raise Fehler("Der Abschnitt «## Abgleich» fehlt oder ist leer. Prüfe die Anforderung zuerst "
                     "mit «wissen» gegen das Bestehende. Nichts gespeichert.")


def cmd_erfassen(gh, a):
    text = lies(a.datei)
    braucht_abgleich(text)
    neu = ENTSCHEID if a.entscheid_offen else NEU
    i = gh.neues_issue(a.titel.strip(), f"<!-- kiloop:anforderung -->\n{text}", neu)
    if stand(i) != neu:
        raise Fehler(f"#{i['number']} ist gespeichert, aber ohne Label. Nicht nochmals erfassen. "
                     "Dem Token fehlen vermutlich Schreibrechte.")
    print(f"Erfasst als #{i['number']}, Stand «{neu}»: {i['title']}\n{i['html_url']}")


def cmd_entscheiden(gh, a):
    i, text = hole(gh, a.nr), lies(a.datei)
    erwarte(i, ENTSCHEID)
    anforderung = lies(a.anforderung)
    braucht_abgleich(anforderung)
    # Zuerst der Text: Bricht es danach ab, bleibt der Entscheid offen und wiederholbar.
    daten = {"body": f"<!-- kiloop:anforderung -->\n{anforderung}"}
    if a.titel:
        daten["title"] = i["title"] = a.titel.strip()
    gh.ruf("PATCH", f"/issues/{a.nr}", daten)
    melde(gh, i, "entscheid", text, NEU)


def cmd_antworten(gh, a):
    i, text = hole(gh, a.nr), lies(a.datei)
    if a.nicht_geloest:
        erwarte(i, GELOEST)
        return melde(gh, i, "nicht-geloest", text, NEU)
    if stand(i) != RUECKFRAGE:
        return melde(gh, i, "frage" if a.frage else "ergaenzung", text)
    # Besteht schon eine Story, geht es mit «In Arbeit» weiter.
    arten = [typ(k["body"]) for k in gh.alle(f"/issues/{a.nr}/comments")]
    relevant = [t for t in arten if t in ("uebernommen", "nicht-geloest")]
    neu = IN_ARBEIT if relevant and relevant[-1] == "uebernommen" else NEU
    melde(gh, i, "frage" if a.frage else "antwort", text, neu)


def cmd_zurueckziehen(gh, a):
    i, text = hole(gh, a.nr), lies(a.datei)
    erwarte(i, ENTSCHEID, NEU, RUECKFRAGE, IN_ARBEIT)
    melde(gh, i, "zurueckgezogen", text, ZURUECK)


def cmd_mitteilen(gh, a):
    melde(gh, hole(gh, a.nr), "mitteilung", lies(a.datei))


def cmd_fragen(gh, a):
    i, text = hole(gh, a.nr), lies(a.datei)
    erwarte(i, NEU, IN_ARBEIT, RUECKFRAGE)
    melde(gh, i, "rueckfrage", text, RUECKFRAGE)


def cmd_uebernehmen(gh, a):
    i = hole(gh, a.nr)
    erwarte(i, NEU)
    text = lies(a.datei) if a.datei else "Die Anforderung ist geprüft und zur Umsetzung aufgenommen."
    melde(gh, i, "uebernommen", text, IN_ARBEIT)


def cmd_geloest(gh, a):
    i, text = hole(gh, a.nr), lies(a.datei)
    erwarte(i, IN_ARBEIT)
    melde(gh, i, "geloest", text, GELOEST)


def cmd_status(gh, a):
    i = hole(gh, a.nr)
    setze_stand(gh, i, a.stand)
    print(f"#{a.nr} {i['title']}: Stand «{a.stand}».")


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

    befehl("pruefen", cmd_pruefen, "Verbindung prüfen, Labels anlegen", nr=False)
    befehl("wissen", cmd_wissen, "Dokumentation und Anforderungen herunterladen", nr=False)
    b = befehl("liste", cmd_liste, "Offene Anforderungen auflisten", nr=False)
    b.add_argument("--stand", choices=list(LABELS))
    b.add_argument("--alle", action="store_true", help="auch gelöste und zurückgezogene")
    befehl("offen", cmd_offen, "Kunde: alles, was auf ihn wartet", nr=False)
    befehl("zeigen", cmd_zeigen, "Anforderung mit Verlauf zeigen")
    b = befehl("erfassen", cmd_erfassen, "Kunde: neue Anforderung", nr=False, datei=True)
    b.add_argument("--titel", required=True)
    b.add_argument("--entscheid-offen", action="store_true",
                   help="Widerspruch noch nicht entschieden, geht noch nicht an den Entwickler")
    b = befehl("entscheiden", cmd_entscheiden, "Kunde: offenen Widerspruch entscheiden", datei=True)
    b.add_argument("--anforderung", required=True, help="Datei mit dem angepassten Text der Anforderung")
    b.add_argument("--titel", help="neuer Titel, falls der alte nicht mehr stimmt")
    b = befehl("antworten", cmd_antworten, "Kunde: antworten oder ergänzen", datei=True)
    art = b.add_mutually_exclusive_group()
    art.add_argument("--nicht-geloest", action="store_true", help="gelöste Anforderung wieder öffnen")
    art.add_argument("--frage", action="store_true", help="der Kunde fragt den Entwickler etwas")
    befehl("zurueckziehen", cmd_zurueckziehen, "Kunde: Anforderung zurückziehen", datei=True)
    befehl("mitteilen", cmd_mitteilen, "Entwickler: Mitteilung ohne neuen Stand", datei=True)
    befehl("fragen", cmd_fragen, "Entwickler: Rückfrage stellen", datei=True)
    befehl("uebernehmen", cmd_uebernehmen, "Entwickler: als Story aufgenommen", datei=False)
    befehl("geloest", cmd_geloest, "Entwickler: gelöst melden", datei=True)
    b = befehl("status", cmd_status, "Nur das Label korrigieren")
    b.add_argument("stand", choices=list(LABELS))
    a = p.parse_args()
    try:
        a.funktion(Git(a.config), a)
    except Fehler as e:
        print(f"FEHLER: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
