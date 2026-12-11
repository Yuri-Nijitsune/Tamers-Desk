# Tamers Desk Beta v1.1.2

## Aktueller Funktionsstand

- PranexWorld 0.2.7 wird über exakte Build-Fingerprints zugeordnet. Historische Reader-Profile bleiben erhalten. Game State Reader, Live Team Tracker, Kartenposition, Inventar sowie Battle Detection und Tech-Scanner liefern Kandidaten unter den jeweiligen Struktur- und Stabilitätsprüfungen. Nicht jedes Feld ist im Live-Betrieb bestätigt.
- Die lokale Player.log-Integration wertet gemeldete Karten-, Positions-, Team- und Kampfereignisse aus. Positionsmeldungen sind ereignisbasiert. Startkontext und veraltete Beobachtungen werden getrennt behandelt. Unbestätigte Werte bleiben unbekannt.
- Die statische Deckbox nutzt 316 Karten und 35 Booster aus dem lokalen Spielkatalog. Kartenbilder werden direkt aus der eingerichteten Spielinstallation geladen. Es werden keine Kartenbilder aus der Spielinstallation mitgeliefert.

## Offene Einschränkungen

- Der Deckbox-Activity-Prototyp erkennt gemeldete Kartenkäufe und Boosteröffnungen und berücksichtigt das Limit von neun Exemplaren pro Karten-ID. Der Ingest ist im vorliegenden Anwendungsstart nicht eingebunden. `card_activity.sqlite3` fehlt am erwarteten Speicherort, und die Initialisierung der Kartenhistorie ist unbestätigt.
- Persönlicher Kartenbestand und gespeicherte Decks sind unter 0.2.7 nicht vollständig auslesbar. Das Limit von neun ist keine Bestätigung der eigenen Kartenanzahl.
- Der Quest-Intelligence-Prototyp bleibt als Quellcode erhalten. Die bestehende Quest-Ansicht unterscheidet statische Definitionen und beobachtete Kandidaten. Questfortschritte wurden im Live-Betrieb noch nicht vollständig bestätigt.
- Die Reader-Initialisierung kann unterschiedlich lange dauern. Die vorhandenen Änderungen begrenzen Scans und veröffentlichen kleine bestätigte Stichproben vor aufwendigeren Kampfsuchen. Eine gleichbleibende Startzeit ist nicht verifiziert.

## Installation

Das Windows-x64-ZIP vollständig entpacken und `TamersDesk.exe` aus dem entpackten Ordner starten. Eine separate Python-Installation ist nicht erforderlich. Einstellungen, Aktivitätsverlauf und Datenbanken bleiben im vorhandenen Benutzerverzeichnis.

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
- Static activities from installed sources; no bundled game data.
- Read-only opt-in before/after activity measurements; separate manual outcome and reward confirmations.
- Persistent per-test diagnostic reports, included only by explicitly selecting the activity report checkbox.
- No verified personal cooldowns or server schedule yet. See README_DE.md for field test.

# Tamers Desk Beta v1.0.2 – Unified Branding
- App-, Fenster-, Dialog-, EXE-, Release- und Diagnose-Namen vereinheitlicht.
- Gemeinsamer lokaler Datenordner mit einmaliger nicht-destruktiver Migration; alte App vorher schließen. Vorhandenes Ziel niemals überschreiben.
- Live-Reader, Animationen und Datenbankschemata unverändert.

# Tamers Desk Beta v1.0.1 — Animated Live Team
- Animierte lokale Feldsprites im Asuka Hub, Team Zone und Team Member.
- Originalatlas und PranexWorld-NPC-Remake-Bildfolgen, acht Richtungen, Idle/Walk/Run-Vorschau, HD bevorzugt. Bestehende Live-Reader, Inventar, Deckbox, Wishlist und Spielstanddaten unverändert.
- Fallbacks: statische lokale Spritegrafik/Platzhalter; keine externen Bilder im Team. Bei vier Profilen sind nur gemeinsame flache Bildfolgen vorhanden. Bewegungen sind Vorschau, nicht live gemessen.
- Test: 327 Unit-Tests, 43 GUI-Tests, isolierter Linux-Start bestanden; echte PNGs und Windows-Feldtest ausstehend.

# Tamers Desk Beta v1.0 — Unified World Knowledge
- RC15 promoted to Beta v1.0. No functional reader or database changes.
- PranexWorld tables preferred; original data fallback only when a table is missing. No resurrection of replaced relationships.
- Digipedia profile/enemy views, evolution requirements, techniques, growth, training, static drops and locations.
- Local map PNGs, zoom/pan, marker layers, validated geometry and experimental X/Z player candidate. No extra full scan; actual PNGs and coordinates need Windows field test.
- Server map battle hints are advisory; unknown live opponents accepted. Static resistances separately labelled. Inventory and collection readers unchanged.
- No game writes, automatic inputs or uploads. See README_DE.md and TEST_RESULTS.txt for evidence and limitations.
