# Feature-Flags im Code

Ein Flag pro Anforderung, Name gleich wie der Ordner der Change, zum Beispiel `012-rechnungen-pdf`. Die Abfrage läuft über [OpenFeature](https://openfeature.dev), den offenen Standard dafür. OpenFeature schaltet nichts, es fragt nur einheitlich ab. Woher die Antwort kommt, bestimmt ein austauschbarer Provider. Hier ist das die Datei der Stufe, einen eigenen Dienst braucht es nicht.

## Die Datei der Stufe

`stufen/prod.json` im Dokumentationsrepo, geschrieben von `kiloop.py`, nie von Hand:

```json
{
  "$schema": "https://flagd.dev/schema/v0/flags.json",
  "flags": {
    "012-rechnungen-pdf": {
      "state": "ENABLED",
      "variants": { "an": true, "aus": false },
      "defaultVariant": "an"
    }
  }
}
```

Das Format stammt von flagd, einer verbreiteten Umsetzung von OpenFeature. Es entscheidet `defaultVariant`. Fehlt ein Flag, gilt es als aus.

## Im Code abfragen

- Jedes Code-Repo hat genau eine Stelle, die OpenFeature einrichtet. Alles andere fragt nur dort nach.
- Frag das Flag möglichst weit aussen ab, am besten einmal pro Funktion: Menüpunkt, Route oder Schnittstelle. Verstreute Abfragen lassen sich später kaum entfernen.
- Der Standardwert ist immer `false`. Fehlt die Datei oder das Flag, läuft das Bisherige.
- Schütz auch den Server, nicht nur die Anzeige. Ein ausgeblendeter Knopf genügt nicht.
- Änderungen an der Datenbank liegen nie hinter dem Flag. Sie müssen mit beiden Einstellungen funktionieren, also zuerst ergänzen und erst beim Aufräumen entfernen.
- Teste beide Einstellungen.
- Gleiches Flag in mehreren Repos: Die App fragt am besten den Server, was an ist. So passen beide immer zusammen.

Beispiel für einen Server mit Node.js (`npm install @openfeature/server-sdk`):

```ts
import { readFileSync } from 'node:fs';
import { InMemoryProvider, OpenFeature } from '@openfeature/server-sdk';

type Flag = { state: string; variants: Record<string, boolean>; defaultVariant: string };

/** Einmal beim Start. Ohne Datei bleibt alles Neue aus. */
export async function richteFlagsEin(pfad = process.env.KILOOP_FLAGS): Promise<void> {
  const flags: Record<string, Flag> = pfad ? JSON.parse(readFileSync(pfad, 'utf8')).flags : {};
  await OpenFeature.setProviderAndWait(new InMemoryProvider(Object.fromEntries(
    Object.entries(flags).map(([name, f]) => [name, {
      variants: f.variants, defaultVariant: f.defaultVariant, disabled: f.state !== 'ENABLED',
    }]))));
}

export const istAn = (flag: string): Promise<boolean> => OpenFeature.getClient().getBooleanValue(flag, false);
```

```ts
if (await istAn('012-rechnungen-pdf')) app.get('/rechnungen/:id/pdf', alsPdf);
```

Für andere Sprachen gibt es eigene SDKs, auch für Kotlin (Android) und Swift (iOS). Sieh in der aktuellen Dokumentation nach, bevor du eines einbaust. Wer später einen Dienst wie flagd oder Unleash will, tauscht nur den Provider.

## Beim Ausrollen

Der Ablauf, der eine Stufe ausrollt, macht drei Dinge:

1. Das Dokumentationsrepo in einem festen Commit holen und `stufen/<stufe>.json` mitgeben, zum Beispiel als Datei im Container mit `KILOOP_FLAGS=/app/flags.json`. Bei einer App gehört sie ins Paket, falls die App nicht den Server fragt.
2. Den Code ausrollen und prüfen, ob er läuft.
3. Erst danach festhalten, was läuft: `kiloop.py ausgerollt <stufe> --repo konto/web --code <Commit> --auswahl <Commit des Dokumentationsrepos>`

Dafür braucht der Ablauf ein Token, das im Dokumentationsrepo lesen und schreiben darf. Es gehört in die Geheimnisse des CI-Systems, nie ins Repo.

Dev rollt bei jedem Pull Request automatisch aus. Test und Prod starten nur von Hand, Prod nur ab `main`.

## Entfernen

Ein Flag ist auf Zeit. Läuft die Funktion auf allen Stufen und ist sie gelöst, kommt es samt dem alten Weg aus dem Code. Zieht der Kunde die Anforderung zurück, kommt es ebenfalls aus dem Code, diesmal samt dem neuen Weg. Beide Abläufe stehen im Skill unter «Aufräumen und archivieren».
