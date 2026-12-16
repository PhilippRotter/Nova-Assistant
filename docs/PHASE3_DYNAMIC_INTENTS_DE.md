# Phase 3 – Dynamische Intent-Architektur

## Erstes Umsetzungspaket – Katalog und Berechtigungsprüfung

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

## Viertes Umsetzungspaket – parametrisierte Semantik, Zeit und Aktivierung

- Sprachlich flexiblere aktuelle Messwertfragen: lokale Registry-Namen und die Messart müssen eindeutig im Text vorkommen. Qwen klassifiziert bei Bedarf nur die bereits lokal eingegrenzte Messart oder unknown. Keine Entitäts-ID, Dienstbezeichnung, Raumwahl oder freie Parameter aus Modellantworten. Keine Übertragung des gesamten Kataloges an das Modell.
- Parametrisierte Mittelwert-, Minimum- und Maximum-Abfragen für Temperatur, Luftfeuchtigkeit und Luftdruck mit deterministischer Zeitraumauflösung und der vorhandenen Recorder-Abdeckungspolitik. Keine erfundenen Zeiträume oder hochgerechneten Teilwerte.
- Ein explizit vom Administrator gewählter primärer Raumsensor darf eine ansonsten mehrdeutige Messart innerhalb eines eindeutig identifizierten Raumes auflösen. Keine automatische Auswahl, kein Übergehen der konkreten Gerätefrage oder eines zweiten gleichnamigen Raumes.
- Lokale Registry-Vorschläge im Admin-Panel: Suchergebnisse beginnen ohne Berechtigung. Einzelne Übernahme, Vorschau und Speicherung bleiben bewusst getrennt.
- Explizite Aktivierung des gespeicherten **Lesekatalogs** nach Abgleich der Entwurfsrevision, SHA-256-Digest, Registry-Identitäten und bisherigen Regeln. Keine stillschweigende Migration fehlender Quellen. Die Aktivierung erfordert deaktivierte globale Gerätesteuerung.
- Aktive Rechte werden an die Registry-Identität und effektive Raumzuordnung gebunden. Änderungen, Entzug, fehlende Identität oder ein deaktiviertes Ziel führen zur Ablehnung. Alte In-Flight-Konfigurationen werden gegen den aktuellen Katalog geprüft. Externe Wissensagenten erhalten keinen alternativen Zugriffspfad.
- Gruppenmitglieder werden mit ihrer Identität an die explizit freigegebene Gruppe gebunden; Gruppenrechte werden nicht vererbt. Abweichende bzw. verschachtelte Mitgliedschaften werden bei kataloggebundenen Zugriffen abgelehnt.
- Direkter Rechteentzug und vollständige Katalogsperre wirken sofort. Die Sperre führt nicht auf Legacy-Berechtigungen zurück. Erneute Freigabe erfordert einen neuen expliziten Prüfvorgang; Entwürfe bleiben getrennt von aktiven Rechten.
- Der lokale Admin-Test erlaubt Zielvorschau ohne Modellaufruf, Datenwert oder Aktion. Semantische Vorschauen zeigen nur den lokal aufgelösten Kandidaten; die Modellklassifizierung steht dabei noch aus.
- Integrationstests in einer isolierten offiziellen HA-Umgebung prüfen echte Registry-Zuordnung, Aktivierung, deterministische und semantische Messwertantworten, veraltete Prüfrevisionen und Sperre. Unit- und Browser-Tests decken große Kataloge, mehrdeutige Ziele und lokale Verwaltung ab.

## Übergangsgrenze und Installation

Die Architektur ist im begrenzten Leseumfang installiert und mit 0.1.30 technisch lokal abgenommen; die noch offenen betrieblichen Quellen und die Abweichung im historischen Prüfprotokoll sind unten dokumentiert. Ohne aktivierten Katalog bleibt das Verhalten bisheriger Installationen unverändert. Ein aktiver Katalog ist verbindlich und fällt nicht auf Legacy-Rechte zurück. Die 60-Regel-Grenze bleibt für die alten statischen Regeln bestehen, nicht für die dynamischen Profile.

Die generischen dynamischen Messarten sind in diesem Stand auf Temperatur, Luftfeuchtigkeit, Luftdruck und Batteriestand begrenzt; vorhandene spezialisierte Regeln behalten Vorrang. Historische generische Batteriewerte, beliebige weitere Messarten und ungeprüfte Attribute sind nicht freigegeben. Der Katalog dokumentiert Steuerfreigaben, aktiviert aber keine neuen Serviceoperationen. Insbesondere Garagentor, Fahrzeug-/Ladeplanung, Geschirrspüler, Kamera, Frigate und Aquarium erfordern die fachlichen Aktions- und Datenprofile der Phasen 4/5. Keine beliebigen Dienste, keine pauschalen Zielselektoren, keine Änderungen der globalen Assist-Freigaben.

Vor dem produktiven Einsatz: erfolgreiche CI am exakten PR-Head, Merge, vollständige main-CI und versionierter Release. Nach Installation zuerst bestehende Regeln ohne aktiven Katalog regressionsprüfen. Privaten Entwurf ausschließlich lokal importieren und prüfen. Erst danach ausdrücklich als Lesekatalog aktivieren, die Referenzsuite und reale dynamische Leseabfragen wiederholen. Keine Phase als lokal abgenommen deklarieren, solange die technische Prüfung fehlt. Die tatsächliche Reihenfolge und dokumentierte Abweichungen sind im Abnahmeprotokoll festzuhalten. Bei einem Fehler Katalog sperren bzw. nur nach erneuter Prüfung einen vorherigen Entwurf aktivieren. Keine interne .storage-Datei direkt bearbeiten.

Qwen3.5:4B und 4096 Kontext unverändert. Private Kataloge und Systemdaten bleiben außerhalb des Repositories. Frigate/Aquarium-Fachmodule bleiben in Phase 4.

Entwicklung im Auftrag des Maintainers mit KI-Unterstützung.


## Technische lokale Abnahme – 17.12.2026, 0.1.30

Die Abnahme betrifft ausschließlich die kataloggebundene Lese-Architektur. Der produktive Katalog wurde für diese Prüfung weder gesperrt noch erneut aktiviert oder geändert.

| Kriterium | Nachweis |
|---|---|
| Version und Regression | 0.1.30 geladen; 118/118 Unit-Tests, 8/8 PR-CI, 9/9 main-CI; lokaler 100-Fragen-Referenzlauf 100/100 einschließlich der versionierten historischen Erweiterung. |
| Migration | Gespeicherter inaktiver Entwurf und aktiver Lesekatalog vorhanden. Erneute lokale Vorschau: keine fehlenden Registry-Einträge, deaktivierten Katalogziele, ungültigen Primärzuordnungen, Migrationslücken oder Gruppenmitgliedschaftskonflikte. |
| Parameter | 37 zusätzliche lokale Textabfragen: 22 gültige Mess-/Historienantworten und 15 erwartete Ablehnungen. Eindeutige Räume, Etagen, Geräte, Messarten, Aliasvarianten, flexible Semantik und historische Mittel-/Extremwerte geprüft. Falsche Etagen, falsche Geräte/Räume, fehlende Primärquelle, nicht verfügbare Quellen, Mehrdeutigkeit, rohe Entity-ID, technische Druckverwechslung und unzulässige Zeit/Messart abgewiesen. |
| Vorschau | Drei lokale Entwurfssimulationen: ein eindeutig aufgelöstes Ziel, zwei erwartete Ablehnungen. Kein Messwert, keine Aktion, keine Aktivierung. |
| Sicherheit | Aktiver Katalog und Regelbestand vor/nach Prüfung identisch; Steuerung/Routinen deaktiviert. Separater Nova-Testassistent bevorzugt keine nativen Assist-Intents. Andere Pipelines und HA-Freigaben unverändert. |
| Aktivierung, Entzug, große Kataloge | Isolierte HA-End-to-End-CI bestätigt Legacy-Zugriffe vor Aktivierung, veraltete Prüfrevision, Aktivierung, dynamische und semantische Messwerte sowie Sperre ohne Legacy-Fallback. Unit-Tests mit 600 synthetischen Profilen. Keine produktive Sperre oder Aktion zu Testzwecken. |

Prüfprotokoll: Der unmittelbar vor der erstmaligen Aktivierung vorgesehene vollständige lokale 100-Fragen-Lauf auf dem damaligen Übergangsrelease ist nicht separat belegbar. Es liegen die vorherige abgenommene Legacy-Referenz aus Phase 2, die isolierte Vorher-/Nachher-CI und die vollständige lokale Regression mit aktivem Katalog auf 0.1.30 vor. Der fehlende historische Nachweis wird nicht rückwirkend als ausgeführt behauptet. Die technische Leseabnahme stützt sich auf die dokumentierten aktuellen Prüfungen; kein Rücksetzen des produktiven Berechtigungsstandes allein für eine nachträgliche Wiederholung.

Betriebliche Restpunkte: einzelne vorübergehend nicht verfügbare Raumsensoren und noch fehlende bestätigte Primärquellen bleiben lokale Sensorpflege. Korrekte Ablehnung ohne Ersatz durch ungeeignete Sensoren ist Teil der bestandenen Architekturprüfung. Die vollständige Versorgung jedes Raumes mit Messwerten ist nicht bestätigt. Sensorpflege und erneute lokale Prüfung bleiben offen und werden nicht als Softwarefehler oder automatische Freigabe behandelt. Keine neuen produktiven Aktionen, keine vollständige Audioketten- oder reale Mehrbenutzerabnahme. Phase 5 erst nach gesondertem Auftrag.

Private Kataloge, konkrete Raumzuordnungen, Messwerte, Zugangsdaten und individuelle Sprachbeispiele verbleiben lokal. Keine Versionsanhebung für diese reine Abnahmedokumentation.
