# Tamers Desk – Beta v1.0.1 – Animated Live Team

Versionskennung `1.0.1-beta`. Basis: Beta v1.0; unveränderte Live-Reader und Wissensdatenbank. Der Windows-Builder erzeugt `release/Tamers_Handbook_v1.0.1-beta_Windows_x64.zip`.

## Animierte Feldsprites
- Asuka Hub und Team Zone zeigen standardmäßig Idle-Animationen; im Team-Mitglied-Fenster sind Idle, Walk, Run und acht Richtungen als Vorschau auswählbar. Kein Auslesen der tatsächlichen Bewegungszustände einzelner Begleiter.
- Lokale `contenido/pelea/perfiles-custom.json`, `datos/pelea/datos/digimon.json` und `datos/pack-inicio/pack_inicio.json` bestimmen die Zuordnung. Der passende Serverkatalog hat bei der Spezies-ID Vorrang. Keine Zuordnung nach bloßem Teamslot, kein Übernehmen eines fremden Basisprofils.
- PranexWorld-NPC-Remake-PNGs aus dem dokumentierten Profilpfad bevorzugt; HD vor Standard. Für Originalpartner werden `sprite.json`, Atlas-Koordinaten, deklarierter HD-Skalierungsfaktor, Bilddauer, Fußpunkt und Spiegelung verwendet. Patamon verwendet die angegebene Idle-Animation 4.
- Sieben eigene PranexWorld-Profile mit Aktionsordnern, vier mit flachen NPC-Bildfolgen; flache Idle-Folgen zeigen das erste Bild, Walk/Run verwenden die vorhandene geordnete Bildfolge. Run kann auf Walk zurückfallen. Bei fehlenden Original- oder Remake-Sprites bisherige lokale Standbilder oder Platzhalter. Keine Digi-API-Porträts im Live Team.
- PranexWorld-Bildzeiten (Idle 250 ms, Walk 120 ms, Run 90 ms) und Alpha-Fußpunkt sind gewählte Darstellungsstandards, keine nachgewiesenen Spielzeiten. Originalzeiten stammen aus den Animationsdefinitionen. Acht Richtungen über fünf Grundrichtungen plus Spiegelung. Keine 3D-Kampfmodelle oder Trainings-Hybridbilder.
- Begrenzter Cache (24 Bildfolgen und 128 Tk-Fotos), bei Wechsel des Installations-/Katalogkontexts neu aufgebaut. Animationen werden in nicht sichtbaren Fenstern nicht weiter gezeichnet und können über Settings / Appearance / Animate team minis abgeschaltet werden. Erster Zugriff lädt die lokalen Dateien; kein zusätzlicher Speicherscan oder Netzwerkzugriff.
- 214 Original-Sprite-JSONs und 3382 Pfade im gelieferten PNG-Index geprüft. Die 19 zugeordneten Profile wurden für alle acht Richtungen und drei Aktionen mit den echten Metadaten, aber künstlichen PNGs getestet. Die tatsächlichen Grafiken, genaue optische Darstellung und Live-Spezies-Zuordnung bleiben Gegenstand des Windows-Feldtests. Nicht alle 152 Profile besitzen nachgewiesene Feldsprites. Das separat aufrufbare Legacy-Fenster bleibt unverändert.

## Installation
Buildkit in einen neuen Ordner entpacken und `Build_Windows_EXE.bat` ausführen. Die erzeugte ZIP unter `release/` vollständig entpacken, `TamersHandbook.exe` starten und `_internal` behalten. Lokale Einstellungen, Wishlist, Decks, Beobachtungen, Sprite-Zuordnungen und Datenbanken bleiben erhalten. Die Game-Daten werden aus der eigenen Installation geladen; keine Originalspieldateien oder Spielgrafiken werden im Bausatz mitgeliefert. Bei fehlender Projektion in Settings die Datenbank aktualisieren.

## Datenpriorität
Neuester anhand seiner Versionsnummer konsistenter PranexWorld-Serverkatalog ist die bevorzugte statische Quelle. Die vollständige Tabelle (auch eine leere Beziehungstabelle) ersetzt die ältere Definition. Fehlt eine Tabelle, kommen lokale Remake-Definitionen mit expliziter ID und Originaldaten als Rückfalllösung zum Einsatz. Keine pauschale Vereinigung ersetzter Beziehungen. Originaltextübersetzungen nur bei passender ID/Name und bestätigtem Textindex; lokale Geometrie und passende Beschreibungen ergänzen die Definitionen. Nicht vollständig auflösbare Vererbungen und fehlende Werte bleiben unbekannt. Die Katalogsignatur ist nicht kryptografisch geprüft. Live-Spielzustände behalten Vorrang.

## Digipedia
- 152 Partner-/Formprofile und 264 Gegnerdefinitionen aus der v15-Quelle; Suchfeld, Typfilter, My Team only, Quellenangabe, optional bereits importierte Digi-API-Porträts.
- Status- und Widerstandswerte, Profil-/Spezies-/Gegnerdefinitions-ID (getrennt), rohe Wachstumskoeffizienten, EXP-Tabellen, Techniken und Lern-/Meisterlevel, Drops, Gruppenbelohnungen, Fundorte, Starter-Packs und Trainingsinformationen.
- PranexWorld-Digitationsregeln statt ersetzter Originalbäume. Erfüllter Partnerlevel wird bei eindeutiger Übereinstimmung mit dem eigenen Team grün markiert. Weitere Werte, Formlevel, Freischaltungen, Itemanforderungen und vollständige persönliche Digitationspfade sind noch nicht live validiert. Kein generischer Digi-API-Wert ersetzt die Spielregeln.
- Statische Begegnungslevel, konfigurierte Levelspannen und tatsächlich beobachtete Level werden getrennt angezeigt. Rohwerte von Drop-Raten und Resistenzen sind keine Prozentangaben. Gruppenbelohnungen sind nicht live skaliert. Typ/Familiennamen und Bilder können bei fehlendem eindeutigen Quellnachweis fehlen.

## World Map
- 203 zugeordnete Geometrien aus `datos/mapas/<id>/mapa.json`; lokale PNG-Grafik in passender Größe, HD-Pfad bevorzugt bei passender x4-Abmessung. Karten ohne Geometrie bleiben als Gebietsübersicht nutzbar. Es handelt sich nicht um ein zusammengesetztes 3D-Weltbild, Beleuchtung/Animation/zusätzliche Ebenen sind nicht gerendert.
- Zoom, Verschieben, Locate, Reset; optionale NPC-/Boss-/Baum-/Angel-/Übergangs-/Schnellreise-Markierungen. Statische Daten, keine tatsächliche Anzeige anderer Spieler. Bedingungen mit bestätigtem Flag/Storywert ausgewertet; unbekannte Bedingungen führen zur Zurückhaltung des Markers. Keine unveröffentlichten Boss-/Staff-/VIP-Informationen bewusst freigegeben. Original-NPCs ohne eindeutigen Namen können als Actor-ID erscheinen.
- Ausgangskoordinaten werden nicht aus Ankunftskoordinaten geschätzt. Attributemasken werden erst nach Dimensions-/Histogrammvergleich akzeptiert. Nur passende lokale L-/P-PNGs; nicht passende oder fehlende Masken ergeben keine Marker. Separate PranexWorld-Polygone nur bei eindeutig zugehörigem Katalog-Übergang. 188 Maskenkandidaten in gelieferten JSON-Dateien, noch keine echten PNG-Dateien getestet.
- Spielerposition aus der bereits validierten ActorCampo-Referenz der bekannten Spielversion, X/Z als Float; Bereichs- und erneute Binding-Prüfung. Bei Kartenverlust/erkannter Kampfaktivität oder ungültigen Werten wird der Marker nicht übernommen. Kein zusätzlicher Vollscan. Nur Kandidat bis zum Windows-Feldtest. Positionswerte nicht in Diagnoseexporten oder Logs.

## Battle Reader
- Server-Kampfgruppen und Kartenzuordnungen sowie zusätzliche Gruppen als Suchhinweise im Map-Profil. Gruppen-ID, Gegnerdefinition-ID und Runtime-Spezies-ID sind getrennt. Beobachtungen bleiben erhalten. Angeln statisch zugeordnet, zusätzliche Begegnungsarten können unbekannt bleiben; kein automatisches Bestätigen von Trittbegegnungen anhand eines Baumes.
- Statische Resistenzen nur bei eindeutigem Namen und ohne vorhandene Live-Resistenzen, klar als statisch bezeichnet. Aktuelle Level, HP, MP und bestätigte Kampfidentität bleiben unverändert. Kein Ausschluss unbekannter Gegner. Eine Beschleunigung der tatsächlichen Kampfsuche ist nicht gemessen.

## Feldtest
1. Spiel und Beta v1.0 starten. Nach vorhandener Datenbank die Digipedia öffnen; My Team, Veemon-/Gabumon-Digitationsregeln, Techniken und Gegnerdaten vergleichen.
2. World Map öffnen; Central Park oder Asuka City testen. Spieler bewegen, Zoom/Locate, Marker einzeln ein-/ausblenden, Karte wechseln. Hintergrund, X/Z, Richtung und Übergänge mit Spiel vergleichen. Fehlende PNGs/Marker sind möglich, bitte Diagnose ergänzen.
3. Wildkampf, Angeln und Treten prüfen; Gegnername, Live-Level und statische Widerstandsanzeige vergleichen. Auch einen Kampf direkt nach Kartenwechsel testen.
4. Inventory, Wishlist und Booster als Regression prüfen. Diagnose exportieren, insbesondere wenn die Kartengrafik, Position oder Kampfzuordnung fehlt.

## Teststand und Grenzen
Mit gelieferten JSON-Dateien geprüft: 294 ausgewählte Quell-JSONs, v15, 152 Profile, 264 Gegner, 407 Gruppen, 688 Techniken, 59 Digitationsregeln, 12.096 Kampfzuordnungen, 172 Stages mit Kandidaten, 203 Karten, 188 Maskenkandidaten, 941 statische Markerkandidaten, 24 Trainingsarten, 427 Items und 316 Karten. Alle acht Sprachcodes plus PT-Alias projiziert. Testinstallation mit Platzhalter-EXE für den reinen SQLite-Import, nicht ausführbar. Automatische Tests: siehe TEST_RESULTS.txt. Native Windows-EXE und echter Live-Spielbetrieb hier nicht getestet. Neue Reader-Funktionen sind weiterhin experimentell. Inventory/Deckbox-Reader auf RC14.1 unverändert; keine Schreibzugriffe, automatische Eingaben oder Uploads.
