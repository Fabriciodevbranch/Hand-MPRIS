🌐 **Sprachen:** [English](../../../CHANGELOG.md) · [Português (BR)](../pt-br/CHANGELOG.md) · [Español](../es/CHANGELOG.md) · **Deutsch** · [Français](../fr/CHANGELOG.md) · [日本語](../ja/CHANGELOG.md) · [中文](../zh/CHANGELOG.md) · [Русский](../ru/CHANGELOG.md)

# Changelog

Alle nennenswerten Änderungen an **Hand MPRIS** werden in dieser Datei dokumentiert.

## [1.1.1] - 2026-12-16
### Sicherheit
- **Durchgehende MediaPipe-SHA-256-Verifizierung**: `HandTracker` erzwingt nun bei **jeder** Initialisierung eine SHA-256-Prüfung über `resources.py` (sowohl für zwischengespeicherte als auch für neu heruntergeladene `hand_landmarker.task`-Dateien) statt nur bei fehlender Datei. Damit entspricht das Laufzeit-Ladeverhalten vollständig `SECURITY.md`.
### Behoben
- **Whisper-Lebenszyklus & Nebenläufigkeits-Wettläufe (Concurrency Races)**:
  - Entlädt lokales Whisper sofort, sobald der Tracking-Dienst abgeschaltet wird (`stop()`, Worker-Ende oder Konfigurationsänderungen im gestoppten Zustand).
  - Serialisiertes Laden der Modelle mittels Generations-Tokens, sodass `unload()` veraltete laufende Vorladevorgänge abbricht/verwirft, Modellwechsel (`base` ↔ `small`) das vorherige Modell **vor** der Allokation des neuen freigeben und per Garbage Collection aufräumen (niemals beide gleichzeitig im RAM) und doppelte bzw. gleichzeitige Ladevorgänge eine einzige Modellinstanz wiederverwenden.
- **Speicherwachstum über wiederholte EIN/AUS-Zyklen des Dienstes**:
  - Verwendet einen einzigen dauerhaften Daemon-Vision-Worker-Thread sowie einen verzögert initialisierten `HandTracker` wieder (der erst bei `shutdown()` der App geschlossen wird, während die Webcam bei `stop()` weiterhin sofort freigegeben wird). Das verhindert Teardown-Lecks in MediaPipe LiteRT/XNNPACK sowie die Vermehrung von Per-Thread-malloc-Arenen in der Linux-glibc.
  - Verwendet einen einzigen dauerhaften Daemon-Loader-Thread in `WhisperAutoSTT` wieder, leert Qt-Vorschaupuffer / `QPixmapCache` beim Stoppen und gibt freigegebene native Allocator-Arenen zurück (`malloc_trim(0)` unter Linux / `EmptyWorkingSet` unter Windows).

## [1.1.0] - 2026-12-16
### Hinzugefügt
- **Widescreen-Dashboard-UI mit mehreren Tabs**: Neu gestaltete PySide6-Oberfläche mit Live-Telemetrieleiste am oberen Rand (`Webcam`, `MPRIS / Mode`, `Voice`, `FPS`, globaler Dienst-Schalter), linker Navigationsleiste mit Icons und Beschriftungen (`Home`, `Gestures`, `Air-Mouse`, `Picture`, `Voice`, `Themes`, `Settings`, `About`), modusabhängigen Live-Gestenaktivitätsanzeigen, automatisch scrollendem Aktionsprotokoll mit Zeitstempeln sowie einer CPU-/RAM-Telemetrieleiste.
- **Live-Karte „Audio & Media Status“**: Zeigt das aktuelle Albumcover, Titel & Künstler, klickbare Schaltflächen für `Previous` / `Play-Pause` / `Next`, eine Fortschrittsleiste der Wiedergabe sowie einen individuell gestalteten, leuchtenden **kreisförmigen Lautstärkeregler** (Circular Volume Gauge), synchronisiert mit Linux MPRIS2 / PipeWire / PulseAudio und Windows GSMTC / WASAPI.
- **5. Theme — Olive & Soft Purple**: Warme, erdige Olivtöne kombiniert mit sanften Lavendel-Violett-Akzenten neben Lavender (Standard), Soft Pink & White, Cozy Blue und Twilight Dark — inklusive einer interaktiven visuellen **Themes**-Galerie.
- **FPS-First-Aushandlung des Kamera-Pixelformats**: Auswahlfeld `Auto` / `MJPEG` / `YUYV` (Linux V4L2) bzw. `Auto` / `MJPEG` / `YUY2` (Windows DirectShow) direkt neben der Auflösung. `Auto` verhandelt direkt mit dem Kameratreiber, bevorzugt MJPEG, sobald unkomprimiertes YUV Auflösung oder FPS limitiert, und priorisiert FPS gegenüber Bildqualität.
- **Zweihand-Air-Mouse-Modus (Haupthand + Zweithand-Pinch für X/Y-Scrollen)**: Wähle in den Air-Mouse-Einstellungen die **rechte** oder **linke** Haupthand; durch Zusammenkneifen von Daumen + Zeigefinger der Zweithand wechselt die Haupthand unter Linux (`evdev.UInput` / `xdotool`) und Windows (`Win32 SendInput`) bis zum Loslassen flüssig ins 2D-X/Y-Scrollen.
### Geändert
- Das Aktionsprotokoll hängt neue Einträge nun chronologisch unten an und scrollt automatisch zum neuesten Eintrag.
- Das HUD der Kameravorschau normalisiert Pfeile und Gedankenstriche sauber für OpenCV-Schriftarten und hält die Spaltenbreiten über alle Modi hinweg stabil.

## [1.0.1] - 2026-12-15
### Hinzugefügt
- **Automatischer Download des MediaPipe-Modells**: Lädt `hand_landmarker.task` beim ersten Start automatisch herunter, falls es fehlt (kein manueller Download-Schritt mehr nötig).
- **Wheel-sicheres Packaging**: `icon.png` direkt in `hand_mpris/data/` gebündelt, zusammen mit vollständigen PyPI-Metadaten und Classifiers in `pyproject.toml`.
- **Open-Source-Community-Infrastruktur**: Plattformübergreifende GitHub-Actions-CI (`ubuntu-latest` & `windows-latest`), Issue-/PR-Vorlagen, `CONTRIBUTING.md`, `CHANGELOG.md`, `SECURITY.md` sowie Theme-Showcase und Datenschutz-Abschnitt in der README.
### Entfernt
- Veraltetes Legacy-GTK4-Stylesheet `assets/lavender.css` entfernt.

## [1.0.0] - 2026-12-15
### Hinzugefügt
- **Plattformübergreifende Unterstützung für Linux & Windows** *(macOS als geplante zukünftige Funktion markiert)*:
  - Native Windows-Mediensteuerung über GSMTC (`winrt-Windows.Media.Control`) und WASAPI-Master-Lautstärke über `pycaw` (mit Fallback auf Win32-Medien-/Lautstärketasten).
  - Natives Win32-`user32.SendInput`-Backend für die virtuelle Maus (Relativ & Absoluter virtueller Desktop).
  - Windows-Webcam-Erkennung über DirectShow / Media Foundation, Known Folders (`FOLDERID_Pictures`), Konfigurationsspeicher in `%APPDATA%` und Windows-Browser-Erkennung.
- **Einheitliche PySide6 (Qt 6)-Desktop-Oberfläche**:
  - Konsistente, gemütliche kartenbasierte UI sowohl unter Linux als auch unter Windows (keine Linux-Systembindungen für GTK4 erforderlich).
  - **4 im laufenden Betrieb umschaltbare Themes**: **Lavender (Standard)**, **Soft Pink & White**, **Cozy Blue** und **Twilight Dark**, mit farblich abgestimmten Kameravorschau-Overlays.
  - **Betriebssystem-bewusster „Über“-Dialog**: Erkennt und zeigt das Host-Betriebssystem automatisch an (z. B. `Linux · Ubuntu ... (Wayland)` oder `Windows · Windows 11`), inklusive kopierbarer Debug-Infos, eigenem Tab **Credits** und Tab **Third-Party Software**.

## [0.3.0] - 2026-12-12
### Geändert
- Der **Sprachassistent** (1-Finger-Sprachbefehle, Standard-Musikdienst, Suchmaschine, Browser-Auswahl, lokale 8-Sprachen-Autoerkennung über Whisper, Whisper-Modellgröße, manuelle Sprachauswahl und FILO-Hintergrund-Tab-Steuerung) wurde aus dem experimentellen Bereich in eine eigene etablierte Sektion überführt.
### Hinzugefügt
- **Experimenteller Maussteuerungs-Modus**: Virtueller handgeführter Mauszeiger (`evdev.UInput` / `xdotool`), umschaltbares relatives (Trackpad) und absolutes (Bildschirmabbildung) Tracking, Daumen+Zeigefinger-Linksklick / Halten zum Ziehen, Daumen+Mittelfinger-Rechtsklick und dynamische, modusabhängige Oberfläche.
- **Experimenteller Fotoaufnahme-Modus**: Freihändiger Countdown-Auslöser per Geste „Offene → Geschlossene Hand“ (`1–15s`), lavendelfarbener Countdown-Ring & Auslöseblitz in der Vorschau, Speicherung sauberer JPEGs unter `<Pictures>/hand_mpris_<date>/hand_mpris_<date>_<HH-MM-SS>.jpg` mit konfigurierbarem Datumsformat (Standard `dd-MM-yy`).
- **Experimentelle kreisförmige Zeigefinger-Lautstärke**: Mit dem Zeigefinger auf den Bildschirm zeigen und im MPRIS-Modus im Uhrzeigersinn (Lautstärke +) bzw. gegen den Uhrzeigersinn (Lautstärke −) kreisen — koexistiert sauber mit dem aufrechten 1-Finger-Sprachassistenten.

## [0.2.1] - 2026-12-12
### Hinzugefügt
- **Spotify-Web-Connect-Fallback**: Die MV3-Erweiterung (`browser_extension/`) erkennt `open.spotify.com`-Tabs und steuert Play/Pause/Next/Previous, wenn Spotify Connect auf ein anderes Gerät streamt und der Browser D-Bus MPRIS2 deregistriert.
- Multi-Instanz-Routing der Browser-Erweiterung über `X-Instance-ID` und verifizierte Tab-Eigentumsprüfungen.

## [0.2.0] - 2026-12-08
### Hinzugefügt
- Mehrsprachiger, LLM-freier **Voice Intent Router** mit Unterstützung für YouTube-Music-Playlists/-Songs (`ytmusicapi`), YouTube-Video-Direktaufrufe, einheitliche Website-Suche über die öffentliche Wikidata-`P856`-API, Google-/DuckDuckGo-Suche und direkte MPRIS-Sprachbefehle.
- Maßgeblicher Python-**FILO- (LIFO-) Tab-Stack** zum Schließen von Tabs mit zwei Fingern.

## [0.1.0] - 2026-12-06
### Hinzugefügt
- Erstveröffentlichung: Webcam-Handgestensteuerung für MPRIS2 (Öffnen/Schließen für Play & Pause, ankerbasiertes Wischen nach links/rechts für Titelwechsel, kontinuierliche schrittweise Auf/Ab-Lautstärke mit PipeWire-Fallback), V4L2-Mehrfachkamera-Auswahl, Lavender-GTK4-Desktop-UI, optionale 8-sprachige Offline-Sprachsuche mit `faster-whisper` und MIT-Lizenz.
