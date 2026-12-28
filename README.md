# Klario-Skills

Zwei Skills für Claude, die Kunde und Entwickler über ein gemeinsames Dokumentationsrepo verbinden.

| Skill | Für wen | Aufgabe |
| --- | --- | --- |
| [klario-anforderung-erfassen](skills/klario-anforderung-erfassen/SKILL.md) | Kunde | Anforderungen per Text oder Sprache erfassen, Rückfragen beantworten, Stand abfragen |
| [klario-anforderungen-abarbeiten](skills/klario-anforderungen-abarbeiten/SKILL.md) | Entwickler | Anforderungen prüfen, als Story aufnehmen, rückfragen, gelöst melden |

Jede Anforderung ist ein GitHub Issue im Dokumentationsrepo und trägt genau eines der Labels «Neue Anforderung», «Rückfrage», «In Arbeit» oder «Gelöst».

## Einrichten

### 1. Dokumentationsrepo

Pro Kundenprojekt ein eigenes, **privates** Repo mit eingeschalteten Issues. Die Labels legt der Skill beim ersten Prüfen selbst an.

### 2. Token

Der Eigentümer des Repos erstellt auf GitHub unter **Settings → Developer settings → Personal access tokens → Fine-grained tokens** ein Token:

- **Repository access:** nur das Dokumentationsrepo dieses Kunden
- **Permissions:** Issues «Read and write» (Metadata «Read-only» kommt automatisch dazu)
- **Expiration:** ein Ablaufdatum, das du dir notierst

Der Kunde braucht so kein eigenes GitHub-Konto. Auf GitHub erscheinen seine Einträge unter dem Konto des Eigentümers. Darum kennzeichnet das Skript jeden Beitrag mit seinem Absender.

### 3. Projekt des Kunden

1. Ordner `skills/klario-anforderung-erfassen` als ZIP packen und in Claude als Skill hochladen.
2. Netzwerkzugriff auf `api.github.com` in den Einstellungen von Claude freigeben. Ohne diese Freigabe kann der Skill nichts übermitteln.
3. Verbindung in den Anweisungen des Projekts hinterlegen:

   ```text
   Klario-Dokumentationsrepo: konto/name
   Klario-Token: github_pat_...
   ```

   Wo Umgebungsvariablen möglich sind, zum Beispiel in Claude Code, sind `KLARIO_REPO` und `KLARIO_TOKEN` die bessere Wahl. Wer die Projektanweisungen lesen kann, sieht auch das Token.

### 4. Entwickler

Ordner `skills/klario-anforderungen-abarbeiten` nach `.claude/skills/` im Entwicklungsrepo oder nach `~/.claude/skills/` kopieren. `KLARIO_REPO` setzen, dazu `KLARIO_TOKEN` oder ein angemeldetes `gh`.

**Dieses Repo enthält nie Tokens oder Kundendaten.**

## Format der Beiträge

Der Text jeder Anforderung und jeder Kommentar aus den Skills beginnt mit einer unsichtbaren Kennzeichnung, zum Beispiel `<!-- klario:rueckfrage -->`. Die Klario-App kann sie auswerten.

| Kennzeichnung | Absender | Stand danach |
| --- | --- | --- |
| `anforderung` | Kunde | Neue Anforderung |
| `antwort` | Kunde | In Arbeit, falls schon aufgenommen, sonst Neue Anforderung |
| `ergaenzung` | Kunde | unverändert |
| `nicht-geloest` | Kunde | Neue Anforderung |
| `rueckfrage` | Entwickler | Rückfrage |
| `uebernommen` | Entwickler | In Arbeit |
| `geloest` | Entwickler | Gelöst, Issue geschlossen |

## Entwickeln

`klario.py` liegt in beiden Skills, weil jeder Skill für sich allein funktionieren muss. Nach einer Änderung die Datei in den anderen Skill kopieren. Der Test schlägt an, wenn die beiden abweichen:

```bash
python3 -m unittest discover tests
```
