# Tamers Desk v0.7.0 RC14.1 – Inventory & Reader Progress Hotfix

## Installation
Buildkit in einen neuen Ordner entpacken und `Build_Windows_EXE.bat` ausführen. Die erzeugte ZIP unter `release/` vollständig entpacken, `TamersHandbook.exe` starten und `_internal` behalten. Bestehende Einstellungen, Wishlist, lokale Decks, Datenbanken und Reader-Profile bleiben erhalten. Es werden keine neuen Originalspieldateien mitgeliefert.

## Änderungen
- Inventory zeigt ausschließlich Items mit positivem, stabil ermitteltem Live-Bestand. Ohne verifizierten Lesekandidaten bleibt die Liste leer und meldet, dass die Besitzmengen noch nicht verfügbar sind. Der Demo-Modus bleibt ausdrücklich gekennzeichnet. Die statischen Itemdefinitionen bleiben intern für Preise, Ausrüstung, Booster und Questanforderungen vorhanden.
- Stückzahlspalte `Quantity` mit eigenem Mindestplatz und rechtsbündigen Zahlen. Nullbestände und unbekannte Mengen werden nicht als besessene Gegenstände dargestellt.
- Dictionary-Reader: zusätzlich zur klassischen nullbasierten Bucket-Variante mit -1 als leer werden einsbasierte Bucket-Köpfe mit 0 als leer unterstützt, sowohl mit klassischer als auch mit kodierter Free-List. Eintragsketten, Hash-Zuordnung, vollständige Abdeckung, gelöschte Einträge, doppelte Schlüssel und zwei konsistente Messungen werden weiterhin geprüft. Widersprüchliche Varianten werden abgelehnt. Keine Annahmen über physische Inventar-Slots.
- Diagnose enthält pro Variante den Ablehnungsgrund, Feldpositionen, Entry-Stride, Bucket-Array-Länge und Marker-Typen. Keine persönlichen Itemmengen, Schlüsselwerte oder Speicheradressen werden hinzugefügt.
- Untere Infozeile im Asuka Hub: Reader-Phase und gemessene Prozentzahl für den aktuellen Suchdurchlauf; Validierung, Verbindungsaufbau und Wiederherstellung; Fortschritt bei Battle-Suchphasen; animierter Wartebalken ohne Prozentangabe, wenn kein Gesamtwert verfügbar ist. Der Hintergrund wird bei reinen Fortschrittsänderungen nicht neu geladen. 100 % Ready steht für den validierten Karten-/Team-Reader, nicht die Fertigstellung sämtlicher experimenteller Module.
- Kartenreader, Wishlist, Battle-/Map-Reader, Sprite- und Datenbankzugriffe bleiben unverändert. Item-/Booster-/Questprojektion verwendet wie bisher denselben Live-Bestand.

## Grundlage
Diagnose `Tamers_Handbook_Yuri_20261207_034003_Diagnose.zip` (RC14): `desk_integration_report.json` meldet Runtime-Feldlayouts für Objects, Flags und Vars; Objects/Flags scheitern mit `bucket_hash`, Vars mit `bucket_chain`. Kartenarray 317 Einträge ist stabiler Kandidat. Rucksack/Ausrüstung stabile Kandidaten. Erste Team-Erkennung nach 74,182 s. Die alternative Bucket-Kodierung ist eine plausible Ursache, aber noch nicht im aktiven Spiel belegt.

## Feldtest
1. Spiel und RC14.1 starten. Reader-Fortschritt unten im Hub beobachten, bei bereitgestelltem Gesamtwert muss er mit der Phase voranschreiten.
2. Inventory öffnen: bis zum gültigen Bestand keine statischen Itemzeilen. Sobald der Bestand bestätigt ist, Mengen und Items mit dem Spiel vergleichen.
3. Ein Item verkaufen, mindestens drei Sekunden warten und zurückkaufen; Booster öffnen. Bei vollständigem Verbrauch/Verkauf muss der Eintrag verschwinden. Deckbox-Bestand mitprüfen.
4. Wenn weiterhin keine Mengen erscheinen: Diagnose exportieren. Die neuen Chain-Failures und Layoutdaten sind für die weitere Untersuchung vorgesehen.

## Teststand und Grenzen
318 Unit-Tests, 41 GUI-Tests (Linux/Xvfb), isolierter Quellcode-Starttest und ZIP-Integritätsprüfung bestanden. Die neue Dictionary-Variante wurde mit simulierten Speicherobjekten geprüft; Windows-Build und tatsächliche Inventar-/Questwerte müssen noch im Feldtest bestätigt werden. Keine zusätzlichen vollständigen Speicherscans, keine Spielschreibzugriffe oder automatischer Versand. Keine Aussage über eine tatsächliche Beschleunigung der Initialisierung. Siehe auch README_RC14_HISTORY.md für den unveränderten Funktionsumfang von RC14.
