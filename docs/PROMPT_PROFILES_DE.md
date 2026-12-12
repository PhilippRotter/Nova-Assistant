# Prompt-Profile verwalten

Die Bibliothek in Nova Assistant 0.1.7 beschleunigt die kontrollierte Prompt-Optimierung. Sie verwaltet ausschließlich Klassifizierungsanweisungen; Modell, Regelkatalog, JSON-Schema, Berechtigungen und Ausführung bleiben eigenständig. Die integrierten Profile `legacy`, `qwen_de_v1`, `qwen_v2` und `qwen_v2_scope` bleiben unveränderlich. Standard bleibt `legacy`.

## Bedienung

1. Tab **Prompts** öffnen, neues Profil anlegen oder ein bestehendes Profil duplizieren.
2. Profil-ID (kleine lateinische Buchstaben, Ziffern, Unterstriche; maximal 32 Zeichen, beginnt mit Buchstaben), Name und Klassifizierungsprompt ausfüllen.
3. **Als neue Revision speichern**. Ein vorhandenes eigenes Profil kann auf Basis jeder Revision weiterentwickelt werden; die neue Revision überschreibt keine ältere.
4. **Im Testlabor auswählen**, gegen die Referenz vergleichen und Ergebnisse exportieren. Die Profilreferenz (z. B. `custom:trial:1`) und SHA-256 des Anweisungstexts erlauben die Zuordnung zum exakten Profilstand. Der gesamte Benchmark enthält weiterhin Modell, Antworten, Erwartung und Laufzeit.
5. Erst nach fachlicher Abnahme die gewünschte gespeicherte Revision separat aktivieren. Die Aktivierung gilt für neue Anfragen ohne Neustart oder Modellwechsel. Laufende Anfragen können noch mit dem vorherigen Stand beendet werden. Offene Bestätigungen werden beim Wechsel verworfen. Rückkehr durch Auswahl und Aktivierung einer älteren Revision oder `legacy`.

## Import und Export

JSON-Export enthält eine einzelne gespeicherte Revision: `version` (1), `slug`, `name`, `instructions`, `source_revision`, `sha256`. Import prüft Format und Prüfsumme, legt eine neue lokale Revision unter der Ziel-ID an und aktiviert nichts. Die Prüfsumme schützt vor unbeabsichtigter Veränderung, sie ist keine digitale Signatur oder Vertrauensgarantie. Keine Modelle, Regeln, Zugangsdaten oder Berechtigungen importieren. Die exportierte JSON-Datei kann private Informationen enthalten, falls diese manuell in den Prompt geschrieben wurden; nicht ungeprüft veröffentlichen.

Maximal 100 gespeicherte eigene Revisionen insgesamt, jeweils 8.000 Zeichen Anweisung und 80 Zeichen Name. Importdateien im Frontend maximal 100 kB. Eine spätere Archivierungs-/Löschfunktion ist nicht Bestandteil dieser Version. HA speichert die Bibliothek in den Config-Entry-Optionen; Backups und Entfernen der Integration wirken entsprechend. Die Profilaktivierung prüft das konfigurierte Kontextbudget konservativ, zusätzlich bleibt die Laufzeitprüfung aktiv. Eine erfolgreiche Softwareprüfung bescheinigt keine Qualität des Prompts.

## Admin-WebSocket / MCP

| Befehl | Nutzdaten |
|---|---|
| nova_assistant/profiles | keine |
| nova_assistant/profile_save | slug, name, instructions, expected_revision (0 bei neuer ID) |
| nova_assistant/profile_export | profile (exakte Referenz) |
| nova_assistant/profile_import | payload (Exportobjekt), slug (Ziel-ID), expected_revision |
| nova_assistant/profile_activate | profile, expected_active |
| nova_assistant/test | text, prompt_profile (Referenz), optional model, keep_alive, force_model |

Speichern und Import sind optimistisch gegen parallele Revisionen abgesichert. Vor Änderungen aktuelle Bibliothek abrufen. Bei einem Konflikt nicht blind überschreiben, sondern erneut lesen und prüfen. Aktivierung ist ein eigenständiger Vorgang. Keine dieser Schnittstellen führt Geräteaktionen aus. Simulation verwendet dieselbe validierte Klassifizierung; echte Geräteausführung bleibt an die bisherigen Regeln und Bestätigungsschritte gebunden. Ein eigener Prompt ist kein Ersatz für diese Sicherheitsschicht.

## Abnahme

Unit-Tests prüfen die unveränderlichen Revisionen, Katalogergänzung und Importprüfung. Der HA-End-to-End-Test prüft unter anderem die Live-Aktivierung und Rückkehr ohne Neustart, der mobile Browsertest die Bedienung. Echte Modelltests folgen separat vor Aktivierung neuer Kandidaten. Bestehende Benchmark-Zieldaten und Ergebnisse siehe [Prompt-Benchmark](PROMPT_BENCHMARK_DE.md).
