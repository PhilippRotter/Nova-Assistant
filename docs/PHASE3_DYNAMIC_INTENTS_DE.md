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

## Übergangsgrenze

Die bisherigen Pakete enthalten einen Importdialog für inaktive Entwürfe, aber noch keinen vollständigen dynamischen Sprachrouter und keine Aktivierung. Bestehende Installationen ohne Katalog behalten ihr bisheriges Verhalten. Ein ausdrücklich gesetzter Katalog (Options-Schlüssel `approval_catalog`) ist verbindlich; bei ungültigem Inhalt oder Entwurfsstatus werden alle bestehenden Routen gesperrt, statt auf die alte Freigabe zurückzufallen. Der Options-Schlüssel wird noch nicht durch eine Benutzeroberfläche gesetzt. Keine manuelle Änderung interner HA-Speicherdateien.

Bei gesetztem Katalog werden zunächst ausschließlich bestehende Leseoperationen unterstützt. Steuerfreigaben sind eine dokumentierte Absicht des Administrators, keine allgemeine Serviceberechtigung. Schreiboperationen, Routinen, direkter Frigate-Zugriff und Bilder bleiben in diesem Übergang gesperrt. Das gilt auch bei eingeschaltetem globalen Steuerungsschalter.

Die Resolver-Funktion ist ein reiner lokaler Baustein, kein Serviceaufruf. Ein späterer Router muss vertrauenswürdige Registry-Profile aufbauen, die aktuelle Benutzerberechtigung, Datenqualität und die Freigabe vor jeder Ausführung erneut prüfen. Keine Entitäts-ID oder freie Servicebezeichnung aus Modellantworten übernehmen.

## Nächste Pakete und Abnahme

1. Registry-Vorschläge für neue Entitäten und sichere, getrennte Aktivierungs-/Entzugs-/Rollback-Transaktion ergänzen. Die lokale Entwurfsvorschau und -bearbeitung sind implementiert; Migrationslücken müssen vor Aktivierung bewusst bearbeitet werden.
2. Vertrauenswürdige Geräteprofile und dynamische Lese-Routen einschließlich Einheiten, Zeiträumen und Quellenqualität; bestehende 13-Regel-Regression erhalten. Kontextbudget nicht durch einen vollständigen Entitätsdump belasten.
3. Zentralen, operationsbezogenen Aktionskatalog, Zustandsprüfung und bestätigungspflichtige Aktionen einbinden. Gruppenmitgliedschaften unmittelbar vor der Aktion prüfen, auch verschachtelte Gruppen und indirekte Ziele. Keine pauschalen HA-Zielselektoren.
4. Rechteprüfung, Änderungs-/Cache-Invalidierung, Manipulations-/Mehrdeutigkeitstests und HA-Laufzeittests; reale Abnahme nach gesondert geprüftem Update.

Frigate- und Aquarium-Fachmodule bleiben gemäß Roadmap in Phase 4. Keine Aktivierung der privaten Konfiguration oder Modelländerung durch dieses Paket.

Entwicklung im Auftrag des Maintainers mit KI-Unterstützung.
