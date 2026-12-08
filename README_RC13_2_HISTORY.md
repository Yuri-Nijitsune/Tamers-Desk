# Tamers Handbook v0.7.0 RC13.2 – Live Deckbox (experimentell)

Ersetzt RC13.1. Diese Version konzentriert sich auf die persönliche Kartensammlung. Der bisher geplante Map Transition Filter und die Battle-Reader-Optimierung sind nicht enthalten.

## Installation

Buildkit vollständig in einen neuen Ordner entpacken. `Build_Windows_EXE.bat` unter Windows x64 ausführen. Nach den Unit-/GUI-Tests und dem eingefrorenen Starttest entsteht `release/Tamers_Handbook_v0.7.0-rc13.2_Windows_x64.zip`. Vollständig entpacken; `_internal` behalten. Bestehende Benutzerdaten werden wiederverwendet. Python 3.10+ x64 mit Tkinter ist nur für den Build erforderlich.

## Live Deckbox

- My Collection: Besitzmengen, Anzahl unterschiedlicher Karten und Gesamtzahl der Kartenkopien.
- Card Library: vorhandene und fehlende Karten; Wishlist: Zielmenge und fehlende Kopien; Booster Packs: Abgleich mit der Wishlist. Booster-Bestand bleibt unbekannt, bis das Live-Inventar angebunden ist.
- My Decks: erkannte Spieldecks (nur lesend) getrennt von lokal erstellten Deckentwürfen.
- Lokale PNG-Dateien aus der konfigurierten PranexWorld-Installation (HD bevorzugt) und vorhandene Wishlist bleiben unverändert. Keine Spielstandsänderungen, Downloads oder neuen persistenten Kartensammlungsdaten.

## Technische Grenzen

Experimenteller Reader auf Basis der gelieferten `field_offsets.json` und der bestätigten Karten-IDs 1..316 in `cartas/cartas.json`. Nur für den bekannten Build 7e955cb53b2a10b25efa9e78da6ca8531c84ed35e00989a95150a1e088c22e01. Nutzt den bestehenden lesenden Reader; keine zweite Prozessverbindung. Sucht typisierte, mit dem aktiven CampoRaiz verbundene Sitzungsobjekte (maximal 8 MiB im Umfeld, frühestens alle 15 Sekunden bei unverändertem Anker). Prüft SesionRed.Cartas, Rückreferenz der ColeccionCartasRed und ColeccionCartas.Iniciada. Das angenommene Layout für Copias ist ein typisiertes ganzzahliges Array mit 317 Einträgen, Index 0 = 0. Das Layout und die tatsächlichen Verknüpfungen sind im echten Spiel noch nicht bestätigt. Nur vollständige, zweimal gleich gelesene Kandidaten werden angezeigt, als experimentelle Live-Werte. Andere Layouts (z.B. Dictionary) werden nicht als Besitz interpretiert; keine geratenen Bestände. Deck-Container nur bei typisiertem Array/List und typisierten Kartenarrays; ansonsten bleibt der Deckbestand unbekannt. PvP-Deckauswahl noch nicht gelesen. Kein zusätzlicher Vollscan. Keine Kontodaten oder Zugangsdaten gelesen, keine Serveranfragen. Bei ungültigem Kartenanker oder Verbindungsverlust werden die Live-Werte verworfen.

## Feldtest

1. Spiel öffnen, Team-Reader initialisieren lassen. Deckbox > My Collection öffnen und bei Bedarf im Spiel einmal die Kartensammlung öffnen.
2. Anzeige der unterschiedlichen Karten und Gesamtzahl sowie einige einzelne Mengen mit dem Spiel vergleichen.
3. Einen Booster öffnen oder eine Karte kaufen, Mengenänderung vergleichen. Wishlist-Zielmenge setzen, fehlende Kopien prüfen.
4. My Decks öffnen und Kartenzahl/Decknamen vergleichen. Lokale Entwürfe müssen getrennt bleiben.
5. Karte wechseln, Spiel beenden; keine fremden oder veralteten Live-Mengen anzeigen.
6. Tools & Diagnostics > Export Logs. Diagnose `card_probe` in reader_report.json sowie `card_reader` in desk_integration_report.json enthalten ausschließlich Status/Route/Containerform, keine persönlichen Mengen/Decknamen.

Status: `no_active_session` = kein typisierter aktiver Sitzungsanker gefunden; `collection_unavailable` = Kartendienst/Sammlung nicht plausibel oder noch nicht initialisiert; `copies_layout_unconfirmed` = unbekannte Containerform; `stabilizing` = erste Messung; `stable_candidate` = wiederholt plausibler Kandidat; `catalog_id_mismatch` = Abweichung vom lokalen Katalog; `unsupported_build` = andere Spielversion. Der Build ist ein Feldtest, keine verifizierte öffentliche Veröffentlichung.

## Tests

299 Unit-Tests, 38 GUI-Tests und isolierter Linux-Starttest bestanden. Windows-Build und Live-Abgleich stehen aus. Die Tests simulieren ein mögliches Layout, beweisen es nicht für das Spiel.
