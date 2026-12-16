# Phase 4 – Fachmodule (erstes Umsetzungspaket)

Phase 4 erweitert die Lese-Funktionen auf Energie/PV, Heizung, Fahrzeug/Laden, Licht/Steckdosen, Multimedia, Wetter/Kalender/Einkauf, Sicherheit/Frigate, Aquarium und Systemdiagnose. Die dynamischen Raumabfragen und Qualitätsregeln aus Phase 2/3 bleiben erhalten. Keine Haushaltsdaten im Repository.

## Lokale, explizite Modulprofile

Eine vorhandene Regel kann optional `module` und `module_topics` erhalten. Beispiel (synthetische Quelle):

```json
{
  "id":"example_flow",
  "label":"Heizungsvorlauf",
  "operation":"read",
  "entities":["sensor.example_flow"],
  "module":"heating",
  "module_topics":[["heizung","vorlauf"],["vorlauftemperatur"]],
  "aliases":["Wie warm ist der Heizungsvorlauf"],
  "quality":{"unit":"°C","minimum":0,"maximum":95,"tolerance":0,"sources":[{"entity_id":"sensor.example_flow","clock":"reported","kind":"reported","max_age":300}]}
}
```

- Zulässige Module: energy, heating, vehicle, lighting, media, daily, security, aquarium, system.
- Gruppen sind Alternativen, Begriffe innerhalb einer Gruppe müssen vollständig vorkommen. Wortgrenzen, maximal zwölf Gruppen mit je vier Begriffen. Keine Modellwahl von Entitäten, Zeiträumen oder Diensten.
- Exakte ganze Lese-Aliase haben Vorrang. Ab 0.1.23 gilt dies auch gegenüber unspezifischen Historienmustern: eindeutig zugeordneten Modulen darf nur ihre eigene geprüfte Historienroute zugeordnet werden. Historische Fragen ohne Modulkonflikt bleiben kompatibel. Optionale `state_labels` (`{"on":"Person erkannt","off":"Keine Person gemeldet"}`) erlauben explizite lokale deutsche Zustandsbezeichnungen; unbekannte/nicht verfügbare Zustände bleiben Fehler. Modul-Kalenderantworten verwenden lokale Zeitangaben. Andernfalls muss ein Modulkandidat lokal eindeutig sein. Mehrere Kandidaten, fehlende Rechte, deaktivierte Regeln oder befehlsartige Modulfragen werden abgelehnt. Kein Ersatz durch Legacy oder Wissen. Bei nicht erkannter Gruppe bleiben Modulregeln außerhalb des Legacy-Modellkatalogs. Ohne Begriffsgruppe sind sie ausschließlich über exakte Phrasen bzw. ausdrücklich konfigurierte Historie erreichbar.
- Bestehende Regeln ohne Modul bleiben kompatibel. Ab 0.1.28 bleiben maximal 60 gespeicherte Regeln/Profile zulässig, mit höchstens 240 intern kompilierten Varianten. Ein kompaktes Frigate-Profil pro Kamera kann mehrere explizite Klassen und Zeiträume abdecken. Weitere parametrisierte Fachprofile folgen separat.
- Aktiver Lesekatalog, gebundene Registry-Identität, HA-Benutzerrechte, Gruppenprüfung und Qualitätsprofile gelten unverändert. Kein neuer Servicezugriff. Für Modulregeln sind zusätzlich ausgewählte skalare Domänen lesbar, etwa switch und number. Keine beliebigen Attribute.
- Ab 0.1.21 sind Frigate-Metadaten ausschließlich über ein security-Modul mit ausdrücklich genehmigter Kamera und Objektklasse zulässig. Im lokalen Katalog muss der Kameraeintrag `permission: read` und den exakten `implementation_guard: frigate_events:<camera>:<label>` haben; ein allgemeiner Kamera-/Bild-Guard reicht nicht. Kameraname und Objektklasse werden fest in der Regel konfiguriert; zulässige Klassen: person, car, dog, cat, bicycle, motorcycle, truck, bus. Lokale Frigate-URL separat konfigurieren; keine Bilder, Unterlabels, Identifikatoren oder Steuerung. Kein automatischer Umbau vorhandener Guards. Ab 0.1.22 kann der Administrator im Katalogentwurf eine explizite Metadatenfreigabe für eine Kamera mit mehreren einzeln benannten Objektklassen (`frigate_events:<camera>:person,car`) setzen. Die Aktivierung erfordert unverändert Prüfung, Speichern und separate Bestätigung. COP-Qualitätsprofile und lokale Darstellung ISO-Zeitstempel unterstützen Ladeplanung und Wärmepumpenabfragen.
- Für feste Zeiträume (Kalender, Wetter, Frigate) exakte Lesephrasen konfigurieren oder eine eindeutige explizite Zeitangabe mit passender Begriffsgruppe nutzen (ab 0.1.22). Widersprüchliche und unpassende Zeitangaben werden verweigert. Historische skalare Fragen verwenden die separate Historienauflösung, nicht den aktuellen Messwert. EUR ist eine eigene Qualitätseinheit. Unveränderte Zustände verwenden, soweit vorhanden, `last_reported` als HA-Datenstand, nicht als garantierte Messzeit.

## Authentifizierter Frigate-Zugriff ab 0.1.24

Ab 0.1.25 öffnet das Zahnrad am Nova-Integrationseintrag wieder den nativen Einstellungsdialog; die Nova-Oberfläche bleibt in der Seitenleiste. Im nativen HA-Dialog für Nova eine Frigate-HTTPS-Basis-URL mit vertrauenswürdigem Zertifikat und einen eigenen Nicht-Admin-Lesebenutzer hinterlegen. Frigate muss dessen Kamerazugriff explizit zulassen; Nova prüft zusätzlich den lokalen Katalog-Guard und die HA-Benutzerrechte. Das Passwort ausschließlich dort eingeben (nicht im Chat, in GitHub oder in der URL). Leeres Passwort erhält die bisherige Anmeldung nur bei unveränderter URL und unverändertem Benutzer; leeres Benutzerfeld entfernt das Passwort. Native Frigate-Anmeldung mit Standard-Cookie `frigate_token` und Bearer-Token gemäß [Frigate-API-Dokumentation](https://docs.frigate.video/configuration/authentication/). Kein Weiterleitungs-Follow, kein TLS-Bypass und kein ungeschützter Port 5000. Pro Abfrage eine isolierte Anmeldung ohne persistierten Token; Login- oder Berechtigungsfehler werden nicht als leerer Ereigniszeitraum ausgegeben. Ein Frigate-Modul ohne Zugangsdaten bleibt gesperrt. Bestehende unmodularisierte Legacy-Regeln ohne aktiven Katalog bleiben kompatibel, werden nicht neu empfohlen.

Ab 0.1.26 werden TLS-, Verbindungs-, Anmelde-, Rollen-/Kamera- und API-Fehler getrennt und ohne Geheimnisse gemeldet. Bei selbstsigniertem Zertifikat ist eine von Home Assistant vertrauenswürdig überprüfbare HTTPS-Adresse erforderlich; kein Abschalten der Zertifikatsprüfung. Die isolierte Sitzung wird nach jeder Abfrage vom gemeinsamen HA-Connector getrennt.

Ab 0.1.27 im nativen Nova-Einstellungsmenü **Frigate-Verbindung** wählen. Dieser separate Dialog speichert ausschließlich die drei Frigate-Felder und benötigt keine Ollama-Verfügbarkeit. Die tatsächliche TLS-, Anmelde- und Rollenprüfung erfolgt weiterhin bei der Ereignisabfrage. Allgemeine Einstellungen bleiben separat erreichbar.

## Kompaktes Frigate-Profil (ab 0.1.28)

Synthetisches Beispiel für den lokalen Experten-JSON-Editor:

```json
{"id":"frigate_example","label":"Frigate Eingang","operation":"frigate_events","module":"security","entities":["camera.example"],"camera_name":"example","frigate_profile":{"location":"Eingang","location_phrase":"am Eingang","labels":["person","car"],"periods":["today","yesterday","last24h"]}}
```

Die sechs Varianten werden intern mit stabilen IDs wie `frigate_example_person_today` kompiliert. Jede Variante durchläuft dieselben Freigabeprüfungen wie eine Einzelregel. Die Profilkonfiguration ist keine Berechtigung. Bestehende Einzelregeln können bewusst durch ein äquivalentes Profil ersetzt werden; keine automatische Migration. Kamera-/Klassen-/Zeitraumkombinationen außerhalb des Profils werden nicht automatisch freigeschaltet. Die Antwort bleibt auf das letzte passende gespeicherte Ereignis begrenzt; maximal zehn gelieferte Treffer sind keine Gesamtzahl. Bilder, Identitäten, mehrere Ziele und unklare Zeiträume sind nicht Teil dieses Pakets.

## Abnahmematrix

| Modul | Lesefunktionen, fachlich lokal zu prüfen |
|---|---|
| Energie | Leistungsbilanz, Preis, Ertrag, Einspeisung und historische Zähler |
| Heizung | Vor-/Rücklauf, Warmwasser, Leistung, COP, Betriebszustände; keine Regelung |
| Fahrzeug | SoC-Qualität, Ladeplan, Status, Energie/Kosten; keine Ladebefehle |
| Licht | Zustände, Helligkeit, Steckdosen; keine Schaltung |
| Media | Wiedergabestatus, Lautstärke; keine Wiedergabesteuerung |
| Alltag | Wetter, explizite Kalender und Einkaufslisten; keine Änderungen |
| Security | aktuelle genehmigte Sensorzustände; authentifizierte Ereignismetadaten vorbereitet, lokale Einrichtung und Abnahme offen; Bilder nicht freigegeben |
| Aquarium | Messwerte und Verbrauch; keine Pumpen-/Dosiersteuerung |
| System | freigegebene Last-/Verfügbarkeitssensoren; keine administrativen Aktionen |

Vor einem Merge müssen alle CI-Jobs am exakten Head grün sein. Anschließend lokale Installation, explizite Zuordnung der bereits freigegebenen Quellen und Begriffsgruppen, die vorhandenen 100 Referenzfragen und je Modul aktuelle, veraltete, fehlende, mehrdeutige und verweigerte Abfragen prüfen. Keine echten Steueraktionen; Mikrofon/Lautsprecher und sichere Aktionsprüfung bleiben spätere Phasen. Der vollständige modulare Funktionsumfang und die reale Abnahme sind offen.
