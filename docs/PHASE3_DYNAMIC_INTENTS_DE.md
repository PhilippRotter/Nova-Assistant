# Phase 3 – Dynamische Intent-Architektur

## Erstes Umsetzungspaket (Entwicklungsstand, nicht abgenommen)

- Lokaler Katalog mit ausdrücklicher Geräte-/Entitätsfreigabe; Standard: gesperrt.
- Entwurf und aktiver Katalog werden unterschieden. Der Entwurf darf niemals als Berechtigungsquelle dienen.
- Gemeinsame Prüfung in `executor.allowed` vor Routing und Ausführung, zusätzlich zu den bisherigen HA-Benutzerrechten.
- Bestehende Regeln: sämtliche `required_entities` einschließlich Qualitäts- und Historienquellen werden geprüft. Fehlende Rechte werden nicht automatisch ergänzt.
- Externe Wissensagenten können bei vorhandenem Katalog nicht als alternativer Zugriffspfad dienen.
- Deterministischer Resolver für exakte, lokale Geräte-/Messart- und Raum-/Etagenprofile. Mehrdeutige Treffer werden abgelehnt, auch wenn nur einer davon freigegeben ist.
- Admin-WebSocket `nova_assistant/approval_preview`: prüft einen übergebenen Katalog ohne Speichern, Aktivieren, Ausführen oder Änderung von Assist-Freigaben. Meldet fehlende Registry-Einträge, deaktivierte bzw. nicht verfügbare Entitäten, zu prüfende Gruppen und Migrationslücken.
- Ausschließlich synthetische Testdaten im Repository. Private Kataloge, Aliase und personenbezogene Sprachbeispiele bleiben lokal.

## Zweites Umsetzungspaket – lokale Entwurfsverwaltung

- Admin-Tab **Freigaben**: privaten JSON-Katalog laden oder importieren, Einzelrechte anhand einer durchsuchbaren und paginierten Liste bearbeiten, gegen die HA-Registry prüfen, ausdrücklich als inaktiven Entwurf speichern und wieder exportieren oder löschen.
- Separater privater HA-`Store` je Integrationseintrag, nicht Teil der Laufzeitoptionen. Der Import akzeptiert ausschließlich `draft_not_active`; fremde Zusatzmetadaten und redundante Zusammenfassungen werden beim Speichern nicht übernommen.
- Die Vorschau liefert einen SHA-256-Digest des kanonischen Entwurfs. Speichern prüft diesen Digest sowie die erwartete gespeicherte Revision. Gleichzeitige Bearbeitungen werden erkannt; ein alter Tab kann einen neueren Entwurf nicht unbemerkt überschreiben.
- Admin-WebSockets `approval_draft_get`, `approval_draft_save`, `approval_draft_clear`. Keine Aktivierungsfunktion, keine Dienste, keine Modellaufrufe und kein Reload durch die Entwurfsverwaltung.
- Die Katalogprüfung meldet auch weiterhin Migrationslücken; ein Entwurf mit offenen Lücken darf gespeichert, aber nicht aktiviert werden.
- Synthetische Speicher-, Konflikt-, Browser- und HA-End-to-End-Tests ergänzen die Sicherheitsprüfungen des ersten Pakets.

## Drittes Umsetzungspaket – dynamische aktuelle Messwerte

- Vertrauenswürdige lokale Profile aus Entitäts-, Geräte-, Raum- und Etagenregistry; Aliase aus der HA-Registry, keine fest eingebauten Hausdaten. Gerätetyp aus Device Class, nicht aus frei interpretiertem Namen.
- Begrenzte deutsch-/englischsprachige Ganzsatzgrammatik für aktuelle Temperatur, Luftfeuchtigkeit, Luftdruck und Batteriestand, optional mit Gerät und Etage. Beispiel: „Wie hoch ist der Batteriestand vom Thermometer im Beispielraum?“
- Bestehende Historienabfragen und exakte Legacy-Aliase behalten Vorrang. Unter einem gesetzten Katalog werden erkannte, aber nicht erlaubte Legacy-Anfragen nicht in andere Intents umgedeutet.
- Ein eindeutiger Treffer ist erforderlich; auch nicht freigegebene, deaktivierte und nicht verfügbare Registry-Ziele mit erkennbarer Device Class werden bei Mehrdeutigkeit berücksichtigt. Unbekannte, unregistrierte oder nicht zugeordnete Entitäten sind keine dynamischen Ziele.
- Generische aktuelle Messwerte nur bei aktivem Katalog, passender Raum-ID, HA-Benutzerrechten und zulässiger Einheit. Gruppen und gesondert abgesicherte Ziele bleiben ausgeschlossen. Bestehende Qualitätsregeln, Sonderberechnungen und Benutzerbeschränkungen werden nicht umgangen. Auflösung nach asynchroner Autorisierung erneut prüfen.
- HA-Meldezeit ausdrücklich als Datenstand kennzeichnen; Höchstalter 24 Stunden, Batteriestände sieben Tage, gegebenenfalls strengere bestehende Regelgrenzen. Nicht als nachgewiesenen Messzeitpunkt darstellen.
- Für diese begrenzte Grammatik weder Modellaufruf noch HA-Serviceaufruf; die Zahl der Profile ist unabhängig von der 60-Regel-Grenze. Keine freie Parameterinterpretation durch das Modell.
- Admin-Vorschau `dynamic_preview` auf dem gespeicherten inaktiven Entwurf: hypothetische Zielauflösung ohne Messwertausgabe, Aktivierung oder Aktion. Im Tab Freigaben als Simulation verfügbar.
- Synthetische Tests: 600 Profile, mehrdeutige und verweigerte Ziele, Einheiten, alte Daten, Rechte- und Registry-Änderungen. HA-End-to-End-Test mit tatsächlicher Registry-Zuordnung und Mobile-Browser-Test.

## Übergangsgrenze

Die bisherigen Pakete enthalten einen Importdialog für inaktive Entwürfe und einen ersten begrenzten dynamischen Leseweg, aber noch keinen vollständigen parametrierten semantischen Router und keine Aktivierung. Bestehende Installationen ohne Katalog behalten ihr bisheriges Verhalten. Ein ausdrücklich gesetzter Katalog (Options-Schlüssel `approval_catalog`) ist verbindlich; bei ungültigem Inhalt oder Entwurfsstatus werden alle bestehenden Routen gesperrt, statt auf die alte Freigabe zurückzufallen. Der Options-Schlüssel wird noch nicht durch eine Benutzeroberfläche gesetzt. Keine manuelle Änderung interner HA-Speicherdateien.

Bei gesetztem Katalog werden zunächst ausschließlich bestehende Leseoperationen unterstützt. Steuerfreigaben sind eine dokumentierte Absicht des Administrators, keine allgemeine Serviceberechtigung. Schreiboperationen, Routinen, direkter Frigate-Zugriff und Bilder bleiben in diesem Übergang gesperrt. Das gilt auch bei eingeschaltetem globalen Steuerungsschalter.

Der Resolver ist für die oben genannten aktuellen Messwerte an die Konversation angebunden. Ein späterer semantischer Router muss denselben vertrauenswürdigen Profil-, Rechte- und Qualitätsweg verwenden. Keine Entitäts-ID oder freie Servicebezeichnung aus Modellantworten übernehmen.

## Nächste Pakete und Abnahme

1. Registry-Vorschläge für neue Entitäten und sichere, getrennte Aktivierungs-/Entzugs-/Rollback-Transaktion ergänzen. Die lokale Entwurfsvorschau und -bearbeitung sind implementiert; Migrationslücken müssen vor Aktivierung bewusst bearbeitet werden.
2. Parametrisierte semantische Klassifizierung und weitere verifizierte Geräteprofile, Zeiträume und Quellenqualität ausbauen; bestehende 13-Regel-Regression erhalten. Die erste deterministische aktuelle Messwertgrammatik ist angebunden. Kontextbudget nicht durch einen vollständigen Entitätsdump belasten.
3. Zentralen, operationsbezogenen Aktionskatalog, Zustandsprüfung und bestätigungspflichtige Aktionen einbinden. Gruppenmitgliedschaften unmittelbar vor der Aktion prüfen, auch verschachtelte Gruppen und indirekte Ziele. Keine pauschalen HA-Zielselektoren.
4. Rechteprüfung, Änderungs-/Cache-Invalidierung, Manipulations-/Mehrdeutigkeitstests und HA-Laufzeittests; reale Abnahme nach gesondert geprüftem Update.

Frigate- und Aquarium-Fachmodule bleiben gemäß Roadmap in Phase 4. Keine Aktivierung der privaten Konfiguration oder Modelländerung durch dieses Paket.

Entwicklung im Auftrag des Maintainers mit KI-Unterstützung.
