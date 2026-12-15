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

## Übergangsgrenze

Dieses Paket stellt noch keinen vollständigen dynamischen Sprachrouter und keinen Importdialog bereit. Bestehende Installationen ohne Katalog behalten ihr bisheriges Verhalten. Ein ausdrücklich gesetzter Katalog (Options-Schlüssel `approval_catalog`) ist verbindlich; bei ungültigem Inhalt oder Entwurfsstatus werden alle bestehenden Routen gesperrt, statt auf die alte Freigabe zurückzufallen. Der Options-Schlüssel wird noch nicht durch eine Benutzeroberfläche gesetzt. Keine manuelle Änderung interner HA-Speicherdateien.

Bei gesetztem Katalog werden zunächst ausschließlich bestehende Leseoperationen unterstützt. Steuerfreigaben sind eine dokumentierte Absicht des Administrators, keine allgemeine Serviceberechtigung. Schreiboperationen, Routinen, direkter Frigate-Zugriff und Bilder bleiben in diesem Übergang gesperrt. Das gilt auch bei eingeschaltetem globalen Steuerungsschalter.

Die Resolver-Funktion ist ein reiner lokaler Baustein, kein Serviceaufruf. Ein späterer Router muss vertrauenswürdige Registry-Profile aufbauen, die aktuelle Benutzerberechtigung, Datenqualität und die Freigabe vor jeder Ausführung erneut prüfen. Keine Entitäts-ID oder freie Servicebezeichnung aus Modellantworten übernehmen.

## Nächste Pakete und Abnahme

1. Admin-UI für Registry-Vorschläge, lokale Katalogvorschau, explizite Freigabe/Entzug und sichere Import-/Aktivierungs-/Rollback-Transaktion. Migrationslücken müssen vor Aktivierung bewusst bearbeitet werden.
2. Vertrauenswürdige Geräteprofile und dynamische Lese-Routen einschließlich Einheiten, Zeiträumen und Quellenqualität; bestehende 13-Regel-Regression erhalten. Kontextbudget nicht durch einen vollständigen Entitätsdump belasten.
3. Zentralen, operationsbezogenen Aktionskatalog, Zustandsprüfung und bestätigungspflichtige Aktionen einbinden. Gruppenmitgliedschaften unmittelbar vor der Aktion prüfen, auch verschachtelte Gruppen und indirekte Ziele. Keine pauschalen HA-Zielselektoren.
4. Rechteprüfung, Änderungs-/Cache-Invalidierung, Manipulations-/Mehrdeutigkeitstests und HA-Laufzeittests; reale Abnahme nach gesondert geprüftem Update.

Frigate- und Aquarium-Fachmodule bleiben gemäß Roadmap in Phase 4. Keine Aktivierung der privaten Konfiguration oder Modelländerung durch dieses Paket.

Entwicklung im Auftrag des Maintainers mit KI-Unterstützung.
