# Einkaufsliste

Nova verwendet die bestehende native Home-Assistant-Einkaufsliste. Der Pfad benötigt einzeln konfigurierte Nova-Regeln, eine geprüfte Registry-Bindung und die passende Benutzerberechtigung. Dieser Meilenstein legt keine Liste an und richtet keine externe Synchronisierung ein.

| Beispiel | Verhalten |
|---|---|
| Was steht auf meiner Einkaufsliste? | Offene Einträge lesen. Die Antwort nennt bis zu 20 und die Zahl weiterer Einträge. |
| Steht Milch schon auf der Liste? | Passende offene Einträge mit eingetragener Menge nennen. Mehrere Treffer, erledigte Einträge und fehlende Einträge werden unterschieden. |
| Wie viele Artikel stehen auf der Einkaufsliste? | Offene Einträge zählen. Mengen werden dabei nicht addiert. |
| Wie viele Dinge fehlen noch? | Nur mit einer zuvor eindeutig gelesenen Liste im selben authentifizierten Dialog beantworten. Der Bezug verfällt nach 45 Sekunden oder bei einem Themenwechsel. |
| Schreib zwei Liter Milch und 500 Gramm Nudeln auf die Einkaufsliste. | Eindeutigen Auftrag direkt bearbeiten. Mengen und Einheiten bleiben im Eintrag erhalten. |
| Und noch Eier und Butter. | Direkt ergänzen, wenn derselbe Nutzer und Dialog in den letzten 45 Sekunden erfolgreich hinzugefügt haben und keine andere Anfrage dazwischenlag. |
| Uns fehlen Eier. | Ein eng begrenzter Modellentscheid darf nur die wörtlich erkannten Artikel bestätigen. Nova fragt ausdrücklich nach, bevor eine Änderung möglich ist. |
| Hak Brot auf der Einkaufsliste ab. | Nova nennt den eindeutig zugeordneten offenen Eintrag und hakt ihn nach einem einmaligen Ja ab. |
| Streich Brot von der Einkaufsliste. | Einen eindeutig zugeordneten offenen Eintrag erst nach einmaliger Bestätigung endgültig entfernen. Die Operation benötigt eine ausdrückliche Regel mit `shopping_remove` und Löschfähigkeit. |

Höflichkeitswörter am Rand eines Einkaufsauftrags werden von Artikeln getrennt. Ähnlich lautende Singular- und Pluralformen mit Mengenangabe können einen neuen Eintrag zur Klärung blockieren. Sie wählen selbst keinen vorhandenen Eintrag zum Ändern oder Löschen aus.

Ein schon offenes Produkt wird nicht doppelt ergänzt. Bei gleicher Menge oder wenn keine neue Menge vorliegt, meldet Nova den vorhandenen Eintrag. Bei unterschiedlichen expliziten Mengen derselben Einheit fragt Nova nach „ersetzen“ oder „erhöhen“. Fehlt die alte Menge, bietet Nova nur das Ersetzen an. Inkompatible Einheiten werden nicht umgerechnet. Eine Mengenänderung braucht die vorhandene Schreibberechtigung, die Updatefähigkeit und eine unveränderte ID mit unverändertem Inhalt. Mögliche Mehrmengen werden vor der Wahl genannt. Ein bloßes „Ja“ wählt keine Menge. Bei mehreren Artikeln mit einem Konflikt bleibt der Auftrag unverändert. Bitte den Konflikt einzeln klären.

„Einkaufsliste“ ohne speziellen Namen darf nur auf eine eindeutig gebundene native Liste verweisen. Vor dem Schreiben prüft Nova erneut Regel, Registry-Bindung, Benutzerberechtigung, Fähigkeit und Eintrags-ID. Home Assistant bietet für mehrere Einkaufsänderungen keine atomare Transaktion. Nach einer Änderung nennt Nova die tatsächlich verifizierten Artikel und die ausgeführte Aktion. Bei Teilfehlern meldet Nova zusätzlich, wie viele Einträge bestätigt wurden, und wiederholt den offenen Teil nicht automatisch. Eine andere Einkaufsanfrage beendet eine offene Löschfrage ausdrücklich. Negation, Zitate, pauschales Löschen und widersprüchliche oder ungeklärte Ziele lösen keine Änderung aus.

Der automatische Test nutzt synthetische Artikel und simulierte HA-Dienste. Der Planning-Benchmark prüft den Vorschlag und Dialogwechsel ohne Dienste oder Zugriff auf Listeninhalte. Er prüft keine tatsächlich gespeicherten Eintragsmengen. Qualität des echten Modells, Gesprochenes und Weitergabe an die angebundene Oberfläche brauchen eine separate praktische Abnahme.

## Drei Regeln für Assist

Der Regeleditor speichert bis zu 120 Einträge. Die folgenden drei Beispielobjekte können per Experteneditor an einen vorhandenen Regelsatz angehängt werden. Der Administrator setzt die bereits freigegebene native Listenentität, ihren konkreten HA-Namen in den Befehlen und die tatsächliche Benutzer-ID für `users` ein. Die Werte unten sind vollständig synthetisch.

```json
[
  {
    "id": "einkauf_hinzufuegen",
    "label": "Beispielliste",
    "operation": "shopping_add",
    "entities": ["todo.beispielliste"],
    "users": ["00000000000000000000000000000001"],
    "commands": ["Füge {text} zu Beispielliste hinzu"]
  },
  {
    "id": "einkauf_abhaken",
    "label": "Beispielliste",
    "operation": "shopping_complete",
    "entities": ["todo.beispielliste"],
    "users": ["00000000000000000000000000000001"],
    "commands": ["Erledige {text} auf Beispielliste"]
  },
  {
    "id": "einkauf_entfernen",
    "label": "Beispielliste",
    "operation": "shopping_remove",
    "entities": ["todo.beispielliste"],
    "users": ["00000000000000000000000000000001"],
    "commands": ["Entferne {text} aus Beispielliste"]
  }
]
```

Assist verwendet Nova als Konversationsagent und muss den Kontext des angemeldeten HA-Nutzers übergeben. Für die Bedienung genügt ein aktiver Nicht-Admin mit Lese- und Steuerrecht auf genau diese Liste, sofern die bereits aktivierte Nova-Gerätebefehlsfreigabe, der Listeneintrag im Katalog und die Registry-Bindung passen. Die Listenfunktionen selbst müssen die jeweilige Operation unterstützen. Die globale Option `allow_control` bleibt für diesen eingegrenzten Pfad aus. Sprachpfade ohne echten HA-Benutzer im Anfragekontext bleiben für diese Schreibaktionen gesperrt.

### Wenn Lesen funktioniert, Schreiben aber abgelehnt wird

Die vorhandene Regel `list` kann eine lesbar freigegebene Liste auch im reinen Lesestatus vorlesen. Die drei nativen Einkaufslisten-Regeln brauchen zusätzlich beides:

- Die **konkrete bereits freigegebene Liste** hat `permission: control` und den maschinenlesbaren `implementation_guard: nova_device_commands_v1`. Ein beschreibender Schutzvermerk erfüllt diese Prüfung nicht.
- Der geprüfte Katalog ist ausdrücklich mit **Gerätebefehlen aktiviert** (`ACTIVATE_DEVICE_COMMANDS`, Status `active_device_commands`). Die globale Option `allow_control` bleibt ausgeschaltet.

Vor der Aktivierung den Entwurf vollständig mit dem aktiven Katalog vergleichen. Nur der Schutzschlüssel der betreffenden Liste soll sich ändern. Prüfen, dass durch die Aktivierung keine weiteren Gerätebefehle freigeschaltet werden und bestehende Registry-Bindungen weiterhin zu den geprüften Identitäten passen.

Bei einer Änderung des aktiven Katalog-Digests invalidiert die normale Aktivierung auch bestehende Lichtprofile und Wrapper-Bindungen. Wenn solche Bindungen benötigt werden, den Katalog erst aktivieren, wenn deren geprüfte identische Wiederherstellung bzw. eine gezielte sichere Migration separat freigegeben ist. Die normale Aktivierung allein genügt dann nicht.

Für einen verbleibenden Fehler den vom Assist-Aufruf tatsächlich verwendeten Benutzer abgleichen. Eine sichtbare Pipeline-Auswahl allein belegt noch keinen authentifizierten Benutzerkontext. Nutzerfilter, HA-Lese-/Steuerrechte, Registry-Bindung und native Listenfähigkeit gelten auch nach korrekter Aktivierung.


### Gezielte Migration des aktiven Katalogs

Wenn die drei Regeln schon vorhanden sind und ausschließlich der native Aktivierungsschritt fehlt, kann ein angemeldeter Administrator den WebSocket-Aufruf `nova_assistant/shopping_activate` verwenden. Die Listenentität im Beispiel ist synthetisch. Die Prüfung liest Identitäten und Berechtigungen und ruft keine Listen- oder Gerätedienste auf.

```json
{"id":1,"type":"nova_assistant/shopping_activate","entity_id":"todo.beispielliste"}
```

Erwartet wird `status: reviewed` mit `review_sha256` und `planned_active_sha256`. Nach ausdrücklicher Freigabe den Prüfdigest unverändert zurückgeben.

```json
{"id":2,"type":"nova_assistant/shopping_activate","entity_id":"todo.beispielliste","expected_review":"<review_sha256>","confirm":"ACTIVATE_EXISTING_SHOPPING_LIST"}
```

Erwartet wird `status: activated`. Der zurückgegebene `active_sha256` muss dem zuvor geprüften Zielwert entsprechen. Die Migration lässt alle gespeicherten Regeln und Nutzerfilter bestehen. Sie setzt den maschinenlesbaren Schutzschlüssel nur auf der schon freigegebenen Liste und aktiviert Gerätebefehle nur bei zuvor leerem nativen Umfang. Einträge, Identitäten und bestehende Licht- und Wrapper-Berechtigungen bleiben bis auf ihre Katalog-Digests erhalten. Ein anderer nativer Schutzschlüssel, unklare Liste, abweichende Registry-Bindung, veränderte Rechte, ein ungeprüftes Lichtprofil, ein veralteter Digest oder eine laufende bzw. vorbereitete Aktion blockiert die Migration. Die Live-Prüfung kann bei einem vorübergehend nicht prüfbaren Ziel fehlschlagen.

**Rücknahme der Schreibfunktion:** Die drei betroffenen Regelobjekte über den normalen Regeleditor mit aktueller Regelprüfsumme auf `enabled: false` setzen. So bleiben Lesen, die übrigen Regeln und die Lichtbindungen erhalten. Der gezielte Aktivierungsaufruf überschreibt keine einmal migrierte Konfiguration. Eine exakte Rücknahme des alten Katalog-Digests benötigt einen gesondert geprüften Rückweg.

## Optionaler Telegram-Export

Ohne eine administrativ geprüfte private Konfiguration bleibt der Versand gesperrt. Für die lokale Einrichtung dient der Admin-WebSocket-Aufruf `nova_assistant/shopping_telegram`. `config` enthält die ID der bestehenden Leseregel unter `list_rule` und genau drei Objekte unter `recipients`. Jedes Objekt enthält:

- `alias` als eindeutigen kleingeschriebenen Namen für „Schick die Einkaufsliste an …“.
- `entity_id` als bereits verifizierte native Telegram-Notify-Entität.
- `owner` als authentifizierte HA-Nutzer-ID für genau zwei persönliche Ziele. Für den einzeln geprüften Gruppenchat ist `owner` null. Ein geteiltes Konto wird keinem persönlichen Ziel als Eigentümer zugeordnet.
- `senders` als ausdrückliche Liste zulässiger HA-Nutzer. Diese brauchen zudem die bestehenden Listenleserechte und HA-Kontrollrechte für das jeweilige Notify-Ziel.

Der erste Aufruf mit `config` liefert `review_sha256` und sendet nichts. Nach Prüfung der Empfänger durch den Administrator dieselbe Konfiguration mit `expected_review` und `confirm: "VERIFY_PRIVATE_TELEGRAM_TARGETS"` übergeben. Die Anbindung prüft Telegram-Plattform, Registry, Konfiguration und Chattyp. Zur Deaktivierung dieselben Schritte mit `config: null` ausführen. Empfängerdaten nur privat in Home Assistant eingeben.

„Schick mir die Einkaufsliste“ sendet direkt, wenn der aktuelle authentifizierte Nutzer genau ein eigenes Ziel hat. Ein anderer benannter Empfänger und der freigegebene Gruppenchat erfordern ein einmaliges Ja im selben Dialog. Gesendet werden ausschließlich offene Einträge samt eingetragener Mengen. Bei Zeitüberschreitung wird kein zweiter Versand gestartet. Die Antwort bestätigt die erfolgreiche Übergabe an Telegram. Eine Lesebestätigung vom Empfänger gibt es dabei nicht.
