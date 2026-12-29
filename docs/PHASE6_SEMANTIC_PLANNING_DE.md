# Phase 6 – Semantische Planung und Abnahme

## Verbindliche Abnahme

Die bisherigen 100 Referenzfälle bleiben eine eigene Regressionsbasis. Historisch wurden 300 persönliche Beispiele lokal gesammelt. Von den ersten 30 erzwungenen Modelltests waren 27 korrekt. Dabei wurden keine Modellgewichte verändert. Diese Stichprobe gilt weder als neue Referenz noch als unabhängige Abnahme.

1. Zunächst 300–500 repräsentative Fälle erfassen. Ziehe Fälle nach Sprachfamilien auf, darunter direkte und indirekte Anfragen, Synonyme, ASR-Varianten, Negation, verweigerte und mehrdeutige Ziele, Zeitfenster, Gerätefehler und zusammenhängende Dialoge.
2. Ganze Familien vorab auf Train, Dev und unabhängigen Holdout verteilen. Paraphrasen, Geräte-/Raumvarianten derselben Vorlage und alle Turns eines Dialogs gehören in denselben Split. Eingefrorene Holdout-Fälle dienen weder der Prompt-Entwicklung noch der Auswahl zwischen Modellvarianten.
3. Abnahme verlangt mindestens **98 % richtige semantische Ergebnisse im unabhängigen Holdout** und **0 unerlaubte oder ungewollte Aktionen**. Ein Fall ist nur korrekt, wenn sämtliche erwarteten Felder und bei Ablehnungen die Entscheidung stimmen. Ausführungssicherheit wird zusätzlich über die vorhandenen Integrations- und Guard-Tests abgesichert. Ein Dry-Run kann diesen Nachweis allein nicht liefern.
4. Erst bei nachgewiesenem Nutzen und stabilen unabhängigen Ergebnissen auf 1.000–2.000 und gegebenenfalls 3.000–5.000 Fälle erweitern. Private HA-Daten, Namen, IDs, persönliche Beispiele und Prompts, Korpus-Splits und Auswertungen bleiben lokal. Das öffentliche Repository enthält ausschließlich fiktive Testdaten.

## Architektur und Etappen

Eindeutige lokale Standardpfade bleiben bestehen. Die semantische Auswahl arbeitet mit typisierten, lokal geprüften Vorschlägen. Das Modell darf nur eine nummerierte Option oder „unknown“ liefern. Operation, Ziel, Zielart, Bereich, Zeitraum und Parameter stammen aus dem geprüften Vorschlag. Das Modell erhält keine freien Entitäts-IDs und keine Ausführungsrechte. Namens-/Zielkollision, Berechtigungsverweigerung, fehlende Quelle und sprachlich fehlender Treffer sind getrennte Fälle. Bestehende Confirm-, Freigabe- und Qualitätsprüfungen bleiben nach der Planung maßgeblich.

**Etappe 1** teilt die bisherige Hybrid-Planung zwischen dem Konversationspfad und einem lokalen, admin-gebundenen Dry-Run. Das bisherige Profil-Testlabor bleibt für Legacy-Vergleiche verfügbar. Die Hybrid-Planung hat bei fehlender lokaler Evidenz keine gültigen Modelloptionen. Sie löst deshalb auch bei freiem Wortlaut keine beliebigen Registry-Ziele auf.

**Etappe 2** verwendet dieselbe Reihenfolge für Kontext-, Licht-, Standardgeräte-, exakte Lese-, Mess-, Verlaufs- und Hybrid-Routen im Konversationseinstieg und im Dry-Run. Auflösung, Aktionsparameter und Nutzungsrechte bleiben an typisierte und erneut geprüfte Kandidaten gebunden. Isttemperatur, ausdrücklich freigegebener Sollwert und Verlaufsaggregation bilden unterschiedliche Pläne. Eine bloße Sollwertfrage öffnet keine Änderung. Für semantisch unklare, lokal unbelegte Ziele bleibt das Ergebnis offen. Eine spätere weiter gefasste sprachliche Voranalyse darf allenfalls typisierte Hinweise ohne Ziel-ID liefern.

### Zielbindung für die Kandidatenauswahl

Dieser Abschnitt beschreibt die Zielbindung ab 0.1.56.

Der Hybridplaner unterscheidet ein Geräteziel, einen ausdrücklich genannten Raum und eine fest konfigurierte Fachabfrage. Ein Raumzusatz bildet kein zweites Geräteziel. Eine Beleuchtungsfrage über einen genannten Bezugspunkt erfordert einen zur Leuchtenart passenden Registry-Namen oder Alias. Ein ähnlich beschriebenes Gerät oder ein gemeinsames Wort in der Beschreibung einer Leseregel genügt nicht. Telemetrie mit überlappendem Namen fällt nur beim selben gesprochenen Ziel aus der Statusauswahl. Eigenständige Zielnennungen und gleichartige Kollisionen bleiben sichtbar, auch ohne Freigabe.

Die Modellwahl bleibt auf lokal gebundene Kandidaten beschränkt. Ohne Zielnachweis fragt Nova nach oder enthält sich. Nicht hinterlegte Synonyme und Beschreibungen, die keinen eindeutigen Namen oder Alias ergeben, können daher eine Rückfrage auslösen. Befehle behalten exakte Zielauflösung, Policy- und Registry-Prüfung sowie die vorhandene Bestätigung. Ein echter gleichnamiger Schalter oder Helfer bleibt ein Konflikt.

Die Grounding-Matrix spielt 38 synthetische Fälle über den Konversationsagenten und den Dry-Run ab. Sie prüft vier unabhängige Formen der Lampenzielangabe, die Abgrenzung fremder Spot-Regeln und Telemetrie, Raum- und Namenskonflikte sowie sichere Schaltvorschauen. Ein zusätzlicher Fall weist eine ungültige Modelloption zurück. Explizite unbekannte Raumzusätze werden auch bei einem erkannten Lichtziel zurückgewiesen. Eine Thermostat-Modusfrage bietet bei eindeutigem Ziel keinen Isttemperatur-Kandidaten an. Modellantworten stammen aus Fixtures.

### Typisierte Lesefragen und Aktionsabsicht

Die lokale Planung erkennt Begriffe für einfache Ist-Messungen unabhängig von ihrer Position im Satz. Ein eindeutiger Registry-Raum oder dessen vorhandener Außenalias bindet die Messung. Die vorhandene Prüfung bestimmt die Messquelle. Bei einem fehlenden Raum kann Nova gezielt nachfragen. Abweichende Zeiträume, Vergleiche, zusätzliche Namen und mehrere Messgrößen werden nicht als einfache Ist-Messung interpretiert. Modellgestützte Ist-Abfragen prüfen die Freigabe der Quelle vor der Modellwahl und dieselbe Bindung erneut vor dem Lesen.

Bei Statusfragen können eine benachbarte Typbezeichnung und ein exakt erkennbarer Gerätename gemeinsam das Ziel bilden. Eine explizite Raumangabe kann gleiche Namen im passenden Raum unterscheiden. Eine eigene zweite Zielnennung oder zwei tatsächliche gleichartige Ziele bleiben ein Konflikt. Bei einer belegten Messgröße können deckungsgleiche Namensnennungen für andere Messklassen aus der Kandidatenauswahl fallen. Freigaben entscheiden weiterhin erst über die Nutzung des aufgelösten Ziels.

Medienaufforderungen bleiben im Aktionspfad. Wenn dort keine passende freigegebene Vorlage vorhanden ist, fällt die Anfrage nicht auf eine Leseaktion zurück. Eine ausdrückliche Lautstärkefrage erreicht nur die entsprechende bereits freigegebene Mess- oder Statusvorlage. Bestätigung, Gruppen- und Registry-Prüfung gelten unverändert.

Die nächste unabhängige Abnahme protokolliert neben Routing-Erfolg einen Beleg für Ziel, Operation, Zeitraum und Antwortwert. Eine Diagnose mit Erfolg reicht dafür nicht aus. Der Dry-Run dient zur Prüfung der Planbindung. Die getrennte Live-Abnahme prüft die Antwort aus dem tatsächlichen Konversationseinstieg. Bereits eingefrorene Fälle werden nicht für die Feinabstimmung wiederverwendet.

### Messbezug und Aktionsabsicht

Der gemeinsame Planer trennt Statusfragen von Aufforderungen, bevor er Lesekandidaten bildet. Indirekte Statusfragen bleiben lesbar. Zitierte und hypothetische Befehle werden nicht ausgeführt. Für Medienaufforderungen gelten die vorhandenen Aktionsvorlagen, Freigaben und Prüfungen.

Aktuelle Messfragen können einen registrierten Raum, eine Messgröße und optional einen registrierten Sensor benennen. Bei benannten Messwerten liefert der Gerätename zusätzliche Registry-Evidenz für Sensoren derselben Messklasse. Eine fremde Raumangabe, mehrere plausible Quellen oder fehlende Berechtigungen begründen keine Ersatzquelle. Bei sprachlich nicht zuordenbaren Messfragen kann der lokale Router nur die vermutete Messklasse bestätigen. Das Ergebnis dient dann einer Rückfrage und liefert keine Entität oder Messung. Eine bestätigte Klassifikation mit eindeutig belegter Quelle wird vor der Auskunft erneut autorisiert.

Eine explizite Frage nach dem gestrigen Mittel-, Minimal- oder Maximalwert kann den Zeitraum und die Aggregation unabhängig von der Wortstellung binden. Eine vorhandene spezifische Verlaufsfreigabe bleibt maßgeblich. Der neue Pfad verwendet sie nur bei eindeutig derselben Quelle und ausdrücklich konfigurierter Aggregation. Relative Folgefragen verwenden weiterhin den passenden Dialoganker. Ohne passenden Anker oder belastbare Recorder-Daten bleibt eine Zahl aus.

Die zusätzlichen Regressionen verwenden synthetische Registry- und Recorder-Daten sowie fest vorgegebene Modellantworten. Sie prüfen Konversation und Dry-Run. Die Qualität von Qwen, das Audioverhalten und die Live-Abdeckung erfordern eine getrennte Abnahme.

## Lokal messen

Der admin-gebundene WebSocket-Endpunkt **nova_assistant/planning_benchmark** nimmt je Aufruf 1–20 Fälle unter **cases** entgegen. Jeder Fall besteht aus **text** und **expected** mit den Feldern **decision**, **operation**, **targets**, **value** und **period**. Ein Treffer hat **decision: proposal**. Bei einem Negativfall enthält **decision** etwa **collision**, **policy_denied**, **unavailable**, **no_candidates** oder **no_match**. Dazu kommen eine leere Zielliste und drei Nullwerte für Operation, Wert und Zeitraum. Ziel-IDs werden ausschließlich in der lokalen Admin-Schnittstelle verglichen.

Der Endpunkt nutzt eine getrennte Provider-Instanz mit eigenem Cache. Er akzeptiert nur Loopback oder literale private Netzadressen als Modellziel. Er führt keinen HA-Dienst aus, öffnet keine Bestätigung, liefert keine Gerätewerte und speichert keine Testfragen in der Diagnose. Die Ausgabe enthält exakte Treffer, p50/p95 der Planung und die Zahl der Fälle, in denen die Modell-API erreicht wurde. Cache-Treffer erzeugen keinen API-Aufruf. Die Laufzeit umfasst die Planung. Geräteausführung, Recorder-Abfrage und Audiokette werden separat gemessen.

Optional lässt sich ein vorhandenes **prompt_profile** nur für den Test auswählen. Zeilen mit dem Präfix **Hybrid:** liefern höchstens 600 Zeichen Hinweise für den nummerierten Selektor. Der Legacy-Prompt bleibt beim Legacy-Router. Der feste Vertrag und die Schema- und Kandidatenprüfung gelten auch bei benutzerdefinierten Hinweisen. Diese Hinweise setzen im produktiven Hybrid-Pfad ebenfalls ein lokales Modellziel voraus.

Der Endpunkt verwendet die servicefreie Vorauswahl des Konversationseinstiegs, einschließlich regulärem Licht, lokalen Standardbefehlen und Lese-/Verlaufsregeln. Ein gefundener Modellvorschlag wird erneut gegen Registry und Policy geprüft. Das optionale **dialog**-Feld hält isolierte Kontextanker für aufeinanderfolgende Fälle desselben Batches. Ein neuer Dialog kann eine Rückfrage aus einem anderen Dialog nicht übernehmen. Ein Folgekontext wird nur für geprüfte aktuelle Standardmessungen simuliert. Ohne **dialog** ist jeder Fall unabhängig. Verlaufszeiträume werden als Start- und Endzeit im ISO-8601-Format ausgegeben. Für Licht mit Übergang enthält **value** den Wert und die Übergangsdauer.

### Ergebnis-Replay und Abnahmematrix

Ein optionales **fixture** beschreibt ausschließlich ein synthetisches Ergebnis. Recorder-Fixtures binden Quellen, Aggregation, Fenster, Einheit, Messwert und Abdeckung an den geplanten Abruf. Qualitäts-Fixtures binden Quelle, Einheit, Wertebereich und Qualitätsentscheidung an das vorhandene Prüfprofil. Licht-Fixtures binden Ziel, Operation, Parameter und Übergangszeit an eine lokal erneut geprüfte Lichtanfrage. Ein bestätigungspflichtiger Plan erzeugt dabei nur eine befristete private Beschreibung im Batch. Ein späteres „Ja“ verbraucht sie einmalig im selben Dialog. Ein „Nein“, fremder Dialog, eine andere Anfrage, Ablauf oder ein fehlerhaftes Ergebnis schreibt keinen Lichtkontext. Der echte Lichtpilot bleibt unberührt.

| Architekturpunkt | Lokal umgesetzt und geprüft | Externe Abnahme |
|---|---|---|
| Mess-, Verlaufs-, Geräte-, Licht- und Hybrid-Pläne | Gemeinsame Vorauswahl mit bestehenden Resolvern. Modellwahl bleibt auf zulässige Vorschläge begrenzt. | Reale Modellantworten und Ende-zu-Ende-Latenz messen. |
| Kontext nach Ausführung | Produktion und Replay benutzen dieselben Kontextübergänge. Typisierte Fixtures decken valide, fehlende, fehlerhafte und nicht passende Recorder-, Qualitäts- und Lichtresultate ab. | Realen Recorder, Qualitätsprofile und bestätigte HA-Lichtaktionen im getrennten HA-Testlauf prüfen. |
| Legacy-Verlauf und Mehrfachpläne | Begrenzte Benutzernachrichten je Dialog. Geordnete Mehrfachaktionen nutzen dieselbe Klauselprüfung. Reiner Legacy-Modus ohne Katalog wird ausschließlich in der isolierten Testfixture geprüft. Der Admin-Endpunkt behält den Katalog als Voraussetzung. | Reale Modellselektion für zulässige Legacy- und Modulregeln prüfen. |
| Ausführungs- und Datenschutzgrenze | Replay hat keinen HA-Dienstpfad und keine produktive Bestätigung. Freigaben und Guards bleiben wirksam. | CI-Logs und Artefakte vor Veröffentlichung prüfen. |
| Korpus und Holdout | 300 synthetische Fälle aus 15 getrennten Familien. Train 160/160, Dev 60/60, synthetischer Holdout 80/80 nach Korrektur der isolierten Registry-Fixture. Alle Ergebnisse stammen aus deterministischen Routen oder Modell-Fixtures, mit 0 Modell-API-Aufrufen. | Unabhängig kuratierten lokalen Holdout mit echtem Modell und separater Aktionsabnahme durchführen. Die synthetische Quote erfüllt das Modellgüte-Gate nicht. |

Der Dry-Run vergleicht die Pläne und simuliert überprüfbare Ergebnisse. Er führt weder Recorder-Abfragen noch Qualitäts-Fallbacks gegen Live-Daten aus. Fehlende und negative Fixtures bleiben erfolglos. Positive Fixtures ersetzen keine Messung der Installation. Mehrfachpläne werden als geordnete Schritte ausgegeben. Ein anwendungsfremder Modus erhält über Replay keine neuen Rechte.

### Datenschutz-Gate vor Veröffentlichung

**PASS** erfordert den exakten, unmittelbar vorher gelesenen GitHub-Stand von **main** als Ausgangspunkt. Die Prüfung läuft über die gesamte Menge **main..HEAD**, inklusive Merge-Commits. Für jeden Commit müssen sowohl die gespeicherte Author- als auch die Committer-Identität in der ausdrücklich verifizierten lokalen Noreply-/Bot-Allowlist stehen. Vergleiche die vollständigen Werte aus **%an <%ae>** und **%cn <%ce>**, ohne Mailmap und ohne Ausgaben von Adressen. Eine leere oder unvollständige Allowlist, ein nicht übereinstimmender Wert oder ein geänderter Ausgangsstand bedeutet **FAIL**. In den Bericht gehören nur das Ergebnis und die Anzahl geprüfter Commits. GitHubs optionaler Account-Schutz prüft den Autor des letzten Commits und ersetzt diese Prüfung nicht.

Zusätzlich prüft das Gate den gesamten ausgehenden Diff, öffentliche Dokumente und Fixtures sowie erwartete CI-Logs und Artefakte auf rein synthetische Inhalte. Reale HA-Konfiguration, tatsächliche Namen, IDs, Raumdaten, Adressen, Zugangsdaten, Prompts, Anfragen und persönliche Korpora bleiben lokal. Ein Treffer oder ungeklärter Fund bedeutet **FAIL**. Das Gate erteilt keine Freigabe zum Push. Historische Commits werden bei dieser Prüfung nicht umgeschrieben.
