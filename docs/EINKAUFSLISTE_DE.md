# Einkaufsliste

Nova verwendet die bestehende native Home-Assistant-Einkaufsliste. Der Pfad benötigt einzeln konfigurierte Nova-Regeln, eine geprüfte Registry-Bindung und die passende Benutzerberechtigung. Dieser Meilenstein legt keine Liste an und richtet keine externe Synchronisierung ein.

| Beispiel | Verhalten |
|---|---|
| Was steht auf meiner Einkaufsliste? | Offene Einträge lesen. Die Antwort nennt bis zu 20 und die Zahl weiterer Einträge. |
| Schreib zwei Liter Milch und 500 Gramm Nudeln auf die Einkaufsliste. | Eindeutigen Auftrag direkt bearbeiten. Mengen und Einheiten bleiben im Eintrag erhalten. |
| Und noch Eier und Butter. | Direkt ergänzen, wenn derselbe Nutzer und Dialog in den letzten 45 Sekunden erfolgreich hinzugefügt haben und keine andere Anfrage dazwischenlag. |
| Uns fehlen Eier. | Ein eng begrenzter Modellentscheid darf nur die wörtlich erkannten Artikel bestätigen. Nova fragt ausdrücklich nach, bevor eine Änderung möglich ist. |
| Hak Brot auf der Einkaufsliste ab. | Einen eindeutig zugeordneten offenen Eintrag direkt abhaken. |
| Streich Brot von der Einkaufsliste. | Einen eindeutig zugeordneten offenen Eintrag erst nach einmaliger Bestätigung endgültig entfernen. Die Operation benötigt eine ausdrückliche Regel mit `shopping_remove` und Löschfähigkeit. |

Ein schon offenes Produkt wird nicht doppelt ergänzt. Bei gleicher Menge oder wenn keine neue Menge vorliegt, meldet Nova den vorhandenen Eintrag. Bei unterschiedlichen expliziten Mengen derselben Einheit fragt Nova nach „ersetzen“ oder „erhöhen“. Fehlt die alte Menge, bietet Nova nur das Ersetzen an. Inkompatible Einheiten werden nicht umgerechnet. Eine Mengenänderung braucht die vorhandene Schreibberechtigung, die Updatefähigkeit und eine unveränderte ID mit unverändertem Inhalt. Mögliche Mehrmengen werden vor der Wahl genannt. Ein bloßes „Ja“ wählt keine Menge. Bei mehreren Artikeln mit einem Konflikt bleibt der Auftrag unverändert. Bitte den Konflikt einzeln klären.

„Einkaufsliste“ ohne speziellen Namen darf nur auf eine eindeutig gebundene native Liste verweisen. Vor dem Schreiben prüft Nova erneut Regel, Registry-Bindung, Benutzerberechtigung, Fähigkeit und Eintrags-ID. Home Assistant bietet für mehrere Einkaufsänderungen keine atomare Transaktion. Bei Teilfehlern nennt Nova die Zahl verifizierter Einträge und wiederholt den offenen Teil nicht automatisch. Eine andere Einkaufsanfrage beendet eine offene Löschfrage ausdrücklich. Negation, Zitate, pauschales Löschen und widersprüchliche oder ungeklärte Ziele lösen keine Änderung aus.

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
