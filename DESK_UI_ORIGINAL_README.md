# Tamers Desk – Asuka UI v0.1.0

**Status: eigenständig lauffähiger UI-Prototyp / Integrationsgrundlage, kein fertiges PranexWorld-Release.**

Diese Version enthält den zuletzt abgestimmten Asuka-Schreibtisch mit leerer Team Zone als Hintergrund, anklickbare Labels und Gegenstände, unabhängige Pop-out-Fenster und die drei temporären Mini-Modelle aus „Tamers Desk – Live-Betrieb“. Die Oberfläche ist Englisch. Tamers Handbook bleibt die Basis für Reader, Datenbanken und Spielinformationen; diese Version greift selbst nicht auf den Spielprozess zu.

## 1. Start

Voraussetzungen: Python 3.10+ mit Tkinter und Pillow (für skalierbare PNGs). Auf Windows genügt normalerweise der offizielle Python-Installer mit aktiviertem Tcl/Tk. Python muss über `py` erreichbar sein, wenn die Batch-Datei verwendet wird.

1. ZIP vollständig entpacken.
2. `Start_Tamers_Desk.bat` starten. Beim ersten Start wird eine lokale `.venv` angelegt und Pillow installiert (Internet erforderlich für die Installation, nicht für den Demo-Betrieb).
3. Gegenstände oder ihre Labels anklicken. Die Fenster können gleichzeitig geöffnet, verschoben und in ihrer Größe verändert werden. Der Digivice besitzt einen eigenen Griff unten rechts; auf Windows soll die Außenfläche transparent sein. Andere Systeme verwenden ein rechteckiges natives Fenster mit achteckigem Innengehäuse.

Manuell, auch unter Linux (ggf. Systempaket `python3-tk` installieren):

```sh
python -m pip install -r requirements.txt
python main.py
python main.py --offline
python main.py --state test-settings.json
```

Der Standardstart verwendet **ausschließlich synthetische DEMO-Daten**. `--offline` zeigt leere Ansichten ohne Daten. Weder Demo noch Offline öffnen einen Spielprozess, laden Webseiten, senden Logs oder ändern das Spiel. Der Demo-Nickname ist nicht erforderlich; Live-Ersteinrichtung muss einen Nickname und einen gültigen Client-Ordner verlangen.

## 2. Bedienung und vorhandene Funktionen

- Asuka-Hub: proportionale Skalierung mit erhaltener Bildgeometrie; Labels und Gegenstände besitzen getrennte Klickzonen. Hover markiert das Label; Tab/Enter erlauben die Tastaturauswahl. Auch Minimize, Maximize, Close und Settings im Artwork sind anklickbar. Zusätzlich gibt es native Fensterdekorationen.
- Pop-outs: jedes Modul höchstens einmal, Teammitglieder jeweils separat; Größen, Positionen und beim Programmende geöffnete Fenster werden lokal gespeichert. Keine automatische Vergrößerung bei Datenänderungen. Reset in Settings → Appearance. Bei Mehrmonitor-Konfigurationen können wiederhergestellte Fenster auf den Hauptbildschirm begrenzt werden.
- Live Team: Agumon, Gabumon, Renamon als vektorbasiert erzeugte PNG-Minis mit Bewegung und Schatten, Hover für Name/Level, Klick für Details, Doppelklick für Digipedia. Settings → Appearance deaktiviert Bewegung. Keine echten 2,5D-Laufzyklen oder Bones.
- Alle 12 Modulfenster plus individuelle Teamfenster sind implementiert; Suchfelder, Filter, Listen, Wishlist, Deckentwürfe, Notizen und manuelle Aktivitätsstatus sind lokal bedienbar.
- News-Monitor und untere Statusleiste überschreiben die im Artwork fest eingebrannten Beispieltexte mit UI-Daten. Die Icons und übrigen Labels sind weiterhin Teile des Hintergrundbildes.

## 3. Dateien und Zuständigkeiten

| Datei | Aufgabe | Integration |
|---|---|---|
| `main.py` | Start, Auswahl Demo/Offline/Backend | Backend-Factory angeben oder `run()` direkt aufrufen |
| `tamers_desk/ui.py` | Hub, Hotspots, Fensterverwaltung, Mini-Rendering, Tech-Scanner | Asset-Auflösung und optional native Windows-Integration ergänzen |
| `tamers_desk/views.py` | Alle übrigen Pop-outs, Filter und lokale Bedienlogik | echte Daten über normalisierten Snapshot; fehlende UI-Details ergänzen |
| `tamers_desk/backend.py` | `Backend`-Vertrag, Demo/Offline, Questfilter und Boosterabgleich | Live-Adapter implementieren, Demo niemals als Live ausgeben |
| `backend_example.py` | Beispiel einer threadsicheren Cache-/Queue-Brücke | vorhandene Handbook-Services anschließen; Worker selbst starten |
| `tamers_desk/state.py` | atomare Speicherung von lokalen Einstellungen | bei Bedarf mit vorhandener Handbook-Konfiguration migrieren |
| `snapshot_example.json` | vollständiges Beispiel der Datenstruktur | nur als Schema-Beispiel, keine Spieldaten |
| `assets/asuka.png` | abgestimmtes Asuka-Hintergrundbild | alternativ später neue Theme-Datei + passende Hotspots |
| `assets/*.png`, `*.svg` | temporäre Minis und Gegner-Sprite | Originalassets nach Freigabe und ID-Zuordnung ersetzen |
| `tests/` | Kernlogik- und GUI-Smoke-Tests | für spätere Integration erweitern |

## 4. Modul für Modul: Was noch angebunden werden muss

| Modul / Schaltfläche | Snapshot-Schlüssel | Anzubindende Funktionen / Datenquellen |
|---|---|---|
| **Rankings** – Bilderrahmen | `rankings` | Offizielle Rankings-Quelle, 7 Kategorien (Digimon Level, Story, Bosses & Leaders, Duels, Collection, Hours Played, Clans), All Time/Weekly, Ränge inklusive Gleichständen, Top 50. Cache, Abruffehler und Zeitstempel ergänzen. UI sortiert nach geliefertem Rang; sie berechnet keine Rangplätze. |
| **News & Updates** – Monitor | `news` | Offizielle News/Events/Game Updates sowie eigene Tamers Desk Updates. Stabile Artikel-ID, Kategorie, Datum, Titel, Body, URL. Cache, Offline-Altdaten und echte Links ergänzen. Gelesen-Status lokal; Monitor zeigt erste vier Artikel. |
| **Activity Calendar** – Kalender | `activities` | Tägliche NPC-Kämpfe, Raids, Events, bekannte Resetzeiten und Grenzen. Teilnahme, Sieg und Belohnungsabholung separat erkennen. Datumsbezug und Zeitzone vom Server liefern, nicht vermuten. Manuelle Korrekturen lokal über `activity_overrides`; automatische Erkennung und Kalenderübersicht fehlen. |
| **Digipedia** – Buch | `digimon`, `team` | Handbook-Digimon-DB: Stats, Resistances, Locations, Drops, Digivolution, Techniques, Sprite-ID. Encounter-DB: beobachtete Min-/Max-Level je Gebiet und Walking/Fishing/Kicking. Originaldaten bevorzugen, PranexWorld-Abweichungen ergänzen. Underwater vorerst nicht integrieren. Digivolutionsanforderungen und Live-Fortschritt aus Teamdaten aufbereiten. |
| **Digivice / Live Battle** – Scanner | `battle`, `connection` | Vorhandenen Battle Reader anbinden: Kampfstart/-ende, aktueller Gegner, Level, HP/MP (inkl. Maxima falls bekannt), Status, Typ, Stats, Resistenzen, Sprite-ID. `reload_battle` an vorhandene Rescan-Logik weiterleiten. Bei Kartenwechsel und Angeln keine falschen Kampfzustände. Unbekannte Werte als `null` liefern. Kein Battle Probe im öffentlichen UI. |
| **Inventory** – Rucksack | `inventory` | BITS, Item-ID, Menge, Spielreihenfolge, Original-Itemdaten, Effekte, Preise, Ausrüstungsboni, Bezugsquelle, Originalsprites. Genau die Spielkategorien: Items (Consumables/Booster Packs als Schnellfilter), Equip (Weapons/Armor/Accessories), Special Items. Favoriten/Low-Stock-Grenzen lokal; Bestandswarnungen im Hub später anschließen. Keine Itemaktionen im Spiel. |
| **Quest Journal** – Notizblock | `quests` | Aktuell bekannte Hauptquest separat oben, Nebenquests, wiederholbare Aufgaben, abgeschlossene Quests. Nur nachweislich freigegebene Namen, aktuelle Ziele, Fortschritt, bekannte Belohnungen. Sichtbarkeitsflags ausdrücklich setzen. **Kein Quest Guide, keine zukünftigen Ziele, keine unbekannten Belohnungen, kein Gesamtstory-Fortschritt.** Lokale Notizen und Tracking. |
| **World Map** – Wandkarte | `map`, `connection` | Offizielle Weltkarte nach Fertigstellung, Map-ID→Kartengebiet und Koordinaten, sichere Gebietsverbindungen und Begegnungen. UI im Querformat, Zoom/Pan und Seitenleiste. Derzeit generischer Kartenrenderer; Grafik muss in `drawmap()` ersetzt werden. Keine eigenen Marker und keine automatische Navigation. |
| **Deckbox / Card Game** – Kartenbox | `cards`, `boosters`, `inventory`, `deck_rules` | Kartensammlung mit stabiler ID und Anzahl, Originalkartenbilder, Kartentyp, Werte, Effekte, bekannte Booster-Kartenpools und ggf. bestätigte Dropchancen. Booster-ID muss der Item-ID im Inventar entsprechen. Deckregeln (Größe, Limits etc.) vom Spiel beziehen; Validierung noch nicht implementiert. Lokale Planung, Wishlist, fehlende Kopien und Boosterabgleich sind vorhanden. Keine Änderungen an Spieldecks. |
| **Tools & Diagnostics** – Terminal | `connection`, `status`, `modules`, `databases`, `reader`, `logs` | User Mode nur einfacher Status, Update Database, Send Logs. Developer Mode zusätzlich Status, DB, Performance, Logs, Reader, Data Manager, Troubleshoot, ZIP-Export. Datenbankupdate, tatsächliche Messwerte, Reparaturaktionen und Diagnose-API implementieren. |
| **Settings** – Zahnrad | lokal + `settings_changed` | Client-Ordner statt EXE, optional Originaldaten, Nickname, Sprache, automatische Verbindung und Notification-Einstellungen. Live-Setup mit Pfadprüfung, vollständige Sprachliste/Übersetzungen, native Benachrichtigungen und ggf. Autostart ergänzen. Layout und Animationen funktionieren lokal. |
| **Live Team Tracker** – Team Zone / Minis | `team` | Bestehenden Team Reader anbinden: stabile Mitglieds-ID, Digimon-ID/Asset, Level, HP/MP, EXP, Attribute, Status, Stats, Ausrüstung, ggf. Digitation. Original-Mini-Modelle/Texturen/Animationen nach Freigabe des Devteams integrieren. Aktuelle Platzhalter bewegen sich entlang einfacher Wege. |

## 5. Integrationsvertrag

Das UI soll keinen zweiten unabhängigen Memory-Scanner starten. Tamers Handbook bleibt Besitzer von Game State, Reader, DB und Logs. Der Adapter überführt diese Daten in die gemeinsame, nur lesbare Struktur. Alle IDs sind stabile Strings, Werte sind JSON-kompatibel. Fehlende Werte `null`/fehlende Felder statt erfundener Nullwerte; unbekannte Listen leer. Die jeweiligen Pop-outs zeigen fehlende Daten als leer/unknown, nicht als bestätigte Spielinformation.

```python
from tamers_desk.ui import run
from backend_example import HandbookBridge

bridge = HandbookBridge()
# In bestehendem Worker: bridge.publish(normalized_snapshot)
# Worker muss auch bridge.actions abarbeiten und Ergebnisse publizieren.
run(bridge)
```

Oder einen eigenen Adapter als Python-Modul starten:

```sh
python main.py --backend my_handbook_adapter:create_backend
```

Der Adapter erfüllt zwei Methoden:

```python
snapshot() -> Mapping[str, Any]
request(action: str, payload: Mapping[str, Any]) -> Mapping[str, Any]
```

- `snapshot()` liefert schnell einen konsistenten, threadsicheren **Cache**; kein Prozessscan, kein HTTP und keine DB-Migration im GUI-Thread. Polling alle 500 ms. Nur die betroffenen Pop-outs werden bei Änderungen neu gerendert.
- `request()` reiht Aktionen ein und kehrt sofort zurück. Ergebnis `{'state': 'queued'|'ok'|'error', 'message': '...'}`. `queued` bedeutet nicht abgeschlossen. Ein echter Worker muss Fortschritt, Erfolg oder Fehler wieder in `status`/`logs` publizieren. UI-Aktualisierung muss im Tk-Hauptthread bleiben.
- `mode` ist `demo`, `offline` oder `live`. Live nur bei echter Datenquelle; bei Readerfehlern auf offline wechseln, statt Demodaten einzusetzen.
- `snapshot_example.json` zeigt alle Felder inkl. Beispielwerten. Für echte Spieldaten sind die Demo-Namen, Level, Stats, Boosterpools, Itemnamen und Kartenwerte nicht maßgeblich.

### Battle / Team

`battle.state`: `active`, `idle` oder `offline`; `battle.enemy` nur bei bestätigtem aktuellen Gegner. `team` ist eine Liste der aktuellen Mitglieder; je Eintrag `id`, `name`, `asset`, `level`, `hp`, `max_hp`, `mp`, `max_mp`, `exp_pct`, `type`, `stage`, `status`, `stats`, `equipment`. Asset-Auflösung auf die Original-Sprite-Datenbank erweitern; die Demo nutzt drei benannte PNGs.

### Quest-Sicherheit

`visible_quests()` lässt nur `visible is True` und Status `Active`/`Completed` durch. Ziel, Fortschritt und Belohnung benötigen jeweils `objective_visible`, `progress_visible`, `reward_visible` mit dem Wert `True`. Rohdaten zu zukünftigen Quests dürfen niemals an die UI geliefert werden. Karten/Inventar/DB-Verknüpfungen müssen beim Adapter ebenso spoilerfrei gefiltert werden. Der UI-Filter ist zusätzliche Absicherung, kein Ersatz für die Freigabeprüfung im Reader. `map.areas` akzeptiert ausschließlich `visible is True`. Der Adapter darf auch in `connections` und `encounters` keine nicht freigegebenen Questinformationen übermitteln.

### Wishlist / Booster-Abgleich

`cards[].id` und `boosters[].card_ids` verwenden dieselben Karten-IDs. `boosters[].id` muss mit `inventory.items[].id` übereinstimmen. `wishlist` speichert Zielmengen, nicht die Anzahl fehlender Kopien. Fehlende Kopien = max(0, Zielmenge − Kartenbestand). Booster werden nach Anzahl verschiedener noch fehlender Wunschkarten sortiert; das ist keine Aussage über Ziehwahrscheinlichkeiten. Kartenbestände werden bei neuem Snapshot erneut verglichen.

## 6. Aktionsübersicht für die Buttons

| Action | Payload | Backend-Aufgabe |
|---|---|---|
| `reload_battle` | `{}` | Battle Reader kontrolliert neu initialisieren |
| `update_database` | `{}` | DB-Version prüfen, Update atomar einspielen, lokale Beobachtungen erhalten, Ergebnis publizieren |
| `send_logs` | Nickname, Sprache, `include_encounters`, `include_system` | Diagnose zusammenstellen, sensible Daten herausfiltern, ZIP komprimieren, nach ausdrücklicher Bestätigung über HTTPS an autorisierte Empfangsstelle senden |
| `export_diagnostics` | wie oben | Lokale Diagnose-ZIP erstellen; im Developer Mode verfügbar |
| `reconnect_game` | `{}` | Verbindungsaufbau koordinieren |
| `restart_readers` | `{}` | Reader kontrolliert neu starten |
| `verify_database` | `{}` | Konsistenz prüfen |
| `rebuild_cache` | `{}` | Cache neu aufbauen, nicht die Nutzerdaten löschen |
| `export_database` / `import_database` | aktuell `{}` | Dateiauswahl, Format-/Versionsprüfung, Backup, Import/Export implementieren |
| `backup_database` | `{}` | Lokales Backup |
| `settings_changed` | Nickname, Sprache, Pfade, Verbindungs-/Benachrichtigungseinstellungen | validieren, übernehmen und ggf. Dienste neu konfigurieren |

**Send Logs:** kein automatischer Versand, kein API-Endpunkt hinterlegt. In der Demo erscheint ausdrücklich eine Simulation. Der Live-Adapter muss vor Versand eine dokumentierte Empfängeradresse, Datenminimierung, Redaktion von Credentials/Token/privaten Pfaden, sicheren Transport, Fehlerstatus und Erfolgsbestätigung implementieren. Die Begegnungsdaten sind standardmäßig eingeschlossen, aber in Privacy abwählbar. Kein Versand im Hintergrund ohne Nutzeraktion.

## 7. Persistenz und Layout

Windows: `%LOCALAPPDATA%/TamersDeskUI/settings.json`, sonst `~/.config/TamersDeskUI/settings.json` (sofern LOCALAPPDATA nicht gesetzt ist). Override mit `--state`. Enthält Fensterpositionen/-größen, geöffnete Module, Notizen, Favoriten, Wishlist, Decks, Aktivitätskorrekturen und Einstellungen. Keine Zugangsdaten speichern. Bestehende Handbook-Settings werden nicht automatisch überschrieben oder migriert. JSON wird über eine temporäre Datei atomar ersetzt.

`HOTSPOTS` sind auf 1000 × 563 normiert und werden mit derselben Transformation wie die Asuka-Grafik skaliert. Für andere Themes muss ein eigener Hotspot-Satz angelegt werden. `SIZES` enthält Startgrößen. Scanner logisch 360 × 460, World Map 960 × 540. Manuelle Skalierung darf keine Inhalte außerhalb des Gehäuses platzieren. Kleinere Fenster haben Mindestmaße; einzelne Ansichten benötigen bei sehr kleinen Auflösungen noch Layout-Feinschliff.

## 8. Empfohlene Integrationsreihenfolge

1. Vorhandenes Handbook-Backend über Adapter verbinden; bestehende Reader und Logs erhalten.
2. Game Connection, Team Reader, Battle Reader (bereits bekannte Funktionen) und Digipedia mit bestehender DB anschließen.
3. Datenbank-Update und Diagnoseexport übernehmen; sicheren Send-Logs-Empfänger separat bereitstellen.
4. Inventar und Kartensammlung aus bestätigten Daten anbinden; Deckregeln validieren.
5. Questfreigaben, Activity-Reset-/Belohnungslogik, News/Rankings und sichere Karteninformationen anbinden.
6. Offizielle Weltkarte und originale Minis nach Verfügbarkeit einsetzen. Verteilung der Assets mit Devteam/Rechteinhabern klären.
7. Sprachen, responsive UI, echte Icons/Sprites, Setup-Wizard, Windows-Kompatibilität und End-to-End-Tests abschließen.

## 9. Bekannte Abweichungen / offene Arbeiten

- Die Pop-outs sind **funktionale Tkinter-Layoutgrundlagen**, keine pixelgenaue Kopie aller vorherigen Chat-Mockups. Listen statt vollständiger Karten-/Item-Raster, native Tabs/Checkboxen statt aller geplanten Slider, keine Podiumansicht, kein vollständiger Monatskalender. Diese Details können später ergänzt werden.
- Der Digivice besitzt ein festes achteckiges Layout und Demo-Sprite. Es werden bis zu sechs Stats und acht Resistenzen dargestellt; für längere oder abweichende Live-Datensätze ist ein kompaktes Folge-/Scrolllayout erforderlich. Live-Spriteauflösung fehlt.
- Die Demo-Snapshot-Aktualisierung rendert betroffene Pop-outs neu. Vor häufiger Live-Aktualisierung müssen Listen/Detailfelder inkrementell aktualisiert werden, damit Eingabefokus und Auswahl bei kontinuierlichen Änderungen erhalten bleiben.
- Die Minis sind PNG-Platzhalter mit Bewegung, keine vollständig riggbaren Modelle. Originalasset-Format und Rendering-Engine noch offen. Unbekannte Teamassets zeigen ein Fragezeichen.
- Sprachwahl speichert die Einstellung, übersetzt die UI jedoch noch nicht. Benachrichtigungen und Auto-Connect sind vorbereitete Einstellungen, keine implementierten OS-/Reader-Aktionen.
- Der tatsächliche Tamers-Handbook-Quellcode wurde für diese Version nicht importiert; keine Aussage über konkrete Klassen/Offsets/Dateien der aktuellen Version. Adapter-Namen sind neu vorgeschlagen, nicht vorhandene API-Endpunkte.
- Tests wurden unter Linux mit virtuellem X11-Display ausgeführt. Die Windows-spezifische transparente Fensterform, die Batch-Datei, DPI-/Multimonitor-Effekte und der echte Spielbetrieb sind nicht auf Windows geprüft.

## 10. Tests

```sh
python -m unittest discover -s tests -v
# Linux ohne Desktop:
xvfb-run -a python -m unittest discover -s tests -v
```

Kernlogik: Demo-Isolation, Offline, Quest-Spoilerschutz, Booster-Matches, Wishlist-Ziele, Persistenz, beschädigte JSON-Datei, Beispiel-Bridge. GUI: Hotspots, Öffnen aller Module, Tabwechsel, Offline-Ansicht und Wiederherstellung. Es handelt sich nicht um Tests gegen PranexWorld.
