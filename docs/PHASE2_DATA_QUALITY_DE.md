# Phase 2 – verbindliche Anforderungen und Abnahme

Beschlossen am 13.12.2026 durch den Auftraggeber. Diese Phase behandelt ausschließlich Datenqualität; dynamische Gerätezuordnung, neue Steueraktionen und umfangreiches persönliches Sprachtraining folgen später. Qwen3.5:4B unverändert. Keine privaten Systemdaten im öffentlichen Repository.

| Nr. | Anforderung | Überprüfbare Abnahme |
|---|---|---|
| 1 | Gesamtes HA-System lesend analysieren; relevante Quellen priorisieren. | Lokales Inventar mit Verfügbarkeit, Messart, Einheiten, Aktualität und fachlicher Relevanz; nicht automatisch freigeben. |
| 2 | Zuverlässigste Quelle anhand Verlauf, Aktualität und Plausibilität bestimmen. | Vergleich dokumentiert; Quellenpriorität und Auswahlgrund reproduzierbar. |
| 3 | Fachlich gleichwertige Ersatzquelle automatisch verwenden. | Nur vorab genehmigte, gleichwertige Quellen mit gleicher Messgröße, Bezug und Einheit bzw. expliziter Konvertierung; Rechteprüfung je Quelle; Ausfall und Rückkehr getestet. |
| 4 | Individuelle Gültigkeitsdauer pro Sensortyp. | Konfigurierbare Profile; Zeitstempel und Semantik berücksichtigen; unveränderte Werte nicht pauschal als veraltet werten; fehlende Aktualitätsinformation kennzeichnen. |
| 5 | Abweichungen prüfen, zuverlässigste Quelle bevorzugen, Konflikt dokumentieren. | Toleranzen und Priorität fachlich konfigurierbar; keine willkürliche Mittelung; bei unauflösbarem Konflikt keine scheinbar sichere Antwort. |
| 6 | Stunden, Tage, Wochen, Monate, Jahre und frei definierte Zeiträume. | Explizite Anfangs-/Endzeit, lokale Zeitzone, DST, Recorder/Statistik; passende Aggregation je Messart, keine willkürlichen Zeiträume aus Modellantworten. |
| 7 | Teilwerte bei Datenlücken nur klar gekennzeichnet. | Abdeckung und fehlende Intervalle ausweisen; keine Hochrechnung als Messwert; bei unzureichender Grundlage keine Zahl. |
| 8 | Geprüfte deterministische Formeln und vorhandene Statistiken. | Einheiten, Vorzeichen, Zählerresets, Leistung/Energie, Summen und Bilanzen testen; keine freie Modellberechnung. |
| 9 | Fahrzeug-SoC: API, lokaler Helfer und Aktualität vergleichen. | Fachliche Gleichwertigkeit und Herkunft unterscheiden (gemeldet/geschätzt); Ladeverlauf und Zeitstempel prüfen; verlässlichsten geeigneten Wert mit Herkunft nennen; keine Änderung der Ladesteuerung. |
| 10 | PV-Leistung/Energie: alternative Quelle; Null nur bei nachweislich fehlender Erzeugung. | Ausfall ist nicht Null; Gesamt-/Teilwerte, Einspeisung/Erzeugung und AC/DC unterscheiden; Null nur aus belastbarer Messung oder bestätigter gleichwertiger Quelle. |
| 11 | Kurze normale Antworten; bei Abweichungen Herkunft, Alter oder Einschränkung nennen. | Sprach-/Texttests für Normalfall, Fallback, Schätzung, veraltete Daten, Konflikt und Teilhistorie. |
| 12 | Eigener Nova-Diagnosebereich für Datenqualität. | Quellenstatus, Fehler, Auswahlgrund, Alter, Konflikte, Abdeckung sichtbar; lokal, begrenzt, ohne Gesprächsspeicherung als Voraussetzung. |
| 13 | Autonome Korrektur bestehender Nova-Lesezuordnungen und erforderliche isolierte Helfer, keine Anlagensteuerung ändern. | **Jede zusätzliche Entitätsfreigabe benötigt vorab ausdrückliche Zustimmung des Auftraggebers**, auch Ersatzquellen und neue Helfer, sofern Nova darauf zugreifen soll. Lesende Bestandsaufnahme ist keine Freigabe. Keine pauschale Exposition, keine stillschweigende Erweiterung des zugelassenen Katalogs, keine Änderung bestehender Heizungs-/Lade-/sonstiger Anlagensteuerung. |
| 14 | Eigenständig entwickeln, testen, mergen, veröffentlichen. | Branch/PR, vollständige grüne CI, versionierter Release. Installation und HA-Neustart ausschließlich durch den Nutzer. Automatische Wartung ändert keine produktive Konfiguration. |
| 15 | Vollständige Abnahme der Phase. | Alle Anforderungen implementiert, automatisiert UND auf dem lokalen System getestet, keine offenen kritischen Fehler. Fehlende Freigaben, Datenbasis oder lokale Tests als Blocker ausweisen. |

## Zusätzliche verbindliche Grenzen

- Neue Entitäten erst mit konkreter Liste (Zweck, Messart, Lese-/Steuerrecht, erforderliche Ersatzquelle) zur Freigabe vorlegen. Keine Rechteerweiterung durch Modell, Cache, Fallback, Statistik oder Lernfunktion. Unfreigegebene Quellen sind nicht nutzbar durch Nova.
- Spätere Geräte-Steuerung stark auf tatsächlich im Alltag genutzte, einzeln freigegebene Entitäten beschränken. Phase 2 fügt keine Steuergeräte oder Schreibaktionen hinzu.
- Isolierte Helfer nur bei fachlichem Nutzen; bestehende Automatisierungen, Energie-/Heizungs-/Ladeoptimierung und Hardwarezuordnung bleiben unangetastet.
- Installation durch Nutzer; vor Ort zunächst lesende Tests. Keine Modellgewichte ändern; bestehende Prompt-Revision 15 und Backup 8 erhalten.
- Der 100-Fragen-Test bleibt Regressionstest, aktualisierte Erwartungen bei neu unterstützten Funktionen versionieren. Große persönliche Trainingsrunde erst Phase 6.

## Umsetzungspakete (Reihenfolge)

A. Lesende Bestandsaufnahme und Quellenbewertung, bestehende Freigaben prüfen, konkrete zusätzliche Freigaben separat anfordern.
B. Wiederverwendbare deterministische Qualitätsprüfung und Auswahl genehmigter gleichwertiger Quellen, Herkunft und Diagnose; keine stillen Nullwerte.
C. Historische Daten und Zeiträume mit Abdeckung, Einheiten, Reset-/Zeitzonenbehandlung; keine freien Entitäts-IDs.
D. Geprüfte Berechnungen, lokale Quellenauswahl für PV/SoC, kurze Antworten und Datenqualitätsdiagnose.
E. Regression, lokale Abnahme, offene Blocker dokumentieren, erst danach Phase 3.

## Abnahmestand der Implementierung 0.1.15

- Qualitätsprofile, genehmigte Ersatzquellen, separate Mess-/Empfangszeiten, optional frischer Status und explizite Konfliktpolitik implementiert; Ausfall, Konflikt und Rückkehr in Tests prüfen.
- Historische Vorschau und freigegebene Sprachabfragen nutzen dieselbe Zugriffsschicht, mit flexiblen expliziten Begriffsgruppen und deterministischen Zeiträumen bis 1.830 Tage. Intervallabdeckung ist kein Beweis lückenloser Rohdaten; fehlende Stunden und Randintervalle werden nicht geschätzt.
- Aktueller Quellenstatus auf Knopfdruck und begrenzte lokale historische Abdeckungsdiagnose. Keine automatische Freigabe und keine Geräteaktion.
- Fachliche Quellenbewertung bleibt lokal; ein zweiter Sensor ist nur bei gleichwertiger Messgröße und nachgewiesenem Nutzen als Fallback geeignet. Unbekannter Betriebsstatus, fehlender Messwert, Einspeiseleistung, Prognose oder unveränderter Zählerstand rechtfertigen keine momentane PV-Null.
- Abnahme nach Nutzerinstallation: bestehende Lesekonfiguration unverändert, historische Begriffsgruppen ergänzen, aktuelle und historische Quellenprüfung, Quellenkonflikt-/Datenlückentests, Referenzbenchmark und dokumentierte verbleibende fachliche Blocker. Kein Übergang zu Phase 3 vor vollständiger Abnahme.

## Ergänzende ausdrückliche Entscheidung zur PV-Leistung (0.1.16)

Der Auftraggeber wünscht für die betreffende Anlage einen gültigen PV-Leistungswert oder 0 W, auch wenn der Wechselrichter nicht erreichbar ist. Damit wird Kriterium 10 für diese ausdrücklich konfigurierte Anlage um eine **gekennzeichnete Nullannahme** ergänzt, nicht um eine Messung oder einen Nachweis fehlender Produktion. Bei gültigen Messwerten haben diese Vorrang; historische Daten, andere Bilanzoperanden und Anlagensteuerungen bleiben unverändert. Kein automatischer Einsatz dieser Ausnahme in anderen Profilen. Der Sonnenstand ist für die ausdrücklich gewünschte bedingungslose Annahme nicht erforderlich. Das Risiko einer unterschätzten Erzeugung und eines unterschätzten Hausverbrauchs bei Kommunikationsfehlern am Tag bleibt bestehen.

## Abschlussabnahme – 13.12.2026, Version 0.1.16

**Phase 2 abgenommen für den vereinbarten, begrenzten Funktionsumfang.** Die lokale Installation und der Neustart erfolgten durch den Auftraggeber. Die nachfolgenden Ergebnisse beziehen sich auf die tatsächlich geladene Version, nicht auf eine reine CI-Simulation.

| Kriterien | Nachweis |
|---|---|
| 1–2: Inventar und Quellenwahl | Systemweite Domänenübersicht, vollständige Sensorbestandsaufnahme und fachlicher Vergleich relevanter bereits zugelassener Quellen; hausbezogene Details bleiben lokal. |
| 3–5: Fallback, Aktualität, Konflikte | Individuelle Profile, Einheitenumrechnung, geprüfte Priorität, getrennte Mess-/Empfangszeit, Konfliktdiagnose und optionale Ablehnung. Ausfall und Rückkehr in automatisierten Tests; lokaler SoC-Fallback und aktuelle Netzbezugsquellen geprüft. |
| 6–8: Historie und Berechnung | Tatsächliche Tages-, Wochen-, Monats-, mehrjährige und individuelle Zeitabfragen; Teilabdeckung, gemeinsame Intervalle, deterministische Energiebilanz, Zeitzone und Reset-/Einheitstests. |
| 9–10: SoC und PV | Lokaler SoC-Fallback bei veralteter API-Messung real geprüft. PV-Nullannahme ausdrücklich lokal aktiviert, reale Nachtabfrage und daraus berechneter Hausverbrauch erfolgreich. Rückkehr gültiger PV-Messungen automatisiert getestet; keine künstliche Manipulation produktiver Messwerte. |
| 11–12: Antwort und Diagnose | Echte Assist-Textabfragen, Quellenalter, Schätzung, Nullannahme, Teilwerte und Live-Qualitätssnapshot geprüft. |
| 13: Freigabegrenzen | 13 bestehende Lese-Intents, 12 ursprüngliche und genau 7 zusätzlich genehmigte Entitäten; keine Steueroperationen, keine Änderung der allgemeinen Assist-Exposition oder Anlagensteuerung. |
| 14–15: Release und Regression | 0.1.16: 60/60 Python-Tests, 8/8 CI vor und nach Merge, veröffentlichter Release, lokal installiert. Vollständiger lokaler Referenzdurchlauf nach Korrekturen 100/100, Mittelwert Routing 1,98 s; zusätzliche Steuerbefehle in Simulation abgelehnt. |

Regressionserwartung: Der unveränderte generische Benchmark v1 ohne konfigurierte historische Intents behält seine ursprüngliche Erwartung. Für die lokal aktivierte Phase-2-Konfiguration gilt die versionierte Überlagerung [router_de_phase2.json](../benchmarks/router_de_phase2.json): ausschließlich die historische Verbrauchsfrage erhält aufgrund der neuen Funktion eine andere erwartete Route. Die erste lokale Regression ergab 98/100 (historische Erkennung fing PV-Prognosen ab), die zweite 99/100 (Solltemperatur-Frage). Nach eingegrenzten historischen Begriffsgruppen und einer eindeutigen lesenden Alias-Ergänzung ergab der vollständige dritte Durchlauf 100/100. Kein unabhängiger Sprachtrainings- oder Audio-Benchmark; keine Aussage über beliebige neue Formulierungen. Qwen3.5:4B, aktive Revision 15 und geschützte Revision 8 unverändert.

Bewusst verbleibende Grenzen: vollständige Recorder-Stunden sind keine lückenlose Rohmessung; maximal 1.830 Tage je Abfrage, begrenzte Begriffsgruppen, keine Hochrechnung fehlender Historie. Die ausdrücklich genehmigte PV-Nullannahme kann bei einem Kommunikationsfehler tatsächliche Erzeugung unterschätzen; tagsüber ist die Rückkehr echter PV-Werte noch nicht in dieser lokalen Nachtabnahme beobachtet worden. Kein zusätzlicher Sonnenstandsensor erforderlich. Diese dokumentierten Grenzen gehören zum akzeptierten Phase-2-Umfang; sie sind keine Zusage beliebiger Datenverfügbarkeit. Erweiterte semantische Zuordnung, vollständige Geräteauswahl, Steuerrechte und Audio-Alltagstests bleiben den nachfolgenden Phasen vorbehalten.

Status: **Phase 2 abgeschlossen; Phase 3 als nächster Arbeitsschritt vorgesehen, noch nicht begonnen.**
