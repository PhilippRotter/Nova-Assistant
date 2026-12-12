# Installation – Nova Assistant 0.1.0

Erste installierbare Testversion. Voraussetzung: Home Assistant Core ab 2026.8, erreichbarer Ollama-Server und ein bereits installiertes Modell. Vorher ein HA-Backup erstellen.

1. Marketplace bzw. HACS öffnen und das Menü für benutzerdefinierte Repositorys aufrufen.
2. Repository `https://github.com/PhilippRotter/Nova-Assistant` hinzufügen; Typ **Integration**.
3. Nova Assistant herunterladen. Falls keine getaggte Version angezeigt wird, den Hauptbranch `main` wählen. Manifestversion: 0.1.0.
4. Home Assistant neu starten, wenn erforderlich.
5. Unter Einstellungen > Geräte & Dienste > Integration hinzufügen nach Nova Assistant suchen. Ollama-Endpunkt und Modell auswählen. Das Modell muss bereits in Ollama verfügbar sein.
6. Zunächst keine Steuerfreigabe aktivieren. Vorhandene Assist-Pipelines und Freigaben unverändert lassen. Eine separate Testpipeline mit Nova als Conversation Agent verwenden.
7. Regeln im Nova-Administrationsbereich erstellen und erst simulieren, dann lesende Abfragen testen. Geräteaktionen nur gezielt nach erfolgreich abgeschlossener Inbetriebnahme freigeben.

Die Integration stellt keine Modelle bereit und verändert bestehende Pipelines nicht automatisch. Die konkrete Modellqualität, Hardware-Aktionen und Sprachkette werden vor Ort geprüft. Ein bestätigter HA-Zustand ist keine unabhängige physische Rückmeldung. Für die erstmalige Prüfung kann das Hinzufügen/Konfigurieren der Integration nach dem Download und Neustart separat erfolgen.

Das Repository ist für die benutzerdefinierte Installation vorbereitet; es ist nicht als offiziell gelisteter öffentlicher Marketplace-Katalogeintrag zertifiziert.
