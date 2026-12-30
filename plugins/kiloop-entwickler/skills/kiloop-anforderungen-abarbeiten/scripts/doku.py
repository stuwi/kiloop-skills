#!/usr/bin/env python3
"""Hilfen für die Dokumentation. Arbeitet nur mit Dateien in einem Klon, speichert nichts im Repo.

  geruest ORDNER --projekt NAME   Gerüst anlegen, ohne Bestehendes zu ändern
  links ORDNER                    interne Links prüfen
"""
import argparse
import os
import re
import sys
import urllib.parse
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from kiloop import VORLAGE  # noqa: E402

START = Path(__file__).resolve().parent.parent / "geruest" / "start"
EIGENE = ("gesamtdoku", "architektur", "openspec", "stufen")
# Zeilen, die nur in einem der beiden Verfahren stehen, enden mit dieser Angabe.
NUR = re.compile(r" *\{\{nur (OpenSpec|Issues)\}\}$")


def seiten(wurzel):
    for ordner, unter, namen in os.walk(wurzel):
        unter[:] = sorted(u for u in unter if not u.startswith(".") and u != "node_modules")
        yield from (Path(ordner) / n for n in sorted(namen) if n.lower().endswith(".md"))


def geruest(wurzel, projekt, openspec=True):
    """Liefert den Inhalt aller Dateien des Gerüsts: Pfad -> Text."""
    dateien = {}
    for quelle in sorted(START.rglob("*.md")):
        pfad = quelle.relative_to(START).as_posix()
        if pfad.startswith("openspec/") and not openspec:
            continue
        zeilen = []
        for zeile in quelle.read_text(encoding="utf-8").splitlines():
            nur = NUR.search(zeile)
            if not nur or (nur[1] == "OpenSpec") == openspec:
                zeilen.append(NUR.sub("", zeile))
        dateien[pfad] = "\n".join(zeilen).replace("{{PROJEKT}}", projekt) + "\n"
    if openspec:
        # Gleicher Inhalt wie bei «kiloop.py einrichten», darum ist die Reihenfolge egal.
        dateien["openspec/config.yaml"] = VORLAGE
        for ordner in ("openspec/specs", "openspec/changes/archive"):
            if not (wurzel / ordner).exists():
                dateien[f"{ordner}/.gitkeep"] = ""
    return dateien


def cmd_geruest(a):
    wurzel = Path(a.ordner)
    if not wurzel.is_dir():
        sys.exit(f"Den Ordner {wurzel} gibt es nicht.")
    if a.ohne_openspec and (wurzel / "openspec/kiloop.json").exists():
        sys.exit("Dieses Repo arbeitet schon mit OpenSpec. Nichts geändert.")
    andere = [p.relative_to(wurzel).as_posix() for p in seiten(wurzel)]
    andere = [p for p in andere if "/" in p and p.split("/")[0] not in EIGENE]
    if andere and not a.dazu:
        sys.exit(f"Hier gibt es schon eine Dokumentation mit eigener Gliederung ({len(andere)} Seiten, zum Beispiel "
                 f"{andere[0]}).\nSie bleibt, bis der Entwickler den Umbau will. Dann mit --dazu nochmals. Nichts geändert.")
    neu, da = [], []
    for pfad, text in geruest(wurzel, a.projekt, not a.ohne_openspec).items():
        ziel = wurzel / pfad
        try:
            ziel.parent.mkdir(parents=True, exist_ok=True)
            with open(ziel, "x", encoding="utf-8") as f:  # «x» überschreibt nie, auch keinen Verweis
                f.write(text)
            neu.append(pfad)
        except (FileExistsError, NotADirectoryError):
            da.append(pfad)
    print("Angelegt:\n  " + "\n  ".join(neu) if neu else "Nichts angelegt, alles ist schon da.")
    if da:
        print("Schon vorhanden und nicht geändert, bei Bedarf von Hand ergänzen:\n  " + "\n  ".join(da))


def tote_links(wurzel):
    """Links auf Dateien, die es nicht gibt. Adressen im Netz und Sprungmarken prüft das nicht."""
    wurzel = Path(wurzel).resolve()
    for seite in seiten(wurzel):
        text = seite.read_text(encoding="utf-8", errors="replace")
        # Code und Kommentare durch gleich viele Zeilen ersetzen, damit die Nummern stimmen.
        text = re.sub(r"^ *(```|~~~).*?^ *\1|<!--.*?-->", lambda m: "\n" * m[0].count("\n"), text, flags=re.S | re.M)
        for nr, zeile in enumerate(text.splitlines(), 1):
            zeile = re.sub(r"(`+).+?\1", "", zeile)
            ziele = re.findall(r"\]\(\s*(?:<([^>]*)>|((?:[^\s()]|\([^\s()]*\))+))", zeile)
            ziele += re.findall(r"^ {0,3}\[[^\]]+\]:\s*(?:<([^>]*)>|(\S+))", zeile)
            for ziel in (x or y for x, y in ziele):
                if re.match(r"[a-zA-Z][\w+.-]*:|//|#", ziel):
                    continue
                pfad = urllib.parse.unquote(re.split(r"[?#]", ziel)[0])
                ort = wurzel / pfad.lstrip("/") if pfad.startswith("/") else seite.parent / pfad
                if not ort.exists():
                    yield f"{seite.relative_to(wurzel).as_posix()}:{nr}: {ziel}"


def cmd_links(a):
    if not Path(a.ordner).is_dir():
        sys.exit(f"Den Ordner {a.ordner} gibt es nicht.")
    tot = list(tote_links(a.ordner))
    if tot:
        sys.exit("Links ins Leere:\n  " + "\n  ".join(tot))
    print("Alle internen Links führen auf eine Datei.")


def main():
    p = argparse.ArgumentParser(description="Gerüst und Prüfung für die Dokumentation")
    u = p.add_subparsers(dest="befehl", required=True)
    b = u.add_parser("geruest", help="Gerüst anlegen, ohne Bestehendes zu ändern")
    b.add_argument("ordner", help="Klon des Dokumentationsrepos")
    b.add_argument("--projekt", required=True, help="Name des Produkts")
    b.add_argument("--ohne-openspec", action="store_true", help="für Projekte mit dem Verfahren «Issues»")
    b.add_argument("--dazu", action="store_true", help="auch neben einer bestehenden Gliederung")
    b.set_defaults(funktion=cmd_geruest)
    b = u.add_parser("links", help="interne Links prüfen")
    b.add_argument("ordner")
    b.set_defaults(funktion=cmd_links)
    a = p.parse_args()
    a.funktion(a)


if __name__ == "__main__":
    main()
