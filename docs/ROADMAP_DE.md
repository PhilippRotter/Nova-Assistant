# Nova Assistant – Entwicklungsfahrplan

Stand: 13.12.2026. Dieser Fahrplan ist für die automatische Wartungsaufgabe verbindlich. Qwen3.5:4B bleibt Standardmodell; möglichst gemeinsames multimodales Modell mit Frigate. Kontext 4096 als Referenz, kein Modellwechsel ohne Auftrag. Native Assist-Intents bevorzugen. Alle Hauswerte werden deterministisch gelesen und berechnet; das LLM klassifiziert, erfindet keine Messwerte und erhält keinen beliebigen Servicezugriff. Keine privaten Systemdaten im öffentlichen Repository.

| Priorität | Aufgabe | Abnahme |
|---|---|---|
| 1 | Intent-Erkennung: deutsche Qwen-Prompt-Varianten, eindeutige Abgrenzung von Ist/Soll, Netz/PV/Haus, Zeiträumen, unbekannt/Wissen; sichere Rückfragen, Negation, Mehrfachanfragen. | Reproduzierbare 100 unterschiedliche, vorab bewertete Anfragen mit realem aufgewärmtem Qwen3.5:4B. Ziel mindestens 98 % exakte geordnete Zuordnungen; keine unerlaubten Geräteaktionen. Referenz und Kandidat getrennt messen. Bis dahin Kandidat optional, Mock-CI nicht als Modellnachweis ausgeben. |
| 2 | Geschwindigkeit: stabile Prompt-Präfixe, Cache-Ausnutzung, kompakte Kataloge, bestätigte direkte Lesezuordnungen. | Warme p50/p95/Ø-Zeiten, Lade-/Prompt-/Generierungsdauer und Fehler separat; keine Verschlechterung der Genauigkeit oder Rechteprüfung. Messwerte nie cachen. |
| 3 | Diagnose und Feedback: korrekt abgelehnt, unklar, falsch, Datenfehler, Timeout, Bestätigung und Erfolg getrennt; lokale optionale Gesprächsspeicherung, manuell bestätigte Korrekturen als Aliase und Regressionstests. | Datenschutz standardmäßig aktiv, keine ungeprüfte Selbstübernahme, Löschung/Retention wirksam, Fehlerursache nachvollziehbar. |
| 4 | Datenqualität: Quellen, Einheiten, Alter, Verfügbarkeit, korrekte alternative Sensoren; PV-Ausfall und Fahrzeug-SoC berücksichtigen. | Keine erfundenen Nullwerte oder veralteten Messwerte als aktuell; fachlich geprüfte Berechnungslogik, Tests mit fehlenden und widersprüchlichen Daten. Haus-spezifische Zuordnung nur nach Freigabe vor Ort. |
| 5 | Parametrisierte Intents: Räume/Etagen, Geräte, Zeiträume und Messarten aus zugelassenen Katalogen; Skalierung über 60 Einzelregeln hinaus. | Keine beliebigen Entity-IDs oder Services aus Modellantworten, eindeutige Parameterauflösung, Rechte je Ziel; Test großer Kataloge. |
| 6 | Module: Beleuchtung/Dimmen, Sonos, Klima, Energie/Ladeplanung, Kalender, Frigate-Ereignisse und vorhandene Beschreibungen. | Erst lesen, dann einzeln freigegebene Aktionen mit Zustandsprüfung; echte Gerätetests vor Ort. Frigate-Bildanalyse nur bei Bedarf, keine privaten Inhalte veröffentlichen. |
| 7 | Familienalltag: Folgefragen, vollständige Whisper–Assist–Piper-Kette, später Sprachsatelliten. | Reale Sprachtests, Störgeräusche, Antwortzeiten und Rückfragen dokumentiert; bestehende Pipeline als Rückfalllösung erhalten. |

## Arbeitsweise
Neue Branches vom aktuellen main, offene PRs zuerst prüfen, keine parallelen Änderungen am gleichen Branch. Kleine Commits, Regressionstests, alle CI-Jobs grün am exakten Head vor Merge. Deutsch ist führende Dokumentationssprache; KI-gestützte Entwicklung transparent kennzeichnen. Produktives HA, Frigate und Ollama nicht durch die Wartungsaufgabe ändern. Ein installierbares Testupdate darf mit offenen Vor-Ort-Abnahmekriterien bereitgestellt werden, aber niemals als vollständig abgenommen bezeichnet werden. Bei Blockern konkrete Ursache dokumentieren.

## Fortschritt
- 1: Reale Erstvergleichsmessung in 0.1.5 abgeschlossen: `legacy` 84/100, `qwen_de_v1` 56/100. Deutsches v1-Profil nicht empfohlen. In 0.1.6 werden zwei inkrementelle Kandidaten mit unveränderter Referenz getestet. 98-%-Ziel nicht erreicht; Kandidaten nicht aktivieren, bevor reale Abnahme bestanden. Details: [Prompt-Benchmark](PROMPT_BENCHMARK_DE.md).
- 2: 0.1.8-Kandidat implementiert flüchtigen Lese-Intent-Cache, separate Schnellpfad-Aliasse und Latenzdiagnose. Reale Abnahme: warmen 100-Fragen-Vergleich mit/ohne Schnellpfad wiederholen, p50/p95 und Fehlerraten messen; Assist-STT/TTS-Traces sowie Ollama-/GPU-Modellkonkurrenz vor Ort prüfen. Keine automatische Migration vorhandener Aliasse und keine produktive Installation durch Wartungsaufgabe.
- 3–7: offen, Grundlagen teilweise vorhanden.

- Ergänzung zu Priorität 1 (0.1.7): lokale Prompt-Bibliothek mit unveränderlichen Revisionen und Import/Export, um weitere Kandidaten ohne Installations-/Neustartzyklen zu testen. Reale Modellabnahme unverändert offen.
