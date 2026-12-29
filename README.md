# Nova Assistant

**0.1.56** bindet Lampen- und Spotfragen genauer an die genannten Geräte und Räume. [Zielbindung und Abnahme](docs/PHASE6_SEMANTIC_PLANNING_DE.md#zielbindung-für-die-kandidatenauswahl).

**0.1.55 – Phase 6** verbindet Konversationsplanung und lokalen Dry-Run über dieselben geprüften Routen. [Architektur, Benchmark und Abnahme](docs/PHASE6_SEMANTIC_PLANNING_DE.md).

**0.1.54** präzisiert Statusfragen und die Messquellenbindung für den Verlauf. [Leserouting und Grenzen](docs/PHASE5_HYBRID_INTENTS_DE.md).

**0.1.53** verbessert die Zielauflösung für Lesefragen, verkürzte Raumtemperaturfragen und die Anzeige der Modellnutzung. [Funktionsweise und Diagnose](docs/PHASE5_HYBRID_INTENTS_DE.md).

**0.1.52 – Phase 5.8** erweitert die natürliche Sprachinterpretation für freigegebene Geräte und Abfragen. [Funktionsweise und Abnahme](docs/PHASE5_HYBRID_INTENTS_DE.md).

**0.1.51 – Phase 5.7** ergänzt ein kataloggebundenes Gerätepaket mit Geräteabnahme und geprüfter Raumbindung für bestehende Leserechte. [Geräteumfang und Abnahmekatalog](docs/PHASE5_DEVICE_ACCEPTANCE_DE.md).

**0.1.50 – Phase 5.6** ergänzt Steckdosen- und Sonos-Lesevorlagen, höfliche Gerätebefehle und die Auflösung raumqualifizierter Lichtnamen. **0.1.49** ergänzt höfliche Helligkeitswünsche, die Haushaltstimer-Bedienung, Sonos-Status und die Thermostat-Isttemperatur. Neue Titel- und Sollwertvorlagen lassen sich simulieren. [Abnahme und Haushaltstimer-Vorschlag](docs/PHASE5_LANGUAGE_DE.md#56-geräteabläufe-und-haushaltstimer-0149).

Nova ist ein lokaler, semantischer Intent-Router für Home Assistant. Das Sprachmodell ordnet frei formulierte Anfragen freigegebenen Regeln zu; Home Assistant liest Messwerte, berechnet Ergebnisse und führt erlaubte Aktionen deterministisch aus. Das LLM erhält keinen beliebigen Zugriff auf HA-Dienste. Native Assist-Intents können weiterhin bevorzugt werden.

Nova Assistant wird im Auftrag von Philipp Rotter mit maßgeblicher Unterstützung künstlicher Intelligenz (ChatGPT) entwickelt und gepflegt. Automatisierte Tests und praktische Inbetriebnahme dienen der Qualitätssicherung.

## Voraussetzungen und Installation

Home Assistant Core ab 2026.8 und ein erreichbarer Ollama-Server mit installiertem Modell. Empfohlenes Referenzmodell: Qwen3.5:4B.

Das Repository im Marketplace/HACS als benutzerdefinierte Integration hinzufügen, den Hauptbranch herunterladen und HA neu starten. Anschließend Nova unter Geräte & Dienste einrichten und eine separate Assist-Pipeline für Tests verwenden. Die Gerätesteuerung zunächst deaktiviert lassen. Für eine isolierte Nova-Testpipeline auch „Lokale Intents bevorzugen“ deaktivieren: Native Assist-Intents können sonst außerhalb des Nova-Katalogs ausgeführt werden. Andere Pipelines und deren HA-Freigaben werden nicht automatisch verändert.

[Deutsche Installationsanleitung](docs/INSTALLATION_DE.md)

## Funktionsumfang

- Lokale Ollama-Intent-Klassifizierung; optional separates Wissensmodell oder ausdrücklich vertrauenswürdiger HA-Wissensagent ohne ausgewiesene Steuerungsfunktionen.
- Sensorabfragen, Berechnungen, Wetter, Kalender, Licht, Klima, Mediensteuerung, Timer-Helfer, Einkaufslisten sowie ausdrücklich geprüfte Routinen.
- Optionale begrenzte Frigate-Ereignismetadaten; keine Bildanalyse.
- Mobiler Regel-Editor, Aliase, Import/Export, Simulationen, Modell- und Prompt-Vergleich, lokale Diagnose.
- Rechteprüfung und einmalige sitzungsgebundene Bestätigung gewöhnlicher semantischer Geräteaktionen.

## Prompt-Profile ohne Neustart

Im Tab **Prompts** können Administratoren fest eingebaute Profile duplizieren, eigene Profile anlegen, als unveränderliche Revision speichern, als JSON exportieren und importieren. Ein Import oder Speichern aktiviert nichts. Die gewünschte gespeicherte Revision ist unmittelbar im Testlabor auswählbar. Nach erfolgreicher Abnahme kann sie separat aktiviert werden; eine frühere Revision oder `legacy` lässt sich jederzeit wieder auswählen. Kein HA-Neustart und keine Änderung des Modells erforderlich. Siehe [Profilverwaltung](docs/PROMPT_PROFILES_DE.md).

## Geschwindigkeit (0.1.8)

Der direkte Schnellpfad verwendet ganze, eindeutige Lesephrasen. Zusätzliche `fast_aliases` können im Intent-Editor gepflegt werden; sie erscheinen nicht im Modellkatalog. Bestehende `aliases` behalten ihr bisheriges Verhalten. Der flüchtige Intent-Cache speichert höchstens 128 einzelne validierte Lesezuordnungen für fünf Minuten. Bei Folgefragen mit Gesprächskontext, Schreibaktionen, Fallbacks, Mehrfachanfragen und erzwungenen Modelltests wird er nicht benutzt. Regeln, Modell und Prompt gehören zum Cache-Schlüssel; Berechtigungen und tatsächliche Messwerte werden weiterhin frisch geprüft. Keine Sensorwerte, Antworten oder Klartext-Anfragen im Cache. Ein formal gültiger, aber semantisch falscher Modell-Intent kann bis zum Ablauf wiederholt werden; deshalb bleibt die reale Abnahme erforderlich.

Die lokale Diagnose zeigt p50/p95 getrennt für Schnellpfad, Cache und Ollama sowie Rechteprüfung, Prompt-Verarbeitung, Generierung und Antwortverarbeitung. Der Test-WebSocket akzeptiert optional `repetitions: 2` oder `3` zusammen mit `force_model: false`, um einen temporären Cache isoliert zu prüfen; der produktive Cache bleibt unangetastet. Whisper und Piper liegen außerhalb der Nova-Konversationsintegration und müssen separat über Assist-Pipeline-Traces gemessen werden.

## Diagnose und Feedback (0.1.9)

Die lokale Diagnose unterscheidet technische Verarbeitungsergebnisse (u. a. Daten nicht verfügbar, unbekannte Zuordnung, ungültige Modellantwort, Timeout, Bestätigung und teilweise erfolgreiche Verarbeitung). Eine erfolgreiche Verarbeitung ist kein Nachweis der inhaltlichen Korrektheit. Administratoren können neue Diagnoseeinträge ausdrücklich als korrekt, falsch oder unklar bewerten und bei einer falschen Zuordnung optional einen freigegebenen Lese-Intent als Korrektur markieren. Bewertungen sind lokale Annotationen, verändern keine Regeln und führen keine Aktionen aus. Alte Einträge ohne Kategorie werden nicht rückwirkend klassifiziert. Die Aufbewahrungsfrist und die Löschfunktion gelten auch für Bewertungen. Gesprächsinhalte bleiben standardmäßig deaktiviert; ohne Text nur bekannte konkrete Anfragen bewerten. Exportierbare HA-Diagnose enthält ausschließlich aggregierte Zähler und Laufzeiten, keine Einzelbewertungen, Intent-IDs oder Gesprächsinhalte.

## Kontrollierte Lernvorschläge und Prompt-Archiv (0.1.10)

Eine als falsch bewertete Anfrage mit zugeordnetem erwartetem Lese-Intent kann als konkrete, vom Administrator bestätigte eigenständige Lesephrase geprüft werden. Der Vorschlag wird gegen alle vorhandenen Aliasnamen und den berechtigten Regelkatalog geprüft. Die Simulation führt keine Aktionen aus. Erst die bewusste Übernahme in den Regelentwurf und das separate Speichern aktivieren den neuen Schnellpfad-Alias. Der Editor schützt den zugrunde liegenden Regelstand per SHA-256 vor veralteten Entwürfen. Ein lokaler Regressionstestfall kann exportiert werden; der Export ist keine vollständige Modellabnahme. Keine automatische Speicherung von Gesprächsinhalten oder selbsttätige Korrektur aus Modellantworten.

Im Prompt-Tab können inaktive Revisionen archiviert, wiederhergestellt und nach vorherigem JSON-Export sowie ausdrücklicher ID-Bestätigung endgültig gelöscht werden. Aktive und als Backup geschützte Revisionen sind vom Archivieren/Löschen ausgeschlossen; mindestens eine auswählbare benutzerdefinierte Rückfallrevision bleibt erhalten, wenn eine Archivierung erfolgt. Beim Löschen bleibt nur die Revisions-ID als Platzhalter bestehen, damit Nummern nicht wiederverwendet werden. Archivierte Profile sind standardmäßig ausgeblendet und nicht im Testlabor auswählbar. Das Limit von 100 Revisionsnummern einschließlich gelöschter Platzhalter bleibt bestehen. Export/Import stellt Inhalte als neue Revision wieder her. Sobald Archiv-/Schutzstatus oder Löschplatzhalter gespeichert wurden, ist ein Downgrade auf ältere Versionen ohne Wiederherstellung des vorherigen Bibliotheksstands nicht kompatibel.

## Releases

Seit 0.1.11 veröffentlicht die CI nach erfolgreichem Testlauf auf dem Hauptbranch eine GitHub-Release mit dem exakten Versionswert aus `manifest.json` als Tag und dem zugehörigen Changelog-Abschnitt. Bereits veröffentlichte Tags werden nicht verschoben. Dadurch soll der Marketplace die Versionsnummer statt einer Commit-ID anzeigen. Pull Requests und fehlgeschlagene Prüfungen veröffentlichen keine Releases.

## Datenqualität (0.1.12 – erstes Umsetzungspaket Phase 2)

Optionale numerische Lese-Qualitätsprofile definieren eine geordnete Liste ausdrücklich freigegebener Quellen, Gültigkeitsdauer und HA-Zeitstempelart je Quelle, Mess-/Melde-/Schätzherkunft, Ziel-Einheit, Wertebereich und Abweichungstoleranz. Gleichwertigkeit und Reihenfolge sind vorab fachlich zu prüfen; der Router erfindet keine Ersatzquellen. Alle konfigurierten Quellen benötigen Leserechte. Unveränderte, erneut gemeldete Werte können mit last_reported geprüft werden; dies belegt nicht zwingend das Alter einer physischen Messung. Ausfall und fehlende Einheit sind kein Nullwert. Bei Widerspruch wird die priorisierte gültige Quelle mit Hinweis ausgegeben. Vorhandene Regeln ohne Qualitätsprofil behalten ihr Verhalten. Keine automatische Entitätsfreigabe. Konfiguration zunächst über den JSON-Experteneditor. Qualitätsprofile unterstützen in diesem Paket nur einzelne numerische Lese-Intents ohne alte Konvertierungsfaktoren, Attribute oder Antworttemplate.

Die Diagnose enthält Quellenstatus, ausgewählte Quelle, HA-Datenalter und Konflikt-/Fallback-Kennzeichnung. Die historische Vorschau im lokalen Admin-Panel verwendet ausschließlich bereits freigegebene Einzel-Sensor-Intents, Recorder-Stunden und explizite Zeitgrenzen mit Zeitzone. Maximal 366 Tage pro Abfrage. Energieänderungen werden nur aus unmittelbar benachbarten reset-normalisierten Recorder-Summen berechnet; Lücken und unvollständige Randstunden werden nicht hochgerechnet. Abdeckung bezieht sich auf verfügbare Statistikintervalle, nicht zwingend lückenlose Rohmessung. Noch keine freie Sprachabfrage historischer Werte, keine automatische historische Quellensubstitution und keine Fallbacks pro Bilanzoperand. Vollständige Phase 2 bleibt offen; siehe [Abnahmekriterien](docs/PHASE2_DATA_QUALITY_DE.md).

## Quellenherkunft und Energiebilanzen (0.1.13)

Qualitätsquellen können zusätzlich die explizite Messzeit aus dem festen Attribut `data_captured_at` statt der HA-Aktualisierungszeit verwenden. Optional genehmigte Status- und Empfangszeitpunkt-Sensoren prüfen Gültigkeit und Transportaktualität; ein frischer Empfang verjüngt keine alte Messung. Schätzungen werden ausdrücklich gekennzeichnet und sind keine bestätigte aktuelle Messung.

`operand_quality` definiert bei einer Summe oder Leistungsbilanz je Operand ein Qualitätsprofil; `max_skew_seconds` begrenzt die Zeitdifferenz. Fehlende Operanden werden nicht mit Null aufgefüllt. `history_sources` ordnet einer freigegebenen Lese-Regel optional einen Energiezähler und einer Bilanz drei explizite Energiezähler in der Reihenfolge Bezug, Erzeugung, Einspeisung zu. Die historische Admin-Vorschau bilanziert nur gemeinsame vollständige, gültige Recorder-Stunden mit unmittelbar benachbarten Summenwerten. Alle zusätzlichen Entitäten werden in die Rechteprüfung einbezogen. Die Zuordnung bleibt ausdrücklich administrativ und lokal; keine automatische Entitätsfreigabe. Historische Sprachabfragen und Vor-Ort-Abnahme bleiben offen.

## Historische Sprachabfragen und Quellenwiederherstellung (0.1.14)

Ein Administrator kann einer vorhandenen Lese-Regel im JSON-Experteneditor bis zu zwölf exakte Fragevorlagen mit einem Platzhalter `{period}` und einer expliziten Aggregation (`energy`, `mean`, `min`, `max`) zuordnen. Beispiel: `"history_phrases":[{"phrase":"Wie viel Strom haben wir {period} verbraucht","aggregation":"energy"}]`. Energiewerte setzen eine zuvor genehmigte Zählerzuordnung (`history_sources`) voraus. Die Vorlagen aktivieren keine zusätzlichen Entitäten. Unterstützt sind unter anderem heute, gestern, vorgestern, letzte/diese Woche, letzten/diesen Monat, letztes/dieses Jahr, die letzten N Stunden/Tage/Wochen/Monate sowie Datumsbereiche im Format TT.MM.JJJJ. Maximal 366 Tage pro Abfrage. Die Auswertung verwendet dieselbe berechtigungsgeprüfte Recorder-Schicht wie die Diagnose, keine freie Datums- oder Entitätswahl durch das Modell. Mehrdeutige oder ungültige passende Vorlagen werden abgelehnt. Noch keine allgemeine semantische Erkennung aller historischen Formulierungen. Teilwerte werden nicht hochgerechnet; Statistikstunden sind kein Nachweis durchgehender Rohmessung.

Der Regel-Editor akzeptiert registrierte, nicht deaktivierte Lesequellen auch ohne aktuellen HA-Zustand. Nicht registrierte fehlende Quellen und fehlende Steuerquellen bleiben gesperrt. Fehlende Messwerte werden nicht als Null ausgegeben. Qualitätsfehler erhalten kurze fachliche Hinweise. Bestehende Regeln ohne historische Fragevorlagen behalten ihr Verhalten. Vor-Ort-Abnahme und PV-Ersatzquelle bleiben offen.

## Phase 2: flexible Historie und Quellenprüfung (0.1.15)

Historische Lese-Regeln können zusätzlich bis zu zwölf `history_topics`-Gruppen (je ein bis vier ausdrücklich konfigurierte Wörter oder Wortfolgen) enthalten. Beispiel: `"history_topics":[["strom","verbraucht"],["stromverbrauch"],["hausverbrauch"]]`. Die deterministische Grammatik kombiniert eine eindeutige Gruppe mit einem erkannten Zeitraum und einer bereits über `history_phrases` zugelassenen Aggregation. Wortreihenfolge, häufige Zeitformulierungen, kleine ausgeschriebene Zahlen, Monatsnamen, Kalenderjahre und explizite Datums-/Uhrzeitbereiche sind variabel. Unbekannte Zusätze und Mehrdeutigkeiten werden nicht erraten; keine beliebigen Entitäten oder freien Modellparameter. Historische Vorlagen behalten ihre bisherige Funktion. Der Zeitraum ist auf 1.830 Tage begrenzt und wird in UTC-stundengenauen Teilabfragen von höchstens 90 Tagen ausgewertet; Mittelwerte werden nach tatsächlich abgedeckter Zeit gewichtet. Nicht eindeutige lokale Uhrzeiten beim Sommerzeitwechsel werden abgelehnt.

Die lokale Datenqualitätsdiagnose bietet eine momentane Prüfung aller freigegebenen Qualitätsprofile ohne Modellanfrage und ohne Geräteaktion. Pro Quelle erscheinen Auswahlstatus, Datenalter, konfigurierte Gültigkeitsgrenze und Konflikte. Historische Antworten speichern zusätzlich Statistikabdeckung und fehlende Stunden im begrenzten lokalen Diagnoseprotokoll. Optional lehnt `conflict_policy: "reject"` eine widersprüchliche Quellenlage ohne Zahl ab; Standard `"prefer"` erhält bestehende explizite Priorität. Ein `status_max_age` kann die Aktualität eines zuvor genehmigten Statussensors separat begrenzen.

Eine fehlende PV-Leistungsmessung bleibt nicht verfügbar, wenn keine fachlich gleichwertige und aktuelle Ersatzquelle zugelassen ist. Weder Einspeisung noch ein unveränderter Energiezähler, prognostizierte Erzeugung oder ein unbekannter Wechselrichterstatus beweisen momentane Nullleistung. Keine automatische Entitätsfreigabe. Die vollständige lokale Abnahme setzt Nutzerinstallation und Prüfung der hausbezogenen Quellen voraus.

## Optionale PV-Nullannahme (0.1.16)

Ein Administrator kann bei einer Anlage, deren Wechselrichter bei fehlender Produktion keine Leistung meldet, im PV-Qualitätsprofil ausdrücklich `"pv_missing_zero":true` setzen. Diese Option nimmt bei fehlendem gültigem Mess- oder Ersatzwert 0 W an – unabhängig vom Sonnenstand. Sie ist standardmäßig deaktiviert und gilt nur für nichtnegative Leistungsprofile; innerhalb einer Bilanz ausschließlich für den Erzeugungsoperand. Die Annahme kann einen Kommunikationsausfall tagsüber nicht von tatsächlicher Nullerzeugung unterscheiden. Antworten und Diagnose kennzeichnen sie als angenommen, nicht gemessen. Keine Änderung der Recorder-Energiewerte, keine Geräteaktion, keine zusätzlichen Entitäten. Bei widersprüchlichen gültigen Quellen bleibt die konfigurierte Konfliktpolitik maßgeblich.

## Lesemodule (Phase 4)

Optional können bestehende Leseregeln einem Fachmodul und expliziten lokalen Begriffsgruppen zugeordnet werden. Das Modell erhält bei einer eindeutig eingegrenzten Modulfrage nur die lokal ausgewählte, berechtigte Regel. Ungetaggte Regeln behalten ihr bisheriges Verhalten. Modulregeln benötigen den aktiven Lesekatalog; kein neuer Schreibzugriff. [Details und dokumentierte Abnahme](docs/PHASE4_MODULES_DE.md). Die Freigabe umfasst die neun Fachmodule mit ausdrücklich konfigurierten Leseprofilen; keine pauschale Gerätefreigabe. Phase 5 ist nicht aktiviert.

## Testlabor

Das Testlabor erzwingt für Modell- oder Prompt-Vergleiche die Inferenz, auch wenn ein exakter Lesealias im Normalbetrieb das Modell umgehen könnte. Bis zu 100 Fragen pro Vergleichsreihe. Der Aufwärmaufruf wird nicht gewertet. Ein Kaltstartvergleich mit Entladen nach jeder Anfrage ist ausdrücklich optional. Das Standardmodell behält im normalen Vergleich seine konfigurierte Keep-Alive-Einstellung; alternative Modelle bleiben während der Reihe 120 Sekunden resident. Die Speicheranzeige bezieht sich auf Ollamas Modellbelegung, nicht die gesamte GPU. Nova stoppt keine fremden Modelle automatisch.

`legacy` bleibt Referenz und Standard. Der deutsche Kandidat `qwen_de_v1` hat im ersten realen Vergleich regressiert (56/100 gegenüber 84/100). `qwen_v2` und `qwen_v2_scope` sind neue, schrittweise abgeleitete Testkandidaten; ihre reale Qualität ist noch nicht nachgewiesen. [Prompt-Benchmark](docs/PROMPT_BENCHMARK_DE.md)

## Dokumentation

[Entwicklungsfahrplan](docs/ROADMAP_DE.md) · [Architektur und Grenzen](docs/ARCHITECTURE.md) · [Anforderungsmatrix](docs/REQUIREMENTS.md) · [Testnachweise](docs/TESTS.md) · [Änderungsprotokoll](CHANGELOG.md)

Die Qualität echter Modelle, Mikrofon-/Lautsprechertests und physischer Geräteaktionen muss vor Ort geprüft werden. Keine Produktivzertifizierung und keine öffentliche Marketplace-Katalogzulassung. Für den lokalen Betrieb ist kein Cloud-Dienst erforderlich; externe Wissensagenten sind optional und müssen bewusst gewählt werden. Das Repository enthält keine haushaltsspezifische Konfiguration.

Lizenz: MIT (unveränderte Originallizenz in LICENSE).
