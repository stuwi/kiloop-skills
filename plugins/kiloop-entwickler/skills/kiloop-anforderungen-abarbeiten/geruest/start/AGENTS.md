# AGENTS.md: Dokumentation von {{PROJEKT}}

Regeln für alle, die an diesem Repo arbeiten, Menschen und KI-Werkzeuge.

<!-- Hinweis: Nach dem Anlegen alle Angaben in doppelten geschweiften Klammern ausfüllen und die Hinweise entfernen. Regeln, die im
Projekt nicht gelten, streichen. Hier steht nur, was in diesem Projekt gilt. Den Ablauf nicht hierher kopieren, sondern auf den
Skill verweisen, sonst veraltet er. -->

## Projektangaben

| Angabe | Wert |
| --- | --- |
| Projekt | {{PROJEKT}} |
| Entscheidet | {{Name oder Rolle}} |
| Git-Server und Konto | {{Server und Konto}} |
| Produktivsystem | {{Adresse, oder «keines»}} |

| Applikation | Code-Repo | Zweig von Prod | Ordner hier | Inhalt |
| --- | --- | --- | --- | --- |
| {{Name}} | `{{konto/repo}}` | `main` | `{{ordner}}/` | {{Kurzbeschrieb, Technik}} |

**Besonderheiten und Ausnahmen:** {{zum Beispiel Repos mit anderer Branch-Regel, oder «keine»}}

Ändert sich der Name eines Repos, die Tabelle und das `README.md` nachführen.

## Aufbau

| Teil | Ort | Beantwortet |
| --- | --- | --- |
| Rahmen nach req42 | `gesamtdoku/anforderungen/` | Warum gibt es das Produkt? |
| Regeln nach OpenSpec | `openspec/specs/` | Was gilt heute genau? | {{nur OpenSpec}}
| Regeln in der Form von OpenSpec | `gesamtdoku/anforderungen/04-funktionale-anforderungen/` | Was gilt heute genau? | {{nur Issues}}
| Handbuch nach Diátaxis | `gesamtdoku/handbuch/` | Wie benutze ich es? |
| Architektur nach arc42, C4 und ADR | `architektur/` | Wie ist es gebaut und warum so? |

Was in welchen Teil gehört, wie man ihn aufbaut, nachführt und prüft, steht im Skill «kiloop für Entwickler», Datei [dokumentation.md](https://github.com/stuwi/kiloop-skills/blob/main/plugins/kiloop-entwickler/skills/kiloop-anforderungen-abarbeiten/references/dokumentation.md). Hier stehen nur Abweichungen davon: {{Abweichungen, oder «keine»}}

Dazu kommt je Applikation ein Ordner für alles Weitere, soweit benötigt: `umsetzungsplan.md`, `stand.md`, `betrieb.md`, `historie.md`, `meilensteine/`. Dateinamen sind klein, ohne Leerzeichen und ohne Umlaute.

## Regeln

- **Jede Aussage steht nur an einem Ort.** Andere Stellen verlinken dorthin.
- **Nur Dokumente:** Markdown, Bilder, Diagramme und die Dateien des kiloop-Ablaufs. Kein Anwendungscode, keine Build-Artefakte, keine Zugangsdaten oder Tokens.
- **Keine Issues und keine Code-Arbeit** in diesem Repo. Stories, Fehler und offene Fragen gehören als Issue in das Code-Repo der Applikation. {{nur OpenSpec}}
- **Kundenanforderungen** liegen als Changes in `openspec/changes/`. Stand, Verlauf, Aufgaben, Nummern und Stufen schreibt nur `kiloop.py` aus dem Skill, nie jemand von Hand. {{nur OpenSpec}}
- **Issues** in diesem Repo sind nur Kundenanforderungen aus kiloop, samt Rückfragen, Entscheiden und Ständen. Entwicklungsaufgaben, Fehler und offene Fragen gehören als Issue in das Code-Repo der Applikation. {{nur Issues}}
- **Nichts erfinden.** Inhalte aus Code, Tests und Quellen ableiten. Unsicheres als «ungeprüft» kennzeichnen.
- **Dokumentation nur hier**, nie doppelt im Code-Repo. Dort bleiben die README zu Einrichtung und Betrieb des Codes und ein Verweis auf dieses Repo.
- **Fertig ist ein Feature erst**, wenn die betroffenen Stellen hier nachgeführt sind. Zuständig ist, wer es umsetzt.

## Sprache und Stil

- Deutsch (Schweiz), «ss» statt Eszett, Anrede «du». Fachbegriffe wie in Kapitel 8 der Anforderungen, Bezeichner wie im Code.
- Kurz, sachlich, ganze Sätze. Tabellen für Aufzählungen mit mehreren Eigenschaften.
- Englisch bleiben in den Regeln nur die Überschriften von OpenSpec und die Wörter MUST, SHALL, WHEN, THEN und AND.

## Commits in diesem Repo

- Direkt auf `main` ist erlaubt, grössere Umbauten laufen über Branch und Pull Request. Einen Branch `dev` gibt es hier nicht.
- Commit-Nachrichten auf Deutsch, kurz.
- Vorher prüfen: `openspec validate --all --strict` und dass kein interner Link ins Leere geht. {{nur OpenSpec}}
- Vorher prüfen, dass kein interner Link ins Leere geht. {{nur Issues}}

## Arbeit an den Code-Repos

<!-- Hinweis: Vorschlag, der sich mit Claude-Projekten bewährt hat. Anpassen oder streichen. Steht die Arbeitsweise schon in der
AGENTS.md der Code-Repos, hier nur darauf verweisen. -->

Wer entscheidet, steht oben unter «Entscheidet».

### Stories und Fragen

- Eine Story ist ein Issue im Code-Repo, mit Abnahmekriterien. Dazu gehört immer, dass die Dokumentation nachgeführt ist.
- Verständliche, klare Stories darf Claude selber freigeben und umsetzen: {{ja oder nein}}. Das gilt nicht für Kundenanforderungen, dort entscheidet immer der Ablauf von kiloop.
- Ist etwas unklar, entsteht ein Frage-Issue (`typ:frage`), und beide Issues verlinken sich gegenseitig. Die Story wird erst nach dem Entscheid ergänzt, freigegeben und umgesetzt.
- Ein Frage-Issue enthält genau eine Frage, verständlich ohne Vorwissen, mit fünf Abschnitten: **Frage** (ein Satz), **Hintergrund** (kurz), **Optionen** (zwei bis vier, je mit Folge), **Empfehlung** (mit Begründung), **Blockiert** (was wartet, oder «nichts»).
- Der Entscheid kommt als Kommentar ins Issue, und das Issue wird geschlossen. Technische Entscheide werden dazu eine ADR, fachliche stehen mit Datum bei der Regel. Folgt daraus Arbeit, entsteht eine Story.
- Freigegebene offene Stories von selbst suchen und umsetzen: {{Zeitplan, oder «nein»}}

### Threads

- Zwei feste Threads: «Stories aufnehmen» schreibt Text und Abnahmekriterien und meldet die Nummer des Issues dem Projektchat. «Fragen entscheiden» sammelt alle Entscheide.
- Pro Story ein Issue, ein Thread und ein eigener Branch. Der Titel des Threads nennt Applikation und Thema. Der Thread bekommt immer die Nummer des Issues mit.
- Stories, die dieselben Bildschirme oder Dateien betreffen, laufen nacheinander. Der Projektchat prüft das vor dem Start.
- Sehr kleine Korrekturen an derselben Stelle laufen zusammen in einem Thread.
- Ein neuer Thread kennt den Chat nicht. Entscheide und Vorwissen stehen darum im Issue oder in diesem Repo.
- Für freigegebene Stories darf der Projektchat Threads selber eröffnen, für alles andere braucht es eine ausdrückliche Bewilligung. Angepinnte Threads nie umbenennen.

### Code, Tests und Ausrollen

- Story-Branches gehen von `dev` aus und kommen nach `dev` zurück. Vor dem Merge den neuesten Stand von `dev` holen und nochmals testen. Datenbank-Migrationen bekommen ihre Nummer erst dann.
- Nach `dev` darf Claude selber mergen, wenn die Tests die Abnahmekriterien abdecken und durchlaufen: {{ja oder nein}}. Danach den Story-Branch löschen und den Thread schliessen.
- Nach `main` und auf Prod kommt etwas nur auf ausdrücklichen Auftrag, immer einzeln. Ausrollen tut {{wer}}.
- Bei kleinen Features nur die wichtigen Tests in diesem Umfeld ausführen, den ganzen Testlauf auf Anfrage.
- Auf dem Produktivsystem nichts tun, was Daten anlegt oder Kosten auslöst, ohne vorher zu fragen.
- Bei Arbeiten auf dem Computer eines Menschen keine Tasten an andere Fenster senden.
- Installationspakete nicht an Nachrichten anhängen, sondern das Release im Code-Repo verlinken.

### Labels in den Code-Repos

| Label | Bedeutung |
| --- | --- |
| `typ:story`, `typ:bug`, `typ:frage`, `typ:epic`, `typ:experiment` | Art des Issues |
| `status:freigegeben` | klar und bereit zur Umsetzung |
| `status:wartet-auf-entscheid` | unklar, ein Frage-Issue ist offen, nicht umsetzen |
| `status:auf-dev` | umgesetzt und auf `dev` |
| `blockiert` | Technik oder Vorarbeit fehlt, nicht für offene Fragen |

Eine Story trägt höchstens einen Status. Ohne Status ist sie neu und noch nicht geprüft. Ist sie auf `main`, den Status entfernen und das Issue schliessen.

### Historie der Merges nach `main`

Bei jedem Merge nach `main` in einem Code-Repo wird `historie.md` im Ordner der Applikation hier ergänzt. Erst dann ist der Merge fertig.

- Pro Merge ein Abschnitt, der neueste zuoberst. Der Titel nennt Datum, Uhrzeit und, falls vorhanden, die Version. Darunter steht der Link zum Merge.
- Pro Funktion oder Korrektur ein Punkt: ein bis zwei Sätze aus Sicht der Benutzer, mit Link zur Story, sonst «Ohne Story». Keine Commit-Texte, keine technischen Bezeichner.

```markdown
## 30.12.2026, 14:30 · Version 1.4.0

[Merge nach main](Link)

- **Neu:** Termine lassen sich direkt im Kalender verschieben. [Story #42](Link)
- **Behoben:** Die Suche findet auch Namen mit Umlauten. [Story #57](Link)
```
