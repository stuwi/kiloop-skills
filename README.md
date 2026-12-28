# Klario-Skills

Zwei Skills für Claude, die Kunde und Entwickler über ein gemeinsames Dokumentationsrepo verbinden.

| Skill | Für wen | Aufgabe |
| --- | --- | --- |
| [klario-anforderung-erfassen](skills/klario-anforderung-erfassen/SKILL.md) | Kunde | Fragen zum Produkt stellen, Anforderungen per Text oder Sprache erfassen, gegen das Bestehende prüfen, Widersprüche entscheiden, Rückfragen beantworten, Stand abfragen |
| [klario-anforderungen-abarbeiten](skills/klario-anforderungen-abarbeiten/SKILL.md) | Entwickler | Anforderungen prüfen, als Story aufnehmen, rückfragen, gelöst melden |

Jede Anforderung ist ein GitHub Issue im Dokumentationsrepo und trägt genau eines der Labels «Entscheid offen», «Neue Anforderung», «Rückfrage», «In Arbeit», «Gelöst» oder «Zurückgezogen».

## Wissen aus dem Dokumentationsrepo

Der Kunde kann jederzeit nach Funktionen, Prozessen und Menüpunkten fragen. Der Skill antwortet nur aus dem Dokumentationsrepo und sagt, wenn dort nichts steht. Je vollständiger die Dokumentation, desto besser die Antworten und der Abgleich.

### Abgleich neuer Anforderungen

Vor dem Übermitteln prüft der Kunden-Skill jede Anforderung gegen die Dokumentation und alle früheren Anforderungen im Dokumentationsrepo.

- **Meinung geändert** (A, dann B, dann wieder A): in Ordnung, das Neueste gilt.
- **Widerspruch** (zwei Vorgaben, die nebeneinander gelten sollen, aber nicht können): Der Kunde entscheidet. Bis dahin steht die Anforderung auf «Entscheid offen» und geht nicht an den Entwickler.

### Was als Wissen zählt

Als Wissen zählen alle Textdateien im Repo (`.md`, `.mdx`, `.txt`, `.adoc`, `.rst`). Claude lädt sie bei Bedarf herunter und durchsucht sie direkt. Es braucht keinen Suchindex und keinen weiteren Dienst, und das Wissen ist immer aktuell. PDF- und Word-Dateien werden nicht gelesen.

## Einrichten

### 1. Dokumentationsrepo

Pro Kundenprojekt ein eigenes, **privates** Repo mit eingeschalteten Issues. Die Labels legt der Skill beim ersten Prüfen selbst an.

### 2. Token

Der Eigentümer des Repos erstellt auf GitHub unter **Settings → Developer settings → Personal access tokens → Fine-grained tokens** ein Token:

- **Repository access:** nur das Dokumentationsrepo dieses Kunden
- **Permissions:** Issues «Read and write» und Contents «Read-only» (Metadata «Read-only» kommt automatisch dazu)
- **Expiration:** ein Ablaufdatum, das du dir notierst

Der Kunde braucht so kein eigenes GitHub-Konto. Auf GitHub erscheinen seine Einträge unter dem Konto des Eigentümers. Darum kennzeichnet das Skript jeden Beitrag mit seinem Absender.

### 3. Claude des Kunden

1. Eine Kopie des Ordners `skills/klario-anforderung-erfassen` erstellen und darin die Datei `klario.json` anlegen:

   ```json
   {"repo": "konto/name", "token": "github_pat_..."}
   ```

   Den Ordner als ZIP packen und im Claude-Konto des Kunden als Skill hochladen. Das Paket enthält das Token lesbar: nur diesem Kunden geben, nie in ein Repo legen. Wer es hat, kann das Dokumentationsrepo dieses einen Kunden lesen und dort Anforderungen ändern. Bei Verdacht das Token auf GitHub löschen und ein neues Paket ausgeben.
2. Netzwerkzugriff auf `api.github.com` in den Einstellungen von Claude freigeben. Ohne diese Freigabe kann der Skill nichts übermitteln.
Danach funktioniert der Skill in jedem Chat des Kunden, auch in einem, den ein Link aus der Klario-App öffnet.

Ohne `klario.json` lässt sich die Verbindung auch in den Anweisungen eines Claude-Projekts hinterlegen («Klario-Dokumentationsrepo: konto/name» und «Klario-Token: …»). Dann läuft der Skill aber nur in diesem Projekt. Wo Umgebungsvariablen möglich sind, gehen auch `KLARIO_REPO` und `KLARIO_TOKEN`.

### 4. Entwickler

Ordner `skills/klario-anforderungen-abarbeiten` nach `.claude/skills/` im Entwicklungsrepo oder nach `~/.claude/skills/` kopieren. `KLARIO_REPO` setzen, dazu `KLARIO_TOKEN` oder ein angemeldetes `gh`.

**Dieses Repo enthält nie Tokens oder Kundendaten.**

## Links aus der Klario-App

Die App ist nur zum Lesen da. Für alles andere öffnet sie Claude mit einem vorbereiteten Text, den der Kunde selbst absendet:

```text
https://claude.ai/new?q=<Text, URL-codiert>
```

| Anlass | Text |
| --- | --- |
| Rückfrage | `Klario-Anforderung #12 «Titel» (konto/name): Ich möchte die Rückfrage beantworten.` |
| Entscheid | `Klario-Anforderung #12 «Titel» (konto/name): Ich möchte entscheiden, was gelten soll.` |
| Frage | `Klario-Anforderung #12 «Titel» (konto/name): Ich habe eine Frage dazu.` |
| Ergänzung | `Klario-Anforderung #12 «Titel» (konto/name): Ich möchte etwas ergänzen.` |
| Reklamation | `Klario-Anforderung #12 «Titel» (konto/name): Das funktioniert noch nicht.` |
| Neues | `Klario (konto/name): Ich habe eine neue Anforderung.` |
| Produktfrage | `Klario (konto/name): Ich habe eine Frage zum Produkt.` |

Auf Android getestet. Für Claude Desktop [dokumentiert](https://support.claude.com/en/articles/14729294-open-claude-desktop-with-a-link) ist die Form `claude://claude.ai/new?q=…`. Weil die Links für Handys nicht offiziell dokumentiert sind, sollte die App den Text zusätzlich zum Kopieren anbieten.

## Format der Beiträge

Der Text jeder Anforderung und jeder Kommentar aus den Skills beginnt mit einer unsichtbaren Kennzeichnung, zum Beispiel `<!-- klario:rueckfrage -->`. Die Klario-App kann sie auswerten.

| Kennzeichnung | Absender | Stand danach |
| --- | --- | --- |
| `anforderung` | Kunde | Neue Anforderung, oder Entscheid offen |
| `entscheid` | Kunde | Neue Anforderung |
| `zurueckgezogen` | Kunde | Zurückgezogen, Issue geschlossen |
| `antwort` | Kunde | In Arbeit, falls schon aufgenommen, sonst Neue Anforderung |
| `frage` | Kunde | wie `antwort`, falls eine Rückfrage offen ist, sonst unverändert |
| `ergaenzung` | Kunde | unverändert |
| `nicht-geloest` | Kunde | Neue Anforderung |
| `mitteilung` | Entwickler | unverändert |
| `rueckfrage` | Entwickler | Rückfrage |
| `uebernommen` | Entwickler | In Arbeit |
| `geloest` | Entwickler | Gelöst, Issue geschlossen |

## Entwickeln

`klario.py` liegt in beiden Skills, weil jeder Skill für sich allein funktionieren muss. Nach einer Änderung die Datei in den anderen Skill kopieren. Der Test schlägt an, wenn die beiden abweichen:

```bash
python3 -m unittest discover tests
```
