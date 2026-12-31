# 5. Bausteinsicht

<!-- Hinweis: C4, Ebene «Container»: was einzeln läuft oder ausgeliefert wird. Die Ebene «Component» nur für Teile, die man sonst
nicht versteht. -->

```mermaid
flowchart TB
  subgraph system["{{PROJEKT}}"]
    a["{{Baustein}}<br/>{{Technik}}"] -->|"{{Protokoll}}"| b[("{{Datenbank}}")]
  end
```

| Baustein | Aufgabe | Ort im Code |
| --- | --- | --- |
| {{Name}} | {{Aufgabe}} | {{Repo und Ordner}} |
