# Tamers Desk v0.7.0 RC13.4 – Wishlist Hotfix

## Installation
Buildkit in einen neuen Ordner entpacken und `Build_Windows_EXE.bat` ausführen. Die erzeugte ZIP unter `release/` vollständig entpacken, `TamersHandbook.exe` starten und `_internal` behalten. Bestehende Einstellungen, Wishlist, lokale Decks, Datenbanken und Reader-Profile bleiben erhalten.

## Änderung
Deckbox > Wishlist zeigt in der neuen Spalte Done einen grünen Haken, sobald der aktuelle, gültige Kartenbestand die Zielmenge erreicht oder überschreitet. Der Haken wird aus dem Live-Snapshot abgeleitet und nicht separat gespeichert. Bei sinkendem Bestand, höherer Zielmenge, fehlender Kartenreferenz oder Offline-Zustand verschwindet er wieder. Wünsche werden nicht automatisch gelöscht. Die Suche erhält die Statusanzeige. Die Detailansicht zeigt den Status in Textform. Im ausdrücklich gewählten Demo-Modus werden nur Demowerte verwendet.

Die Reader und Datenbanklogik bleiben gegenüber RC13.3 unverändert. Lokale Kartengrafiken aus PranexWorld und Digi-API ausschließlich in Digipedia bleiben erhalten.

## Feldtest
1. Wishlist öffnen, eine Karte mit bekannter Besitzmenge auswählen.
2. Ziel auf die Besitzmenge setzen: grüner Haken. Ziel darüber setzen: kein Haken.
3. Booster öffnen und Zielerreichung beobachten. Suchfilter verwenden. Nach Neustart müssen die Wünsche erhalten sein.
4. Bei unbekanntem Live-Bestand darf kein erfüllter Wunsch angezeigt werden.

## Diagnose RC13.3 (07.12., 03:06)
Stabiler Kartenbestand-Kandidat: Int32[317], statische Service-/Store-Zugänge; direkte Kampfcontroller-Referenz wurde im Reader-Bericht verwendet. Erste Karte 3,697 s, Team 3,965 s. Die drei ausgewiesenen Hinweis-bis-Kandidat-Messungen liegen bei 4,945–5,397 s. Vollscans kommen weiterhin vor. Bag und Ausrüstung sind stabile Kandidaten; Items/Flags/Vars nicht vollständig lesbar. Keine neuen Reader-Änderungen in RC13.4.

## Tests
307 Unit-Tests, 39 GUI-Tests sowie Linux-Quellcode-Starttest erfolgreich. Native Windows-Build und Live-Test des Wishlist-Hotfixes stehen aus. Siehe TEST_RESULTS.txt. Bisherige RC13.3-Technik und Feldtestanleitung: README_RC13_3_HISTORY.md.
