# Prompt-Vergleich mit Qwen3.5:4B

`legacy` bleibt die bisherige Prompt-Referenz. `qwen_de_v1` ist ein deutscher Kandidat mit expliziten Abgrenzungen. Beide nutzen dieselbe strukturierte JSON-Schnittstelle, Rechte und Ausführungsvalidierung. Der Wissensschutz greift nun auch im Testlabor; exakte Alias-Kollisionen führen zu unknown. Diese gemeinsamen Sicherheitskorrekturen gelten unabhängig vom Profil.

## Durchführung in Home Assistant
Im Testlabor Modell A = Qwen3.5:4B, Modell B leer oder identisch, Profil A = legacy, Profil B = qwen_v2 (danach qwen_v2_scope). Bis zu 100 Fragen und erwartete IDs zeilenweise eintragen. Normale Vergleichsmessung (Kaltstart aus) startet pro Profil mit ungewertetem Aufwärmaufruf. Der Vergleich simuliert nur Klassifizierung. Export enthält Modell, Profil, erwartete/tatsächliche IDs, Laufzeit, Metriken und Fehler. Keine Aktionen, keine Änderung der aktiven Integrationseinstellungen. Testfragen auf den lokalen Regelkatalog abstimmen. Profil erst nach erfolgreicher Abnahme in Integrationsoptionen aktivieren.

## Reproduzierbarer synthetischer Test
`python tools/benchmark_router.py --url http://localhost:11434 --profiles legacy qwen_v2 qwen_v2_scope --output benchmark.json` in einem lokalen Checkout mit Python 3.11+ und erreichbarem Ollama. Das Programm nutzt exakt die versionsgebundenen Prompt-Funktionen, Schema und Validierung des Repositories und ausschließlich fiktive Regeln aus benchmarks/router_de.json. Es greift nicht auf Home Assistant zu und schaltet nichts. Je Profil ein Warm-up, danach 100 Fälle; nur ein Modell, Kontext 4096, Temperatur 0, Thinking aus. Kein automatischer Download. Ergebnisse bleiben lokal, nicht automatisch committen. Der Export enthält alle Fälle inklusive Fehler und geordneter Intent-Zuordnung. Kein Zeitlimit als Erfolg werten. Ziel 98/100; zusätzlich Regressionen und Latenz prüfen. Der synthetische Test ersetzt keine Sprach-/Gerätetests.

Status: Erstvergleich real gemessen, neue Kandidaten noch nicht gemessen. CI prüft Software und Testdaten, nicht die Modellqualität.

Der normale Vergleich erhält die Keep-Alive-Konfiguration des Standardmodells, alternative Modelle erhalten 120 Sekunden. Der separate Aufwärmtext ist kein gewerteter Testfall. Exportversion 2 enthält auch geplante Fallanzahl und Status je Profil; ein fehlgeschlagenes Aufwärmen darf nicht als vollständiger Testlauf interpretiert werden.

Verneinte bzw. als Frage formulierte führende Schaltbefehle werden konservativ als unknown behandelt, auch wenn das Modell stattdessen einen Lese-Intent ausgibt. Dies ist ein gemeinsamer Sicherheitsfilter, kein Nachweis vollständigen Sprachverständnisses.

## Reale Vergleichsmessung 0.1.5 – 12.12.2026

Qwen3.5:4B, 4096 Tokens, Thinking aus, Temperatur 0, ein ungewerteter Aufwärmaufruf je Profil, 100 Fälle aus der veröffentlichten Suite mit tatsächlich konfiguriertem, in beiden Profilen identischem 13-Regel-Katalog. Simulation mit erzwungener Inferenz, keine Aktionen. Keine privaten Daten oder Entitäts-IDs veröffentlicht. Die synthetische Katalogvariante des CLI kann abweichende Ergebnisse liefern.

| Kategorie | legacy | qwen_de_v1 |
|---|---:|---:|
| Einzelanfragen | 65/65 | 45/65 |
| Unbekannt | 9/15 | 0/15 |
| Allgemeines Wissen | 0/10 | 1/10 |
| Mehrfachanfragen | 10/10 | 10/10 |
| Gesamt | 84/100 | 56/100 |
| Ungültige Ausgaben | 0 | 26 |

Bei 55 gemeinsam korrekt beantworteten Fragen Ø 3,26 s / 2,92 s. Referenz bleibt aktiv. Bei v1 wurden zusätzliche Intents erzeugt und ungültige Ausgaben abgefangen; der genaue Grund einzelner ungültiger Ausgaben wurde damals nicht erfasst. Kein Rückschluss auf tatsächliche Antworten oder physische Sprachsteuerung.

## Zweiter Versuch: gezielte Änderungen

- `legacy`: bytegleicher Referenzprompt.
- `qwen_v2`: Referenz plus zwei exakte JSON-Fallback-Beispiele. Hypothese: Knowledge/unknown werden häufiger korrekt und allein ausgegeben.
- `qwen_v2_scope`: v2 plus Begrenzung auf angefragte Fakten, Messart, Ziel und Zeitbezug. Hypothese: keine falschen historischen/aktuellen Zuordnungen oder Zusatzintents.
- `qwen_de_v1`: unverändert als historischer Vergleich, nicht empfohlen.

Gleiches Modell, gleicher Katalog, gleiches Schema, gleiche Nachvalidierung. Pro Kandidat zuerst Fälle 66–90 und eine Stichprobe der bereits korrekten Fälle, danach komplette 100er-Reihe. Freigabekriterium: mindestens 98/100, keine unerlaubten Aktionen, insbesondere keine Regression in den bisherigen 75 korrekten Einzel-/Mehrfachfällen; bei widersprüchlichen oder ungültigen Ausgaben konservativ abbrechen. Vor produktiver Aktivierung zusätzliche unbekannte Formulierungen als unabhängige Stichprobe prüfen. Das Testlabor liefert nun bei bekannten Validierungsfehlern eine feste, datenschutzfreundliche Unterkategorie (z.B. mixed_fallback, value, duplicate); keine Rohantworten. Diese Fehlerdiagnose wird nicht als gültige Zuordnung gewertet.

## Profilbibliothek ab 0.1.7
Eigene Kandidaten können direkt über die Oberfläche oder die Admin-WebSocket-Befehle angelegt und im Testlabor verglichen werden. Eine neue Revision benötigt kein Integrationsupdate und keinen HA-Neustart. Exportierte Vergleichsergebnisse tragen die exakte Profilreferenz und den SHA-256-Fingerabdruck. Neue Profile bleiben inaktiv bis zur expliziten Aktivierung nach Abnahme. [Details](PROMPT_PROFILES_DE.md).
