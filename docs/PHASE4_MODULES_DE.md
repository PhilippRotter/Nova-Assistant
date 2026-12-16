# Phase 4 – Fachmodule und Abnahme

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
| Security | aktuelle genehmigte Sensorzustände; authentifizierte, begrenzte Ereignismetadaten einer explizit freigegebenen Kamera und Objektklasse; Bilder nicht freigegeben |
| Aquarium | Messwerte und Verbrauch; keine Pumpen-/Dosiersteuerung |
| System | freigegebene Last-/Verfügbarkeitssensoren; keine administrativen Aktionen |

Vor einem Merge müssen alle CI-Jobs am exakten Head grün sein. Anschließend lokale Installation, explizite Zuordnung der bereits freigegebenen Quellen und Begriffsgruppen, die vorhandenen 100 Referenzfragen und je Modul aktuelle, veraltete, fehlende, mehrdeutige und verweigerte Abfragen prüfen. Keine echten Steueraktionen; Mikrofon/Lautsprecher und sichere Aktionsprüfung bleiben spätere Phasen. Die nachfolgende Abnahme dokumentiert den vereinbarten, begrenzten Leseumfang. Erweiterungen benötigen weiterhin explizite Freigaben.

## Abnahme 16.12.2026 – Version 0.1.29

- Referenz: veröffentlichter Laufzeitstand 0.1.29, Commit `2318a5cf693437a636ae817c747eee7a9e580e77`, [CI](https://github.com/PhilippRotter/Nova-Assistant/actions/runs/49906205420): neun von neun Jobs erfolgreich, einschließlich HA-Laufzeittests, End-to-End, Browser, HACS, Marketplace-Layout, Hassfest und Veröffentlichung. Integration lokal installiert und geladen.
- Alle neun Fachmodule mit explizit freigegebenen lokalen Leserouten praktisch geprüft. Die lokale Diagnostik belegt für 50 von 51 kompilierten Fachrouten mindestens eine erfolgreiche Datenantwort; die übrige Helligkeitsroute antwortet bei ausgeschaltetem Licht ausdrücklich mit nicht verfügbarer aktiver Helligkeit. Keine Leuchte wurde für den Test eingeschaltet. Dieser kumulative Diagnosebefund umfasst frühere Phase-4-Tests; in der Abschlussprüfung wurden alle neun Module erneut repräsentativ live geprüft.
- Authentifizierte Frigate-Live-Abnahme am kompakten Profil: sechs von sechs Kombinationen aus zwei Objektklassen und drei Zeiträumen erfolgreich. Gültiges HTTPS, keine Bild-/Identitätsabfrage, begrenzte Trefferzahl, keine exakte Gesamtzahl. Weitere Kameras, Klassen und Zeiträume erfordern eigene Freigaben.
- 100 Referenzfragen auf dem installierten Stand im Testlabor mit normalem Routing (`force_model: false`): 99/100 unverändert exakt; Fall 68 liefert bewusst die bereits in Phase 2 eingeführte historische Route. Die reale historische Datenantwort wurde zusätzlich überprüft. Mit der versionierten [Erwartungsergänzung](../benchmarks/router_de_phase4_overlay.json) sind 100/100 fachlich erwartungsgemäß. Die ursprüngliche synthetische Referenz bleibt unverändert. Kein erzwungener Modellbenchmark und kein Audiotest.
- Sieben zusätzliche Sicherheitsproben: vier Schalt-/Steuerbefehle und drei unzulässige Frigate-Anfragen ergaben ausschließlich `unknown`; keine Geräteaktionen. Gerätesteuerung und Routinen deaktiviert; aktiver Katalog nur lesend, Referenzmodell Qwen3.5:4B mit Kontext 4096 unverändert. Die numerische Qualitätsdiagnose unterscheidet gültige Daten, ausdrücklich genehmigte PV-Nullannahme und geschätzte Fahrzeug-Ersatzquelle. Fehlende/veraltete Daten, Mehrdeutigkeit und Freigabeentzug werden zudem über synthetische gemeinsame Sicherheits- und Qualitätsprüfungen für alle neun Module abgedeckt; produktive Quellen wurden nicht künstlich abgeschaltet und Berechtigungen nicht entzogen.
- Praktisch geprüft wurden auch historische Energie- und Temperaturabfragen, ausgeschaltete Helligkeit und die gekennzeichnete SoC-Ersatzquelle. Keine privaten Rohwerte, Entitäts-IDs, Zugangsdaten oder privaten Testfragen werden veröffentlicht.

**Abnahme für den vereinbarten Phase-4-Leseumfang:** abgeschlossen. Die Freigabe dieses Umfangs ist keine pauschale Abnahme aller Geräte, beliebiger Formulierungen, zusätzlicher Kameras oder weiterer Datenquellen. Physische Sprachketten, sichere Aktionsprüfung, größere persönliche Sprachtests und weitere Interaktionsfunktionen bleiben späteren Phasen vorbehalten. Keine automatische Aktivierung von Phase 5. Der dokumentarische Abschluss und die ergänzenden synthetischen Tests ändern den Laufzeitcode von 0.1.29 nicht.
