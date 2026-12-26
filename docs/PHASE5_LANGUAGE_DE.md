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

## 5.3.9 Sprachbasis als gebündeltes Update (0.1.46)

Die gemeinsame Zahlenschicht normalisiert ausschließlich eindeutig gruppierte Zahlen (z. B. „3.000 Kelvin“) und gültige getrennte Zahlwortkomposita unmittelbar vor den vom Domänenadapter angegebenen Einheiten. Der KI-Pfad entscheidet nach wie vor, was gemeint ist. Die unabhängige Evidenzprüfung vergleicht jeden genannten Wert, Einheit, Richtung und Übergang mit dem Modellvorschlag. Sie erzeugt keinen Serviceaufruf. Werte außerhalb der freigegebenen Gerätefähigkeiten, Widersprüche, Dezimalwerte und nicht verbrauchte explizite Parameter werden nicht stillschweigend umgesetzt. Einfacher Text mit einem weiteren anaphorischen Einstellungsauftrag kann als ein zusammengehöriger Plan verarbeitet werden, nicht als Sequenz oder zweites Gerät. Kombinationen, RGB-Kanäle, Weißlicht-Vorgaben und Übergänge bleiben konservativ bestätigungspflichtig. Weißlicht-Vorgaben sind 2700, 4000 und 6000 K; wenn die Leuchte diese Temperatur nicht unterstützt, wird abgelehnt statt angepasst.

Das Testlabor hat 36 synthetische Fälle, einschließlich 8 negativer Kontrollfälle. „Alle Licht-Testfälle prüfen“ führt sie nacheinander aus; Abbruch stoppt nach der laufenden Anfrage. Ohne Zugriff auf echte Leuchten. Ein Zeitüberschreitungsfehler erfüllt weder die Genauigkeits- noch die Ablehnungsanforderung. Die 3-Sekunden-Quote gilt für alle tatsächlich geprüften gültigen Befehle; p50 und p95 betreffen nur korrekt zugeordnete gültige Fälle. Browser-Neuladen bzw. Tabwechsel beendet weitere Tests nach der laufenden Anfrage. Vergleich mit dem vollständigen Schema ist weiterhin möglich.

Audioketten-Diagnose: p50/p95 je Stufe für vorhandene gültige Start-/Endereignisse, jeweils mit Stichprobenumfang; nicht lesbare Traces separat. Fehlende Ereignisse werden nicht als 0 Sekunden gezählt. VAD-Latenz ist die Zeit vom STT-Start bis zum VAD-Start, nicht die gesamte Aufnahme. Gesamtlaufzeit nur bei vorhandenem Run-Start und Run-End. Keine Audios, Transkripte oder privaten Gerätenamen in diesem Testkatalog. Kein Wechsel der produktiven Whisper-Konfiguration vor der vergleichbaren Audiomessung.

Nach einmaliger Installation und Neustart: zunächst Testlabor-Suite, anschließend 4–6 repräsentative reale Sätze (insbesondere gruppierte Kelvinzahl, zweiteilige Kombination, Übergang, Effekt/Bestätigung, Kontext und sichere Ablehnung). Anschließend Audiokette separat messen. Native Effektdauer unverändert.

## 5.4 Audiokette und allgemeine Sprachinteraktion (0.1.47)

### 5.4.1 Domänenübergreifende Sprachbasis
Die neue gemeinsame Gesprächsrahmen-Schicht entfernt nur begrenzte Gesprächspartikeln an den Rändern einer Äußerung. Zahlen, Einheiten, Verneinungen und bedeutungstragende Wörter bleiben bestehen. Die Adapter prüfen weiterhin lokal gebundene Ziele und getypte Parameter; der Modellpfad interpretiert semantische Messwertanfragen und Lichtvorschläge, nicht beliebige Dienste. Bereits verifizierte, eng gebundene Lese-Folgefragen können ohne erneuten Modellaufruf fortgesetzt werden. Keine Übernahme eines Zieles über Nutzer-, Geräte-, Sitzungs- oder Freigabegrenzen hinweg. Die vorhandenen Fristen und einmaligen Bestätigungen sind unverändert. „Ja. Ja!“ ist nur eine eindeutige kurze Bestätigung, „Ja, nein“ und zusätzliche Handlungsaufträge werden nicht akzeptiert. Eine Frage mit Fragezeichen zählt nicht als Bestätigung.

Die gemeinsame Ganzzahlverarbeitung wird auch für zulässige Zeiträume genutzt (z. B. „in den letzten vier und zwanzig Stunden“). Halbe Einheiten werden nicht als 50 interpretiert. Keine automatische Schätzung oder Einheitenumrechnung. Die bisherigen Zeit- und Freigabegrenzen gelten weiter.

Im Testlabor 14 zusätzliche feste, synthetische Sprachfälle (9 gültige und 5 negative) sequenziell ausführen: freie Messwertfragen, Themen-/Raumfortsetzung, Historie, Prozent-Ellipse, klare Bestätigung, Mehrdeutigkeit und Negation. Fünf gültige Fälle prüfen das konfigurierte Modell, die übrigen die lokale Grammatik und Schutzlogik. Eine korrekte lokale Ablehnung ist kein KI-Laufzeitbeweis. Alle 36 bisherigen Lichtfälle wiederholen. Keine echten Entitäten, Dienstaufrufe, private Beispielnamen oder Persistenz in diesen Tests.

### 5.4.2 Vergleichbare STT-Messung statt blindem Modellwechsel
Die vorhandene Audioketten-Diagnose zählt unvollständige Läufe, fehlenden Text, Timeout und sonstige Fehler getrennt. STT-Start bis STT-Ende umfasst auch Aufnahmezeit. Bei vorhandenen VAD-Ereignissen zusätzlich Sprechbeginn/-ende und Zeit von Sprechende bis STT-Ende getrennt ausweisen. TTS-Ereigniszeit ist kein Nachweis der Wiedergabedauer. Fehlende Ereignisse niemals als Nullzeit ausgeben. Nur aggregierte Stichprobenumfänge, p50 und p95; keine Audio- oder Transkriptspeicherung.

A/B-Test im Testlabor:
1. Sechs bereits funktionierende, harmlose **Leseanfragen** auswählen (Messwert, Energie, Wetter, Kalender, Zahlen). Dieselben Sätze unter denselben Mikrofon-/Umgebungsbedingungen in beiden Reihen sprechen. Keine zusätzlichen Assist-Läufe dazwischen; HA-Trace-Puffer umfasst nur eine begrenzte Anzahl.
2. Pipeline wählen, aktuelle STT-Konfiguration als lokale Notiz eintragen, Messreihe A starten; genau sechs Sprachläufe durchführen. Semantisch richtige Antworten zählen und Messreihe abschließen. Fehlende oder unvollständige Läufe separat ausweisen.
3. Nur eine aktuell unterstützte STT-Einstellung anpassen, beispielsweise die Beam-Größe. Ausgangskonfiguration sichern, kein Download eines anderen Modells ohne Genehmigung. Falls Whisper separat läuft, nur diesen Dienst neu starten; HA bleibt unangetastet. Vor B einen Aufwärmlauf durchführen. Kein automatischer Wechsel durch Nova.
4. Messreihe B mit derselben Pipeline und denselben sechs Sätzen durchführen. Eine Verbesserung muss Bedeutungsqualität erhalten oder erhöhen und Laufzeit bzw. Fehlerrate nachvollziehbar verbessern. Sechs Läufe sind ein Pilot, keine statistisch belastbare Qualitätsquote; bei Gleichstand oder Verschlechterung Ausgangskonfiguration wiederherstellen und ggf. weitere Serien durchführen. Die A/B-Daten leben nur im Browser bis zum Neuladen oder ausdrücklichen Verwerfen.
5. Separate Tests mit Störgeräuschen und aktivierungswortbasierten Satelliten erst nach dem vergleichbaren Pilotlauf. „No text recognized“ erfordert Prüfung von Mikrofon/VAD/STT; eine schnellere Nova-Klassifizierung löst keinen fehlenden Transkripttext.

Prioritätsentscheidung: Die vorhandene Spracherkennung ist für den Nutzer ausreichend. Der A/B-Vergleich bleibt als optionales Diagnosewerkzeug verfügbar und ist keine Voraussetzung für die weitere Funktionsentwicklung. Die produktive STT-Konfiguration bleibt unverändert. Für die verkürzte Abnahme die synthetischen Sprach- und Lichtregressionen sowie wenige repräsentative reale Sätze prüfen. Bei reproduzierbaren Fehlern gezielt nachbessern, sonst die verbleibenden Phase-5-Alltagsfunktionen in gebündelten Paketen erweitern. Kein pauschaler Zugriff auf weitere Geräte. Die vollständige Audiomessung bleibt als zurückgestellte Aufgabe dokumentiert.

## 5.5 Gesprächskontext und Gerätebefehle (0.1.48)

Nach einer erfolgreichen exakten Lese-Regel für einen einzelnen, freigegebenen Raum-Sensor übernimmt „Und gestern im Durchschnitt?“ im selben Dialog Raum und Messgröße. Die Recorder-Abfrage prüft die Freigabe und liefert nur vorhandene belastbare Statistikwerte. Sind für die feste Regel historische Aggregationen eingerichtet, gelten diese auch für die Folgefrage. Der Kontext braucht aktivierten Gesprächsverlauf und verfällt nach 90 Sekunden. Luftdruck verwendet die HA-Geräteklasse atmospheric_pressure. Technischer Druck der HA-Geräteklasse pressure braucht ein ausdrücklich genanntes Gerät. Bei einer Luftdruckfrage ohne Raum fragt Nova nach. Die ausgeschriebene Luftdruckfrage aus den 14 Sprachtests nutzt mit Raumangabe jetzt die feste Grammatik und benötigt keinen Modellaufruf.

Ein klarer absoluter Helligkeitswert darf auch bei ausgeschaltetem Ziel angewendet werden, wenn das reguläre Lichtprofil Einschalten und Helligkeitsänderung erlaubt. Relative Helligkeit braucht eingeschaltete Ziele. Die bestehende Profilbestätigung und die Gruppenprüfung gelten auch für diese Befehle.

### Lokale Modell-Diagnose

Unter **Diagnose** zeigt Nova Modellwartezeit und HTTP-Dauer getrennt an. Bei einer Zeitüberschreitung wird die zuletzt erreichte Phase erfasst: Warteschlange, bis zu den Antwort-Headern oder Lesen des Antwortinhalts. Die Phase vor den Headern umfasst unter anderem Verbindungsaufbau und Wartezeit auf Ollama. Ohne vollständige Ollama-Antwort lässt sich diese Phase nicht zuverlässig in Modellladen, Prompt-Verarbeitung und Generierung zerlegen. Das konfigurierte Zeitbudget umfasst Warteschlange und Anfrage. Läufe für denselben aktiven Nova-Eintrag, einschließlich der Modellprüfung im Testlabor, nutzen einen gemeinsamen Aufrufplatz. Nova gibt ihn bei Abbruch oder Zeitüberschreitung wieder frei. Es gibt keinen automatischen Wiederholungsversuch oder Modellwechsel. Whisper und die produktive Ollama-Konfiguration benötigen für dieses Update keine Änderung.

### Steckdosen, Sonos und Timer einrichten

1. Im Freigabe-Entwurf jedes gewünschte Ziel unter **Entitäten einzeln bearbeiten** aufnehmen und **Native Befehlsfreigabe vormerken** wählen. Im JSON entspricht das der Entitätsfreigabe „control“ mit dem implementation_guard „nova_device_commands_v1“. Vorhandene Sondergrenzen müssen gesondert beurteilt werden.
2. Unter **Intents** je Ziel und Operation eine Regel mit eindeutigem Gerätenamen oder Registry-Alias in jeder Befehlsvorlage speichern. Nutzereinschränkungen lassen sich im Regel-Editor hinterlegen. Nova und Home Assistant prüfen die Rechte erneut bei der Bestätigung. Für diesen Katalog bleiben die globale Steuerung und Routinen deaktiviert.
3. Den Entwurf prüfen, lokal speichern und ausdrücklich **Katalog mit Gerätebefehlen aktivieren** auswählen. Danach unter **Testlabor → Gerätebefehl simulieren** mindestens eine passende Vorlage, einen Befehl ohne eindeutiges Ziel und einen verneinten oder kombinierten Befehl eingeben. Die Vorschau verwendet die Rechte des angemeldeten Administrators und öffnet keine Bestätigung.
4. Bei späterer Praxisabnahme verlangt Nova für jeden neuen Gerätebefehl eine ausdrückliche Bestätigung innerhalb von 45 Sekunden im selben Dialog, mit demselben Benutzer und Gerät. Bis zur Bestätigung dient die Ansage als Rückmeldung über Ziel und Aktion. Zwei Vorlagen mit demselben Wortlaut, auch bei deaktivierten Regeln, oder kollidierende Gerätenamen werden abgelehnt.

| Ziel | Operation und Beispielvorlage |
|---|---|
| Registrierte direkte Steckdose mit HA-Geräteklasse outlet | **switch_on** und **switch_off**, etwa „Schalte Beispielsteckdose ein“ und „Schalte Beispielsteckdose aus“. Unterstützte Plattformen sind Shelly, TP-Link, Hue, Matter, ESPHome, Tasmota, ZHA und Z-Wave JS. |
| Eigenständiger Sonos-Player | **media_play** und **media_pause** für die vorhandene Wiedergabe. **volume** mit „Stelle Beispielradio auf {value} Prozent“ für 0–100 %. Gruppierte Player sind gesperrt. |
| Vorhandener registrierter HA-Timer-Helfer | **timer_start** mit „Starte Beispieltimer für {value} Minuten“ und Faktor 60. Faktor 1 steht für Sekunden, 3600 für Stunden. Erlaubt sind 1 Sekunde bis 24 Stunden in ganzen Sekunden. **timer_cancel** beispielsweise mit „Stoppe Beispieltimer“. Ein laufender oder pausierter Timer wird nicht durch einen Start überschrieben. Ablaufaktionen kommen aus der HA-Konfiguration des Helfers. |

Zielnamen müssen unterscheidbar sein, etwa „Beispieltimer“ statt nur „Timer“. Implizite Aktionen wie „Mach sie wieder an“, beliebige Medienauswahl, neue Timer-Helfer und Sprachclient-Erinnerungen gehören zu späteren Ausbaustufen. Keine Katalog-, Regel- oder Rechteänderung wird aus einem gesprochenen Kommando abgeleitet.

Vor der praktischen Freigabe genügen drei gezielte Serien: Temperatur mit gestrigem Durchschnitt und Luftdruck im selben Testlauf, absolute Helligkeit bei ausgeschaltetem Licht gefolgt von einem relativen Negativtest sowie die neuen Befehlsvorlagen mit einem bestätigten Timer im isolierten Testaufbau. Lokale Assist-Intents für die Nova-Testpipeline separat berücksichtigen.

## 5.6 Geräteabläufe und Haushaltstimer (0.1.49)

Für die Geräteabnahme im Testlabor dieselben vollständigen Vorlagen verwenden wie im Assist-Dialog. Die Vorschau liest die aktuelle Rechte- und Zielkonfiguration und öffnet keine Bestätigung. Im synthetischen Konversationstest werden zunächst Vorschau und ein verwaistes „Ja“, dann Anfrage, Bestätigung, genau ein Dienstaufruf und der gemeldete Zielzustand geprüft. Das gilt für Steckdose an/aus, Sonos Wiedergabe/Pause/Lautstärke und Timer Start/Abbruch. Implizite Ziele, freie Umformulierungen außerhalb der Vorlagen, ungefähr angegebene Dauer oder Lautstärke, Negation, Mehrfachziele und Namenskollisionen führen zu keiner Geräteaktion. Vor der Bestätigung prüft Nova insbesondere erneut, ob Rechte fortbestehen, der Sonos-Player einzeln ansprechbar ist und ein Timer-Abbruch noch denselben Lauf betrifft.

Höfliche Wünsche der Form „Ich hätte gern … auf … Prozent“ gelangen mit eindeutigem Ziel in die bestehende semantische Lichtprüfung. Zur praktischen Abnahme reicht zunächst ein repräsentativer Satz mit ausgeschaltetem Licht und genehmigtem Lichtprofil. Die Gerätevorlagen können anschließend im Testlabor geprüft werden. Die Hörprobe braucht eine separate Freigabe und einen eigenen Haushaltstimer.

### Vorschlag zur Entscheidung: Haushaltstimer mit hörbarem Ablauf

1. Einen separaten HA-Timer-Helfer mit eindeutigem Namen „Haushaltstimer“ anlegen. Die Freigabe auf genau diesen Helfer und zwei Vorlagen beschränken, etwa „Starte Haushaltstimer für {value} Minuten“ und „Stoppe Haushaltstimer“. Beide Aktionen laufen über die reguläre Bestätigung.
2. Eine HA-Automation ausschließlich für das Fertig-Ereignis dieses Helfers erstellen. Als einzige Aktion eine kurze Ansage über einen konkret gewählten Lautsprecher mit lokaler TTS ausgeben, etwa „Der Haushaltstimer ist abgelaufen.“ Lautsprecher und Ansage vor der Einrichtung festlegen. [HA Timer](https://www.home-assistant.io/integrations/timer/), [HA TTS](https://www.home-assistant.io/integrations/tts/)
3. Nach eigener Freigabe zweimal prüfen: Kurzen Timer ablaufen lassen und die einmalige Ansage hören, anschließend einen zweiten Timer bestätigen und abbrechen. Beim Abbruch bleibt die Ansage aus. Wenn der Timer während eines HA-Ausfalls abläuft, holt das Fertig-Ereignis die Ansage beim Start nicht nach. [HA Timer](https://www.home-assistant.io/integrations/timer/)

Diese Vorbereitung umfasst ausschließlich synthetische Helfer. Bestehende Ladezeitlimit-Timer und zugehörige Automatisierungen sind aus der Einrichtung und Abnahme ausgeschlossen.

### Erweiterter Umfang im gemeinsamen Gerätetest

Die folgenden Operationen brauchen jeweils eine vollständige, ausdrücklich konfigurierte Vorlage mit eindeutigem Registry-Namen. Die Beispiele sind für synthetische Entitäten. Regeln, Kataloggrenze und HA-Berechtigungen gelten für Sprachdialog und Testlabor. Für reine Abfragen bei Medien, Timer und Klima genügt eine Lesefreigabe mit der nativen Kataloggrenze. Das Feld für maximales Zustandsalter kann stale Daten sperren; ein aktiver Timer mit abgelaufenem oder fehlendem Endzeitpunkt wird grundsätzlich abgelehnt.

| Operation | Beispielvorlage | Verhalten |
|---|---|---|
| **timer_pause**, **timer_resume** | „Pausiere Beispieltimer“, „Setze Beispieltimer fort“ | Nur aktiv bzw. pausiert, mit Bestätigung und Bindung an denselben Lauf. Fortsetzen übernimmt die Restzeit. Start und Abbruch bleiben separat. |
| **timer_remaining** | „Wie lange läuft Beispieltimer?“ | Inaktiv, laufend oder pausiert mit Restzeit. Für aktive Timer wird sie aus dem Endzeitpunkt berechnet. |
| **media_status** | „Spielt Beispielradio?“ | Wiedergabestatus laut HA, nur bei als einzeln gemeldetem Sonos-Player. |
| **media_resume**, **media_next_track**, **media_previous_track** | „Setze Beispielradio fort“, „Wechsle beim Beispielradio zum nächsten Titel“, „Wechsle beim Beispielradio zum vorherigen Titel“ | Simulation nach Prüfung des Wiedergabestatus, der HA-Fähigkeit und der gemeldeten Gruppenzugehörigkeit. |
| **climate_temperature** | „Wie warm meldet Beispielthermostat?“ | Aktuell vom namentlich genannten Einzelthermostat gemeldete Isttemperatur in der HA-Temperatureinheit. |
| **climate_setpoint_preview** | „Stelle Beispielthermostat auf {value} Grad“ | Simulation mit Steuerfreigabe für genau dieses Ziel. Erfordert einen einzelnen Celsius-Sollwert, Heiz- oder Kühlmodus, HA-Fähigkeit, Schrittweite und Grenzwerte. |

Sonos führt Transportbefehle über den Koordinator aus. Home Assistant kann während der Auflösung noch unbekannter Gruppenmitglieder den vorherigen Stand melden. Die neuen Titel- und Fortsetzen-Vorlagen bleiben deshalb Simulationen, die keine Bestätigung öffnen. Die vorhandenen abgesicherten Vorlagen für Wiedergabe und Pause werden weiter unterstützt. [Sonos-Transport und Gruppenermittlung](https://github.com/home-assistant/core/blob/dev/homeassistant/components/sonos/media_player.py), [Gruppenauflösung](https://github.com/home-assistant/core/blob/dev/homeassistant/components/sonos/speaker.py)

Die Sollwertprüfung öffnet ebenfalls keine Bestätigung und ruft keinen Thermostatdienst auf. Der einzelne Zielwert wird gegen Grenzen und Schrittweite geprüft. Modi, Bereichssollwerte und gekoppelte Automatisierungen sind außerhalb dieses Pakets. Der Timer läuft natürlich in HA ab. Ein manuelles Erzwingen des Fertig-Ereignisses ist wegen möglicher Ablaufautomationen ausgeschlossen. [HA Klima](https://www.home-assistant.io/integrations/climate/), [HA Timer](https://www.home-assistant.io/integrations/timer/)

Für die spätere Abnahme genügen ein Lichtwunsch, eine gültige und eine gruppierte Sonos-Testlaboranfrage, eine Thermostat-Isttemperatur sowie ein gültiger und ein schrittwidriger Sollwert in der Simulation. Pause, Restzeit, Fortsetzung und Hörprobe gehören ausschließlich zu einem separat freigegebenen Haushaltstimer.


### Raumqualifizierte Lichtnamen (0.1.50)

Beispiel: Ein registrierter Alias „Seitliches Licht Beispielraum“ kann als „das seitliche Licht im Beispielraum“ gesprochen werden. Nova prüft dazu den geordneten Namen, die grammatische Endung und den eindeutig benannten, im Registry-Eintrag zugeordneten Raum, bevor es ähnlich klingende oder umgestellte Varianten bewertet. Ein zweites gleich gut benanntes Einzel- oder Gruppenziel bleibt mehrdeutig. Zur Ausführung gilt weiterhin die reguläre Bestätigung mit anschließender Prüfung der Gruppenmitglieder und Registry-Bindungen.

Falls die Vorschau mit dem vollständigen, unverwechselbaren Gruppennamen weiterhin ablehnt, zuerst das aktive Lichtprofil für den tatsächlichen Assist-Benutzer und seine Katalogbindung prüfen. Anschließend die aktuelle Registry-Bindung und effektive Raumzuordnung der Gruppe und der Mitglieder mit den freigegebenen Einträgen vergleichen. Ein bloß abweichender Fingerabdruck wird ausdrücklich abgelehnt. Eine überholte Freigabe darf erst nach Sichtprüfung der Entitäten und Gruppenmitglieder neu bestätigt werden.

### Gerätepaket für die Alltagserprobung (0.1.50)

- **Steckdose**. Das Testlabor prüft „Schalte Beispielsteckdose ein“, „Schalte Beispielsteckdose aus“ oder die separat freizugebende Frage „Ist Beispielsteckdose eingeschaltet?“ (**switch_status**). Reine Statusfreigaben benötigen nur eine native Lesefreigabe. Für Ein und Aus sind die jeweilige Regel, die Steuerfreigabe und eine Bestätigung nötig.
- **Einzelner Sonos-Player**. Vorhandene Start-, Pause- und Lautstärkevorlagen bleiben verfügbar. Zusätzlich kann neben „Spielt Beispielradio?“ auch „Wie laut ist Beispielradio?“ (**media_volume_status**) separat als Leseregel freigegeben werden. Die Antwort nennt den gemeldeten Lautstärkewert und bei bekanntem Zustand die Stummschaltung. Fortsetzen unter einer eigenen Vorlage sowie Titel vor/zurück bleiben Simulationen. Der Sonos-Transport läuft über den Koordinator und der bekannte Gruppenstand kann sich verzögert aktualisieren. [HA-Sonos-Gruppenauflösung](https://github.com/home-assistant/core/blob/dev/homeassistant/components/sonos/speaker.py)
- **Spracheingabe**. „Bitte, schalte Beispielsteckdose ein“, „Schalte bitte Beispielsteckdose ein“ und „Schalte Beispielsteckdose ein, bitte“ können dieselbe freigegebene Vorlage nutzen. Zahlen wie „35 Prozent“, „35 %“ und „35%“ sind für eine deutsche Sonos-Prozentvorlage gleichwertig. Weitere Formulierungen wie „Mach Beispielsteckdose an“ sind eigene vollständige Vorlagen je Operation. Nova prüft das tatsächlich gesprochene Ziel zusätzlich zur Vorlage. Unklare Ziele, Gruppen, Negationen und mehrteilige Befehle bekommen keine Steuerbestätigung.
- **Haushaltstimer**. Den aus Abschnitt 5.6 vorgesehenen neuen Helfer einzeln auswählen. Für Start, Pause, Fortsetzen und Abbruch separate Befehlsregeln anlegen. Für Status und Restzeit kann dieselbe Leseregel mehrere vollständige Fragevorlagen nutzen, etwa „Wie lange läuft Haushaltstimer?“ und „Wie ist der Status von Haushaltstimer?“. Die bestehende Timer-Laufbindung gilt auch mit höflichen Satzrändern.

Sobald Helfer und Lautsprecherauswahl separat genehmigt sind, kann die Ablaufautomation in Home Assistant folgende Form haben. Die Namen sind ausschließlich Beispiele. Die Ereignisfilterung muss auf den neu angelegten Helfer zeigen. Die Ansage verwendet eine zuvor ausgewählte lokale TTS-Entität und genau einen zuvor ausgewählten Lautsprecher. [HA Timer](https://www.home-assistant.io/integrations/timer/), [HA TTS](https://www.home-assistant.io/integrations/tts/)

```yaml
alias: Hörbarer Ablauf des Beispiel-Haushaltstimers
triggers:
  - trigger: event
    event_type: timer.finished
    event_data:
      entity_id: timer.beispiel_haushalt
actions:
  - action: tts.speak
    target:
      entity_id: tts.beispiel_lokale_stimme
    data:
      media_player_entity_id: media_player.beispiel_ansage
      message: Der Haushaltstimer ist abgelaufen.
mode: single
```

Bei der späteren Abnahme zuerst je eine Statuslesung und einen Steuerbefehl pro freigegebenem Einzelgerät im Testlabor prüfen. Für den neuen Haushaltstimer danach getrennt einen Ablauf mit Ansage und einen Abbruch ohne Ansage prüfen. Ladezeitlimit-Timer sind von dieser Einrichtung ausgeschlossen. Thermostat-Zielwerte bleiben Simulation.
