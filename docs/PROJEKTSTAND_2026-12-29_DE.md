# Nova Assistant am 29. Dezember 2026

## Verifizierter Stand

Version 0.1.58 ist veröffentlicht und in Home Assistant geladen. Der Release-Commit ist `03ab53d1fcc917308780b40dc88888c04e9cd8ff`. Die GitHub-CI bestand einschließlich Home-Assistant-End-to-End. Der Live-Abgleich bestätigte lesbare Lampenzustände und Raumtemperaturen sowie unveränderte Freigaben und Registry-Bindungen.

Der Konversationsagent und der servicefreie Planning-Benchmark teilen die Vorauswahl. Eindeutige lokale Routen sind schnell. Bei unklaren Formulierungen kann ein lokaler Modellrouter aus begrenzten Vorschlägen wählen oder die Messklasse für eine Rückfrage bestätigen. Entität, Typ, Parameter und Berechtigung werden deterministisch geprüft. Schreibaktionen folgen den vorhandenen Freigaben und Bestätigungsregeln.

## Gepaarter Vergleich 0.1.57 zu 0.1.58

Beide Versionen erhielten dieselben vorab eingefrorenen Fälle und Zielbindungen. Ein eindeutiger Treffer setzt passende Ziel-, Wert- und gegebenenfalls Zeitraumevidenz voraus. Live-Abfragen waren lesend. Aktionen liefen ausschließlich in der Simulation. Es gab keine physischen Schaltvorgänge.

| Pfad | Korrekt | Falsch | Berechtigte Rückfragen | Ungeklärt |
|---|---:|---:|---:|---:|
| 100 Live-Leseturns | 29 → 28 | 0 → 0 | 0 → 0 | 71 → 72 |
| 150 Dry-Run-Turns | 57 → 64 | 12 → 6 | 18 → 18 | 63 → 62 |

Sechs Live-Turns wurden neu bestätigt. Sieben identische Nichterreichbarkeitsantworten blieben im jüngeren Lauf ohne eindeutigen Quellenbeleg. Zehn Simulations-Turns je Version hatten keinen verifizierten Simulationsnachweis und zählen als ungeklärt. Fünf Aktionsanfragen wurden noch als Lesefragen interpretiert. Ein Simulationsvorschlag traf das falsche Ziel. Natürliche Varianten für Spotbeleuchtung, Akkustände, Thermostat-Sollwerte und einzelne Feuchtefragen bleiben schwierig. Texttests prüfen das Routing nach der Transkription. Eine Aussage zur Erkennungsqualität der Audiokette folgt daraus nicht.

## Weiterarbeit

Die Einkaufsliste ist der nächste eigenständige Meilenstein. Ziel ist der Umgang mit einer bestehenden Home-Assistant-Todo-Liste: abfragen, ergänzen, abhaken und gezielt entfernen, mit überprüfbaren Zielbindungen und ausdrücklicher Freigabe der Operation. Tests verwenden synthetische Listen.

Weitere Geräteentwicklung und der Architekturvergleich pausieren. Für den späteren Vergleich sind drei Varianten vorgesehen: die aktuelle Baseline, ein stärker modellgestützter Hybrid und ein Intent-first-Router. Jede Variante soll dieselben eingefrorenen Fälle mit einer künstlich kleinen und einer vollständigen Freigabekohorte durchlaufen. Ausführungsschutz und Orakel bleiben gleich. Kriterien sind Absicht, Ziel, Rückfragen, Fehlvorschläge und Latenz. Training ist erst nach der strukturellen Fehlerklärung zu bewerten.
