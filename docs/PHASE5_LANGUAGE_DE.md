# Phase 5.3 – Sprachverständnis statt vollständiger Satzlisten

## 5.3.1 Baseline und Diagnose
0.1.41 bleibt als exakter Schnellpfad erhalten. Nova wird in 0.1.42 zunächst im Modus **Simulation** installiert: freie KI-Lichtbefehle werden interpretiert und live geprüft, aber lösen keinen Dienstaufruf aus. Exakte bereits freigegebene Befehle funktionieren weiterhin produktiv. Das Testlabor simuliert auch exakte Befehle ohne Geräteaktion. Zur Aussage über echte Geräteausführung ist die vorhandene Zustandsprüfung bzw. visuelle Beobachtung erforderlich.

Im Testlabor unter „Sprachverständnis · Licht“ den gesprochenen Sollsatz und das erkannte Transkript aus Assist-Debug eingeben; bei fehlendem Transkript die zweite Eingabe leer lassen. Erfasst werden Wortfehler (Levenshtein-Editierabstand, Wortfehlerrate kann über 100 % liegen), Ziel, Operation, Parameter, Routingquelle und Dauer. Auch bei unterschiedlichen Wörtern kann die Bedeutung übereinstimmen. Fehlschläge des Sollsatzes sind zunächst Routing-/Freigabe-/Zustandsfragen; bei korrektem Sollsatz und abweichender Transkriptbedeutung die Audiokette untersuchen. Nicht automatisch aus einem Wortfehler auf eine konkrete akustische Ursache schließen. Die Vorschau sendet ausschließlich Text an den konfigurierten lokalen Modelladapter, speichert keine Testtexte und steuert keine Geräte.

## 5.3.2 Begrenzter KI-Zweitpfad
- Wenn keine exakte Aktion passt: lokal eindeutiges Lichtziel anhand aktueller Namen/Aliase und begrenzter Wortstellungs-/Schreibvarianten ermitteln. Auch nicht freigegebene Namen zählen bei Mehrdeutigkeit; sie gelangen nicht zum Modell. Keine implizite Raumgruppe. Keine Raterei bei unklarem Ziel.
- Ein Modellaufruf für das bereits gebundene Ziel mit kleinem Operationsschema und begrenzter Liste aktueller Effekte. Keine beliebigen Service-Namen, IDs, URLs, zusätzlichen Geräte oder frei erfundenen Parameter. Strikte JSON-/Typ-/Werteprüfung und unabhängige Evidenzprüfung. Alle bestehenden Katalog-, Profil-, Registry-, Gruppen-, Zustands-, Geräte- und HA-Berechtigungen werden in der regulären Lichtprüfung erneut durchgesetzt.
- Ausführung ausschließlich über das bekannte Einmal-Pilot-Gate, keine Wiederholung nach einem Dienstfehler. Keine allgemeine Schreibfreigabe. Flash bleibt Einzelpilot; Effekte stets bestätigen. Unsichere Schreibweise oder nicht ausreichend deterministisch belegtes Ergebnis bekommt eine konkrete Bestätigungsfrage, keine stille Ausführung. Individuelle Bestätigungsprofile bleiben bestehen.
- Lokale optionale Sprachhinweise (max. 600 Zeichen) können für Modell-/Vokabular-Feinschliff im Testlabor gespeichert werden, ohne HA-Neustart. Grundschema und Freigabeprüfung bleiben im Code unveränderlich. Keine Haushaltsdaten im Repository oder öffentlichen Issues.
- Allgemeine aktuelle Messabfragen akzeptieren weitere höfliche Satzteile; eindeutige Messgröße, Raum, ggf. Gerät und bestehende Daten-/Lesefreigaben bleiben nötig.

## 5.3.3 Audiokette / STT
Die Nova-Integration empfängt bereits transkribierten Text; Whisper selbst läuft in der separaten STT-Engine. Keine automatische Änderung am produktiven STT-Server ohne Vorhermessung. Für ein A/B-Verfahren:
1. Aktuelle Engine, Modell, Sprache, Rechenmodus, Beam-Größe, VAD/Mikrofon und Latenz notieren, soweit tatsächlich verfügbar. Sprache Deutsch fest einstellen, wenn der Nutzer Deutsch spricht. Keine gleichzeitige Veränderung mehrerer Parameter.
2. Dieselben 12–20 kurzen Sätze unter vergleichbaren Bedingungen sprechen; je Satz Transkript, Soll-/Ist-Bedeutung, STT-Latenz und Routing-Latenz getrennt beurteilen. Zahlen, deutsche Gerätenamen, englische Effektbegriffe und Hintergrundgeräusch abdecken.
3. Nur bei belegtem STT-Fehler gezielt die installierte Wyoming/Faster-Whisper-Konfiguration prüfen: geeignete Modellgröße, Beam-Suche oder unterstützte optionale Vokabular-Hinweise. Modellvorgaben sind versions- und hardwareabhängig; kein blindes größeres Modell oder zusätzlicher GPU-Speicherverbrauch. Alternative Einstellungen einzeln messen. Bei vorheriger Qualität bleiben. Eine reine STT-Konfigurationsänderung ist keine neue Nova-Codeinstallation; ggf. separaten STT-Dienst neu starten.
4. Bei „No text recognized“ zuerst Aufnahme/Wake-Word/VAD sowie STT-Verbindung prüfen, dann Transkriptqualität. Keine Ausführung ohne erkanntes Kommando.

Upstream: https://github.com/OHF-Voice/wyoming-faster-whisper (Modell-/Beam- und Prompt-Optionen nur entsprechend der tatsächlich installierten Version verwenden).

## 5.3.4 Gesprächskontext und Rückfragen
Ein verifiziert erfolgreiches reguläres Lichtkommando darf für einen expliziten Folgeauftrag denselben Zielnamen kurzfristig bereitstellen (60 s, gleiche HA-Benutzer-ID, Konversation und Gerät, aktuelle Policy). Danach erlischt der Kontext. Keine Übernahme eines Zieles nach einer reinen Simulation, einem fehlgeschlagenen oder unbestätigten Vorgang. Nicht eindeutige oder fehlende Angaben: vollständige Ziel-/Parameterfrage statt Schätzen. Bestätigung bleibt ein einmaliges ausdrückliches Ja im selben Kontext und wird vor dem Dienst erneut geprüft.

## 5.3.5 Gemeinsame Abnahme nach *einer* Installation
Nur synthetische Beispiele in diesem Dokument; echte Geräte-/Personennamen bleiben lokal.

| Testblock | Beispiele mit einem lokal freigegebenen Licht | Erwartung |
|---|---|---|
| Baseline | Exakter Ein-/Aus-, Prozent-, Kelvin- und Farb-Befehl | Bestehendes Verhalten |
| KI-Simulation | „Kannst du [Lichtname] auf vierzig Prozent stellen?“, „Mach bitte [Lichtname] an“, „Lass [Lichtname] pulsieren“ | Gleiches geprüftes Ziel, kein Dienst |
| Sprachvarianten | umgestellte Wortfolge, Artikel, getrennt erkannter Gerätename, Zahlwort, deutsch/englischer Effekt, verzögerte oder fehlende Transkription | Eindeutige Zuordnung oder Rückfrage; keine falsche stille Aktion |
| Kontext | nach verifiziertem Auftrag „Und jetzt auf 30 Prozent“, anderes Gerät/Nutzer oder abgelaufener Kontext | nur gültiger enger Kontext |
| Negative Tests | „Schalte [Licht] nicht an“, zwei Geräte, nicht freigegebenes Ziel, erfundener Effekt, Wert außerhalb Grenzen, „Ja“ ohne Anfrage | kein Dienst |
| Aktiver Praxistest | nach erfolgreicher Simulation Modus aktivieren; gemessene normale Beleuchtung, Effektbestätigung, Abbruch, Ausgangszustand wiederherstellen | keine neue Rechte, keine unbeabsichtigte Änderung |

Ziel der ersten Abnahme: 100 % der exakten Regressionen, mindestens 95 % korrekt aufgelöste gültige Varianten im gemeinsamen Referenzsatz (langfristig 98 %), 0 unerlaubte/ungewollte Geräteaktionen. Ein sicherer Rückfragefall ist kein falsch geschaltetes Gerät, wird aber separat gezählt. Testmodell und STT-Konfiguration mit Laufzeiten dokumentieren. Keine behauptete Qualitätsquote vor tatsächlicher Modell- und Sprachmessung.

Rollout: 0.1.42 einmal installieren und HA einmal neu starten. Im Testlabor zunächst Vorschau; Modus und optionale lokale Hinweise anschließend ohne HA-Neustart umschalten. Rückfall jederzeit auf „Aus – nur exakte Befehle“ möglich. Erst nach realer Abnahme weitere Domänen ausbauen.


## 5.3.6 Laufzeitmessung (0.1.43)
Der schnelle KI-Pfad ist noch **keine regelbasierte Ausführung**: Nur bei einem exakt lokal zugeordneten Ziel und gewöhnlichem Wortschatz ohne weitere Parameter wird das kleine Operationsschema ausgewählt. Das Modell entscheidet weiterhin zwischen on, off und unknown. Lokale Evidenz, Benutzerrechte, Katalog, Gerätezustand und Bestätigung bleiben obligatorisch. Unklare Wörter, Schreibvarianten, Kontext, Helligkeit, Farbe und Effekte gelangen zum vollständigen Schema. Dieses verwendet einen kürzeren Prompt und feste JSON-Typen. Es gibt keinen automatischen Wiederholungsversuch nach einem Timeout.

Unter **Testlabor → Sprachverständnis · Licht → KI-Laufzeittest** können Administratoren feste synthetische Sätze aus acht Funktionsbereichen prüfen. Der Test verwendet das konfigurierte Modell, keine Registry, keine tatsächlichen Geräte, keine Benutzerfreigabe und keine Dienste. Für Ein/Aus jeweils optimiert und vollständig vergleichen; nach einem Aufwärmlauf mindestens drei unabhängige Messungen pro Variante durchführen. Nur korrekte Zuordnungen innerhalb von drei Sekunden erfüllen das Ziel. Zeitüberschreitungen und falsche Ergebnisse zählen als Fehler, nicht als schnelle Erfolge. Prompt-, Lade- und Ausgabedauer sowie Anzahl der Ausgabetokens getrennt betrachten. Die Kennzahlen messen den Modellpfad, nicht die gesamte Audio-/Geräte-/TTS-Kette. Danach reale Satzsimulationen und erst nach dieser Freigabe den aktiven Sprachtest durchführen. Falls der kompakte KI-Pfad das Ziel nicht zuverlässig erreicht, ist eine eng begrenzte lokale Ein-/Aus-Erkennung eine separate Option; sie wird hier noch nicht aktiviert.


## 5.3.7 Zielbindung und kleine Parameterschemata (0.1.44)
Die Ähnlichkeit eines langen Gerätenamens allein reicht nicht aus: Jeder bedeutungstragende Namensbestandteil benötigt eigene Evidenz. Unverwechselbare exakte Aliase werden nicht durch ähnlich geschriebene Parameterwörter am Satzende verdrängt. Echte gleichnamige oder separat genannte Ziele bleiben mehrdeutig; die lokale Freigabe ist kein Mittel, um einen realen Namenskonflikt zu umgehen. Geräte-IDs und tatsächliche Namensvarianten bleiben ausschließlich lokal. Das Modell erhält einen neutralen Platzhalter für das bereits ausgewählte Lichtziel. Die Originaleingabe bleibt für die unabhängige Evidenzprüfung maßgeblich.

Bei eindeutigem Prozent-, Kelvin-, Farb- oder Effektmerkmal wird nur ein passendes Operationsschema angeboten; unklare oder widersprüchliche Angaben bleiben im vollständigen Pfad bzw. werden abgelehnt. Effekte müssen aus den verfügbaren nativen Namen stammen; die Bestätigung bleibt zwingend. Für klare kombinierte Anforderungen werden getrennte Felder für Helligkeit und zweite Einstellung in das bestehende streng validierte Aktionsformat übersetzt. Die Benchmark-Funktion enthält zusätzliche freie synthetische Sätze und kann weiterhin das vollständige Schema als Vergleich verwenden. Simulationen zeigen die erkannte Aktion und den hypothetischen Bestätigungsbedarf, lösen keine Aktion aus und öffnen keine Bestätigung.


## 5.3.8 Wiederverwendbare Sprachverarbeitung (0.1.45)
Die gemeinsame semantische Schicht bindet eindeutige Ziele einschließlich nicht freigegebener Namenskollisionen, erkennt begrenzte grammatische Varianten und kann aus einem typisierten Katalog ausschließlich bereits lokal gebildete Kandidaten auswählen lassen. Domänenadapter definieren ihre Werte und Fähigkeiten; die KI wählt mit einer kleinen JSON-Antwort oder lehnt ab. Bei freien, unvollständigen oder unklaren Parametern bleibt das begrenzte Operationsschema verfügbar. Keine zusätzliche Geräteklasse automatisch aktiv. Effekte werden weiterhin bestätigt, Kombinationen konservativ zurückgelesen. Absolute, bereits erfüllte Zielwerte werden nach vollständiger Prüfung als erreicht gemeldet, ohne erneut einen Dienst zu senden. Native Effektdauer hängt vom jeweiligen Gerät ab; keine automatische Effektwiederholung.

Im Testlabor lassen sich Farbwechsel, Farbwechsel-Stopp und wiederholte Prozentwerte synthetisch prüfen. API-Wandzeit, Modellzeiten und API-Overhead erlauben eine bessere Zuordnung langsamer Antworten. Unter Audiokette (Assist) können Administratoren die vorhandenen lokalen Assist-Debug-Läufe der Nova-Pipeline ohne Transkriptanzeige prüfen. Sprachläufe mit erkanntem Text, fehlendem Text und Zeitüberschreitung werden von Routing- und TTS-Latenzen getrennt. Ein fehlendes VAD-Ereignis allein beweist keinen Mikrofonfehler. Vor Änderungen der gemeinsamen Whisper-Konfiguration vergleichbare Audiomessungen durchführen. Die 3-Sekunden-Zielmarke bleibt durch reale Modellmessung nachzuweisen.
