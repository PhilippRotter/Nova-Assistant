# Änderungsprotokoll

## 0.1.66 – Stabilere Einkaufslisten-Sprache

- Nova trennt Höflichkeitswörter von Artikelnamen. Mögliche Mengen- und Pluralkonflikte stoppen das Hinzufügen zur Klärung. Das ß bleibt beim Speichern und bei bestätigten Mengenänderungen erhalten.
- Weitere klare Wortstellungen, Folgefragen und getrennt transkribierte Listennamen werden lokal erkannt. Telegram versteht zusätzliche Formulierungen für dieselben freigegebenen Empfänger. Nutzerbindung und einmalige Bestätigungen bleiben bestehen.

## 0.1.65 – Einkaufslisten-Abfragen, Bestätigung und Telegram-Export

- Nova beantwortet Fragen nach vorhandenen Artikeln samt Mengen und zählt offene Einträge über die bestehende Leseregel. Kurze Folgefragen nutzen den Listenbezug im authentifizierten Dialog.
- Abhaken und Entfernen erfordern eine einmalige Bestätigung. Hinzufügen bleibt direkt. Nova nennt nur verifizierte Änderungen.
- Der optionale Telegram-Export bleibt ohne private Admin-Freigabe deaktiviert. Er bindet die bestehende Einkaufsliste an fest geprüfte Telegram-Ziele. Andere Empfänger und der freigegebene Gruppenchat erfordern eine einmalige Bestätigung.

## 0.1.64 – Einkaufsliste vorlesen und Artikel eindeutig auswählen

- Gängige Listenfragen wie „Zeig mir die Einkaufsliste“ nutzen bei eindeutigem Ziel die vorhandene freigegebene Leseregel ohne Modellaufruf.
- Beim Abhaken oder Entfernen unterscheidet Nova fehlende, erledigte und mehrdeutige Einträge und fragt gezielt nach. Einfache vorausgehende Artikel werden beim Abgleich berücksichtigt. Entfernen erfordert weiterhin eine einmalige Bestätigung.

## 0.1.63 – Lange vorhandene Einkaufslisteneinträge

- Lange vorhandene Artikelnamen blockieren das Hinzufügen neuer Einträge zur Home-Assistant-Einkaufsliste nicht mehr. Der authentifizierte Assist-End-to-End-Test deckt einen langen erledigten Eintrag und die bestehenden Berechtigungsprüfungen ab.

## 0.1.62 – Einkaufslisten-Diagnose und Assist-Tests

- Neue Einträge mit einem einfachen unbestimmten Artikel vor einem einzelnen Produktwort erhalten den Produktnamen als Listentext. Ausdrückliche Mengen und Einheiten bleiben erhalten.
- Abgelehnte Einkaufsbefehle protokollieren eine feste Fehlerkategorie ohne Benutzerkennungen, Artikel oder Sprachtext. Die Ursache einer Ablehnung in einer produktiven Assist-Sitzung bleibt offen, bis für einen echten authentifizierten Aufruf die Diagnosekategorie vorliegt.
- Der isolierte HA-End-to-End-Test prüft mit authentifizierten Testkonten das Hinzufügen, Lesen, Abhaken, bestätigte Löschen und die Ablehnung unberechtigter Zugriffe.

## 0.1.61 – Gezielte Aktivierung der Einkaufsliste

- Ein neuer Admin-Aufruf prüft die Aktivierung einer bereits zugelassenen Einkaufsliste. Nur die drei bestehenden Regeln zum Hinzufügen, Abhaken und Entfernen werden für ihre bisherigen Nutzer aktiviert.
- Regeln, Registry-Bindungen und übrige Gerätefreigaben bleiben bestehen. Lichtprofile und Wrapper-Bindungen werden nur nach erneuter Prüfung an den neuen Katalog-Digest gebunden. [Aufruf und Rücknahme](docs/EINKAUFSLISTE_DE.md).

## 0.1.60 – Platz für die Einkaufslisten-Regeln

- Der gespeicherte Nova-Regelkatalog fasst bis zu 120 Einträge. Drei gezielte Einkaufslisten-Regeln können zu 60 bereits konfigurierten Regeln hinzukommen. Die vorhandenen Berechtigungen und Registry-Bindungen werden weiter geprüft.
- Die Einkaufsliste kann im Kontext eines aktiven Home-Assistant-Nutzers mit passenden Listenrechten bedient werden. Die Regeln speichert weiterhin ein Administrator. [Einkaufslisten-Beispiel für Assist](docs/EINKAUFSLISTE_DE.md).

## 0.1.59 – Einkaufsliste im Gespräch

- Nova liest die bestehende Home-Assistant-Einkaufsliste vor, fügt ausdrücklich genannte Artikel direkt hinzu und hakt eindeutige offene Einträge ab. Endgültiges Entfernen erfordert eine konkrete einmalige Bestätigung und eine konfigurierte Löschregel.
- Eine indirekt formulierte Einkaufsabsicht kann zu einer Rückfrage führen. Folgesätze ergänzen Artikel innerhalb des kurzzeitig gebundenen Einkaufskontexts. Regeln, Nutzerberechtigungen und Registry-Bindungen werden weiter geprüft.
- Doppelte Einträge werden vermieden. Mengen lassen sich erst nach ausdrücklicher Wahl und erneuter Prüfung ändern. Teilfehler werden ausgewiesen. [Einkaufsliste und Testgrenzen](docs/EINKAUFSLISTE_DE.md).

## 0.1.58 – Präzisere Messfragen und getrennte Aktionsabsicht

- Messfragen nutzen Raum, Gerät und Messgröße zur Zielbindung. Gleichnamige Quellen und unklare Ortsbezüge führen weiterhin zur Rückfrage.
- Fragen nach gestrigen Mittel-, Minimal- oder Maximalwerten binden Zeitraum und Quelle an die vorhandenen Verlaufsfreigaben. Folgefragen behalten ihren Gesprächskontext.
- Medienaufforderungen fallen bei fehlender Aktionsvorlage nicht auf eine Statusabfrage zurück. Bei ungelösten Messfragen kann das Modell die Messklasse für eine Rückfrage bestätigen. [Phase-6-Abnahme](docs/PHASE6_SEMANTIC_PLANNING_DE.md).

## 0.1.57 – Messfragen, Gerätebezug und Gesprächskontext

- Der Planer bindet frei formulierte Messfragen an vorhandene Räume und geprüfte Quellen. Semantische Abfragen prüfen die Quellenfreigabe vor und nach der Modellwahl.
- Typ, Gerätename und ausdrücklich genannter Raum helfen, gleichlautende Entitäten zu unterscheiden. Echte Zielkonflikte bleiben offen.
- Medienbefehle bleiben im Aktionspfad. Folgefragen nutzen den vorhandenen Gesprächskontext und erhalten ohne passenden Kontext eine gezielte Rückmeldung.

## 0.1.56 – Präzisere Zielbindung für Statusfragen

- Lampen- und Spotfragen nutzen passende Registry-Namen und Aliase. Ortsbezüge grenzen das Ziel ein. Fachfremde Leseregeln fallen vor der Modellwahl aus der Auswahl.
- Unbekannte Raumzusätze und mehrdeutige Ziele führen zu einer Rückfrage. Eindeutige lokale Lichtbefehle behalten die Freigabe- und Bestätigungsprüfung.
- Fragen nach dem Thermostat-Modus bieten bei eindeutigem Ziel keinen Isttemperatur-Kandidaten an. Konversationshandler und Dry-Run sind mit synthetischen Fällen geprüft. [Phase-6-Abnahme](docs/PHASE6_SEMANTIC_PLANNING_DE.md).

## 0.1.55 – Phase 6: Gemeinsame semantische Planung

- Konversationsagent und lokaler Admin-Benchmark teilen die Vorauswahl für Messwerte, Verlauf, Gerätestatus, Licht und hybride Modellvorschläge. Die Modellwahl bleibt auf geprüfte Kandidaten begrenzt. Freigaben und Bestätigungsregeln gelten weiter.
- Der Dry-Run prüft Pläne und mehrstufige Dialoge ohne Geräteaktionen. Synthetische Recorder-, Qualitäts- und Lichtresultate prüfen auch den Kontext für Folgefragen.
- Der synthetische Korpus umfasst 300 Fälle, davon 80 im getrennten Holdout. Reale Modellgüte und Latenz werden separat abgenommen. [Phase-6-Abnahme](docs/PHASE6_SEMANTIC_PLANNING_DE.md).

## 0.1.54 – Gerätekategorie, Erreichbarkeit und Verlauf

- Statusfragen unterscheiden Geräte von gleichnamiger Telemetrie. Echte Zielkollisionen sowie generische TV- oder Thermostatfragen ohne eindeutiges Ziel führen zu einer gezielten Rückfrage.
- Offline-Status eines eindeutig freigegebenen Geräts ist lesbar. Raumtemperaturfragen binden zulässige konfigurierte Historie an dieselbe Messquelle. Außentemperatur nutzt einen eindeutig gebundenen Außenbereich.
- Die lokale Diagnose zeigt grobe Gründe für fehlende Treffer, Kollisionen und Erreichbarkeit innerhalb der bestehenden Aufbewahrungsfrist.

## 0.1.53 – Robustere Lesefragen und sichtbare Modellaufrufe

- Lageangaben für Leuchten und begrenzte Lautvarianten freigegebener Gerätenamen helfen bei Lesefragen. Gleichnamige oder ähnlich klingende Geräte bleiben ein Grund zur Rückfrage.
- Verkürzte Raumtemperaturfragen nutzen denselben Mess- und Verlaufspfad wie vollständige Fragen. Die Kandidatenauswahl trennt Messgrößen von Gerätestatus.
- Die Diagnose unterscheidet lokale Hybrid-Auswahl, Cache und Modell-API. Änderungen an Assist, Spracherkennung, Ollama und Aktionsfreigaben sind nicht erforderlich.

## 0.1.52 – Hybride Sprachinterpretation

- Freie Varianten erreichen freigegebene Einzelgeräte, gerätebezogene Statusabfragen und bestehende Leseprofile über eine begrenzte lokale Kandidatenauswahl. Indirekte und ziel-vorangestellte Lesefragen sind eingeschlossen. Das Modell wählt typisierte Vorschläge per Kennziffer.
- Gerätespezifische Ausführung und Einmalbestätigung bleiben an vorhandene Freigaben und Live-Prüfungen gebunden. Das Testlabor kann die neue Auswahl ohne Bestätigung oder Schreibaktion prüfen.
- [Architektur, Grenzen und kurze Abnahme](docs/PHASE5_HYBRID_INTENTS_DE.md).

## 0.1.51 – Gerätepaket, Abnahmekatalog und lesende Raumkorrektur

- Einzelne bereits freigegebene Lichtrelais erhalten einen eigenen Registry- und Raum-gebundenen Vorlagenpfad. Roboterreinigung, Pause und Rückkehr sowie gezieltes Hinzufügen und Abhaken auf der lokalen Einkaufsliste brauchen jeweils eine eigene Regel und eine Einmalbestätigung.
- TV-, Thermostat- und Saugroboterstatus sowie offene Einkäufe sind separat lesbar. Select, Number, Time, Button und Cover haben typgeprüfte Simulationen. Sonos-Titelwechsel, Thermostat-Sollwerte und vorhandene Sondergrenzen bleiben abgesichert.
- Der Abnahmekatalog enthält synthetische positive und negative Eingaben. Die gezielte Raumbindung erlaubt nach Admin-Vorschau genau eine bestehende, zuvor unzugeordnete Lese-Identität im bereits genehmigten Raum. Bestehende Licht- und Wrappernachweise werden vor einer Bindungsübernahme geprüft.

[Gerätematrix und Abnahme](docs/PHASE5_DEVICE_ACCEPTANCE_DE.md)

## 0.1.50 – Gerätebefehle und raumqualifizierte Lichtnamen

- Nova erkennt geordnete Lichtnamen mit ausdrücklich genanntem, eindeutigem Registry-Raum auch mit üblichen Raumpräpositionen und gebeugten Adjektiven. Der Raum muss der tatsächlichen Entitäts- oder Gerätezuordnung entsprechen.
- Gleichwertige Ziele bleiben mehrdeutig, einschließlich deaktivierter und nicht freigegebener Entitäten. Der Raum erzeugt keine Gruppenfreigabe. Grammatische Treffer verlangen weiterhin Bestätigung. Gruppenmitglieder, Registry-Bindungen und Einschaltfreigabe werden vor der Ausführung geprüft.
- Neue Leseregeln für den gemeldeten Steckdosenstatus und die eingestellte Sonos-Lautstärke. Die Lesefreigabe erlaubt keine Steuerung. Gruppen, nicht verfügbare oder als angenommen markierte Lesewerte werden abgelehnt.
- Exakte Gerätevorlagen erlauben „Bitte“ am Satzrand oder direkt nach einem unterstützten Befehlsverb. Sonos-Prozentvorlagen verstehen auch Prozentzeichen. Das tatsächlich gesprochene Ziel wird zusätzlich zur Vorlage geprüft, Mehrdeutigkeiten bleiben gesperrt.
- Der Haushaltstimer-Ablauf ist durchgehend mit synthetischen Geräten geprüft. Die Vorbereitung einer lokalen Ablaufansage ist dokumentiert.

## 0.1.49 – Phase 5.6: Geräteabläufe und Helligkeitswünsche

- Höfliche Helligkeitswünsche mit eindeutigem Prozentwert durchlaufen die bestehende Lichtprüfung einschließlich Zielbindung, Freigabe und Bestätigung.
- Das Testlabor und der Konversationseinstieg sind mit synthetischen Steckdosen, Sonos-Playern und Timer-Helfern geprüft. Die Szenarien decken die Geräteoperationen sowie mehrdeutige oder verneinte Befehle, Bestätigungsbindung und Änderungen an Berechtigungen, Gruppen oder Timer-Läufen ab.
- Absolute Sonos-Lautstärke wird erst bei exakt erreichtem Wert als bereits eingestellt behandelt. Für 0 Prozent muss die Rückmeldung tatsächlich 0 Prozent melden.
- Vorbereitung eines separaten Haushaltstimers mit lokaler Ansage beim Ablauf dokumentiert. Die Einrichtung erfordert eine eigene Freigabe.
- Haushaltstimer können nach Bestätigung pausiert und mit der vorhandenen Restzeit fortgesetzt werden. Status und Restzeit sind separat abfragbar.
- Sonos-Wiedergabestatus und die gemeldete Thermostat-Isttemperatur sind über eigene Leseregeln verfügbar. Fortsetzen und Titelwechsel bei Sonos sowie ein einzelner Celsius-Sollwert sind prüfbare Simulationen ohne Geräteaktion. Bestehende Sonos-Wiedergabebefehle bleiben verfügbar.


## 0.1.48 – Phase 5.5: Gesprächskontext und Gerätebefehle

- Erfolgreiche feste Raum-Messabfragen behalten den Kontext für historische Rückfragen wie „Und gestern im Durchschnitt?“. Raum, Messgröße und freigegebene Quelle werden erneut geprüft. Bei Luftdruckfragen ohne Raum fragt Nova nach.
- Die Modell-Diagnose trennt Warteschlange, Zeit bis zu den HTTP-Headern und Lesen der Antwort. Ein gemeinsames Zeitbudget begrenzt die Anfrage. Nova wiederholt verstrichene Aufrufe nicht automatisch.
- Eindeutige absolute Prozentwerte können eine ausgeschaltete, dimmbare Leuchte mit vorhandener Einschalt- und Helligkeitsfreigabe einschalten. Relative Änderungen setzen eingeschaltete Ziele voraus.
- Einzelne native Steckdosen, eigenständige Sonos-Player und vorhandene Timer-Helfer sind über geprüfte Befehlsvorlagen und eine einmalige Bestätigung bedienbar. Der Katalog benötigt eine ausdrückliche Aktivierung und Freigabe je Ziel. Das Testlabor prüft Vorlagen ohne Dienstaufruf.

[Konfiguration und Abnahme](docs/PHASE5_LANGUAGE_DE.md#55-gesprächskontext-und-gerätebefehle-0148).

## 0.1.47 – Phase 5.4: Audiokette und allgemeine Sprachinteraktion

- Gemeinsame, begrenzte Verarbeitung von Gesprächspartikeln, höflichen Formulierungen und Ellipsen. Messwert- und historische Folgefragen mit verifiziertem Kontext, Prozent-Kurzantworten und eindeutige wiederholte Bestätigungen. Unklare Änderungen, zusätzliche Ziele, Verneinungen und fehlende Berechtigungen bleiben gesperrt. Keine neuen Gerätefreigaben.
- Gemeinsame einheitengebundene Ganzzahlverarbeitung auch für historische Zeiträume. Bruchwörter werden nicht als absolute Ganzzahl interpretiert; keine automatische Dezimalrundung.
- Testlabor: 14 zusätzliche feste domänenübergreifende Sprachfälle (9 positive, 5 negative), davon fünf über das konfigurierte Modell; bestehende 36 Lichtfälle unverändert. Erweiterte Audioketten-Zeitmessung separates Sprechintervall und STT nach Sprechende, sofern Ereignisse vorhanden. A/B-Vergleich je sechs neue Sprachläufe mit manueller Bedeutungsbewertung, ohne gespeicherte Transkripte oder Audio und ohne Geräteaktionen durch das Testlabor. Kein automatischer Wechsel der Whisper-Einstellungen.
- Vor-Ort-Abnahme, reale Modell- und vergleichbare STT-Messung stehen aus.

## 0.1.46 – Gebündeltes Sprachverständnis- und Diagnoseupdate

- Domänenunabhängige Zahlennormalisierung für eindeutige Tausendertrennzeichen und getrennte Zahlwörter vor bekannten Einheiten. Keine Dezimalrundung oder automatische Einheitenumrechnung. Das Modell entscheidet weiterhin über die Operation; die lokale Prüfung verhindert geänderte oder verlorene Werte.
- Zusammengehörige Lichtparameter einschließlich anaphorischer Teilbefehle, Weißlicht-Vorgaben (2700/4000/6000 K), RGB/RGBW/RGBWW und expliziter Übergangszeiten. Alle Werte und Fähigkeiten werden erneut geprüft; keine unvollständige Teilaktion. Keine Änderung der Rechte, der Effektbestätigung oder nativen Effektdauer.
- Testlabor: 36 synthetische Fälle (28 gültig, 8 negativ) als einzeln ausführbare oder sequenzielle abbrechbare Prüfung. Korrektheit, Ablehnungen, 3-Sekunden-Ziel, Median/p95; keine Geräteaktion. Audiokette zeigt Stichprobenumfänge und Zeitverteilungen je Stufe ohne Transkripte. Vorschau berücksichtigt bereits erreichte Zustände und das tatsächliche Bestätigungsprofil. Reale Modell-/Audio-/Geräteabnahme steht aus.

## 0.1.45 – Wiederverwendbare Sprachzuordnung und getrennte Audioketten-Diagnose

- Generische lokale Namensbindung, begrenzte typisierte Kandidaten und strikte Modellauswahl; explizite Prozent-/Kelvin-/Farb-/Effektwerte werden dem Modell zur Auswahl angeboten. Grammatische Namensvarianten, Farbwechsel mit freier Wortstellung und klare Stop-/Finish-Formulierungen. Keine zusätzlich freigegebenen Geräte; Effekte bleiben bestätigungspflichtig.
- Wiederholte reguläre absolute Lichtbefehle melden bereits erreichte Zielwerte ohne erneuten Dienstaufruf. Einmalpilot und Rechteprüfung bleiben strikt.
- KI-Laufzeittest mit zusätzlichen synthetischen Fällen sowie API-, Modell- und Overhead-Zeiten. Lokal angezeigte Assist-Trace-Messung trennt Aufnahme/STT, Routing und TTS; keine Transkripte oder Audiodaten gespeichert. Reale Modell-/Audio-Abnahme und gezielte STT-Optimierung bleiben erforderlich.

## 0.1.44 – Freie Lichtformulierungen: Zielbindung und Parameterschemata

- Unscharfe Namenszuordnung prüft jeden bedeutungstragenden Namensbestandteil, einschließlich kurzer Raumqualifikatoren. Ein bloß ähnlicher langer Präfix reicht nicht; echte Mehrdeutigkeiten und nicht freigegebene Ziele bleiben gesperrt.
- Lokal gebundenes Lichtziel im Modelltext durch einen neutralen Platzhalter ersetzt. Eindeutige Parametermerkmale begrenzen das KI-Operationsschema; native Effektnamen und getrennte Felder für kombinierte Einstellungen vermeiden unnötig komplexe Ausgaben. Unabhängige Parameter-, Rechte- und Geräteprüfung bleibt unverändert. Effekte weiterhin bestätigen.
- Simulationsmodus nennt erkannte Aktion, ohne eine nicht vorhandene Bestätigung zu erfragen. Synthetische Laufzeitfälle für Prozentzeichen, freie Farb-/Effektformulierungen und kombinierte Einstellungen ergänzt. Echte Modell- und Sprachabnahme bleibt erforderlich.

## 0.1.43 – Licht-KI: Laufzeit und robuste Diagnose

- Für eindeutige Ein-/Aus-Anfragen mit lokal exakt gebundenem Ziel nutzt das Modell ein kleines Operationsschema (höchstens 24 Ausgabetokens); sämtliche anderen Anfragen bleiben beim vollständigen Parameterschema (höchstens 96 Ausgabetokens). Keine zusätzliche Gerätefreigabe, keine KI-Umgehung und keine Änderung der Bestätigungspflicht.
- Das vollständige Schema nutzt feste JSON-Typen und einen kürzeren Prompt; höfliche Handlungsfragen werden von Sachfragen unterschieden. Korrektur überlappender Namensvarianten bei Höflichkeitswörtern.
- Testlabor: KI-Zeitüberschreitung und unaufgelöste Zuordnung getrennt von tatsächlichen Bedeutungsänderungen; Lade-, Prompt- und Generierungszeiten sowie Tokenzahlen. Fest vorgegebene synthetische Modellproben vergleichen optimiertes und vollständiges Schema ohne Gerätezugriff oder Speicherung. Ziel: korrekte Klassifizierung innerhalb von drei Sekunden; reale Modell- und Sprachmessung weiterhin erforderlich.

## 0.1.42 – Phase 5.3: Sprachverständnis und Audioprüfung

- Exakte Lichtbefehle bleiben schnell und unverändert. Ein optionaler KI-Zweitpfad interpretiert freie Wortstellung, gesprochene Werte und eindeutige Namensvarianten anhand eines lokal gebundenen Lichtziels und eines begrenzten, strikt validierten Operationsschemas. Kein Modellzugriff auf Dienste oder rohe Entitäts-IDs.
- Start im Simulationsmodus; der Administrator kann aus, Simulation oder aktiv sowie kurze lokale Sprachhinweise ohne Home-Assistant-Neustart umschalten. Unklare Namensvarianten, Parameterkombinationen und Effekte benötigen eine Bestätigung; gewöhnliche eindeutig belegte Befehle behalten die individuelle Bestätigungseinstellung. Keine neuen Rechte.
- Einmaliger, benutzer-/gesprächs-/gerätegebundener Lichtkontext für eindeutige Folgeanfragen nach verifiziertem Erfolg; keine Übertragung auf andere Nutzer oder Geräte. Mehrdeutige, nicht freigegebene, negierte, zeitversetzte oder nicht belegte Aktionen werden abgelehnt.
- Lokale Transkript-/Sollsatz-Simulation mit Wortfehlerrate, Routingvergleich, Laufzeit und fehlenden Transkripten. Keine Geräteaktion, kein Export oder Speichern der Testtexte. Allgemeine Messabfragen akzeptieren zusätzliche höfliche Formulierungen bei weiterhin eindeutiger lokaler Quelle.
- Offline-Regressionssuite und HA-/Browser-Prüfungen erweitert. Reale Modell-, Audio- und Geräteabnahme bleibt offen. Whisper-Serverparameter werden erst nach einem Audio-A/B-Basistest angepasst.

## 0.1.41 – Lichtsteuerung: gesprochene Effektnamen

- Effektbefehle akzeptieren optionale Artikel sowie ausgewählte eindeutige deutsche Namen und getrennt gesprochene englische Standard-Effektnamen. Exakte Gerätenamen werden bevorzugt, keine unscharfe Zuordnung von Transkriptionsfehlern.
- Jede Leuchte muss denselben eindeutigen nativen Gruppeneffekt melden. Verifikation nutzt den tatsächlich gesendeten Effekt; unzulässige oder unbekannte Effekte bleiben gesperrt und erhalten eine verständliche Rückmeldung. Bestätigungspflicht, bestehende Benutzerprofile und normale Lichtbefehle bleiben unverändert.
- Regressionstests für Sprachvarianten, Gerätefähigkeiten, Gruppen, Bestätigung und Fehltranskriptionen. Reale Sprach-/Effekt-Abnahme ausstehend.

## 0.1.40 – Lichtaktionen: differenzierte Ausführungsrückmeldungen

- Unterscheidet bestätigte Zielzustände, von Home Assistant angenommene Effekt-/Blitzbefehle ohne verifizierbare Rückmeldung, unbestätigte Zielzustände und fehlgeschlagene Dienstaufrufe. Keine Erfolgsmeldung bei fehlender Gerätebestätigung.
- Nur explizit geprüfte Effekt-/Blitzbefehle dürfen ohne Zustandsnachweis als angenommen gemeldet werden; widersprüchliche oder nicht verfügbare Zustände bleiben unbestätigt. Keine Wiederholung, kein erweiterter Zugriff, Bestätigungspflicht unverändert.
- Diagnosewert command_sent und Regressionstests für Einzel- und Gruppenaktionen. Lokale visuelle Abnahme ausstehend; keine automatische Profiländerung.

## 0.1.39 – Lichtfähigkeiten: native Feature-Flags

- Akzeptiert ganzzahlige HA-Feature-Flags einschließlich IntFlag-Unterklassen, lehnt boolesche und ungültige Werte weiterhin ab. Korrigiert potenziell falsch abgelehnte Effekte, Übergänge und Pilot-Blitzbefehle. Regressionstest ergänzt; keine automatische Erweiterung bestehender Freigaben. Lokale Abnahme ausstehend.

## 0.1.38 – Phase 5.2.2: erweiterte Gruppen- und Benutzersteuerung

- Kombinierte Helligkeits- und Farbparameter sowie explizites Einschalten mit Einstellungen; jede Teilfunktion muss freigegeben sein. Native RGBW/RGBWW-Kanalwerte bei gemeldeter Geräteunterstützung.
- Unterschiedliche relative Zielhelligkeiten, native Farbmodi und explizit gebundene raumübergreifende Gruppen. Vorab vollständig geprüfte Mitgliederpläne, identische Dienste gebündelt, erneute Prüfung vor weiteren Teilaufrufen, keine Atomaritätszusage oder automatische Wiederholung.
- Lightener v2: aktuelle explizite Mitglieder-Kennlinien für absolute/relative Gruppenhelligkeit und kombinierte Einstellungen, einschließlich kennlinienbedingter Aus-/Einschaltung. Keine veränderliche Gruppenweiterleitung, unbekannte Konfiguration wird abgelehnt.
- Getrennte Profile für ausdrücklich ausgewählte aktive HA-Benutzer und optionale Bestätigung normaler Lichtaktionen; Effekte und Test-Blinken bleiben bestätigungspflichtig. Bestehende HA-Rechte, Katalog, Registry und Gruppenbindungen bleiben zwingend. Raumqualifizierte eindeutige Namen/Aliase; keine implizite Raumweiterleitung.
- Lokale Abnahme der neuen Funktionen und realer Audiokette ausstehend; keine automatische Aktivierung.

## 0.1.37 – Phase 5.2.2: Lichtfreigabe-Oberfläche und Sonderlicht-Endpunkte

- Admin-Oberfläche unter Freigaben → Lichtsteuerung: aktuelle Gerätefähigkeiten, gemeinsame Gruppeneffekte, Kelvin-Grenzen, explizite Funktionsauswahl, Speichern/Widerrufen mit Konfliktschutz. Keine Aktion beim Speichern.
- Switch-as-X: separate explizite Bindung nicht invertierter Shelly-Relais im selben Gerät/Raum. Exakt geprüfte Quellidentität, HA-Rechte und Zustandsübereinstimmung; nur Ein/Aus/Umschalten über den freigegebenen Licht-Wrapper. Kein eigenständiger Schalterzugriff; Bindung und Freigabe widerrufbar.
- Dediziertes Reolink-Licht: Ein/Aus/Umschalten/Helligkeit ausschließlich über die Lichtentität; keine Kamera- oder Sicherheitsfunktionen. Weitere Geräteparameter weiterhin anhand tatsächlicher Fähigkeiten.
- Eindeutige registrierte Aliase und Artikel für reguläre Lichtbefehle, zusätzliche Ein/Aus- und Prozent-Formulierungen. Keine freie Geräteauswahl durch das Sprachmodell. Lokale Abnahme ausstehend.

## 0.1.36 – Phase 5.2.2: Lichtparameter und reguläre Lichtprofile

- Zusätzliche Farbnamen, frei wählbare RGB-Chromatizität (Helligkeit getrennt), native RGB/HS/XY, Warm-/Neutral-/Kaltweiß, relative Helligkeit, Umschalten, gemeldete Effekte, Übergänge von 1–10 Sekunden und ausdrücklich einzeln freigegebene kurze/lange Blitzbefehle. Fähigkeiten und Parameter pro Mitglied prüfen; keine unbestätigten visuellen Effekte als Erfolg ausgeben.
- Optionales dauerhaftes Lichtprofil pro explizit ausgewählter Entität und Operation, an den freigebenden Administrator und aktiven Katalog gebunden. Standardmäßig deaktiviert. Reguläre Kommandos benötigen keine vorherige manuelle Einmal-Freigabe, aber weiterhin eine sitzungsgebundene Bestätigung. Keine globale Steuerfreigabe, keine Vererbung auf Einzelmitglieder, kein Blitzbefehl im regulären Profil. Katalogänderung widerruft das Profil.
- Reale Abnahme 0.1.35: 10/10 Gruppenaktionen, alle drei HA-Zielzustände bestätigt, ursprüngliche Parameter und Ausschaltzustand wiederhergestellt. Neue Parameter und reguläre Profile erst nach lokaler Abnahme freigeben.

## 0.1.35 – Phase 5.2.2: geprüfte Lichtgruppen und XY-Farben

- Vorhandene Steuerfreigaben für explizit gebundene flache native Group-/Lightener-Lichtgruppen werden ausschließlich im Einmal-Pilot berücksichtigt. Alle Mitglieder werden vor Freigabe und Ausführung auf Registry-Identität, effektiven Raum, HA-Rechte, Verfügbarkeit, Fähigkeiten und widersprechende Katalogfreigaben geprüft. Keine individuelle Rechtevererbung.
- Ein Serviceaufruf auf die eingefrorene geprüfte Mitgliederliste; Bestätigung nennt die Zahl der Leuchten. Zielzustand aller Mitglieder separat prüfen, Teiländerungen bei fehlender Verifikation melden; keine automatische Wiederholung oder Atomaritätszusage.
- Native XY-Farben über HA-RGB-zu-XY-Konvertierung für Rot/Grün/Blau/Gelb; native HS-Farben bleiben erhalten. Einheitlicher nativer Modus für Gruppen, XY-Toleranz 0,035. Effekte, Wrapper und gemischte Farbmodi bleiben gesperrt.
- Nummerierte Gerätenamen mit Punkt am Anfang zugelassen; keine rohen Entity-IDs. Keine allgemeinen Schreibrechte oder automatische Pilotfreigabe. Reale Gruppenabnahme separat.

## 0.1.34 – Phase 5.2.2: erweiterte Einzellichtsteuerung

- Vorhandener Einmal-Pilot unterstützt einzeln registrierte Licht-Endpunkte der Plattformen Shelly, MQTT, Tuya und Nanoleaf; keine Gruppen/Wrapper oder Kamera-Scheinwerfer. Keine automatischen Freigaben.
- Helligkeit 1–100 %, Farbtemperatur in Kelvin innerhalb der Geräte- und Pilotgrenzen sowie Rot, Grün, Blau und Gelb bei nativem HS-Modus. Änderungen nur bei bereits eingeschaltetem Licht, Fähigkeit und aktueller Zustand erneut geprüft; Wert ist Teil von Vorschau, Freigabe und Bestätigung.
- Verifikation der HA-Attribute (Helligkeit ±2 Prozentpunkte, Farbtemperatur ±75 K und passender Modus, HS ±5 Grad/Prozentpunkte). Keine Wiederholung bei Fehlern. Synthetische positive und negative Tests, isolierte HA-Negativtests. Reale Abnahme der neuen Funktionen ausstehend.
- 0.1.33 Ein-/Aus-Pilot lokal mit bestätigten HA-Zustandswechseln und Wiederherstellung technisch geprüft. Gruppen und XY-/RGB-Farbsteuerung werden getrennt entwickelt.

## 0.1.33 – Phase 5.2: abgeschirmter Licht-Einmal-Pilot

- Separater flüchtiger Admin-Pilot für genau ein registriertes direktes Shelly-Licht und eine Ein-/Aus-Aktion. Kein allgemeiner Schreibzugriff, kein Modellrouting, keine Gruppen/Wrapper oder anderen Geräte.
- Lokale Vorschau und explizite Freigabe mit Prüf-Digest; 120 Sekunden Freigabefrist, 30 Sekunden Bestätigungsfrist. Erneute Benutzer-/Registry-/Konfigurations-/Zustandsprüfung, einmaliger Serviceaufruf, HA-Zustandsverifikation, kein Retry.
- Admin-WebSockets für Vorschau, Freigabe, Status und sofortige Sperre. Keine automatische Aktivierung; reale Prüfung separat. Rückfragen mit „Abbrechen“ korrekt beantworten.

## 0.1.32 – Phase 5: historische Folgefragen und Rückfragen

- Explizite Raumklärung bei ausgewählten aktuellen Messfragen ohne Raum. Historische Folgefragen mit ausdrücklich genanntem Zeitraum und Auswertungsart oder gezielter Rückfrage nach Mittelwert, Minimum oder Maximum.
- Nach erfolgreich ausgewerteter generischer Historienabfrage kann die etablierte Auswertungsart beziehungsweise der Zeitraum übernommen werden. Keine implizite historische Auswertungsart, kein Ausweichen auf aktuelle Werte, keine Umgehung dedizierter Historienprofile.
- Flüchtiger sitzungsgebundener Kontext und erneute Freigabeprüfung unverändert; Rückfragen werden einmalig konsumiert. Unit- und isolierte HA-End-to-End-Tests; lokale Abnahme ausstehend. Keine Geräteaktionen, neuen Rechte oder Modelländerungen.

## 0.1.31 – Phase 5: erste sichere Lese-Folgefragen

- Flüchtiger, benutzer-/sitzungs-/gerätegebundener Kontext für erfolgreich aufgelöste aktuelle Raummesswerte. Begrenzte Folgefragen zu anderer Messgröße oder anderem Raum ohne Modellaufruf. 90 Sekunden, höchstens 100 Slots, keine Messwerte im neuen Kontextspeicher.
- Erneute lokale Ziel- und Berechtigungsprüfung; keine Steuerung, kein Kontexttransfer zwischen Sitzungen, keine alten Ergebnisse bei überlappenden Turns. Unvollständige nicht unterstützte Folgefragen erfordern eine vollständige neue Abfrage.
- Synthetische Unit- und HA-End-to-End-Regressionen; lokale Installation und Abnahme separat. Keine Änderung der Freigaben, des Sprachmodells oder der HA-Pipelines.

## 0.1.30 – Stabilisierung vor Phase 5

- Begrenzte zusätzliche Ganzsatzmuster für aktuelle Raumtemperatur und Luftfeuchtigkeit sowie eindeutige historische Satzstellungen, Minimum und Maximum. Keine automatische Geräte- oder Raumfreigabe.
- Explizite deutsche Wortbeugungen bei Aquarium und Arbeitsspeicher im Fachmodul-Resolver. Keine unscharfe Namenssuche; Security-Profile unverändert.
- Überlappende historische Vorlagen derselben Route verdecken keine eindeutige gültige Zeitangabe mehr. Konkurrierende gültige Resultate und andere Routen bleiben gesperrt.
- Verständliche Rückmeldungen bei uneindeutigen Messparametern und Modell-Timeouts. Regressionstests für die neuen Satzmuster und Ablehnungsgrenzen.
- Separate Nova-Testpipeline ohne bevorzugte native Intents empfohlen. Keine Aktivierung der Steuerung, Änderung der HA-Freigaben oder automatische Migration. Sensorverfügbarkeit und lokale Nachprüfung bleiben separat.

## 0.1.29 – Frigate-Routinggrenzen präzisiert

- Explizite Frigate-Komposita wie Frigate-Aufnahmen und nicht unterstützte Kamera-/Medienanfragen werden lokal abgegrenzt, statt unnötig an den allgemeinen Modellrouter weitergeleitet zu werden. Mehrere bekannte Kamerastandorte in einer nicht exakt definierten Frage werden abgelehnt.
- Synthetische Regressionstests für zusammengesetzte Begriffe, unzulässige Medienabfragen und mehrdeutige Standorte. Keine zusätzlichen Freigaben oder Geräteaktionen.

## 0.1.28 – Kompakte Frigate-Kameraprofile

- Ein lokal konfiguriertes Kameraprofil kombiniert explizite Objektklassen und Zeiträume. Die begrenzt generierten Lesevarianten verwenden unverändert die Registry-, HA-Benutzer-, Kamera-/Objekt- und HTTPS-Prüfungen. Kein Modell erzeugt Entitäten oder Parameter. Bisherige Einzelregeln bleiben kompatibel; lokale Migration separat.
- Maximal 60 gespeicherte Profile/Regeln, 240 kompilierte Varianten; kollidierende IDs und mehrdeutige Fragen werden verweigert. Nur eindeutige letzte Ereignisse/Existenzfragen, keine exakten Gesamtzahlen oder Identitäten. Kontextprüfung verwendet die tatsächlich gesendeten Legacy- bzw. Einzelmodulkataloge.

## 0.1.27 – Eigener Einstellungsdialog für Frigate

- Frigate-Zugangsdaten lassen sich getrennt von Ollama, Prompt, Regeln und Freigaben speichern. Der native Dialog zeigt gezielte Eingabefehler statt einer allgemeinen Modell-/Konfigurationsmeldung.
- Bei geänderter URL oder geändertem Benutzer bleibt die erneute Passworteingabe erforderlich. Keine Zugangsdaten in Panelantworten; keine Änderung von Gerätefreigaben, Modell oder TLS-Prüfung.

## 0.1.26 – Geschützte Frigate-Verbindung diagnostizieren

- Unterscheidet TLS-Vertrauensfehler, Verbindungsfehler, Login-/Tokenfehler, Weiterleitungen, Rollen-/Kameraabweichungen, Rate Limits und nicht erreichbare API-Endpunkte anhand fester Meldungen ohne Zugangsdaten oder rohe Antworttexte.
- Isolierte Frigate-Sitzung wird vom gemeinsamen HA-Connector getrennt statt den Connector zu schließen. Keine Änderung der TLS-Prüfung.
- Laufende Anfragen berücksichtigen auch Änderungen des Frigate-Logins in der Freigabeprüfung.

## 0.1.25 – Nativer Einstellungsdialog wieder erreichbar

- Nova bleibt als Administrator-Oberfläche in der Seitenleiste erreichbar. Das Zahnrad am Integrationseintrag öffnet wieder den nativen Home-Assistant-Einstellungsdialog statt des Nova-Panels. Dadurch kann die lokale Frigate-Anmeldung ohne Weitergabe von Zugangsdaten eingerichtet werden.
- HA-Laufzeittest sichert die getrennte Panelregistrierung ab. Keine Änderung der bestehenden Regeln, Berechtigungen oder Zugangsdaten.

## 0.1.24 – Phase 4: Geschützter Frigate-Zugriff und Messwertgrenzen

- Fachmodul-Ereignisse benötigen HTTPS mit gültigem Zertifikat, einen dedizierten Frigate-Lesebenutzer und erfolgreiche Prüfung der entfernten Benutzerrolle und Kamerafreigabe. Login in separater HTTP-Session, keine Weiterleitungen, kein TLS-Bypass, kein ungeschützter Port 5000. Zugangsdaten nur im nativen lokalen HA-Dialog; nicht im Nova-Panel, Prompt oder Diagnoseexport. Kein automatischer Wechsel zu anonymer API.
- Ausgeschaltete Leuchten melden explizit fehlende aktive Helligkeit, auch wenn ein alter Einstellwert vorhanden ist. Fehlende bzw. unplausible Attribute werden nicht als Messwerte ausgegeben.
- Volumeneinheiten L, mL und m³ für explizite numerische Qualitätsprofile. Keine Vermischung mit Energie- oder Durchflusseinheiten.
- Vollständige lokale Referenz-Routingprüfung auf 0.1.23: 100/100, 33 Fachprofile praktisch geprüft (32 gültige Datenantworten, eine korrekt nicht verfügbare Helligkeit). Installation und Abnahme von 0.1.24 sowie Frigate-Anmeldung stehen getrennt aus.

## 0.1.23 – Phase 4: Fachmodul- und Historienrouting

- Exakte lokale Fachmodulfragen haben Vorrang vor unspezifischen historischen Mustern. Fachbezogene Historien bleiben separat möglich; Testlabor und reale Konversation nutzen dieselbe Auswahl. Keine Ausweichroute bei verweigerten oder mehrdeutigen Modulzielen.
- Optionale explizite deutsche Zustandsbezeichnungen für skalare Modulquellen (z. B. Person erkannt statt allgemeine Bewegung). Keine Ausführung oder Modellinterpretation der Bezeichnungen.
- Modul-Kalenderantworten lokalisieren Startzeiten und kennzeichnen ganztägige oder unbekannte Zeiten. Rollierende 24-Stunden-/7-Tage-Abfragen verwenden tatsächliche UTC-Zeitspannen.

## 0.1.22 – Phase 4: Fachliche Zeit- und Qualitätsprüfung

- COP als eigenständige Qualitätseinheit; lokale, zeitzonenbewusste Darstellung von Zeitstempeln (z. B. Ladeplan). Zukünftige HA-Empfangszeitstempel nicht als frisch akzeptieren; verständliche Fehler bei veralteten/fehlenden Quellen.
- Feste Zeiträume bei eindeutig erkannten Modul-Begriffsgruppen zulassen, widersprüchliche Zeitangaben verweigern.
- Frigate-Metadatenfreigabe als expliziter Kamera-/Objektklassenentwurf im Admin-Panel; mehrere einzeln benannte Klassen, keine Wildcards. Falsch zugeordnete oder ungültige Ereignisdaten nicht als leeren Zeitraum ausgeben; keine Bild-, Identitäts- oder Steuerdaten.

## 0.1.21 – Phase 4: Fachliche Lesegrenzen und Frigate-Metadaten

- Deutsche Zustandsausgabe für bekannte Zustände, HA-Zeitstempel und Aktualitätsprüfung auch bei unverändert gemeldeten Modulwerten; EUR als eigene Dimension, keine Umrechnung in Strompreise.
- Zusätzliche skalare Quellen im Admin-Editor sichtbar. Keine automatische Entitätsfreigabe.
- Zeitlich mehrdeutige skalare Modulfragen werden nicht mit aktuellen Werten beantwortet; feste Zeiträume bei Kalender, Wetter und Frigate erfordern exakte Phrasen, getrennte Historienauflösung bleibt erhalten.
- Frigate ausschließlich Metadaten einer explizit freigegebenen Kamera und Objektklasse mit exakt passendem Katalog-Guard. Keine Bilder, Kennzeichen, Gesichter oder Steuerung. Berechtigung nach HTTP-Abruf erneut prüfen. Lokale Einrichtung und Abnahme offen.

## 0.1.20 – Phase 4: Lesemodule (erstes Entwicklungspaket)

- Optionale lokale Modulzuordnung und explizite Begriffsgruppen pro Leseregel. Exakte Phrasen bleiben deterministisch; bei semantischen Modulfragen erhält das Modell höchstens eine lokal ausgewählte Regel. Mehrdeutige oder verweigerte Modulziele führen nicht auf den Legacy-Katalog zurück.
- Modulregeln benötigen einen aktiven Lesekatalog und die vorhandene Identitäts-, Gruppen-, Benutzer- und Qualitätsprüfung. Zusätzliche skalare HA-Domänen nur für Modulregeln; keine neuen Dienste, Steueroperationen oder automatischen Freigaben.
- Filter und Modulzuordnung im Intent-Editor, synthetische Regressionstests und Abnahmeplan. Bestehende Regeln ohne Modul bleiben kompatibel; lokale Modulkonfiguration und Vor-Ort-Abnahme ausstehend.

## 0.1.19 – Phase 3: Raumklima und Sprachvarianten

- Atmosphärischer Luftdruck und technischer Druck werden anhand der tatsächlichen HA Device Class getrennt; technische Druckabfragen benötigen eine Geräteangabe. Geprüfte Einheiten auch für Recorder-Statistiken.
- Primäre Raumquellen einschließlich explizit gebundener Sensorgruppen; kein automatischer Ersatz bei fehlender oder veränderter Primärquelle. Optional strikt nur explizite primäre Raumklimaquellen, ohne neue Entitätsrechte.
- Weitere aktuelle und historische Satzvarianten. Bestehende Einzelquellen-Qualitätsprofile bleiben bei dynamischen Anfragen wirksam.
- Keine neue Gerätesteuerung. Individuelle Raumzuordnung und lokale Abnahme bleiben außerhalb des öffentlichen Repositorys.

## 0.1.18 – Phase 3: Gruppenmigration korrigieren

- Explizit freigegebene native Sensor- und Binärsensorgruppen sowie Lightener-Lichtgruppen werden mit überprüfter flacher Mitgliedschaft als Leseziele unterstützt. Gruppenmitglieder erhalten keine Einzelrechte.
- Die Registry- und Gruppenprüfung bestehender Leserouten erfolgt bereits vor der Katalogaktivierung; Migrationsblocker erscheinen in der Vorschau.
- Kein neuer Schreibzugriff und keine automatische Freigabe.

## 0.1.17 – Phase 3: dynamische Lese-Architektur und lokaler Freigabekatalog (Teststand)

- Private, inaktive Katalogentwürfe mit Registry-Vorschlägen, Einzelrechten, Vorschau, Import/Export und Revisionsschutz.
- Eindeutige dynamische Raum-, Etagen-, Geräte- und Messartauflösung für aktuelle Temperatur, Luftfeuchtigkeit, Luftdruck und Batteriestand; explizite primäre Raumsensoren. Begrenzte semantische Klassifizierung ohne freie Modell-IDs.
- Historische parametrische Mittelwert-, Minimum- und Maximum-Abfragen mit geprüften Zeiträumen und vorhandener Recorder-Qualitätspolitik.
- Explizite Lesekatalog-Aktivierung mit Migrationsprüfung, Identitätsbindung, Gruppenprüfung, direktem Entzug und vollständiger Sperre. Keine automatische Aktivierung, keine neuen Serviceoperationen.
- Bestehende Regeln ohne aktiven Katalog unverändert. Neue Modul- und Steuerfunktionen sowie Vor-Ort-Abnahme bleiben gesonderte Schritte.

## 0.1.16 – Phase 2: optionale PV-Nullannahme

- Explizit konfigurierbare `pv_missing_zero`-Option für nichtnegative Leistungsprofile. Gültige Messwerte und fachlich konfigurierte Ersatzquellen haben immer Vorrang.
- Bei fehlender gültiger PV-Leistung wird nur nach administrativer Aktivierung 0 W angenommen, auch tagsüber. Keine Behauptung einer gemessenen Null; Diagnose und Antwort kennzeichnen die Annahme.
- Für Leistungsbilanzen ausschließlich auf dem Erzeugungsoperand zulässig; Netzbezug/Einspeisung bleiben unverändert geprüft. Historische Energieauswertungen werden nicht verändert oder mit Null aufgefüllt.
- Standard deaktiviert; keine automatische Entitätsfreigabe. Lokale Aktivierung nach Installation.

## 0.1.15 – Phase 2: flexible Historie und vollständigerer Qualitätsstatus

- Administratorgeprüfte historische Begriffsgruppen, variable Wortreihenfolge, gesprochene kleine Zahlen, Monatsnamen, Kalenderjahre und explizite Uhrzeitbereiche.
- Historische Zeiträume bis 1.830 Tage mit 90-Tage-Teilabfragen, korrekter Zeitgewichtung und lückenbewussten Summen.
- Mehrdeutige lokale Uhrzeiten und nicht eindeutig zugelassene historische Messgrößen ablehnen.
- Historische Statistikabdeckung und fehlende Stunden im lokalen Diagnoseprotokoll; aktuelle Prüfung aller zugelassenen Qualitätsprofile auf Knopfdruck, ohne Modell oder Geräteaktionen.
- Optionale strikte Konfliktbehandlung und Gültigkeit des Quellenstatus; pro Quelle Alter und Grenze sichtbar.
- Keine automatische PV-Nullannahme, keine neuen Entitäten und keine Steuerrechte. Vor-Ort-Abnahme bleibt erforderlich.

## 0.1.14 – Phase 2: historische Sprachabfragen und robuste Lesequellen

- Explizite historische Fragevorlagen für bestehende freigegebene Lese-Intents, deterministische Kalenderzeiträume und gemeinsamer Recorder-Zugriff mit Rechteprüfung.
- Ungültige und mehrdeutige Zeiträume ablehnen; Teilwerte mit Statistikabdeckung kennzeichnen.
- Registrierte, vorübergehend fehlende Lesequellen im Regel-Editor zulassen; unbekannte, deaktivierte und fehlende Steuerquellen weiterhin ablehnen.
- Konkretere Meldungen zu fehlenden, veralteten und zeitlich nicht vergleichbaren Messwerten.
- Gezielte Tests für Kalendergrenzen, DST, historische Modellumgehung und Quellenvalidierung. Keine neuen Entitätsfreigaben.

## 0.1.13 – Phase 2: Quellenherkunft und Energiebilanzen

- Tatsächlicher Messzeitpunkt getrennt vom HA-Zeitstempel und optionalem Empfangszeitpunkt, explizite Gültigkeitsprüfung von Quellen.
- Qualitätsprofile je Bilanzoperand, Einheiten- und Zeitabgleich, keine stillen Nullwerte.
- Historische Energiequellen explizit pro Regel zuordnen; Verbrauchsbilanz nur über gemeinsame gültige Recorder-Stunden.
- Lokale Diagnose und Rechteprüfung einschließlich aller zusätzlich konfigurierten Lesequellen.
- Keine automatische Entitätsfreigabe oder neue Geräteaktionen. Historische Sprachabfragen und lokale Abnahme bleiben offen.

## 0.1.12 – Phase 2: erste Datenschicht und historische Vorschau

- Opt-in-Qualitätsprofile für einzelne numerische Lese-Intents: freigegebene Quellen, individuelle Aktualität, dimensionssichere Konvertierung, Grenzen, Konflikt- und Fallback-Hinweise.
- Berechtigungsprüfung aller konfigurierten Quellen; lokale Quellenstatusdiagnose, keine automatischen Entitätsfreigaben.
- Admin-Vorschau bereits freigegebener Recorder-Statistiken mit explizitem Zeitraum, Stundenabdeckung, fehlenden Randintervallen und reset-normalisierten Energiesummen.
- Tests für Ausfall, Einheiten, Zeitstempel, Datenlücken und Sommerzeit. Vor-Ort-Abnahme, Bilanz-Fallbacks, vollständige Datenquellenanalyse und weitere Historienfunktionen bleiben offen.

## 0.1.11 – Sicherheitskorrektur und versionierte Releases

- Zusätzliche konservative Sperre für umgangssprachliche deutsche Stellbefehle und höflich formulierte Steueranfragen im Lernvorschlag, Schnellpfad und Lese-Cache.
- Keine Erweiterung der Schreibberechtigungen oder der bisherigen Befehlsfreigabe.
- Regressionstests für die neu erkannten Formulierungen.
- GitHub-Releases nach erfolgreicher CI auf main; Release-Tag entspricht der Manifest-Version, Versionshinweise stammen aus dem Changelog.

## 0.1.10 – Phase 3: kontrollierte Lernvorschläge und Prompt-Verwaltung

- Manuell bestätigte Lesephrase aus einer expliziten Diagnosekorrektur als geprüfter Schnellpfad-Alias-Entwurf; keine automatische Übernahme.
- Lokaler Regressionstestfall-Export und Konfliktprüfung beim Speichern des Regelentwurfs.
- Archivierung, Wiederherstellung und Schutz von Backup-Revisionen; endgültige Löschung ausschließlich archivierter, ungeschützter, inaktiver Revisionen mit ID-Bestätigung.
- Unveränderte fortlaufende Revisionsnummern durch Platzhalter; kein automatischer Eingriff in bestehende Bibliotheken oder Gerätesteuerung.
- Regressionstests für Vorschläge, Duplikate, veraltete Regelstände und die Bibliotheksverwaltung.

## 0.1.9 – Phase 3: differenzierte Diagnose und Feedback

- Technische Verarbeitungsergebnisse getrennt von manueller semantischer Bewertung; keine rückwirkende Annahme der Korrektheit.
- Admin-only lokale Bewertung neuer Diagnoseeinträge mit optionaler erwarteter Lese-Intent-ID; keine selbsttätigen Regeländerungen.
- Kategorien und Bewertungen in der mobilen Diagnose, aggregierte Zähler in HA-Diagnose, bestehende Aufbewahrung und Löschung unverändert.
- Erste Grundlage für später kontrolliert übernommene Alias- und Regressionstestvorschläge.

## 0.1.8 – Phase 2: Latenz und flüchtiger Intent-Cache

- Begrenzter RAM-Cache für einzelne kontextfreie Lesezuordnungen; Schlüssel umfasst freigegebenen Regelbestand, Prompt und Modell, keine Sensorwerte.
- Optionale separate Schnellpfad-Aliasse ohne Vergrößerung des Modellkatalogs; Altregeln bleiben kompatibel.
- Isolierte wiederholte Simulationen, getrennte lokale Laufzeitmessungen und p50/p95 je Verarbeitungspfad.
- Regressionstests für Ablauf, Kapazität, Berechtigungswechsel, Profilwechsel, Mehrdeutigkeit und Schreibbefehle. Reale Modell- und Sprachpipeline-Abnahme bleibt erforderlich.

## 0.1.7 – lokale Prompt-Bibliothek

- Eigener mobiler Tab für Prompt-Profile, unveränderliche Revisionen, Duplizieren, JSON-Import und -Export mit SHA-256-Prüfung.
- Admin-only WebSocket-Schnittstellen für Profilverwaltung, Simulation und explizite Aktivierung ohne HA-Neustart; integrierte Profile bleiben unverändert.
- Testergebnisse tragen die Profilreferenz und den SHA-256-Fingerabdruck; keine automatische Aktivierung nach Speicherung oder Import.
- Konfliktschutz, lokale Speicherung in HA-Config-Entry-Optionen, Rückkehr zu früheren Revisionen. Keine Änderung der Rechte- und Ausführungsvalidierung.

## 0.1.6 – schrittweise Qwen-Optimierung

- Zwei neue optionale Profile: `qwen_v2` (explizite JSON-Fallbacks) und `qwen_v2_scope` (zusätzlich begrenzter Anfrageumfang und Zeitbezug). Referenz und deutscher v1-Prompt bleiben unverändert.
- Reale Erstbenchmark-Ergebnisse dokumentiert: 84/100 Referenz, 56/100 v1; kein Profilwechsel.
- Testlabor zeigt sichere Fehlerunterkategorien bei ungültigen Modellantworten und nutzt beim Aufwärmen einen hinterlegten Lese-Intent, sofern vorhanden.
- Lokaler Benchmark mit gezielter Profilauswahl. Neue Kandidaten erst nach echter Abnahme aktivieren.

## 0.1.5 – Qwen-Prompt-Vergleich

- Versioniertes deutsches Qwen-Testprofil `qwen_de_v1`; Referenz `legacy` bleibt Standard bis zur realen Abnahme.
- Vergleich zweier Prompt-Profile beim selben Modell, bis zu 100 Testfragen, getrennte Ergebnisse und Export.
- Mehrdeutige identische Lese-Aliase führen zur Rückfrage; Wissensschutz wird auch im Testlabor angewendet.
- Deutscher Entwicklungsfahrplan und reproduzierbare synthetische Benchmark-Suite.

## 0.1.4 – frontend cache compatibility

- Register the panel JavaScript at a versioned URL derived from the integration manifest, so updates cannot reuse a stale frontend module URL.
- Verify delivery of the versioned panel resource in the isolated Home Assistant end-to-end test.

## 0.1.3 – mobile administration

- Responsive four-tab interface: overview, intents, test lab and diagnostics.
- Compact status cards, searchable collapsed rules, grouped advanced settings and sticky save action.
- Warm-up excluded from normal comparative benchmarks; cold mode remains explicit. Failed warm-up skips the affected model.

## 0.1.2 – routing efficiency and benchmark diagnostics

- Compact intent catalog and shorter classification prompt; unique exact read aliases bypass the model in ordinary use (benchmark still forces inference).
- Reject unrelated read/knowledge plans for clear imperative commands.
- Optional cold-start comparison, Ollama timing metrics, distinct timeout/invalid output/connection errors, loaded-model VRAM view. Alternate benchmark models default to 60-second residency; normal model settings unchanged.

## 0.1.1 – registry alias compatibility

- Fix administration panel on real Home Assistant registries containing computed-name alias sentinels; include only explicit non-empty string aliases.
- Regression test for mixed alias types and missing aliases.

## 0.1.0 – first installable test version

- Local Ollama semantic routing, separate knowledge model and deterministic reads.
- Native model discovery, settings, explicit rules, supported household modules.
- Permission checks, session-bound one-shot control confirmations and verified optional routines.
- Admin panel with rule import/export, simulation, model comparison and bounded private diagnostics.
- Optional Frigate metadata queries and trusted knowledge-only HA agent.
- HA runtime, virtual-light end-to-end, mobile browser and custom-repository validation.

Commissioning and real model/voice/physical device testing remain required. See the acceptance matrix for scope boundaries.
