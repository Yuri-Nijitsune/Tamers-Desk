# Tamers Desk v0.7.0 RC14 – Dynamic Inventory & Item State Manager

## Installation
Buildkit in neuen Ordner entpacken, `Build_Windows_EXE.bat` ausführen. Die erzeugte ZIP unter `release/` vollständig entpacken, `TamersHandbook.exe` starten und `_internal` behalten. Bestehende Einstellungen, Wishlist, lokale Decks, Datenbanken und Reader-Profile bleiben erhalten. Keine originalen Spielbinärdateien oder neuen Spieldateien werden mitgeliefert. Kein erneuter Import erforderlich, wenn der Installationsindex gültig ist.

## Neu
- Dictionary-Feldbeschreibungen aus der geladenen Klasse lesen (GameAssembly-Version gebunden): Positionen der Felder, Elementklasse und Entry-Stride werden anhand der Laufzeitmetadaten geprüft. Der bisherige Layout-Kandidat bleibt ausschließlich bei nicht verfügbaren Feldbeschreibungen als Rückfall erhalten.
- Alle aktiven Bucket-Ketten und die Free-List vollständig validieren, unabhängig von Entry-Position/Reihenfolge. Zwei identische Messungen innerhalb des Containers und zwei stabile Reader-Samples sind Voraussetzung. Keine zusätzlichen vollständigen Speicherscans; keine Prozessschreibzugriffe oder Methodenaufrufe.
- Eine gemeinsame Itemprojektion nach exakten numerischen Item-IDs. Unbekannte numerische IDs separat anzeigen, nicht blind `0x8000` maskieren. Nicht nachgewiesene Mengen bleiben unbekannt. Die Option Owned only zeigt ausschließlich bestätigte positive Mengen.
- Keine echte physische Inventar-Slotliste bestätigt: Der Dictionary-Zugriff ermittelt Gesamtmengen pro Schlüssel. Bei mehrdeutigen normalisierten Schlüsseln erfolgt keine erfundene Addition. Game order bezeichnet vorerst die Katalogreihenfolge, nicht bestätigte Spielslots.
- Deckbox: Booster-Mengen aus demselben Bestand, auch bei geöffnetem Fenster aktualisieren. Filter auf sicher vorhandene Booster möglich; Kartendetails zeigen Bestand möglicher Booster. Die grüne Wishlist-Markierung bleibt unverändert.
- Quest Journal: explizite `pago.objetos`-Anforderungen erst anzeigen, wenn akzeptierte Quest und belegte Ziel-/Abgabephase durch Liveflags nachgewiesen sind. Bei fehlenden expliziten Flags wird eine vollständige sequenzielle Flaggruppe nur dann als Kandidat verwendet, wenn ein mitgeliefertes Entwicklerprofil alle Flags und geforderten Gegenstände enthält. Keine Testprofile als Spielstand übernehmen. Erfüllte Anforderungen mit Haken; Inventar zeigt ◆ an benötigten Gegenständen. Besitz bedeutet nicht Questabschluss.
- Diagnose: getrennte Dictionary-Layout-/Ablehnungsgründe und aggregierte Zähler für stabil beobachtete Bestandszunahmen/-abnahmen, neue/entfernte IDs. Keine Itemnamen, persönlichen Mengen, BIT-Werte, Questflags oder Speicheradressen in den neuen Diagnosedaten. Transaktionsursache (Kauf, Verkauf, Verbrauch, Beute) wird nicht geraten.
- Bestehende BIT-, Rucksack-, Karten-, Team-, Battle- und Sprite-Funktionen beibehalten; Digi-API nur Digipedia.

## Feldtest
1. Inventory, Deckbox > Booster Packs und Quest Journal öffnen. Warten, bis Karte/Team erkannt sind. Itemliste und Mengen mit dem Spiel vergleichen.
2. Einen Gegenstand verkaufen, mindestens 3 Sekunden warten und zurückkaufen. Erneut warten; auch neue Gegenstände und vollständig verbrauchte/verkaufte Items ausprobieren.
3. Booster öffnen; prüfen, ob Anzahl im Inventory und Booster-Reiter sinkt und neue Karten erkannt werden.
4. Wenn möglich Inventar sortieren oder unterschiedliche Reihenfolge durch Käufe/Erhalt erzeugen. Bestände müssen unabhängig von der Position gleich bleiben.
5. Aktive Quest mit bereits freigegebener Abgabeanforderung testen, Items erhalten/abgeben und die Anzeige vergleichen. Ausrüstung und BIT prüfen.
6. Karte wechseln, Spiel/Handbook neu starten, vollständiges Diagnose-ZIP exportieren. Sind Mengen unbekannt, bitte ebenfalls exportieren. Persönliche Bestände werden nicht automatisch exportiert.

## Grenzen
RC14 wurde unter Linux mit simulierten Speicherobjekten und echten statischen Spieldateien geprüft. Native Windows-EXE und echtes IL2CPP-Dictionary-Layout sind noch zu testen. Das Layout der FieldInfo-Zugänge ist durch die bereitgestellte DLL belegt; die tatsächlichen Laufzeit-Feldbeschreibungen, Entry-Offsets und Keys bleiben Kandidaten. Der Reader unterstützt weiterhin das aus der signierten HashCode-Felddefinition abgeleitete klassische Bucket-/Free-List-Modell; andere Laufzeitvarianten werden abgelehnt und diagnostiziert. Kein Bank-Reader, keine bestätigte separate Slot-/Stackliste, keine vollständige automatische Questverwaltung. Keine neuen Battle- oder Map-Reader-Änderungen.

## Tests
312 Unit-Tests, 40 GUI-Tests, isolierter Starttest sowie Originaldaten-Import (134 Quelldateien, acht Sprachen, 427 Items, 316 Karten, 35 Booster) bestanden. Siehe TEST_RESULTS.txt und DICTIONARY_METADATA_VALIDATION.json. Windows-Feldtest erforderlich.
