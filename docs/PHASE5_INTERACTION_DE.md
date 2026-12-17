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


## Paket 3 – 0.1.33: sichere Gerätesteuerung, erster Einmal-Pilot

Lokale Textabnahme der Pakete 1/2 auf 0.1.32: 100/100 Referenzfälle nach Wiederholung eines initialen Modell-Timeouts, erfolgreiche Raum-/Messgrößen-/Zeit-/Aggregationswechsel, historische Resultate mit Recorder-Stunden abgeglichen, korrekte Ablehnung unzulässiger Fortsetzungen. Physische Audiokette bleibt offen. „Abbrechen“ verwirft nun offene Raum-/Aggregationsrückfragen mit passender Antwort. Automatische Fortsetzung nach erfolgreich beantworteten Leseabfragen bleibt separat zu prüfen.

**Kein allgemeines Aktivieren von Steuerrechten.** Der erste Pilot begrenzt sich auf ein direkt registriertes Shelly-Licht in einem bestätigten Raum, ohne Gruppenmitgliedschaft oder Implementierungsschutz. Nur vorhandene Steuer-Vormerkung im aktiven, identitätsgebundenen Katalog, keine neuen persistenten Rechte. Andere Plattformen, insbesondere Template-, Gruppen-, Wrapper- und MQTT-Lichter, sowie Helligkeit, Farbe, Heizungen, Steckdosen, Tore, Fahrzeug und sämtliche beliebigen Dienste ausgeschlossen. Kein Modellaufruf für das eng begrenzte Kommando. Kein Zugriff für fehlende Identität oder Nicht-Administratoren. Dies ist ein Testumfang, keine endgültige Benutzer-/Gerätepolitik.

Admin-only WebSocket-Schnittstelle (zunächst kein UI-Schalter):
- `nova_assistant/light_pilot_status`: nur Zustand armed/confirmation_pending/running.
- `nova_assistant/light_pilot_preview`: entity_id und operation (on/off), prüft Katalogrecht, Registry-Identität, effektiven Raum, aktuelle Verfügbarkeit, Namenseindeutigkeit, HA-Rechte/Exposition und Gegen-Zustand. Gibt genaues deutsches/englisches Testkommando, Prüf-Digest und erwartete Aktion zurück. Keine Aktion und kein Speichern.
- `nova_assistant/light_pilot_arm`: exakt dieselbe entity_id/operation, expected_review aus der frischen Vorschau, confirm ARM_ONE_LIGHT_ACTION. Expliziter Administratorentscheid, genau eine Aktion. Sperrt parallele Freigaben. Flüchtige Freigabe für höchstens 120 Sekunden; kein Neustart und keine dauerhafte Änderung.
- Nova erhält „Schalte [exakter Name] ein/aus“ bzw. „Turn [exact name] on/off“. Ohne passende Einmalfreigabe wird kein Modellpfad und kein Schreibzugriff genutzt. Bei passender Freigabe erneute Prüfung, Rückfrage mit genauem Namen und Aktion. Nur „Ja“ bzw. eine bestehende eindeutige Bestätigungsphrase derselben Benutzer-/Conversation-/Gerätebindung innerhalb von 30 Sekunden darf ausführen. Ablehnung, andere Eingabe, Wechsel der Sitzung des freigebenden Benutzers, Ablauf, Neustart oder Katalogwechsel entwerten die Bestätigung. Überlappende Turns werden verworfen. Ein bestätigter Test verbraucht die Freigabe vor dem Serviceaufruf.
- Direkt vor Ausführung erneute Prüfung aller Rechte und Bindungen sowie unverändertem Ausgangszustand und Konfiguration. Nur `light.turn_on` bzw. `light.turn_off` mit einem expliziten geprüften entity_id. Kein Wiederholungsversuch bei Fehlern. Ergebnis bestätigt ausschließlich den von HA gemeldeten Zielzustand, nicht unabhängige physische Beobachtung.
- `nova_assistant/light_pilot_disarm`, confirm DISARM_LIGHT_PILOT: sperrt ausstehende Aktionen sofort; ein bereits gestarteter Service lässt sich dadurch nicht rückwirkend verhindern. Globale Alt-Steuerung und Routinen bleiben deaktiviert. Neustart entwertet den gesamten Pilot.
- Testlabor ohne reale Sitzung: erkannte Aktionsbefehle melden unknown/light_pilot und führen niemals aus. Unit-Tests mit synthetischen Registries, Benutzerrechten und Service-Mock (positiver Ein-/Ausführungspfad, Wiederholungsverbot, Ablehnungen, Zustands-/Konfigurationswechsel). Isolierte HA-End-to-End-Tests prüfen die gesperrte Standardeinstellung und Ablehnung von Template-Lichtern und unbestätigten Befehlen. Keine produktive Aktion in dieser Entwicklung. Reale Geräteprüfung, Admin-Oberfläche, weitere sichere Profile und separate Mehrbenutzerabnahme bleiben offen.

Die physische Einmalaktion erfordert ausdrückliche Auswahl und Freigabe des konkreten Geräts sowie der Richtung durch den Betreiber. Kein pauschales Schalten aller vorgemerkten Geräte. Phase 5.2 ist begonnen, nicht abgeschlossen.


## Paket 4 – 0.1.34: zusätzliche Licht-Endpunkte und gebundene Parameter

Die reale technische Abnahme von Paket 3 (0.1.33) ist für ein direktes Shelly-Ein/Aus-Licht bestanden: getrennt freigegebene und bestätigte Aktionen, beide HA-Zustandswechsel in Recorder nachgewiesen, Ausgangszustand wiederhergestellt, Pilot gesperrt, Katalog/Regeln unverändert. Kein unabhängiger physischer Sichtnachweis oder Audiotest. Keine allgemeinen Rechte freigeschaltet.

Erweiterung des unverändert flüchtigen Admin-Piloten auf einzelne registrierte Licht-Endpunkte der Plattformen Shelly, MQTT, Tuya und Nanoleaf. Registrierung, bestehende Katalog-Steuervormerkung, effektiver Raum, Identitätsbindung, keine Gruppenmerkmale, eindeutige Bezeichnung, HA-Rechte und gegebenenfalls Assist-Exposition bleiben Pflicht. MQTT-/Cloud-Zustandsmeldungen sind keine unabhängige physische Bestätigung; einzelne Endpunkte werden vor einem realen Test separat geprüft. Switch-as-X, Reolink, Template, native Gruppen und Lightener bleiben gesperrt.

Vorschau/Freigabe akzeptieren zusätzlich zur bisherigen operation on/off optional value:
- brightness: ausschließlich Ganzzahl 1–100, native Dimmfähigkeit und gültige Ausgangshelligkeit; „Dimme [exakter Name] auf 40 Prozent“ oder „Stelle [exakter Name] auf 40 Prozent Helligkeit“.
- kelvin: Ganzzahl 1500–10000 und innerhalb der gemeldeten min/max_color_temp_kelvin, native color_temp-Fähigkeit; „Stelle [Name] auf 3000 Kelvin“.
- color: rot/grün/blau/gelb (auch englisch), nativer HS-Farbmodus muss unterstützt sein; „Stelle [Name] auf blau“. Keine angenommene Farbkonvertierung für reine XY-/RGB-Modi. Keine Effekte oder Szenen.

Parametrierte Aktionen erfordern einen bereits eingeschalteten Zustand und eine tatsächliche Änderung außerhalb der Prüftoleranz. Wert, Modus, Helligkeit, Farbtemperatur, HS-Farbe und gemeldete Fähigkeiten werden zusätzlich in die Prüfung gebunden. Geänderter Zustand oder Parameter entwertet die Bestätigung. Der erwartete Wert erscheint in der Rückfrage. Nur ein Service-Aufruf an genau den freigegebenen Endpunkt; Verifikation von HA-Zustand und Zielattribut mit Toleranz (2 Prozentpunkte Helligkeit, 75 K im color_temp-Modus, 5 Grad Farbton und 5 Prozentpunkte Sättigung im HS-Modus). Andere Attribute werden nicht als unverändert garantiert. Kein automatischer Retry. Reale Tests müssen den Ausgangszustand einschließlich Farbe/Helligkeit getrennt dokumentieren und wiederherstellen.

Lichtgruppen benötigen eine eigene Gruppenpolicy mit expliziter Prüfung aller betroffenen Mitglieder und deren aktueller Identität/Verfügbarkeit, ohne neue individuelle Rechte aus Gruppenzugehörigkeit abzuleiten. In der Bestandsaufnahme sind nicht alle Mitglieder separat als steuerbar vorgemerkt. Gruppen werden in diesem Paket nicht aktiviert. Keine Haushaltsdaten oder IDs im Repository. Reale Abnahme der neuen Parameter und Plattformen, Gruppen und grafische Freigabeoberfläche sind offen.
