# Tamers Desk v0.7.0 RC13.3 – Typed Live Reader

## Installation

Den vollständigen Build-Bausatz in einen neuen Ordner entpacken und `Build_Windows_EXE.bat` ausführen. Die erzeugte Windows-x64-ZIP liegt unter `release/`. Komplett entpacken und `TamersHandbook.exe` starten. `_internal` nicht entfernen. Bestehende Einstellungen, Datenbanken, lokale Deckentwürfe, Wishlist und Reader-Profile bleiben erhalten. Nur eine Live-Instanz gleichzeitig starten. Bei Bedarf über Settings den vollständigen Clientordner auswählen und die Datenbank aktualisieren.

## Änderungen

- Fünf feste, DLL-relative TypeInfo-Slots der exakt untersuchten Spielversion: ClienteOnline, ServiciosColeccionCartas, AlmacenCartas, PeleaCartasCampo und ReporteBugHud. Laufzeitklasse, Namespace und statische Referenz werden geprüft. Uninitialisierte Metadatentokens sind keine Zeiger. Keine zusätzliche Vollsuche für diese Einstiege.
- Deckbox: bisherige falsche Sitzungsverbindungen ersetzt durch typisierte Kartenservices, Kartenspeicher und gebundene Kartenmenü-Kandidaten. Die Sammlung muss zur aktiven Sitzung gehören; widersprüchliche Kandidaten werden verworfen. Erwartet Int32[317] (Index 0 reserviert), zwei stabile Stichproben, exakte Katalog-ID-Zuordnung. Spieldecks getrennt von lokalen Deckentwürfen. PNG-Grafiken weiterhin direkt aus der Installation, Wishlist bleibt erhalten.
- Deck Builder: Client-Konstanten 40 Karten und höchstens 4 Kopien pro Karte als Prüfhinweise (keine Garantie der Serverregeln). Die Konstante UltimaColeccionable = 314 ist Metadatenwissen, kein bereits angepasster Sammlungsfortschrittsnenner.
- Inventory: experimentelles Auslesen von Gegenstands-Dictionary, Rucksackdaten, BIT und Ausrüstungsarrays über den validierten Spielstand. Klassisches Dictionary-Layout wird inklusive Buckets, Einträgen und Freiliste geprüft. Nur stabile Kandidaten anzeigen. Nicht zuordenbare Sonderkennungen bleiben unbekannt; keine pauschale Bitmasken-Umrechnung. Bankbestand weiterhin nicht angebunden.
- Quest Journal: Kandidaten für Storyflags; nur durch explizite Annahme-/Abholflags nachgewiesene Missionen automatisch anzeigen. Zielzähler aus bekannten Flags. Kein vollständiger Quest-/Story-Evaluator, keine Entwickler-Testprofile als Spielstand. Lokale Notizen bleiben erhalten.
- Battle Reader: ReporteBugHud.Actual -> _pelea als typisierter Direktzugang; bestehende Aktivitäts-/Team-/Gegnerprüfung und Stabilitätsprüfung bleiben verpflichtend. Gezielte und vollständige Suchwege bleiben Rückfalloptionen. ChatPelea ist noch nicht angebunden.
- Angel-/Trittaktivität wird diagnostisch am aktiven Kartenobjekt beobachtet; zeitliche Hinweise sind noch keine sichere Begegnungsklassifikation. Unterwassergebiete bleiben normale Karten.
- Map Transition Filter: letzte bestätigte Karte bei kurzem Verlust der Referenz nach einem Kampf maximal 3 Sekunden als veraltet anzeigen. Keine alte Karten-ID als bestätigte Live-Karte oder zum Lernen von Begegnungen verwenden. Echte neue Karten weiterhin prüfen.
- Digi-API ausschließlich für Digipedia. Keine Änderungen am Spiel, keine automatische Eingabe, keine Übertragung von Daten. Keine Original-Spieldateien oder Binärdateien im Buildkit.

## Feldtest unter Windows

1. Spiel und RC13.3 starten, Karte und Team abwarten. Zeit bis zur Erkennung beobachten.
2. Deckbox > My Collection / My Decks öffnen. Mit der Sammlung im Spiel vergleichen. Wenn noch kein Bestand erscheint, im Spiel Kartenmenü und Kartengeschäft öffnen. Einen Booster öffnen; nach kurzer Stabilisierung Kartenmengen vergleichen. Wishlist mit Zielmenge überprüfen.
3. Inventory: BIT, Itemmengen, Rucksackkapazität vergleichen. Einen Gegenstand verkaufen, mindestens 3 Sekunden warten, denselben kaufen, erneut warten. Prüfen, ob die Menge und BIT korrekt wechseln. Ausrüstung eines Teammitglieds wechseln und prüfen.
4. Quest Journal: bereits angenommene Mission prüfen; bei normalem Spiel ein Ziel erfüllen oder Belohnung abholen. Keine zukünftigen Aufgaben sollten plötzlich sichtbar sein.
5. Live Battle aktivieren. Normale Kämpfe auf derselben und verschiedenen Karten durchführen; Angel- und Trittbegegnungen testen. Zeit bis zur Anzeige des Gegners beobachten. Rewardscreen und anschließende Kartenanzeige beachten. Reload Battle nur bei Bedarf nutzen.
6. Diagnose über Tools & Diagnostics > Export Logs lokal exportieren; Dateistruktur und Begegnungsdaten einschließen. Auch bei fehlenden Live-Daten exportieren. Keine persönlichen Kartenmengen, Itemmengen, BIT-Werte, Decknamen, Questflags oder Notizen in den neuen Strukturdiagnosen. Die bisherigen bewusst ausgewählten Begegnungs-/Systemberichte bleiben enthalten.

## Diagnosehinweise

`card_probe`: Status der aktiven Sammlung, statischen Klassen, Zugangswege, Arraytyp/-länge, Decklayout. `personal_report`: Zustand und Änderungszähler der Container. `battle_discovery_source`: unter anderem `typed_hud_reference` bei erfolgreichem direktem Einstieg. `encounter_method_hint`: zeitlicher Hinweis auf Angel-/Trittaktivität. `display_map_stale`: Anzeigeüberbrückung, keine gültige neue Kartenmessung.

## Einschränkungen

Die Feldtypen, DLL-Prüfsummen, TypeInfo-Token und der Offset des statischen Feldblocks wurden offline ermittelt. Die tatsächliche Laufzeitinitialisierung der statischen Klassen, Dictionary- und Array-Layouts, Sonderitem-Zuordnungen und der Erfolg des direkten Kampfzugangs müssen im Spiel geprüft werden. Keine garantierte Suchbeschleunigung. Die neuen typisierten Reader sind nur für die exakt unterstützte Spielversion aktiviert. 307 Unit-Tests, 38 GUI-Tests sowie Linux-Quellcode-Starttest bestanden. Ein nativer Windows-Build und ein Feldtest sind noch ausstehend.
