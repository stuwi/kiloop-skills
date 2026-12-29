# kiloop-Skills

Zwei Skills für Claude, die Kunde und Entwickler über ein gemeinsames Dokumentationsrepo verbinden. Dieses Repo ist zugleich ein Plugin-Marktplatz: Claude installiert die Skills direkt von hier und kann sie aktuell halten.

| Skill | Plugin | Für wen | Aufgabe |
| --- | --- | --- | --- |
| [kiloop-anforderung-erfassen](plugins/kiloop-kunde/skills/kiloop-anforderung-erfassen/SKILL.md) | kiloop für Kunden (`kiloop-kunde`) | Kunde | Fragen zum Produkt stellen, Anforderungen per Text oder Sprache erfassen, gegen das Bestehende prüfen, Widersprüche entscheiden, offene Fragen abholen und beantworten, Stand abfragen |
| [kiloop-anforderungen-abarbeiten](plugins/kiloop-entwickler/skills/kiloop-anforderungen-abarbeiten/SKILL.md) | kiloop für Entwickler (`kiloop-entwickler`) | Entwickler | Anforderungen prüfen, als Story aufnehmen, rückfragen, gelöst melden |

Jede Anforderung ist ein Issue im Dokumentationsrepo, auf GitHub oder auf einem eigenen Server mit Forgejo, und trägt genau eines der Labels «Entscheid offen», «Neue Anforderung», «Rückfrage», «In Arbeit», «Gelöst» oder «Zurückgezogen».

## Wissen aus dem Dokumentationsrepo

Der Kunde kann jederzeit nach Funktionen, Prozessen und Menüpunkten fragen. Der Skill antwortet nur aus dem Dokumentationsrepo und sagt, wenn dort nichts steht. Je vollständiger die Dokumentation, desto besser die Antworten und der Abgleich.

### Abgleich neuer Anforderungen

Vor dem Übermitteln prüft der Kunden-Skill jede Anforderung gegen die Dokumentation und alle früheren Anforderungen im Dokumentationsrepo.

| Fall | Folge |
| --- | --- |
| Neu und passt | Wird sofort aufgenommen |
| Widerspricht Früherem, ist aber umsetzbar | Wird aufgenommen, mit einer sichtbaren Info |
| Mit Bestehendem nicht vereinbar | Der Kunde löst es zuerst. Bis dahin höchstens «Entscheid offen», nicht beim Entwickler |
| Nicht klar, wie es gemeint ist | Der Skill fragt im Chat nach, bevor er etwas aufnimmt |

### Was als Wissen zählt

Als Wissen zählen alle Textdateien im Repo (`.md`, `.mdx`, `.txt`, `.adoc`, `.rst`). Claude lädt sie bei Bedarf herunter und durchsucht sie direkt. Es braucht keinen Suchindex und keinen weiteren Dienst, und das Wissen ist immer aktuell. PDF- und Word-Dateien werden nicht gelesen.

## Einrichten

### 1. Dokumentationsrepo

Pro Kundenprojekt ein eigenes, **privates** Repo mit eingeschalteten Issues. Die Labels legt der Skill beim ersten Prüfen selbst an.

### 2. Token

Das Token gilt nur für das Dokumentationsrepo dieses einen Kunden, darf Issues lesen und schreiben und Dateien nur lesen. Setz wenn möglich ein Ablaufdatum und notier es dir.

**Forgejo** (ab Version 15), unter **Einstellungen → Anwendungen → Zugriffstoken**:

- **Repositorys:** «Bestimmte Repositorys», nur das Dokumentationsrepo
- **Berechtigungen:** `issue` Lesen und Schreiben, `repository` Lesen, alles andere kein Zugriff

**GitHub**, unter **Settings → Developer settings → Personal access tokens → Fine-grained tokens**:

- **Repository access:** nur das Dokumentationsrepo
- **Permissions:** Issues «Read and write», Contents «Read-only»

Der Kunde braucht kein eigenes Konto. Seine Einträge erscheinen unter dem Konto, das das Token erstellt hat. Darum kennzeichnet das Skript jeden Beitrag mit seinem Absender.

### 3. Claude des Kunden

1. In Claude unter [Plugins](https://claude.ai/customize/plugins) **Add → Add marketplace** wählen, `stuwi/kiloop-skills` eingeben und danach nur **kiloop für Kunden** hinzufügen. Für neue Fassungen beim Marktplatz **Sync automatically** einschalten oder **Check for updates** wählen. Wurde der Skill früher als Datei hochgeladen, diese Fassung vorher entfernen, sonst ist er doppelt da. War schon ein Plugin unter dem früheren Namen installiert, zuerst den [Umstieg](#umstieg-von-klario) machen.

   In Team- und Enterprise-Konten kann die Verwaltung eigene Marktplätze sperren. Dann den Ordner `plugins/kiloop-kunde/skills/kiloop-anforderung-erfassen` als ZIP packen und als Skill hochladen.
2. In den Einstellungen von Claude den Netzwerkzugriff auf den Server freigeben: bei Forgejo dessen Adresse, zum Beispiel `git.example.ch`, bei GitHub `api.github.com`. Ohne diese Freigabe kann der Skill nichts übermitteln.
3. Ein Claude-Projekt für den Kunden anlegen und die Verbindung in den Projektanweisungen hinterlegen:

   ```text
   kiloop-Dokumentationsrepo: https://git.example.ch/konto/name
   kiloop-Ordner: gesamtdoku
   kiloop-Token: ...
   ```

   Bestehende Projekte mit der früheren Schreibweise (`Klario-Dokumentationsrepo:`, `Klario-Ordner:`, `Klario-Token:`) laufen ohne Anpassung weiter.

   Der Ordner ist freiwillig. Ist er gesetzt, zählt nur er als Wissen, der Rest des Repos bleibt aussen vor. Das Token selbst kann aber das ganze Repo lesen.

   Wer die Projektanweisungen lesen kann, sieht auch das Token. Damit lässt sich das Dokumentationsrepo dieses einen Kunden lesen und dort Anforderungen ändern. Bei Verdacht das Token löschen und ein neues eintragen.
4. Den Link zu diesem Projekt in der kiloop-App beim Kunden hinterlegen.

Wo Umgebungsvariablen möglich sind, gehen auch `KILOOP_REPO`, `KILOOP_ORDNER` und `KILOOP_TOKEN`. Soll der Skill ohne Projekt in jedem Chat laufen, kann dem Paket eine `kiloop.json` mit `{"repo": "...", "ordner": "...", "token": "..."}` beiliegen. Dieses Paket nur dem einen Kunden geben und nie in ein Repo legen.

### 4. Entwickler

In claude.ai gleich wie beim Kunden, aber mit **kiloop für Entwickler**. Das Plugin steht dann auch in Claude Code bereit. Nur in Claude Code geht es so:

```sh
claude plugin marketplace add stuwi/kiloop-skills
claude plugin install kiloop-entwickler@kiloop
```

Danach `KILOOP_REPO` und bei Bedarf `KILOOP_ORDNER` setzen, dazu `KILOOP_TOKEN`. Bei GitHub genügt auch ein angemeldetes `gh`.

**Dieses Repo enthält nie Tokens oder Kundendaten.**

## Links aus der kiloop-App

Die App ist nur zum Lesen da. Für alles andere öffnet ein Link das Claude-Projekt des Kunden. Ein vorbereiteter Text lässt sich dabei nicht mitgeben (von stuwi getestet). Darum holt der Skill dort selbst alles ab, was auf den Kunden wartet, zeigt es einheitlich an und führt durch die Antworten. Der Kunde schreibt zum Beispiel «offene Fragen».

Zusätzlich bietet die App vor jedem Link einen fertigen Text zum Kopieren an. Damit landet der Kunde direkt an der richtigen Stelle. In der Klammer steht das Dokumentationsrepo, damit nichts ins falsche Projekt geschrieben wird.

| Anlass | Text |
| --- | --- |
| Rückfrage | `kiloop-Anforderung #12 «Titel» (konto/name): Stell mir die offene Rückfrage als Fragekarte zum Antippen: mit passenden Antworten, der Empfehlung zuerst und immer auch einer offenen Antwort. Halte meine Antwort gleich bei dieser Anforderung fest.` |
| Entscheid offen | `kiloop-Anforderung #12 «Titel» (konto/name): Erklär mir in zwei Sätzen, was nicht zusammenpasst, und lass mich per Fragekarte entscheiden: mit den möglichen Wegen, der Empfehlung zuerst und immer auch einer offenen Antwort. Zeig mir vor dem Speichern, was neu gilt.` |
| Neue Anforderung, In Arbeit | `kiloop-Anforderung #12 «Titel» (konto/name): Sag mir kurz, wo das steht, und frag mich per Fragekarte, ob ich etwas ergänzen, fragen oder zurückziehen möchte. Lass immer auch eine offene Antwort zu.` |
| Gelöst | `kiloop-Anforderung #12 «Titel» (konto/name): Das funktioniert noch nicht. Finde mit Fragekarten heraus, was genau fehlt, immer auch mit einer offenen Antwort. Melde es danach dem Entwickler.` |
| Zurückgezogen | `kiloop-Anforderung #12 «Titel» (konto/name): Wir brauchen das doch wieder. Prüf, was sich seither geändert hat, kläre Offenes mit Fragekarten, immer auch mit einer offenen Antwort, und nimm es als neue Anforderung auf.` |
| Alles Offene | `kiloop (konto/name): Hol alle offenen Fragen ab und führ mich Punkt für Punkt hindurch. Stell jede als Fragekarte zum Antippen: mit passenden Antworten, der Empfehlung zuerst und immer auch einer offenen Antwort. Halte jede Antwort gleich bei der richtigen Anforderung fest.` |
| Anleitung | `kiloop (konto/name): Ich habe eine Frage zur Anleitung «Titel». Schlag mir auf einer Fragekarte die wichtigsten Themen daraus vor, immer auch mit einer offenen Antwort. Antworte aus der Dokumentation und sag dazu, wenn etwas erst geplant ist.` |
| Neues | `kiloop (konto/name): Ich möchte eine neue Anforderung erfassen. Frag mich zuerst offen, worum es geht. Kläre Unklares mit Fragekarten, immer auch mit einer offenen Antwort. Prüf sie gegen das Bestehende und nimm sie auf.` |

Der Skill erkennt die Texte am Anfang und am Sinn, der genaue Wortlaut darf sich ändern. Texte, die mit dem früheren Namen «Klario» beginnen, erkennt er ebenso. Gross- und Kleinschreibung spielt keine Rolle. Fragekarten zeigt er, wo Claude das kann, sonst dieselbe Auswahl als Text mit Buchstaben.

## Format der Beiträge

Der Text jeder Anforderung und jeder Kommentar aus den Skills beginnt mit einer unsichtbaren Kennzeichnung, zum Beispiel `<!-- kiloop:rueckfrage -->`. Die kiloop-App kann sie auswerten.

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

## Name

Das Produkt heisst seit Dezember 2026 «kiloop», immer kleingeschrieben, vorher «Klario». Seit Issue #5 gilt das auch für alle technischen Namen: Marktplatz, Plugins, Skills, `kiloop.py`, `kiloop.json` und die Variablen `KILOOP_…`.

Was schon geschrieben ist, bleibt lesbar. Weiterhin verstanden werden:

- die Kennzeichnung `<!-- klario:… -->` in bestehenden Anforderungen, auch gemischt mit neuen im selben Issue
- der Verweis `Klario-Anforderung: konto/repo#12` in bestehenden Stories
- Projektanweisungen mit `Klario-Dokumentationsrepo:`, `Klario-Ordner:` und `Klario-Token:`
- Texte, die mit «Klario» beginnen

Geschrieben wird nur noch der neue Name. Die Labels sind gleich geblieben.

## Umstieg von Klario

Wer die Plugins vor der Umbenennung installiert hat, richtet sie einmal neu ein. **Zuerst entfernen, dann neu hinzufügen.** Umgekehrt klappt es in Claude Code nicht, weil es das Repo unter dem alten Marktplatz `klario` schon kennt. Die Projektanweisungen beim Kunden bleiben, wie sie sind.

### In claude.ai

1. Unter [Plugins](https://claude.ai/customize/plugins) **Add → Manage marketplaces** wählen und im Menü neben dem alten Marktplatz `klario` **Remove**. Das entfernt auch die Plugins, die daraus installiert sind.
2. Wurde der Skill einmal als Datei hochgeladen, auch `klario-anforderung-erfassen` oder `klario-anforderungen-abarbeiten` bei den Skills entfernen.
3. **Add → Add marketplace** wählen, `stuwi/kiloop-skills` eingeben und **kiloop für Kunden** oder **kiloop für Entwickler** hinzufügen.
4. Einen neuen Chat beginnen.

Diese Schritte folgen der Anleitung von Claude und sind in claude.ai noch nicht ausprobiert.

### In Claude Code

```sh
claude plugin marketplace remove klario
claude plugin marketplace add stuwi/kiloop-skills
claude plugin install kiloop-entwickler@kiloop
```

Der erste Befehl entfernt auch die alten Plugins. Danach die Variablen umbenennen: `KLARIO_REPO`, `KLARIO_ORDNER`, `KLARIO_TOKEN` und `KLARIO_API` heissen jetzt `KILOOP_…`, eine beigelegte `klario.json` heisst `kiloop.json`. Die alten Namen werden nicht mehr gelesen. Zuletzt Claude Code neu starten.

Kam das Plugin über claude.ai in Claude Code, genügt der Umstieg dort.

### Nicht beide Fassungen gleichzeitig

Bleibt die alte Fassung neben der neuen, etwa als hochgeladene Datei oder je eine in claude.ai und in Claude Code, ist der Skill doppelt da. Claude nimmt dann einmal die eine und einmal die andere, und die alte erkennt neue Beiträge nicht.

### Ohne Umstieg

Geprüft mit Claude Code 2.1.358:

- Bis zur nächsten Aktualisierung des Marktplatzes läuft die alte Fassung weiter, versteht aber die neuen Kennzeichnungen nicht.
- Danach laden die alten Plugins nicht mehr: `Plugin klario-kunde not found in marketplace klario`. Es geht nichts verloren, die Schritte oben beheben es.

## Entwickeln

`kiloop.py` liegt in beiden Skills, weil jeder Skill für sich allein funktionieren muss. Nach einer Änderung die Datei in den anderen Skill kopieren. Der Test schlägt an, wenn die beiden abweichen:

```bash
python3 -m unittest discover tests
```
