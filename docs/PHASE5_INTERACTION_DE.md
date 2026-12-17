# Phase 5 – Intelligente Interaktion

## Umfang und Reihenfolge

1. Gesprächskontext und Rückfragen: kurze eindeutig auflösbare Lese-Folgefragen, zeitlich begrenzter sitzungsgebundener Kontext, keine geratenen Ziele. Danach gezielte Rückfragen zu fehlenden Parametern.
2. Sichere Gerätesteuerung: explizite Ziel-/Operationsprofile, zulässige Parameter, erneute Rechte- und Registry-Prüfung, Bestätigung und Abbruch, Zustandsprüfung. Erst isolierte Tests, dann einzeln freigegebene reale Testgeräte.
3. Mehrfachbefehle: vollständig vorgeprüfte und geordnete Teilaufträge, keine stillen Teilaktionen, verständliche Teilergebnisse und Abbruch bei Fehlern. Keine Zusage atomarer HA-Serviceausführung.
4. Timer und Erinnerungen: klar begrenzte Zeitparameter, eindeutige Benutzer-/Gerätebindung und nachvollziehbare Stornierung. Keine frei generierten Automationen oder Dienste.
5. Individuelle Rechte: effektive HA-Rechte plus Nova-Katalog, getrennte Benutzer-/Sitzungstests, Verweigerung bei fehlender Identität oder geänderten Berechtigungen.
6. Abnahme: 100-Fragen-Regression, neue Interaktions- und Negativtests, reale kontrollierte Einzelaktionen und verifizierte Zustände. Phase 6 nicht vorziehen.

## Paket 1 – 0.1.31: deterministische Lese-Folgefragen

- Nur mit vorhandenem Katalog und aktivierter bestehender Gesprächshistorie. Nach erfolgreicher dynamischer aktueller Raumabfrage (Temperatur, Feuchtigkeit, atmosphärischer Druck) wird ausschließlich der dafür geprüfte strukturierte Raum-/Messparameter plus lokale Quellenreferenz gehalten. Keine Messwerte, Rohdialoge oder Modellantworten in diesem neuen Kontextspeicher.
- Beispiel (synthetische Räume): „Wie warm ist es im Beispielraum?“ → „Und die Luftfeuchtigkeit?“ → „Und im Nebenraum?“. Die zweite Frage behält Raum und gegebenenfalls Etage, die dritte übernimmt die Messart, aber keine Etage des vorherigen Raumes. Jeder Zielzugriff verwendet den bestehenden dynamischen Resolver und die aktuelle Freigabe-/Qualitätsprüfung.
- Maximal 100 Slots, 90 Sekunden ab letzter erfolgreicher Antwort, nur flüchtig im Provider; Schlüssel aus authentifiziertem HA-Benutzer, Conversation-ID und Geräte-ID (falls von HA geliefert). Kein Kontext für fehlende Benutzer- oder Sitzungs-ID. Änderung der Optionen, geänderte Quellenauflösung, fehlender Kontext und abgelaufene Slots verhindern Fortsetzung.
- Jeder neue Turn verbraucht den bisherigen Kontext vor dem ersten Await; nur eine erfolgreiche zulässige Raumabfrage kann ihn erneuern. Ein verspäteter paralleler Turn kann keinen älteren Kontext wiederherstellen.
- Unter aktivem Katalog führen unvollständige oder nicht unterstützte „Und/And“-Anfragen zu einer Aufforderung, Messgröße und Raum vollständig zu nennen. Keine Weiterleitung dieser Folgefragen an den allgemeinen Router. Testlabor ohne reale Sitzung meldet bei nicht erzwungenem Modelltest unresolved.
- Das erste Paket unterstützt keine geerbten Gerätereferenzen, historischen Zeiträume, Steueraktionen, Timer, oder Folgefragen zu beliebigen Legacy-/Fachmodulantworten. Keine neue ausführbare Berechtigung. Bestehende Geräte-/Steuerprofile bleiben unverändert.
- Abnahmegrenzen: synthetische Unit- und HA-End-to-End-Tests für Sitzungstrennung, Ablauf, Konfigurationswechsel, Überlappung, Verweigerung und erfolgreiche Folgefragen. Installation und reale Prüfung mit separater Nova-Pipeline ausstehend; reale Benutzer-/Geräteidentität und physische Sprachkette nicht durch synthetische Tests belegt.

Qwen3.5:4B, 4096 Kontext und bestehende Freigaben bleiben unverändert. Persönliche Sprachbeispiele und lokale Konfigurationen bleiben außerhalb des Repositories. Entwicklung im Auftrag des Maintainers mit KI-Unterstützung.


## Paket 2 – 0.1.32: historische Folgefragen und gezielte Rückfragen

- Eine kurze, ausdrücklich erkannte aktuelle Messfrage ohne Raum (beispielsweise „Wie warm ist es?“) führt zu „In welchem Raum?“. Die Antwort muss eine vollständige lokale Raumbezeichnung mit passender Präposition enthalten. Keine automatische Raumwahl, kein alternativer Modellpfad für erkannte Fortsetzungsfragmente. Unbekannte oder nicht freigegebene Ziele werden durch den normalen Resolver abgewiesen.
- Nach einer erfolgreichen dynamischen Raumabfrage kann eine Folgefrage den historischen Zeitraum und die Auswertungsart explizit nennen, beispielsweise „Und gestern maximal?“. Ist nur ein gültiger Zeitraum genannt, fragt Nova nach Mittelwert, Minimum oder Maximum. Die Antwort muss einer dieser ausdrücklich unterstützten Varianten entsprechen. Kein impliziter Mittelwert.
- Nach erfolgreicher generischer Historienabfrage darf eine Folgefrage den Zeitraum ändern und die bereits festgelegte Auswertungsart übernehmen oder bei unverändertem Zeitraum ausdrücklich eine andere Auswertungsart wählen. Es werden nur die bisherigen drei generischen Raummessarten unterstützt. Keine historische Batterieabfrage, kein Ausweichen auf eine aktuelle Messung, keine Überschreitung der bestehenden Recorder-Zeitraum- und Abdeckungsgrenzen.
- Dedizierte Legacy-Historienprofile und Fachmodule behalten ihre eigenen Zugriffs- und Qualitätsgrenzen; der generische Folgepfad darf sie nicht umgehen. Erfolgreiche generische Abfragen sind Voraussetzung für den gespeicherten Kontext; offene Rückfragen sind ausdrücklich typisierte, einmalig konsumierte Ausnahmen.
- Rückfragen und historische Parameter bleiben im gleichen flüchtigen, 90 Sekunden gültigen benutzer-/sitzungs-/gerätegebundenen Speicher. Keine freie Parameterinterpretation, keine Messwertspeicherung oder Änderung von Berechtigungen. Das Testlabor simuliert keine authentifizierte Gesprächsfortsetzung; erkannte Fragmente melden dort unresolved, sofern kein erzwungener Modelltest gewählt wird.
- Unit-Tests für historische Parameter, Zeitraumgrenzen, Abbruch durch unzulässige Eingaben und Raumklärung; isolierter HA-End-to-End-Test für vollständige Rückfragekette und Ablehnung fehlender Recorder-Daten. Die erfolgreiche lokale Historien-Folgeantwort auf vorhandenen Statistiken und die physische Sprachkette bleiben separat abzunehmen.

Paket 1 ist als 0.1.31 veröffentlicht. Paket 2 wird als 0.1.32 vorbereitet. Keine neuen Steueraktionen oder Rechte; Installation und lokale Nachprüfung separat. Die übrigen Teilpakete der Phase 5 sind offen.
