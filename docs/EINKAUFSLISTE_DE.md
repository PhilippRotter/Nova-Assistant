# Einkaufsliste

Nova verwendet dieselbe native Home-Assistant-Einkaufsliste wie vorhandene angebundene Oberflächen. Der unterstützte Pfad benötigt bestehende, einzeln konfigurierte Nova-Regeln und eine geprüfte Registry-Bindung für eine native `shopping_list`. Dieser Meilenstein legt keine Liste an und richtet keinen externen Sync ein.

| Beispiel | Verhalten |
|---|---|
| Was steht auf meiner Einkaufsliste? | Offene Einträge lesen. Die Antwort nennt bis zu 20 und die Zahl weiterer Einträge. |
| Schreib zwei Liter Milch und 500 Gramm Nudeln auf die Einkaufsliste. | Die einzeln gesprochenen Einträge zur Bestätigung wiederholen. Mengen und Einheiten bleiben Text. |
| Hak Brot und Butter auf der Einkaufsliste ab. | Exakt je einen offenen Eintrag zuordnen und nach Bestätigung abhaken. |
| Streich Brot von der Einkaufsliste. | Nur den eindeutig ermittelten offenen Eintrag nach Bestätigung entfernen. Benötigt eine ausdrücklich konfigurierte Regel mit `shopping_remove` und die Löschfähigkeit der Liste. |

„Einkaufsliste“ kann ohne eigenen Listennamen nur bei einer eindeutig gebundenen nativen Liste verwendet werden. Schreibaktionen gehen erst nach passender, einmaliger Bestätigung an Home Assistant. Nova prüft die Regel, Tabellenbindung, Benutzerberechtigung, Fähigkeit und Eintrags-ID erneut. Bei einem bekannten offenen Produkt fragt Nova nach einem präziseren Auftrag, statt einen zweiten Eintrag anzulegen oder Mengen automatisch zusammenzuführen. Es werden bis zu acht Artikel pro Auftrag verarbeitet. Bei einem Teilfehler nennt Nova die Zahl bestätigter Änderungen. Home Assistant bietet für mehrere Einkaufsänderungen keine atomare Liste-Transaktion. Ein unbestätigter Teil wird nicht automatisch wiederholt.

Der lokale Einkaufspfad benötigt eine erkennbare Listenabsicht und wörtlich belegte Artikel. Der vorhandene Hybridpfad für klar benannte Ziele arbeitet weiterhin mit begrenzten, strukturierten Vorschlägen. Er darf keine Artikel, Ziele, Mengen oder Freigaben hinzufügen. Unbekannte Aufträge, Negation, Zitate, „alles löschen“ und unklare Einträge führen zur Rückfrage oder bleiben ohne Aktion. Eine nachträgliche Bestätigung ist an denselben Nutzer und Dialog gebunden.

Die lokalen Tests verwenden synthetische Artikel und eine simulierte HA-Serviceschnittstelle. Die servicefreie Planung berührt keine Produktivliste. Modellqualität, Audiotranskription und die Weitergabe an die tatsächlich angebundene Oberfläche benötigen eine getrennte praktische Abnahme.
