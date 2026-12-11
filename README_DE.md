# Tamers Desk Beta v1.1.2

Der Windows-x64-Build enthält die Python-Laufzeit. ZIP entpacken und `TamersDesk.exe` aus seinem Ordner starten. Die vorhandenen Einstellungen und Daten in `%LOCALAPPDATA%\TamersDesk` werden weiterverwendet. PranexWorld und seine Ressourcen werden aus der eingerichteten lokalen Installation gelesen.

Der aktuelle Stand umfasst das exakt zugeordnete 0.2.7-Reader-Profil, die lokale Player.log-Auswertung und die statische Deckbox. Der Umfang der überprüften Funktionen und die offenen Punkte stehen in den [Beta-Hinweisen](BETA_NOTES.md). Die älteren Release-Notizen folgen unten.

# Tamers Desk Beta v1.0.4 – Activity Intelligence & Battle Statistics

- Automatische, lesende Aufzeichnung von stabilen Kampf-Kandidaten, unabhängig vom geöffneten Fenster. Battle Reader muss aktiviert sein.
- Gegnerfolge + Karte + statische Gruppennamen ergeben Aktivitätskandidaten; keine sichere Laufzeit-Gruppen-ID. Raid/NPC-Überschneidungen bleiben sichtbar.
- Eigene JSON-Datei je Beobachtung in `%LOCALAPPDATA%/TamersDesk/activity_history/`. Atomare Zwischenstände; Unterbrechungen bleiben erhalten. Nur lokaler Nickname/Installations-Scope, keine serverseitig verifizierte Account-ID.
- 30 Sekunden stabile Idle-Nachbeobachtung; bei Karten-/Bindungswechsel oder neuem Kampf wird der Eintrag als unterbrochen gespeichert. Bits, EXP (pro unverändertem Slot/Spezies), Item-Differenzen sind Nettoänderungen, keine bewiesenen Belohnungen. Erfasster Gegner-HP-Abfall ist keine persönliche Raid-Schadenszahl.
- Typgeprüfte Abschlussobjekte und eng begrenzte Ergebnis-String-Kandidaten auf dem bekannten Spiel-Build. Unbekannte Codierung bleibt unbekannt; kein Sieg aus Bits, HP oder Idle allein.
- Bekannte ClienteOnline-TypeInfo/Instanz wird nur strukturell geprüft. Leader-Listen, persönliche Server-Cooldowns, Raid-Schaden und echte Kampfgruppen-/Typfelder nicht verifiziert. Keine Netzwerkanfragen, Spieländerungen oder neuen Vollscans.
- Activity Calendar > Battle history: letzte 20 automatische Beobachtungen, Statistiken und explizite Bestätigung von zugeordneten Aktivitäten. Lokale Cooldown-Schätzung ab Abschlusszeitpunkt nach manuell bestätigtem Sieg UND Aktivitätsbelohnung; 24 h Leader, 20 h für passende Kartenduelle. Kein Server-Verfügbarkeitsnachweis; keine Schätzung für unbekannte Regeln. Vorhandene manuelle Berichte werden genutzt.
- Diagnose: Activity-Option einschalten, Preview erzeugen, ZIP exportieren. `activity_tests.json` enthält bisherige manuelle Berichte sowie `automatic_history` (letzte 50 Beobachtungen). Kein automatischer Versand.
- Feldtest: Datenbank aktualisieren, Battle Reader aktivieren, stabile Anzeige abwarten; Leader, Raid und NPC getrennt bestreiten, danach jeweils mindestens 35 s ohne andere Kämpfe/Inventaränderungen auf derselben Karte bleiben. Einen Leader innerhalb der Belohnungsfrist erneut testen, sofern möglich. Optional einen regulären Wildkampf und einen verlorenen Kampf beobachten. In History Kandidat, Resultat und Aktivitätsbelohnung nur bestätigen, wenn tatsächlich bekannt. Diagnose exportieren.
- Windows-Build und Live-Feldtest ausstehend; keine Spieldateien und keine Tester-Daten gebündelt.

# Tamers Desk Beta v1.0.3.1 – Diagnostics UI Hotfix

Hotfix: Alle Diagnoseoptionen verwenden Toggle-Slider; die Vorschau ist horizontal und vertikal scrollbar, die Aktionsleiste bleibt sichtbar. Activity-Export bleibt freiwillig und standardmäßig aus. Keine Reader-Änderung.

## Neuer Testmodus
- Activity Calendar importiert den neuesten gültigen Serverkatalog und die lokale Leader-Rematch-Datei aus der vorhandenen Installationsdatenbank. Keine mitgelieferten Spieldaten. Falls die Liste leer bleibt, Update Database ausführen.
- V15: 150 Definitionen (19 NPC-Bosse, 6 Leader, 9 Raid-Einträge aus Errungenschaften, 112 NPC-Kartenduell-Belohnungen, 4 PvP-Cups). Inaktive Einträge sind standardmäßig ausgeblendet. „Aktiv“ bezeichnet den Katalogstatus, nicht persönliche Freischaltung oder laufende Raid-Verfügbarkeit. Datamons Karte ist in dieser Projektion nicht belegt.
- Leader: 24-h-Belohnungsfenster pro Account/Stage/Gruppe, keine pauschale Mitternachtsregel. NPC-Kartenduelle: 20 h bzw. einmalige Belohnung laut Katalog. Keine geratenen Raidzeiten oder persönlichen Cooldowns.
- Vor einem einzelnen Kampf Activity Calendar öffnen, Kategorie und Aktivität auswählen, auf stabilen Personal Reader warten und „Start before fight“ klicken. Erst nach angezeigtem „Baseline saved“ kämpfen. Nach Ende und Empfang der Belohnung warten, bis der Reader wieder stabil ist, dann „Finish after reward“ klicken. Sieg und Belohnung separat beantworten; Cancel in den Ergebnisdialogen bedeutet unbekannt. „Cancel test“ bricht den gesamten Test ab.
- Für den Feldtest nacheinander einen Leader, einen Raid und einen NPC-Boss testen. Battle Reader vorher aktivieren. Vor jedem Kampf eine neue Messung starten, auch wenn derselbe Boss in mehreren Kategorien vorkommt.
- Read-only auf vorhandenen, typvalidierten Kandidaten: Flags, Variablen, Gegenstandsmengen, Bits, Karte und Kampfzustand. Es werden nur Änderungen an vorhandenen stabilen Containern aufgezeichnet, keine beliebigen Speicherblöcke oder Zugangsdaten. Die Auswahl beschränkt Flag-/Variablenschlüssel auf dw3:/pw:-Namensräume. Unbekannte oder nicht stabile Felder werden nicht erraten.
- Die Testdateien (JSON) werden lokal in activity_tests/ im bestehenden App-Datenverzeichnis gespeichert, unabhängig von events.jsonl. Kein Upload. Ein Reader-/Spielstandwechsel kann die Messung unterbrechen. Max. 500 Änderungsereignisse pro Test; bis zu 30 jüngste Berichte des lokalen Profils im Export. Die Nickname-/Installationszuordnung ist keine verifizierte Account-ID.
- Export diagnostics: „Include activity test reports (changed flags, variables, item IDs)“ aktivieren, Preview prüfen, ZIP speichern. Es enthält activity_tests.json mit Deltas und manuell bestätigten Ergebnissen. Keine vollständigen Ausgangswörterbücher. Nicht identifizierte Server-Cooldowns und persönliche Belohnungszustände bleiben unbekannt.
- Diese Version liefert noch keinen automatisch verifizierten Sieg, keinen persistenten Live-Cooldown und keine vollständige Kalenderhistorie. Die Testdaten sollen die nächste Reader-Zuordnung begründen. Es ist möglich, dass manche Informationen ausschließlich auf dem Server existieren.
- Linux-Tests mit simulierten Reader-Daten; Windows-Build und echter PranexWorld-Feldtest ausstehend.

# Tamers Desk – Beta v1.0.2: Namensvereinheitlichung

Die bisherige Beta v1.0.1 bleibt funktional unverändert. Alle App-Fenster, Dialoge, Build-/Diagnosenamen und Windows-Dateieigenschaften verwenden Tamers Desk. Die ausführbare Datei heißt `TamersDesk.exe`, das Startskript `Start_Tamers_Desk.bat`.

## Windows-Builder

ZIP in einen neuen Ordner entpacken, **alte App vollständig schließen**, `Build_Windows_EXE.bat` ausführen. Die fertige Datei liegt unter `release/Tamers_Desk_v1.0.2-beta_Windows_x64.zip`. Den kompletten Ordner `TamersDesk` samt `_internal` entpacken.

## Migration beim ersten Start

Neuer gemeinsamer Datenordner: `%LOCALAPPDATA%\TamersDesk`; die UI-Einstellungen liegen darunter in `ui/settings.json`. Bei erstmaliger Einrichtung werden die bisherigen Daten aus `TamersHandbook` (oder, wenn dieser fehlt, `PranexWorldCompanion`) und die UI-Daten aus `TamersDeskUI` kopiert. SQLite-Datenbanken werden über die SQLite-Backup-API gesichert. Die neue Struktur wird erst nach erfolgreichem vollständigem Kopieren übernommen. Die Originalordner bleiben erhalten; bei bestehendem Zielordner werden keine Daten überschrieben oder automatisch zusammengeführt. Bei einem Fehler wird der Start mit einer Meldung abgebrochen, statt einen leeren Datenbestand zu benutzen. Für Linux wird entsprechend `.local/share/TamersDesk` verwendet; die bisherigen UI-Einstellungen aus `.config/TamersDeskUI` werden übernommen.

Alte Datenbank-Feldnamen und historische Dokumente bleiben absichtlich unverändert, damit keine Datenbankkonvertierung erforderlich ist. Die bereits gespeicherten Installationspfade, Karten-/Inventardaten, Beobachtungen, Wishlist, Decks und Einstellungen werden nicht in den Builder gepackt. Der vorherige App-Ordner auf einem frei gewählten Laufwerk wird nicht automatisch umbenannt; der neue ZIP-Ordner trägt den neuen Namen.

Die nativen Windows-EXE-Dateieigenschaften werden beim Windows-Build erzeugt. Ein tatsächlicher Windows-Feldtest ist weiterhin erforderlich.

## Funktionsstand

Für alle unveränderten Funktionen und die Feldtest-Hinweise siehe `README_BETA_1_0_1_HISTORY.md`. Historische Versionsnamen und Installationspfade dort sind nur Archivinformationen.

## Automatisierte Tests und Windows-Builds

GitHub Actions führt die Linux-Tests bei Pull Requests und Pushes auf `main`
aus. Windows-x64-Pakete werden bei manuellen Workflow-Starts und Pushes von
Versions-Tags mit dem Präfix `v` erstellt. Build-Downloads und
Fehlerdiagnosen stehen 14 Tage lang bereit. Die Anleitung für Download,
Prüfsumme und Veröffentlichung steht in [BUILD.md](BUILD.md).
