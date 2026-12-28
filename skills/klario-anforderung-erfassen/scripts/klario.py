#!/usr/bin/env python3
"""Zugriff auf die Anforderungen im Klario-Dokumentationsrepo (GitHub Issues).

Diese Datei liegt identisch in beiden Klario-Skills. Sie braucht nur Python 3.

Verbindung, in dieser Reihenfolge:
  1. --config DATEI, eine JSON-Datei mit {"repo": "konto/name", "token": "..."}
  2. Umgebungsvariablen KLARIO_REPO und KLARIO_TOKEN
Fehlt das Token, wird ein angemeldetes GitHub-Programm `gh` verwendet.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request

NEU, RUECKFRAGE, IN_ARBEIT, GELOEST = (
    "Neue Anforderung", "Rückfrage", "In Arbeit", "Gelöst")
LABELS = {
    NEU: ("1d76db", "Erfasst, noch nicht geprüft"),
    RUECKFRAGE: ("fbca04", "Der Entwickler braucht eine Antwort vom Kunden"),
    IN_ARBEIT: ("8250df", "Als Story aufgenommen"),
    GELOEST: ("0e8a16", "Umgesetzt und zurückgemeldet"),
}
# Typ -> (Absender, Überschrift). Die Überschrift ist nötig, weil Kunde und
# Entwickler auf GitHub unter demselben Konto erscheinen können.
TYPEN = {
    "anforderung": ("kunde", None),
    "antwort": ("kunde", "Antwort des Kunden"),
    "ergaenzung": ("kunde", "Ergänzung des Kunden"),
    "nicht-geloest": ("kunde", "Der Kunde meldet: noch nicht gelöst"),
    "rueckfrage": ("entwickler", "Rückfrage des Entwicklers"),
    "uebernommen": ("entwickler", "In Arbeit"),
    "geloest": ("entwickler", "Gelöst"),
}
MARKE = re.compile(r"<!-- klario:([a-z-]+) -->")


class Fehler(Exception):
    pass


class GitHub:
    def __init__(self, config=None):
        daten = {}
        if config:
            try:
                with open(config, encoding="utf-8") as f:
                    daten = json.load(f)
            except (OSError, ValueError) as e:
                raise Fehler(f"Konfiguration {config} ist nicht lesbar: {e}")
        self.repo = daten.get("repo") or os.environ.get("KLARIO_REPO", "")
        self.token = daten.get("token") or os.environ.get("KLARIO_TOKEN", "")
        self.api = os.environ.get("KLARIO_API", "https://api.github.com")
        self.repo = re.sub(r"^https://github\.com/|(\.git)?/?$", "", self.repo.strip())
        if not re.fullmatch(r"[\w.-]+/[\w.-]+", self.repo):
            raise Fehler("Kein Dokumentationsrepo angegeben (erwartet: konto/name).")
        if not self.token and not shutil.which("gh"):
            raise Fehler("Kein Zugangstoken für das Dokumentationsrepo hinterlegt.")

    def ruf(self, methode, pfad, daten=None):
        pfad = f"repos/{self.repo}{pfad}"
        if not self.token:
            return self._ruf_gh(methode, pfad, daten)
        anfrage = urllib.request.Request(
            f"{self.api}/{pfad}", method=methode,
            data=None if daten is None else json.dumps(daten).encode(),
            headers={"Authorization": f"Bearer {self.token}",
                     "Accept": "application/vnd.github+json",
                     "Content-Type": "application/json",
                     "User-Agent": "klario-skill"})
        try:
            with urllib.request.urlopen(anfrage, timeout=30) as antwort:
                return json.load(antwort)
        except urllib.error.HTTPError as e:
            text = e.read().decode(errors="replace")
            try:
                text = json.loads(text)["message"]
            except (ValueError, KeyError, TypeError):
                text = text[:200]
            raise Fehler(f"GitHub meldet {e.code}: {text}{hinweis(e.code)}")
        except OSError as e:
            raise Fehler(
                f"GitHub ist nicht erreichbar ({getattr(e, 'reason', e)}). Möglicherweise ist "
                "api.github.com in den Netzwerkeinstellungen von Claude nicht freigegeben.")

    @staticmethod
    def _ruf_gh(methode, pfad, daten):
        befehl = ["gh", "api", "-X", methode, pfad]
        if daten is not None:
            befehl += ["--input", "-"]
        r = subprocess.run(befehl, capture_output=True, text=True,
                           input=None if daten is None else json.dumps(daten))
        if r.returncode:
            raise Fehler(f"GitHub meldet: {r.stderr.strip()[:300]}")
        return json.loads(r.stdout)

    def alle(self, pfad):
        trenner, seite, ergebnis = "&" if "?" in pfad else "?", 1, []
        while True:
            teil = self.ruf("GET", f"{pfad}{trenner}per_page=100&page={seite}")
            ergebnis += teil
            if len(teil) < 100:
                return ergebnis
            seite += 1


def hinweis(code):
    return {
        401: " Das Token ist ungültig oder abgelaufen.",
        403: " Dem Token fehlt eine Berechtigung (nötig: Issues lesen und schreiben), "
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
    # Fremde Marken im Text dürfen den Verlauf nicht verfälschen.
    return MARKE.sub("", text)


def hole(gh, nr):
    issue = gh.ruf("GET", f"/issues/{nr}")
    if "pull_request" in issue:
        raise Fehler(f"#{nr} ist ein Pull Request, keine Anforderung.")
    if not set(namen(issue)) & set(LABELS):
        raise Fehler(f"#{nr} trägt kein Klario-Label und ist darum keine Anforderung.")
    return issue


def erwarte(issue, *erlaubt):
    if stand(issue) not in erlaubt:
        raise Fehler(f"#{issue['number']} hat den Stand «{stand(issue)}». "
                     f"Möglich ist das nur bei: {', '.join(erlaubt)}. Nichts geändert.")


def sichere_labels(gh):
    vorhanden = {x["name"].lower() for x in gh.alle("/labels")}
    for name, (farbe, text) in LABELS.items():
        if name.lower() not in vorhanden:
            gh.ruf("POST", "/labels", {"name": name, "color": farbe, "description": text})


def setze_stand(gh, issue, neu):
    """Genau ein Klario-Label setzen, andere Labels behalten."""
    daten = {"labels": [n for n in namen(issue) if n not in LABELS] + [neu]}
    if neu == GELOEST:
        daten.update(state="closed", state_reason="completed")
    elif issue["state"] == "closed":
        daten["state"] = "open"
    ergebnis = gh.ruf("PATCH", f"/issues/{issue['number']}", daten)
    if stand(ergebnis) != neu:
        raise Fehler(f"GitHub hat das Label «{neu}» nicht gesetzt. "
                     "Dem Token fehlen vermutlich Schreibrechte.")


def melde(gh, issue, art, text, neu=None):
    """Kommentar schreiben und danach, falls nötig, den Stand wechseln."""
    nr = issue["number"]
    gh.ruf("POST", f"/issues/{nr}/comments",
           {"body": f"<!-- klario:{art} -->\n**{TYPEN[art][1]}**\n\n{text}"})
    if neu and (stand(issue) != neu):
        try:
            sichere_labels(gh)
            setze_stand(gh, issue, neu)
        except Fehler as e:
            raise Fehler(f"Der Kommentar in #{nr} ist gespeichert, der Stand aber nicht geändert: {e}\n"
                         f"Den Kommentar nicht nochmals senden, sondern: status {nr} \"{neu}\"")
    print(f"#{nr} {issue['title']}: Kommentar gespeichert, Stand «{neu or stand(issue)}».")


def cmd_pruefen(gh, a):
    repo = gh.ruf("GET", "")
    if not repo.get("has_issues", True):
        raise Fehler("Im Dokumentationsrepo sind Issues ausgeschaltet.")
    sichere_labels(gh)
    print(f"Verbindung zu {gh.repo} steht, die Labels sind vorhanden.")
    if not repo.get("private"):
        print("WARNUNG: Dieses Repo ist öffentlich. Alle können die Anforderungen lesen.")


def cmd_liste(gh, a):
    issues = [i for i in gh.alle("/issues?state=all")
              if "pull_request" not in i and set(namen(i)) & set(LABELS)]
    if a.stand:
        issues = [i for i in issues if a.stand in namen(i)]
    elif not a.alle:
        issues = [i for i in issues if stand(i) != GELOEST]
    for i in issues:
        zeile = f"#{i['number']} | {stand(i)} | {i['title']} | geändert {i['updated_at'][:10]}"
        if stand(i) != GELOEST and i.get("comments"):
            t = typ(gh.alle(f"/issues/{i['number']}/comments")[-1]["body"])
            zeile += f" | zuletzt: {TYPEN[t][1] if t else 'Kommentar direkt auf GitHub'}"
        print(zeile)
    if not issues:
        print("Keine Anforderungen gefunden.")


def cmd_zeigen(gh, a):
    i = hole(gh, a.nr)
    print(f"#{i['number']} {i['title']}\nStand: {stand(i)}\nErfasst: {i['created_at'][:10]}\n"
          f"Link: {i['html_url']}\n\n{ohne_marke(i['body'])}")
    for k in gh.alle(f"/issues/{a.nr}/comments"):
        t = typ(k["body"])
        wer = TYPEN[t][0] if t else f"direkt auf GitHub, Konto {k['user']['login']}"
        print(f"\n--- {k['created_at'][:10]}, {wer}\n{ohne_marke(k['body'])}")


def cmd_erfassen(gh, a):
    text = lies(a.datei)
    sichere_labels(gh)
    i = gh.ruf("POST", "/issues", {
        "title": a.titel.strip(), "body": f"<!-- klario:anforderung -->\n{text}", "labels": [NEU]})
    if stand(i) != NEU:
        raise Fehler(f"#{i['number']} ist gespeichert, aber ohne Label. Nicht nochmals erfassen. "
                     "Dem Token fehlen vermutlich Schreibrechte.")
    print(f"Erfasst als #{i['number']}: {i['title']}\n{i['html_url']}")


def cmd_antworten(gh, a):
    i, text = hole(gh, a.nr), lies(a.datei)
    if a.nicht_geloest:
        erwarte(i, GELOEST)
        return melde(gh, i, "nicht-geloest", text, NEU)
    if stand(i) != RUECKFRAGE:
        return melde(gh, i, "ergaenzung", text)
    # Besteht schon eine Story, geht es mit «In Arbeit» weiter.
    arten = [typ(k["body"]) for k in gh.alle(f"/issues/{a.nr}/comments")]
    relevant = [t for t in arten if t in ("uebernommen", "nicht-geloest")]
    neu = IN_ARBEIT if relevant and relevant[-1] == "uebernommen" else NEU
    melde(gh, i, "antwort", text, neu)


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
    sichere_labels(gh)
    setze_stand(gh, i, a.stand)
    print(f"#{a.nr} {i['title']}: Stand «{a.stand}».")


def main():
    p = argparse.ArgumentParser(description="Klario-Anforderungen lesen und bearbeiten")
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
    b = befehl("liste", cmd_liste, "Offene Anforderungen auflisten", nr=False)
    b.add_argument("--stand", choices=list(LABELS))
    b.add_argument("--alle", action="store_true", help="auch gelöste")
    befehl("zeigen", cmd_zeigen, "Anforderung mit Verlauf zeigen")
    b = befehl("erfassen", cmd_erfassen, "Kunde: neue Anforderung", nr=False, datei=True)
    b.add_argument("--titel", required=True)
    b = befehl("antworten", cmd_antworten, "Kunde: antworten oder ergänzen", datei=True)
    b.add_argument("--nicht-geloest", action="store_true", help="gelöste Anforderung wieder öffnen")
    befehl("fragen", cmd_fragen, "Entwickler: Rückfrage stellen", datei=True)
    befehl("uebernehmen", cmd_uebernehmen, "Entwickler: als Story aufgenommen", datei=False)
    befehl("geloest", cmd_geloest, "Entwickler: gelöst melden", datei=True)
    b = befehl("status", cmd_status, "Nur das Label korrigieren")
    b.add_argument("stand", choices=list(LABELS))
    a = p.parse_args()
    try:
        a.funktion(GitHub(a.config), a)
    except Fehler as e:
        print(f"FEHLER: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
