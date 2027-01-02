# kiloop-Skills

Zwei Skills für Claude, die Kunde und Entwickler über ein gemeinsames Dokumentationsrepo verbinden. Dieses Repo ist zugleich ein Plugin-Marktplatz: Claude installiert die Skills direkt von hier und kann sie aktuell halten.

| Skill | Plugin | Für wen | Aufgabe |
| --- | --- | --- | --- |
| [kiloop-anforderung-erfassen](plugins/kiloop-kunde/skills/kiloop-anforderung-erfassen/SKILL.md) | kiloop für Kunden (`kiloop-kunde`) | Kunde | Fragen zum Produkt stellen, Anforderungen per Text oder Sprache erfassen, gegen das Bestehende prüfen, Widersprüche entscheiden, offene Fragen abholen und beantworten, Stand abfragen, auf Wunsch Sitzungen über Dialektor auswerten |
| [kiloop-anforderungen-abarbeiten](plugins/kiloop-entwickler/skills/kiloop-anforderungen-abarbeiten/SKILL.md) | kiloop für Entwickler (`kiloop-entwickler`) | Entwickler | Anforderungen prüfen und freigeben, als Stories aufnehmen, rückfragen, Stufen zusammenstellen, gelöst melden, die Dokumentation aufbauen, nachführen und prüfen |

Jede Anforderung ist eine Change nach [OpenSpec](https://openspec.dev) im Dokumentationsrepo, auf GitHub oder auf einem eigenen Server mit Forgejo. Issues gibt es nur in den Code-Repos, als Aufgaben für die Umsetzung. Was auf welcher Stufe an ist, bestimmen Feature-Flags nach [OpenFeature](https://openfeature.dev).

Die Skills enthalten nur den Ablauf und nichts über einzelne Projekte. Anforderungen und Dokumentation liegen immer im eigenen, privaten Dokumentationsrepo des Projekts.

## Ablauf

1. **Erfassen:** Der Kunde beschreibt seinen Wunsch in Claude. Der Skill prüft ihn gegen die Dokumentation, klärt Offenes mit Fragekarten und leitet die Regeln ab. Er beurteilt die Machbarkeit, nicht den Aufwand.
2. **Bestätigen:** Der Kunde sagt Ja. Eine kleine Änderung ist damit freigegeben, alles andere sieht der Entwickler durch.
3. **Umsetzen:** Pro betroffenes Code-Repo entsteht ein Issue. Alle fragen dasselbe Flag ab.
4. **Ausrollen:** Dev bekommt alles von selbst. Für Test und Prod wählt der Entwickler, welche Anforderungen dabei sind.
5. **Abschliessen:** Läuft die Anforderung auf Prod, wird sie als gelöst gemeldet. Läuft sie überall, kommt das Flag aus dem Code, und die Change wird archiviert. Ihre Regeln gehören ab dann zu den gültigen.

Zieht der Kunde etwas zurück, das schon in Arbeit ist, wird es auf allen Stufen abgewählt. Darf sein Token die Stufen nicht ändern, holt der Entwickler das mit `kiloop.py aufraeumen 12` nach. Die Liste der Anforderungen weist ihn darauf hin, dass Code dazu bestehen kann. Ist dieser entfernt, nimmt `aufraeumen 12 --code-entfernt` das Flag ganz aus den Stufen.

| Stand | Bedeutung | Wer ist am Zug |
| --- | --- | --- |
| Entscheid offen | mit etwas Bestehendem nicht vereinbar | Kunde |
| Neue Anforderung | erfasst, noch nicht freigegeben | Entwickler |
| Rückfrage | der Entwickler braucht eine Antwort | Kunde |
| Freigegeben | darf umgesetzt werden | Umsetzung |
| In Arbeit | Issues in den Code-Repos bestehen | Umsetzung |
| Gelöst | läuft auf Prod und ist zurückgemeldet | niemand |
| Zurückgezogen | vom Kunden beendet, im Archiv | niemand |

## Aufbau im Dokumentationsrepo

```text
openspec/
  kiloop.json                 Einstellungen: Freigabe und Stufen
  config.yaml                 Vorgaben für OpenSpec, Sprache Deutsch
  nummer.txt                  zuletzt vergebene Nummer
  specs/<bereich>/spec.md     Regeln, die überall gelten
  changes/012-kurzer-name/    eine Anforderung, der Name ist auch das Flag
    .openspec.yaml            Nummer, Stand, Freigabe, Flag
    proposal.md               Anlass, Wunsch, Abgleich
    specs/<bereich>/spec.md   was sich an den Regeln ändert
    verlauf.md                Rückfragen, Antworten, Entscheide
    tasks.md                  ein Punkt pro Issue im Code-Repo
    doku.md                   vorbereiteter Text fürs Handbuch, bis zu «Gelöst»
  changes/archive/            abgeschlossen oder zurückgezogen
stufen/
  dev.json, test-1.json …     Auswahl pro Stufe, im Format von flagd
  ausgerollt/<stufe>.json     was wirklich läuft, pro Code-Repo
```

Es gibt nur einen Stand der Dokumentation und keinen Branch pro Stufe. Welche Regeln auf einer Stufe gelten, folgt aus den gültigen Regeln und dem, was dort läuft. `kiloop.py doku <stufe>` erzeugt daraus eine lesbare Fassung.

### Einstellungen

```json
{
  "freigabe": "klein",
  "stufen": [
    {"name": "dev", "titel": "Dev", "automatisch": true},
    {"name": "test-1", "titel": "Test 1"},
    {"name": "prod", "titel": "Prod", "produktiv": true}
  ]
}
```

| `freigabe` | Ohne Freigabe des Entwicklers geht in die Umsetzung |
| --- | --- |
| `klein` | nur eine kleine Änderung: etwas Bestehendes in einem einzigen Bereich, ohne Widerspruch und offene Punkte, und ohne Rechte, Anmeldung, gespeicherte Daten, Kosten oder Schnittstellen |
| `alles` | alles, bei dem nichts offen ist |
| `nichts` | nichts |

Nach einer Rückfrage gibt in jedem Fall der Entwickler frei. Auf einer Stufe mit `automatisch` ist Neues von selbst an. Auf der Stufe mit `produktiv` muss eine Anforderung laufen, bevor sie als gelöst gemeldet wird. Fehlen die Stufen, gibt es keine Flags.

## Wissen aus dem Dokumentationsrepo

Der Kunde kann jederzeit nach Funktionen, Prozessen und Menüpunkten fragen. Der Skill antwortet nur aus dem Dokumentationsrepo und sagt, wenn dort nichts steht. Je vollständiger die Dokumentation, desto besser die Antworten und der Abgleich.

### Abgleich neuer Anforderungen

Vor dem Übermitteln prüft der Kunden-Skill jede Anforderung gegen die Dokumentation und alle früheren Anforderungen im Dokumentationsrepo.

| Fall | Folge |
| --- | --- |
| Neu und passt | Wird nach dem Ja des Kunden aufgenommen |
| Widerspricht Früherem, ist aber umsetzbar | Wird aufgenommen, mit einer sichtbaren Info |
| Mit Bestehendem nicht vereinbar | Der Kunde löst es zuerst. Bis dahin höchstens «Entscheid offen», nicht beim Entwickler |
| Nicht klar, wie es gemeint ist | Der Skill fragt im Chat nach, bevor er etwas aufnimmt |

### Was als Wissen zählt

Als Wissen zählen alle Textdateien im Repo (`.md`, `.mdx`, `.txt`, `.adoc`, `.rst`). Claude lädt sie bei Bedarf herunter und durchsucht sie direkt. Es braucht keinen Suchindex und keinen weiteren Dienst, und das Wissen ist immer aktuell. PDF- und Word-Dateien werden nicht gelesen.

## Dokumentation aufbauen und aktuell halten

Der Entwickler-Skill bringt ein festes Vorgehen und ein Gerüst mit. Die Dokumentation hat vier Teile, und jede Aussage steht nur an einem Ort:

| Teil | Standard | Beantwortet |
| --- | --- | --- |
| Rahmen | [req42](https://github.com/Hruschka/req42-framework), schlank | Warum gibt es das Produkt? |
| Verhalten | [OpenSpec](https://openspec.dev) | Was gilt heute genau? |
| Handbuch | [Diátaxis](https://diataxis.fr) | Wie benutze ich es? |
| Architektur | [arc42](https://arc42.org) mit [C4](https://c4model.com) und ADR | Wie ist es gebaut und warum so? |

- **Am Anfang:** «Leg das Doku-Gerüst an» und «Dokumentiere das Projekt». Claude liest Dokumente, Code und Tests, zeigt zuerst die Gliederung und legt Widersprüche als Fragen vor.
- **Bei jedem Feature:** Wer es umsetzt, führt die Dokumentation nach. Das Handbuch beschreibt, was auf Prod läuft, der neue Text erscheint darum erst mit «Gelöst».
- **Von Zeit zu Zeit:** «Stimmt die Doku noch mit dem Code überein?», zum Beispiel monatlich oder vor einem Release. Einen Zeitplan richtet der Skill nicht von sich aus ein.

Das ganze Vorgehen steht in [dokumentation.md](plugins/kiloop-entwickler/skills/kiloop-anforderungen-abarbeiten/references/dokumentation.md), das Gerüst samt [Vorlage für die `AGENTS.md`](plugins/kiloop-entwickler/skills/kiloop-anforderungen-abarbeiten/geruest/start/AGENTS.md) und Mustern im [Ordner daneben](plugins/kiloop-entwickler/skills/kiloop-anforderungen-abarbeiten/geruest). Bestehende Dateien überschreibt es nie, und eine andere Gliederung bleibt, bis der Entwickler den Umbau will. Es geht auch in Projekten mit dem Verfahren «Issues».

## Einrichten

### 1. Dokumentationsrepo

Pro Projekt ein eigenes, **privates** Repo mit mindestens einer Datei. Der Entwickler richtet es einmal ein:

```bash
python3 kiloop.py einrichten --stufen dev,test-1,test-2,prod --freigabe klein
```

Das legt `openspec/` und `stufen/` an und ändert nichts Bestehendes. Ohne Stufen und Flags geht es mit `--ohne-stufen`. In Claude genügt die Bitte «Richte das Dokumentationsrepo für kiloop ein».

### 2. Token

Das Token gilt nur für das Dokumentationsrepo dieses einen Kunden und darf dort Dateien lesen und schreiben. Setz wenn möglich ein Ablaufdatum und notier es dir.

**Forgejo** (ab Version 15), unter **Einstellungen → Anwendungen → Zugriffstoken**:

- **Repositorys:** «Bestimmte Repositorys», nur das Dokumentationsrepo
- **Berechtigungen:** `repository` Lesen und Schreiben, alles andere kein Zugriff

**GitHub**, unter **Settings → Developer settings → Personal access tokens → Fine-grained tokens**:

- **Repository access:** nur das Dokumentationsrepo
- **Permissions:** Contents «Read and write»

Der Kunde braucht kein eigenes Konto. Seine Einträge erscheinen unter dem Konto, das das Token erstellt hat. Darum kennzeichnet das Skript jeden Beitrag mit seinem Absender.

**Schreibrecht begrenzen.** Ein solches Token kann technisch jede Datei im Repo ändern, auch die Auswahl der Stufen und die Anweisungen für Claude. Auf Forgejo lässt sich das eingrenzen:

1. Ein eigenes Konto für den Kunden anlegen, als Mitarbeiter mit Schreibrecht hinzufügen und das Token dort erstellen.
2. `main` als geschützten Branch einrichten und Pushes nur für das Konto des Entwicklers erlauben.
3. Als ungeschützte Dateimuster `openspec/changes/**;openspec/nummer.txt` eintragen.

Damit kann der Kunde erfassen, antworten und zurückziehen, aber nichts anderes ändern. Zieht er etwas zurück, das schon ein Flag hat, wählt es der Entwickler ab. Ausprobiert mit Gitea 1.27, aus dem Forgejo entstanden ist, auf Forgejo selbst noch nicht. GitHub kennt für `main` keine solche Ausnahme nach Dateien. Dort gilt: das Token nur Leuten geben, denen du das ganze Repo anvertraust, und Änderungen ausserhalb von `openspec/changes/` im Verlauf im Auge behalten.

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

   Wer die Projektanweisungen lesen kann, sieht auch das Token. Damit lässt sich das Dokumentationsrepo dieses einen Kunden lesen und ändern. Bei Verdacht das Token löschen und ein neues eintragen.
4. Den Link zu diesem Projekt in der kiloop-App beim Kunden hinterlegen.

Wo Umgebungsvariablen möglich sind, gehen auch `KILOOP_REPO`, `KILOOP_ORDNER` und `KILOOP_TOKEN`. Soll der Skill ohne Projekt in jedem Chat laufen, kann dem Paket eine `kiloop.json` mit `{"repo": "...", "ordner": "...", "token": "..."}` beiliegen. Dieses Paket nur dem einen Kunden geben und nie in ein Repo legen.

### 4. Sitzungen über Dialektor (freiwillig)

Mit [Dialektor](https://dialektor.ch) werden auch Gespräche mit mehreren Personen auf Mundart zu Anforderungen: Claude legt die Sitzung an, ihr nehmt in Dialektor auf, ordnet die Namen zu und gebt das Transkript frei. Danach holt Claude es und geht die Anliegen mit dem Kunden durch. Ohne diese Einrichtung bleibt alles, wie es ist.

1. **Schlüssel erstellen**, in Dialektor unter «Zugang für andere Anwendungen»: für ein Team auf der Teamseite, das können nur Teamadmins, für ein privates Konto unter «Mein Konto». Er ist nur beim Erstellen ganz sichtbar.

   | Schlüssel | Beginnt mit | Damit geht |
   | --- | --- | --- |
   | Lesen und schreiben | `dialektor_rw_` | Sitzungen starten und auswerten |
   | Nur lesen | `dialektor_ro_` | nur auswerten |

2. **In den Projektanweisungen ergänzen.** Pro Claude-Projekt ist ein Team oder ein Konto verbunden:

   ```text
   Dialektor-Schlüssel: ...
   Dialektor-Zimmer: Aula
   ```

   Das Zimmer ist freiwillig. Ohne Angabe nimmt Claude das einzige oder fragt. Mit `Dialektor-Adresse:` lässt sich eine andere Installation als `dialektor.ch` angeben.
3. **Netzwerkzugriff auf `dialektor.ch` freigeben**, am selben Ort wie für den Git-Server: in Claude unter **Settings → Capabilities**, je nach Konto «Allowed websites» oder «Additional allowed domains». In Team- und Enterprise-Konten macht das die Verwaltung.
4. **Ausprobieren:** in einem neuen Chat «Sitzung aufnehmen» sagen.

**Wer darf aufnehmen?** Im privaten Konto nur dieses Konto. Im Team die Person, die den Schlüssel erstellt hat, und die Teamadmins. Weitere trägt man in Dialektor in der Sitzung als Sekretariat ein. Alle Anwesenden müssen mit der Aufnahme einverstanden sein.

**Kosten:** Das Transkribieren kostet Credits des Teams oder Kontos in Dialektor.

**Schlüssel schützen:** Wer die Projektanweisungen lesen kann, sieht ihn und kann damit alle Sitzungen des Teams oder Kontos lesen, nicht nur die aus diesem Projekt. Claude zeigt nur die eigenen. Zum Ersetzen in Dialektor einen neuen Schlüssel erstellen, in den Projektanweisungen eintragen und den alten widerrufen. Bei Verdacht zuerst widerrufen. Gestartete Sitzungen bleiben auswertbar, solange der neue Schlüssel zum selben Team oder Konto gehört.

**Was wo liegt:** Aufnahme und Transkript bleiben in Dialektor. Ins Dokumentationsrepo kommen nur die Anforderungen, mit Titel, Datum und Link der Sitzung. Auswerten lassen sich nur Sitzungen, die aus diesem Claude-Projekt gestartet wurden.

Wo Umgebungsvariablen möglich sind, gehen auch `DIALEKTOR_SCHLUESSEL`, `DIALEKTOR_ADRESSE` und `DIALEKTOR_ZIMMER`. In einer `kiloop.json` heissen die Felder `dialektor_schluessel`, `dialektor_adresse` und `dialektor_zimmer`.

Geprüft ist das bisher nur gegen eine nachgebildete Schnittstelle, noch nicht mit einer echten Aufnahme und nicht aus der Claude-App.

### 5. Entwickler

In claude.ai gleich wie beim Kunden, aber mit **kiloop für Entwickler**. Das Plugin steht dann auch in Claude Code bereit. Nur in Claude Code geht es so:

```sh
claude plugin marketplace add stuwi/kiloop-skills
claude plugin install kiloop-entwickler@kiloop
```

Danach `KILOOP_REPO` und bei Bedarf `KILOOP_ORDNER` setzen, dazu `KILOOP_TOKEN`. Bei GitHub genügt auch ein angemeldetes `gh`.

Ohne Token nutzt das Skript bei GitHub das Programm `gh`. Wo dieses nicht schreiben darf, zum Beispiel in Claude Code im Web, geht es über einen Klon des Dokumentationsrepos: `KILOOP_ARBEITSKOPIE` nennt dessen Ordner, gespeichert wird dann mit `git push`.

Zum Archivieren und für die Dokumentation pro Stufe braucht es zusätzlich das Programm OpenSpec (`npm install -g @fission-ai/openspec`, Node.js ab 22.20). Geprüft mit Version 2.5.0. Der Skill des Kunden kommt ohne aus.

Wie die Flags in den Code kommen und was der Ablauf beim Ausrollen tun muss, steht in [feature-flags.md](plugins/kiloop-entwickler/skills/kiloop-anforderungen-abarbeiten/references/feature-flags.md).

**Dieses Repo enthält nie Tokens, Schlüssel, Kundendaten oder echte Gespräche.**

## Verfahren mit Issues

Liegt im Dokumentationsrepo kein `openspec/kiloop.json`, arbeiten die Skills wie bisher: Jede Anforderung ist ein Issue mit genau einem Label. Bestehende Projekte laufen so ohne Anpassung weiter, ohne Freigabe, Regeln und Stufen. Das Token braucht dort Schreibrecht auf Issues und Leserecht auf Dateien.

Umstellen: alle offenen Anforderungen abschliessen, das Token anpassen, `einrichten` ausführen. Die Nummern gehen nach den Issues weiter. Abgeschlossene Issues bleiben, wo sie sind, zählen aber nicht mehr zum Wissen.

Die kiloop-App liest beide Verfahren und erkennt selber, welches gilt.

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

Jeder Beitrag in `verlauf.md` beginnt mit einer unsichtbaren Kennzeichnung samt Zeitpunkt (UTC), zum Beispiel `<!-- kiloop:rueckfrage 2026-12-30T14:05:00Z -->`. Darauf folgen eine fette Überschrift und der Text. Bei Issues steht dieselbe Kennzeichnung ohne Zeitpunkt am Anfang jedes Kommentars.

Eigene Angaben stehen in `.openspec.yaml`, je eine Zeile pro Feld, der Wert ist gültiges JSON. OpenSpec lässt Felder mit `x-` ausdrücklich zu. `x-kiloop-aufgeraeumt` kommt nur bei Zurückgezogenem dazu, sobald kein Code mehr besteht:

```yaml
schema: spec-driven
created: 2026-12-30
x-kiloop-nummer: 12
x-kiloop-stand: "In Arbeit"
x-kiloop-freigabe: "Kunde"
x-kiloop-erfasst: "2026-12-30T14:00:00Z"
x-kiloop-geaendert: "2026-12-30T14:05:00Z"
x-kiloop-flag: true
```

Der Titel ist die erste Zeile von `proposal.md`. Die Überschriften `Why` und `What Changes` verlangt OpenSpec, dem Kunden werden sie als «Worum es geht» und «Gewünscht» gezeigt.

| Kennzeichnung | Absender | Stand danach |
| --- | --- | --- |
| `anforderung` | Kunde | nur bei Issues: Neue Anforderung, oder Entscheid offen |
| `entscheid` | Kunde | Neue Anforderung, bei einer kleinen Änderung Freigegeben |
| `zurueckgezogen` | Kunde | Zurückgezogen, Change im Archiv |
| `antwort` | Kunde | In Arbeit, falls schon aufgenommen, sonst Neue Anforderung |
| `frage` | Kunde | wie `antwort`, falls eine Rückfrage offen ist, sonst unverändert |
| `ergaenzung` | Kunde | unverändert. Ändert sie den Inhalt einer freigegebenen Anforderung: Neue Anforderung |
| `nicht-geloest` | Kunde | Neue Anforderung |
| `mitteilung` | Entwickler | unverändert |
| `rueckfrage` | Entwickler | Rückfrage |
| `freigegeben` | Entwickler | Freigegeben |
| `uebernommen` | Entwickler | In Arbeit |
| `geloest` | Entwickler | Gelöst |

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

Der Zugriff auf Dialektor steht in `dialektor.py` und liegt nur im Skill für Kunden. Die Tests bilden die Schnittstelle in `tests/fake_dialektor.py` nach.

Liegt `openspec` im Pfad, prüfen die Tests die erzeugten Changes auch mit dem echten Programm.
