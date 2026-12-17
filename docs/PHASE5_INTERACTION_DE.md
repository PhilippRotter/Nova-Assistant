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
