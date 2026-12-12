# Prompt-Vergleich mit Qwen3.5:4B

`legacy` bleibt die bisherige Prompt-Referenz. `qwen_de_v1` ist ein deutscher Kandidat mit expliziten Abgrenzungen. Beide nutzen dieselbe strukturierte JSON-Schnittstelle, Rechte und Ausführungsvalidierung. Der Wissensschutz greift nun auch im Testlabor; exakte Alias-Kollisionen führen zu unknown. Diese gemeinsamen Sicherheitskorrekturen gelten unabhängig vom Profil.

## Durchführung in Home Assistant
Im Testlabor Modell A = Qwen3.5:4B, Modell B leer oder identisch, Profil A = legacy, Profil B = qwen_de_v1. Bis zu 100 Fragen und erwartete IDs zeilenweise eintragen. Normale Vergleichsmessung (Kaltstart aus) startet pro Profil mit ungewertetem Aufwärmaufruf. Der Vergleich simuliert nur Klassifizierung. Export enthält Modell, Profil, erwartete/tatsächliche IDs, Laufzeit, Metriken und Fehler. Keine Aktionen, keine Änderung der aktiven Integrationseinstellungen. Testfragen auf den lokalen Regelkatalog abstimmen. Profil erst nach erfolgreicher Abnahme in Integrationsoptionen aktivieren.

## Reproduzierbarer synthetischer Test
`python tools/benchmark_router.py --url http://localhost:11434 --output benchmark.json` in einem lokalen Checkout mit Python 3.11+ und erreichbarem Ollama. Das Programm nutzt exakt die versionsgebundenen Prompt-Funktionen, Schema und Validierung des Repositories und ausschließlich fiktive Regeln aus benchmarks/router_de.json. Es greift nicht auf Home Assistant zu und schaltet nichts. Je Profil ein Warm-up, danach 100 Fälle; nur ein Modell, Kontext 4096, Temperatur 0, Thinking aus. Kein automatischer Download. Ergebnisse bleiben lokal, nicht automatisch committen. Der Export enthält alle Fälle inklusive Fehler und geordneter Intent-Zuordnung. Kein Zeitlimit als Erfolg werten. Ziel 98/100; zusätzlich Regressionen und Latenz prüfen. Der synthetische Test ersetzt keine Sprach-/Gerätetests.

Status: reale Messung noch offen; CI prüft die Software und die Testdaten, nicht die Modellqualität.

Der normale Vergleich erhält die Keep-Alive-Konfiguration des Standardmodells, alternative Modelle erhalten 120 Sekunden. Der separate Aufwärmtext ist kein gewerteter Testfall. Exportversion 2 enthält auch geplante Fallanzahl und Status je Profil; ein fehlgeschlagenes Aufwärmen darf nicht als vollständiger Testlauf interpretiert werden.

Verneinte bzw. als Frage formulierte führende Schaltbefehle werden konservativ als unknown behandelt, auch wenn das Modell stattdessen einen Lese-Intent ausgibt. Dies ist ein gemeinsamer Sicherheitsfilter, kein Nachweis vollständigen Sprachverständnisses.
