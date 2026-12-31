# Dokumentation aufbauen, nachführen und prüfen

Gilt für jedes Dokumentationsrepo. Lies zuerst dessen `AGENTS.md`: Was dort steht, geht vor. Hat ein Projekt schon eine andere Gliederung, behältst du sie und wendest die Regeln unten sinngemäss an, bis der Entwickler den Umbau ausdrücklich will.

| Bitte des Entwicklers | Abschnitt |
| --- | --- |
| «Leg das Gerüst an» | [Gerüst](#gerüst) |
| «Dokumentiere das Projekt» | [Bestandsaufnahme](#bestandsaufnahme) |
| ein Feature umsetzen oder als gelöst melden | [Nachführen](#nachführen-bei-jedem-feature) |
| «Stimmt die Doku noch mit dem Code überein?» | [Prüfung](#prüfung-von-zeit-zu-zeit) |

## Vier Teile

| Teil | Standard | Beantwortet | Ort |
| --- | --- | --- | --- |
| Rahmen | [req42](https://github.com/Hruschka/req42-framework), schlank | Warum gibt es das Produkt? | `gesamtdoku/anforderungen/` |
| Verhalten | [OpenSpec](https://openspec.dev) | Was gilt heute genau? | `openspec/specs/` |
| Handbuch | [Diátaxis](https://diataxis.fr) | Wie benutze ich es? | `gesamtdoku/handbuch/` |
| Architektur | [arc42](https://arc42.org), Schaubilder nach [C4](https://c4model.com), Entscheide als ADR | Wie ist es gebaut und warum so? | `architektur/` |

**Jede Aussage steht nur an einem Ort.** Alle anderen Stellen verlinken darauf.

| Art der Aussage | Gehört nach |
| --- | --- |
| Ziel, Rolle, fachliche Abgrenzung | req42, Kapitel 1 bis 3 |
| Übersicht der Funktionen | req42, Kapitel 4: nach Modulen und Epics, mit Link auf die Spec, ohne Regeln |
| Regel, Grenzwert, Ausnahme, wer was darf | Spec |
| Fachlicher Ablauf über mehrere Bereiche, Stände | req42, Kapitel 5 |
| Verlangte Qualität, mit Messwert, für das Produkt als Ganzes | req42, Kapitel 6 |
| Feste Vorgabe von aussen | req42, Kapitel 7 |
| Bedeutung eines Wortes | req42, Kapitel 8 |
| Geplantes | req42, Kapitel 11, oder eine offene Change |
| Fachliches Risiko, Annahme, Ungeprüftes | req42, Kapitel 12 |
| Schritte, Menüpunkte, Hilfe bei Problemen | Handbuch |
| Schnittstelle, Baustein, technischer Ablauf, Verteilung | arc42, Kapitel 3 und 5 bis 8 |
| Selbst gewählte Technik und ihr Grund | ADR in `architektur/09-entscheide/` |
| Fachlicher Entscheid und sein Datum | bei der Regel, unter «Quellen» der Spec |
| Technisches Risiko, Altlast | arc42, Kapitel 11 |
| Einrichten und Betreiben des Codes | README des Code-Repos |

Bestimmt ein Messwert das Verhalten einer Funktion, zum Beispiel «Daten sind höchstens 30 Sekunden alt», gehört er in die Spec. Kapitel 6 verlinkt dorthin.

Ziele, Randbedingungen, Qualität und Begriffe kennt auch arc42. Sie stehen nur in req42, die Kapitel 1, 2, 10 und 12 von arc42 fallen darum weg. Risiken sind geteilt: fachliche in req42, technische in arc42.

Aus dieser Übersicht in Kapitel 4 (`04-funktionale-anforderungen/README.md`) liest die kiloop-App die Module für ihre Liste der Specs: Jede Überschrift `## …` ist ein Modul, dazu gehören die Specs, auf die der Abschnitt verlinkt.

Angelegt wird nur, was Inhalt hat. Ein leeres Kapitel ist kein Fortschritt.

### Handbuch

Vier Arten von Seiten, je ein Ordner, sobald es eine Seite gibt: `einstieg/` (zum ersten Erfolg geführt), `anleitungen/` (eine Aufgabe lösen), `nachschlagen/` (Menü, Felder, Einstellungen), `hintergruende/` (Zusammenhänge verstehen). Misch sie nicht auf einer Seite. Hat das Produkt mehrere Rollen, bekommt `anleitungen/` einen Ordner pro Rolle. Das Handbuch beschreibt, was auf Prod läuft, in den Wörtern der Oberfläche und ohne technische Begriffe. Es wiederholt keine Regel im Wortlaut, sondern sagt, was man tut und sieht.

### Links

Was `gesamtdoku/` verlässt, braucht die volle Adresse, denn die kiloop-App zeigt nur diesen Ordner oder nur das Handbuch. Aus dem Handbuch verlinkst du möglichst nur im Handbuch: Ein Kunde kommt sonst nicht überall hin.

### Schaubilder

Mermaid im Text, eine C4-Ebene pro Bild. Nimm gewöhnliche Diagramme (`flowchart`, `sequenceDiagram`), denn die eigene C4-Form von Mermaid gilt noch als Versuch.

## Gerüst

Es liegt diesem Skill bei: `geruest/start/` wird angelegt, `geruest/muster/` sind Vorlagen für einzelne Seiten. Alles arbeitet in einem Klon des Dokumentationsrepos:

```bash
python3 scripts/doku.py geruest PFAD/ZUM/KLON --projekt "Name"
```

- Bestehende Dateien ändert der Befehl nie, er nennt sie nur. Gibt es schon eine `AGENTS.md`, zeig dem Entwickler, was aus der Vorlage dort fehlt, und ergänze es nach seinem Ja.
- Hat das Repo eine eigene Gliederung, bricht er ab. `--dazu` nur, wenn der Entwickler den Umbau will.
- `kiloop.py einrichten` geht vorher oder nachher. Das Gerüst allein stellt das Verfahren nicht um.
- Fülle danach in `AGENTS.md` die Angaben zum Projekt aus. Dort steht nur, was in diesem Projekt gilt oder abweicht. Den Ablauf beschreibt diese Datei, kopier ihn nicht.
- Brauchst du ein Kapitel oder eine Seite, kopier das Muster an seinen Ort, ersetz alle `{{…}}`, entferne die Hinweise und trag die Seite in der `README.md` darüber ein.

| Muster | Ablage |
| --- | --- |
| `spec.md` | `openspec/specs/<bereich>/spec.md` |
| `anforderungen/*.md` | `gesamtdoku/anforderungen/` |
| `handbuch/*.md` | `gesamtdoku/handbuch/<art>/<thema>.md`, Anleitungen bei mehreren Rollen unter `anleitungen/<rolle>/` |
| `architektur/*.md` | `architektur/` |
| `architektur/09-entscheide/0000-muster.md` | `architektur/09-entscheide/0001-kurzer-titel.md`, dazu die `README.md` dort |

## Bestandsaufnahme

Für ein Projekt mit Code und wenig Dokumentation. Leg zuerst das Gerüst an. Bei einem grossen Projekt schlag vor, mit den wichtigsten Funktionen zu beginnen, und nenn sie. Der Rest steht bis dahin in der Übersicht als «noch nicht beschrieben».

1. **Quellen lesen.** Bestehende Dokumente, Entscheide, Issues und READMEs liefern Ziele, Begriffe und Gründe. Sammle zuerst die Begriffe (Kapitel 8). Halte den Commit jedes Code-Repos fest, mit dem du vergleichst.
2. **Code und Tests lesen.** Sie zeigen, was die Software heute tut. Daraus entstehen Entwürfe für Specs und Architektur. Nimm den Zweig, aus dem Prod ausgeliefert wird.
3. **Gliederung zeigen.** Leg dem Entwickler die Bereiche, Module und Epics als kurze Liste vor, bevor du alles ausschreibst. Schneide sie aus Sicht der Benutzer, nicht nach Repo oder Datei. Ein Bereich ist so gross, dass man ihn am Stück lesen mag.
4. **Specs schreiben**, danach Kapitel 4 und den übrigen Rahmen, dann Handbuch und Architektur.
5. **Widersprüche vorlegen.** Sagen Dokument und Code Verschiedenes, entscheidet keines von beiden allein. Sammle die Fälle und stell sie gebündelt als Fragen, je mit Optionen und Empfehlung. Bis zum Entscheid steht an der Stelle «**Offen:** …» mit beiden Fassungen. Den Code änderst du dabei nicht.
6. **Abschliessen.** `openspec validate --all --strict` und `python3 scripts/doku.py links PFAD/ZUM/KLON` laufen durch. In `gesamtdoku/README.md` steht, mit welchem Commit verglichen wurde, wie geprüft wurde und was ungeprüft ist.

### Die ersten Specs

Sie entstehen direkt in `openspec/specs/<bereich>/spec.md`, ohne Change, denn es ändert sich ja nichts. Das gilt nur für die Bestandsaufnahme und für Berichtigungen. Jede Änderung am Verhalten läuft danach über eine Change.

- Es steht nur drin, was heute gilt. Geplantes gehört in die Roadmap oder in eine Change, halb Gebautes nur mit dem Teil, der schon läuft. Regeln offener Changes bleiben dort, auch wenn sie auf Dev schon an sind.
- Jede Regel hat mindestens ein Szenario und ist am Code belegt, am besten durch einen Test. Übernimm nicht jede Einzelheit des Codes: Eine Regel ist, was jemand bemerkt, wenn es sich ändert.
- «Purpose» muss ausgefüllt sein und mindestens 50 Zeichen haben, sonst scheitert die strenge Prüfung.
- Der Text einer Regel vor dem ersten Szenario hat höchstens 500 Zeichen, Tabellen und Hinweise eingerechnet. Ist er länger, teil die Regel auf oder verschieb Einzelheiten in Szenarien.
- Unter «Quellen», nach «Requirements», stehen Belege und Entscheide mit Datum. OpenSpec lässt den Abschnitt beim Archivieren stehen.
- Ist etwas unsicher, steht unter der Regel «**Ungeprüft:** …» mit dem Grund. Das und «**Offen:** …» gehören vor das erste Szenario, sonst zählen sie zum Beispiel. Erfinde nichts, auch keine Gründe für frühere Entscheide. Dort steht «nicht festgehalten».

## Nachführen bei jedem Feature

Zuständig ist der Agent, der das Feature umsetzt. Es ist erst fertig, wenn die Dokumentation stimmt.

| Teil | Wann | Was |
| --- | --- | --- |
| Regeln | mit der Anforderung | stehen in der Change und gehen beim Archivieren in die Specs über. Weicht die Umsetzung davon ab, klär es, bevor du fertig meldest |
| Handbuch | mit der Story vorbereiten, mit «Gelöst» übernehmen | nur Seiten, auf denen sich etwas ändert |
| Architektur | sobald der Code im Hauptzweig ist | nur bei neuen Bausteinen, Schnittstellen oder Entscheiden. Liegt es noch hinter einem Flag, steht das dabei |
| Roadmap, Begriffe | mit «Gelöst» | erledigte Zeile entfernen, neue Wörter ergänzen |
| Kapitel 4 | beim Archivieren | nur wenn eine Spec neu dazukommt oder wegfällt |

**Solange ein Feature hinter einem Flag liegt,** erscheint es nicht im Handbuch, denn dieses beschreibt Prod. Schreib den fertigen Text in `doku.md` im Ordner der Change, pro Seite ein Abschnitt mit dem Pfad als Überschrift. Bei mehreren Stories ergänzen alle dieselbe Datei. Ist die Anforderung auf Prod und als gelöst gemeldet, überträgst du den Text ins Handbuch und löschst `doku.md` im selben Commit. Vergleiche dabei mit der heutigen Fassung der Seite, sie kann sich inzwischen geändert haben.

**Ohne Flag oder ohne Stufen** übernimmst du den Text, sobald die Änderung auf Prod läuft.

**Ohne Anforderung des Kunden,** etwa bei einer internen Story: Ändert sich das Verhalten, passt du Spec und Handbuch zusammen an, sobald es auf Prod läuft. Ändert sich nichts, was jemand bemerkt, genügt die Architektur, falls betroffen.

Ist nichts betroffen, steht das in der Story, zum Beispiel «Dokumentation: nicht betroffen, nur Umbau im Code».

## Prüfung von Zeit zu Zeit

Sinnvoll monatlich oder vor einem Release. Richte nie von dir aus einen Zeitplan ein, das bestellt der Entwickler.

1. Nimm aus `gesamtdoku/README.md` die Commits der letzten Prüfung und sieh dir an, was sich im Code seither geändert hat. Ohne Angabe vergleichst du alles.
2. Vergleiche die betroffenen Specs, Seiten und Schaubilder mit dem Code auf dem Zweig von Prod. Prüf auch die Gegenrichtung: Was kann die Software, das nirgends steht?
3. Such tote Links (`python3 scripts/doku.py links PFAD/ZUM/KLON`, nur interne), doppelte Aussagen, vergessene `{{…}}`, Einträge in der Roadmap, die es schon gibt, und `doku.md` bei Changes, die schon gelöst sind.
4. Behebe klare Fehler: Schreibfehler, tote Links, veraltete Namen, Doppeltes. Bei allem, was die Bedeutung ändert, weisst du nicht, ob Dokument oder Code recht hat. Das legst du als Frage mit Optionen und Empfehlung vor.
5. Lass `openspec validate --all --strict` laufen und führ Commit und Datum in `gesamtdoku/README.md` nach.
6. Berichte kurz: womit verglichen, was behoben, welche Fragen offen, was ungeprüft.

Den Code änderst du dabei nicht. Einen Fehler im Code meldest du, oder du legst ein Issue an, wenn das Projekt es so hält.

## Projekte mit dem Verfahren «Issues»

`kiloop.py pruefen` nennt das Verfahren. Die Dokumentation aufzubauen stellt es nicht um. Es gilt alles oben, mit diesen Unterschieden:

- Das Gerüst legst du mit `--ohne-openspec` an.
- Die Specs liegen als `<bereich>.md` in `gesamtdoku/anforderungen/04-funktionale-anforderungen/`, neben der Übersicht und in derselben Form. So findet sie auch der Kunden-Skill, und bei einem späteren Umstieg werden sie nur verschoben.
- `openspec validate` entfällt. Prüf von Hand, dass jede Regel ein MUST oder SHALL und ein Szenario hat.
- Es gibt keine Changes und kein Archivieren. Die neuen Regeln und den Text fürs Handbuch bereitest du in der Story vor und übernimmst beides, wenn die Änderung auf Prod läuft und als gelöst gemeldet ist.
