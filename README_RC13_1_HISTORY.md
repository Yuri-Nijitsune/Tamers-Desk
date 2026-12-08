# Tamers Handbook v0.7.0-rc13.1 – Deckbox Hotfix

RC13.1 ersetzt RC13. Die übrigen Reader- und Importfunktionen sind unverändert. Die folgenden Punkte haben Vorrang vor den historischen RC13-Hinweisen weiter unten.

- Card Library wählt automatisch eine Karte aus und zeigt ihre lokale PNG-Vorschau. Aus dem konfigurierten Datenordner: `datos/cartas/arte/hd/001.png` (Beispiel ID 1), danach `datos/cartas/arte/001.png`. Die exakten Pfade der Kartendefinition werden bevorzugt; wenn dort kein Pfad steht, wird die Karten-ID für den jeweiligen Standardpfad verwendet. Keine Grafikdownloads, keine Kopien und kein Digi-API-Zugriff für Deckbox. Fehlende PNGs werden ausdrücklich angezeigt.
- Wishlist-Reiter ist auch bei fehlendem Katalog erreichbar. In Card Library eine Karte auswählen, Target copies einstellen, Add to Wishlist drücken. Open Wishlist öffnet die Liste. Set target ändert die Zielanzahl, Remove löscht den Eintrag. Speicherung wie bisher in lokalen Desk-Einstellungen. Kartenbesitz bleibt unbekannt; Zielanzahl ist keine bestätigte Fehlmenge.
- Wishlist-Knöpfe liegen oberhalb der wachsenden Inhaltsbereiche. Boosterquellen und Modellwahrscheinlichkeiten erscheinen in der scrollbareren Kartendetailansicht. Die Diagnose zählt lokale HD-, Standard- und fehlende Bilder pro in dieser Sitzung angefragter Karte, ohne absolute Pfade oder persönliche Wunschliste zu exportieren.
- Windows-Feldtest: Card Library öffnen, mehrere Karten auswählen, Wishlist hinzufügen/ändern/entfernen, App neu starten. Anschließend Logs exportieren. Kein neuer Datenbankimport erforderlich, wenn der RC13-Katalog gültig ist.
- 293 Unit-Tests, 37 GUI-Tests und isolierter Linux-Starttest erfolgreich. Native Windows-EXE und DPI-/Feldtest ausstehend.

## RC13-Hintergrund (historisch)

# Tamers Handbook v0.7.0-rc13 / Tamers Desk – Inventory, Quest & Card Foundation

Entwicklungs-Testversion auf RC12 mit einer gemeinsamen Reader-Instanz. Kein fertiges öffentliches Release. Die Asuka-Oberfläche bleibt Standard; die ältere Handbook-Ansicht bleibt im selben Prozess erreichbar. Keine Änderungen oder automatischen Eingaben im Spiel, kein automatischer Upload. Digi-API bleibt auf Digipedia-Porträts beschränkt.

## Installation

1. Das Buildkit vollständig in einen neuen Ordner entpacken und `Build_Windows_EXE.bat` unter Windows x64 ausführen. Nach Unit-/GUI-Tests und dem eingefrorenen Starttest entsteht `release/Tamers_Handbook_v0.7.0-rc13.1_Windows_x64.zip`. Dieses vollständig entpacken; `_internal` nicht löschen. Python 3.10+ x64 mit Tkinter ist nur zum Erstellen der EXE erforderlich.
2. `TamersHandbook.exe` starten. Vorhandene Einstellungen und Datenbanken unter `%LOCALAPPDATA%/TamersHandbook` (bzw. Legacy-Ordner) bleiben erhalten. Layout und lokale Planungsdaten liegen unter `%LOCALAPPDATA%/TamersDeskUI/settings.json`.
3. Falls erforderlich: Settings > Nickname und vollständigen PranexWorld-Clientordner einstellen. Tools & Diagnostics > Update Database startet eine normale lokale Prüfung. Der erweiterte Katalog wird aus der bestehenden fingerprintgebundenen SQLite-Dateitabelle projiziert, nicht als zweite Spiel-Datenbank angelegt. Kein erzwungener Neuaufbau und keine Neuinstallation der PNGs.
4. Tools & Diagnostics > Open existing Handbook controls öffnet weiterhin die bisherige Oberfläche und die Begegnungs-Testmarkierungen. Settings > Advanced Handbook settings / Digipedia import bleibt für Porträts verfügbar.

Die Spiel-JSONs und Originalgrafiken werden **nicht im Buildkit verteilt**. RC13 verwendet die vorhandenen Dateien im Clientordner, insbesondere `datos/campo.json`, `datos/menu-campo/objetos.json`, `datos/cartas/{cartas,reglas,rivales}.json`, `datos/textos/...`, `datos/contenido-servidor/contenido-v*.json`, `contenido/campo/objetos-custom.json`, `contenido/misiones/...` und `contenido/estados/...`. Fehlen Dateien, bleiben entsprechende Inhalte unbekannt. Die bereitgestellten Testprofile werden niemals gestartet oder als Nutzerspielstand verwendet. Die Versionsnummer des lokalen Serverkatalogs wird geprüft; eine kryptografische Signaturprüfung findet nicht statt.

## Inventory

- Durchsuchbarer Itemkatalog mit Kategorien, Originaltexten (gewählte Sprache, sonst EN), lokalen Icons, Kauf-/Verkaufspreisen, Mengenlimits, Effektdefinitionen und rohen Ausrüstungseigenschaften/Setboni. Der aktuelle lokale PranexWorld-Katalog hat bei numerischen Regeln Vorrang vor den Originaldefinitionen. Die ursprüngliche lokalisierte Beschreibung und Serverbeschreibung werden getrennt angezeigt. Custom-Namen ohne Übersetzungen bleiben in der Quellsprache.
- Rucksack-/Bankregeln als statische Referenz; tatsächliche Kapazität und Mengen sind unbekannt. Keine Nullbestände aus fehlenden Daten ableiten. Favoriten und Lagerlimits bleiben lokale Planung.
- Experimentelle BIT-Anzeige aus dem bereits bekannten EstadoPartida-Feld 0x58 (nur bei validierter, frischer Kartenbindung und wiederholter gleicher Lesung; ungefähr einmal pro Sekunde). BIT-Änderungen aktualisieren das Label ohne Neuaufbau der Itemliste. Keine weiteren Vollscans. Bei Kartenverlust/Disconnect wird BIT ausgeblendet. Der Betrag wird nicht in Ereignislog oder Diagnose geschrieben.
- Lesende Typdiagnose von Historia, Flags, Vars, Objetos, Mochila und Equipado der aktiven Teamobjekte. Noch keine dekodierten Bestände oder Ausrüstungszuordnungen.

## Deckbox

- Card Library: lokale Kartendefinitionen, Kartenfarben, AP/HP, Originaleffekttexte und Kartenkunst (HD bevorzugt; wenn nicht vorhanden Originalgrafik). Preise und Händlerreferenzen aus Originalregeln sind als solche gekennzeichnet. Die Karten-/Item-IDs sind getrennt (`card:...` und `item:...`).
- Deck Builder, My Decks und Wishlist speichern ausschließlich lokale Pläne. Besitz ist unbekannt, daher werden fehlende Kopien/Bestände nicht als Null angezeigt. Zwei Originalbeispieldecks enthalten je 40 Karten; dies ist keine vollständige Prüfung der zulässigen Deckregeln.
- Booster Packs: Verknüpfung über Item-ID, mögliche Inhalte, Wunschlistenabgleich, Modellwahrscheinlichkeit für mindestens eine Kopie pro Pack. Originalmodell: sechs Slots, 16 gleichwahrscheinliche Einträge je Slot, unabhängige Auswahl angenommen. Nicht als aktuelle PranexWorld-Serverwahrscheinlichkeit verifiziert. Besitzfilter sind ohne Live-Bestand nicht nutzbar.
- My Collection bleibt ohne verifizierten Live-Zugang leer/unbekannt. Keine Suche nach nicht verifizierten Kartenobjekten.

## Quest Journal

- Statische Missionsdefinitionen werden intern indiziert; Entwicklerprofile dienen nur zur Ermittlung von Flag-Hinweisen. Katalogdefinitionen haben Vorrang. Beim Vergleich werden Extraktor-Kommentare und Herkunftsfelder ignoriert; die Definitionen werden nicht blind gemischt.
- `Add known quest`: Nur bereits im Spiel sichtbare Quest bestätigen, optional exakte Missions-ID eingeben, Namen und aktuelles Ziel selbst bestätigen/eintragen. Ein bekannter ID-Treffer liefert ausschließlich den Namen, keine weiteren Ziele/Belohnungen. `Edit objective`, `Mark complete locally`, Notizen und Tracking sind lokale Aktionen, keine Spielstandsänderungen. Das Journal ist nach Clientordner und Nickname getrennt (keine verifizierte Account-Bindung).
- Keine automatische Enthüllung zukünftiger Quests, kein echter Fortschritt aus Entwicklerprofilen, keine automatische Flag-Auswertung im Spiel. Der aktuelle Flag-Zugang ist nur eine Typdiagnose. Persönliche Journaltexte werden nicht in die neue Moduldiagnose aufgenommen.

## World Map und campo.json

- Aktuelle Karte erhält einen Namen über die explizite Katalogverknüpfung `stage.lugar_cartel -> lugares.id -> SSTNAME`; spezielle Remake-Namen werden als Quellenname verwendet. Keine unbekannten Weltkartenkoordinaten oder unbesuchten Karten als live darstellen.
- Aktuelle Karte zeigt statische Zähler für Leiterenden, Sprünge, Baumobjekte und Angelpunkte. Original-Bedingungstabelle bleibt in der lokalen SQLite-Quelle; Referenzanzahl wird erfasst, keine spekulative Auswertung von Storybedingungen.
- Angelkandidaten: Übereinstimmung von Türnummern in `campo.json` und `pesca` des Serverkatalogs sowie von Fanggruppen und Skriptkampf-Einträgen 4/7; nur dann werden vorhandene Gegnerdefinitionen und Level angezeigt. Kennzeichnung „catalog/script match; not live verified“. Keine automatische Klassifizierung der beobachteten Live-Kämpfe.
- Bäume sind statische Objekte, nicht automatisch bestätigte Trittbegegnungen. Kicking-Gegner und tatsächliche Angellevel/Varianten bleiben offen. Unterwassergebiete haben keine eigene Begegnungskategorie.

## Ein gemeinsamer großer Feldtest (Windows)

1. Vorhandenen RC12-Cache verwenden, App starten, Datenbank prüfen lassen. Startzeit, erste Karte, erstes Team und ggf. erste BIT-Anzeige beobachten.
2. Inventory: Name, Bild, Preis, Kategorien (z. B. Powerladung), BIT mit Spiel vergleichen; einen Gegenstand kaufen/verwenden, BIT-Veränderung beobachten. Ausrüstung im Spiel wechseln, das Diagnoseprogramm verändert nichts. Erwartung: Mengen/ausgerüstete Items noch unbekannt.
3. Deckbox: Kartengrafiken, Farben, Suche, Deckentwurf, Speichern/Laden, Wishlist und Boosterinhalte prüfen. Spiel-Kartensammlung und Deckmenü normal öffnen, ggf. Booster normal öffnen; Besitz wird in RC13 noch nicht gelesen. Wahrscheinlichkeit ist ein Originalmodell.
4. Quest Journal: eine bereits enthüllte Quest eintragen, Ziel ändern, lokal abschließen, App neu starten. Dabei normale Quest im Spiel annehmen und Fortschritt erzeugen; keine automatischen Questbehauptungen erwarten.
5. Aktuelle Karte und Angelinformationen prüfen; normal angeln und treten, RC10-Testmarken bei Bedarf über bestehende Handbook-Ansicht setzen. Mehrere Kämpfe, Reload Battle und schnelle Kartenwechsel. BIT soll bei ungültiger Kartenbindung verschwinden, statischer Katalog erhalten bleiben.
6. App und Spiel einmal neu starten, mehrere Pop-outs öffnen, Windows-DPI/Flackern prüfen. Die Kampfsuchgeschwindigkeit wurde in RC13 nicht verbessert.
7. Zum Schluss Tools & Diagnostics > Export Logs. Systemübersicht und Begegnungen einschließen; Export vor freiwilliger Weitergabe prüfen. `desk_integration_report.json` enthält `extended_catalog` (Quellenzahlen, Zuordnungen, offene Anbindungen) und `personal_reader` (nur Typ-/Validierungshinweise). Kein automatischer Versand, keine Rohspeicherblöcke, keine persönlichen BIT-/Inventarwerte, keine Questnotizen in diesen neuen Diagnosen. Bisherige Logs enthalten weiterhin Nickname/Sprach-/Buildangaben und optional Begegnungen.

## Offline- und Entwicklerprüfung

`python main.py` startet die Live-Integration; `--demo` ist ausdrücklich synthetisch und `--offline` verwendet leere Ansichten; `--legacy` startet die bisherige Ansicht allein. Keine zwei unabhängigen Live-Instanzen parallel betreiben. `python main.py --self-test <Pfad.json>` startet mit temporären Daten. Historische RC12- und ältere Anleitungen: `README_RC12_HISTORY.md`; Original-UI-Anleitung: `DESK_UI_ORIGINAL_README.md`.

Teststand: 293 Unit-Tests, 36 GUI-Tests, isolierter Starttest unter Linux bestanden. Zusätzlich realer, isolierter SQLite-Import der 134 ausgewählten bereitgestellten JSON-Dateien aus Items_Cards_Quests.zip und campo.json, Cache-Wiederverwendung, acht Sprachprojektionen, 427 lokale Itemgrafikreferenzen und 316 HD-Kartenreferenzen bestätigt; zwei Originalbilder geladen und vier Pop-outs geöffnet. Details in TEST_RESULTS.txt und SOURCE_VALIDATION.json. Keine echte Windows-EXE oder Live-Spielverbindung in diesem Test. Der Windows-Feldtest ist erforderlich; Live-BIT, Containerstrukturen, Besitz, Questfortschritt und Kampfsuche bleiben ausdrücklich unbestätigt bzw. offen. Vor öffentlicher Verteilung Rechte der gelieferten Asuka-UI klären.
