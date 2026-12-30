# kiloop-skills

Regeln für alle, die an diesem Repo arbeiten, Menschen und KI-Werkzeuge. Aufbau und Einrichtung stehen im [README](README.md).

## Arbeitsweise

Gilt seit dem 29.12.2026 für alle kiloop-Repos (`kiloop-webapp`, `kiloop-skills`, `kiloop-android`), auf Entscheid von stuwi.

### Stories und Threads

- Neue Stories gehen immer an den Thread «Stories aufnehmen». Dort entstehen Text und Abnahmekriterien als Issue. Er meldet die Issue-Nummer dem Projektchat, dieser startet für jede freigegebene Story einen eigenen Thread zur Umsetzung.
- Feste Threads gibt es nur zwei: «Stories aufnehmen» und «Fragen entscheiden». Alle Stories und alle Entscheide laufen darüber.
- Pro Story ein Issue, ein Thread und ein eigener Branch. Der Titel des Threads nennt Applikation und Thema.
- Stories, die dieselben Bildschirme oder Dateien betreffen, laufen nacheinander. Der Projektchat prüft das vor dem Start.
- Sehr kleine Korrekturen an derselben Stelle laufen zusammen in einem Thread.
- Ein neuer Thread kennt den Chat nicht. Entscheide und Vorwissen stehen darum im Issue oder im Repo.
- Für freigegebene Stories darf der Projektchat Threads selber eröffnen. Für alles andere braucht es die ausdrückliche Bewilligung von stuwi.
- Angepinnte Threads nie umbenennen. Das Anpinnen macht stuwi selber.

### Branches

- Feste Branches sind `main` und `dev`. Beide werden nie gelöscht.
- Story-Branches gehen von `dev` aus und kommen nach `dev` zurück.
- Vor dem Merge nach `dev` den neuesten Stand von `dev` holen und nochmals testen. Datenbank-Migrationen bekommen ihre Nummer erst dann.
- Ist die Story auf `dev`, immer aufräumen: Story-Branch löschen, Thread schliessen.
- Vor jedem Merge nach `main` das Okay von stuwi holen. Nie direkt auf `main` pushen.
- Bei jedem Merge nach `main` die Historie der Applikation in `kiloop-doc` ergänzen (`webapp/historie.md`, `skills/historie.md` oder `android/historie.md`). Erst dann ist der Merge fertig. Form und Regeln stehen in der [AGENTS.md dort](https://github.com/stuwi/kiloop-doc/blob/main/AGENTS.md), Abschnitt «Historie der Merges nach `main`».

### Status und Art der Issues

Die Labels heissen in allen drei Code-Repos gleich.

| Label | Bedeutung |
|---|---|
| `typ:story` | Lieferbares Stück mit Abnahmekriterien |
| `typ:bug` | Fehler im Verhalten |
| `typ:frage` | Offene Frage, die einen Entscheid braucht |
| `typ:epic` | Bündelt mehrere Stories |
| `typ:experiment` | Kurzer Versuch, beantwortet eine Frage |
| `status:freigegeben` | Klar und bereit zur Umsetzung |
| `status:wartet-auf-entscheid` | Unklar, Frage-Issue ist offen, nicht umsetzen |
| `status:auf-dev` | Umgesetzt und auf `dev` gemergt |
| `blockiert` | Technik oder Vorarbeit fehlt, nicht für offene Fragen |

- Eine Story trägt höchstens einen Status. Ohne Status ist sie neu und noch nicht geprüft.
- Ist die Story auf `main`, den Status entfernen und das Issue schliessen.
- Ein Frage-Issue (`typ:frage`) hat fünf Abschnitte: Frage, Hintergrund, Optionen, Empfehlung, Blockiert. Unter «Blockiert» stehen die Stories, die auf den Entscheid warten.

### Dokumentation

- Die Dokumentation aller Applikationen liegt in [`stuwi/kiloop-doc`](https://github.com/stuwi/kiloop-doc) (privat). Aufbau, Sprache und Regeln dafür stehen in der [AGENTS.md dort](https://github.com/stuwi/kiloop-doc/blob/main/AGENTS.md).
- Eine Story ist erst fertig, wenn die betroffenen Stellen in `kiloop-doc` nachgeführt sind.

## In diesem Repo

- Vor dem Merge nach `dev`: `python3 -m unittest discover tests`, mit installiertem `openspec` (`npm install -g @fission-ai/openspec`), sonst fehlen die Prüfungen mit dem echten Programm.
- Die Skills müssen in jedem Projekt funktionieren. Namen von Projekten, Stufen und Code-Repos gehören in deren Dokumentationsrepo, nicht hierher.
- Beide Verfahren, OpenSpec und Issues, laufen über dieselben Befehle in `kiloop.py`. Eine Änderung immer mit beiden testen.
- Claude installiert die Plugins vom Standardbranch `main`. Was dort liegt, geht an Kunden und Entwickler.
- Dieses Repo ist öffentlich. Es enthält nie Tokens, Kundendaten oder Internes.
- Neu geschrieben wird nur «kiloop». Welche früheren Schreibweisen weiter gelesen werden, steht im README unter «Name». Diese nicht entfernen, bestehende Anforderungen und Stories hängen daran.
