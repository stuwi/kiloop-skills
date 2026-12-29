# klario-skills

Regeln für alle, die an diesem Repo arbeiten, Menschen und KI-Werkzeuge. Aufbau und Einrichtung stehen im [README](README.md).

## Arbeitsweise

Gilt seit dem 29.12.2026 für alle Klario-Repos (`klario-webapp`, `klario-skills`, `klario-android`), auf Entscheid von stuwi.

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

## In diesem Repo

- Vor dem Merge nach `dev`: `python3 -m unittest discover tests`.
- Claude installiert die Plugins vom Standardbranch `main`. Was dort liegt, geht an Kunden und Entwickler.
- Dieses Repo ist öffentlich. Es enthält nie Tokens, Kundendaten oder Internes.
