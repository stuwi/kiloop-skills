# 3. Kontextabgrenzung

<!-- Hinweis: C4, Ebene «System Context». Ein Kasten pro Person oder System, an jedem Pfeil steht, was darüber läuft.
Gewöhnliche Mermaid-Diagramme verwenden, denn die eigene C4-Form von Mermaid ist noch ein Versuch. -->

```mermaid
flowchart LR
  person(["{{Rolle}}"]) -->|"{{tut was}}"| system["{{PROJEKT}}"]
  system -->|"{{Daten, Protokoll}}"| fremd["{{Fremdes System}}"]
```

| Nachbar | Was darüber läuft | Protokoll und Zugang |
| --- | --- | --- |
| {{System}} | {{Daten}} | {{Protokoll}} |
