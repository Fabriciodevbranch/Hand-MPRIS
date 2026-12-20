🌐 **Sprachen:** [English](../../ARCHITECTURE.md) · [Português (BR)](../pt-br/ARCHITECTURE.md) · [Español](../es/ARCHITECTURE.md) · **Deutsch** · [Français](../fr/ARCHITECTURE.md) · [日本語](../ja/ARCHITECTURE.md) · [中文](../zh/ARCHITECTURE.md) · [Русский](../ru/ARCHITECTURE.md)

# Hand MPRIS — Architektur & Technische Referenz

Dieses Dokument enthält die vollständige technische Referenz für Entwickler und Power-User: Plattformkompatibilität, Gesten-Referenztabellen, Threading- & Architekturdiagramm, Projektstruktur, CLI-Optionen und Konfigurationsschlüssel.

---

## Unterstützte Plattformen

| Plattform | Status | Medien- & Lautstärke-Stack | Virtuelle Maus |
| :--- | :--- | :--- | :--- |
| **Linux** *(Wayland & X11)* | **Unterstützt** | Direktes D-Bus MPRIS2 (`dbus-next`) + PipeWire (`wpctl`) / PulseAudio (`pactl`) | `evdev.UInput` (`/dev/uinput`) / `xdotool` (X11) |
| **Windows** *(Windows 10 & 11)* | **Unterstützt** | Windows GSMTC (`winrt-Windows.Media.Control`) + Core Audio WASAPI (`pycaw`) / Win32-Tasten | Natives Win32 `user32.SendInput` |
| **macOS** | **Geplant (Zukunft)** | Für eine zukünftige Version geplant | Für eine zukünftige Version geplant |

---

## Gesten-Referenz

### Medien-Modus (Standard)
| Geste | Voraussetzung | Aktion |
| :--- | :--- | :--- |
| **Offene Hand → Faust schließen** | Bestätigtes `OPEN → CLOSED` innerhalb von `1.0s` | `Pause()` *(Linux MPRIS2 / Windows GSMTC / Spotify Web Connect)* |
| **Faust → Hand öffnen** | Bestätigtes `CLOSED → OPEN` innerhalb von `1.0s` | `Play()` *(Linux MPRIS2 / Windows GSMTC / Spotify Web Connect)* |
| **Nach links wischen** | Offene Hand, horizontaler Anker-Versatz > Schwellenwert | `Next()` *(mit Rückschwung-Abklingzeit)* |
| **Nach rechts wischen** | Offene Hand, horizontaler Anker-Versatz > Schwellenwert | `Previous()` *(mit Rückschwung-Abklingzeit)* |
| **Auf / Ab bewegen** | Offene Hand *(wenn Kreis-Lautstärke AUS ist)* | Lautstärke `+step%` / `-step%` *(in den unteren 15 % geschützt)* |
| **Zeigefinger zeigen & kreisen (UZS / GUZS)** *(Exp.)* | Kreisförmige Zeigefinger-Lautstärke aktiviert | Lautstärke `+step%` (im UZS) / `-step%` (gegen UZS) |
| **1 Finger aufrecht** | Sprachassistent aktiviert *(ruhig gehalten)* | Mikrofon öffnen & Aufnahme starten |
| **1 Finger → Schließen** | Während der Sprachaufnahme | Transkribieren, Intent parsen & Aktion ausführen |
| **2 Finger offen** | Sprachassistent aktiviert | Obersten von der App geöffneten Tab / oberstes Fenster schließen (FILO) |

### Maussteuerungs-Modus *(Experimentell — Zweihand)*
| Geste | Aktion |
| :--- | :--- |
| **Haupthand bewegen** *(Rechts oder Links)* | Mauszeiger bewegen (Relatives Trackpad oder Absolute Bildschirmabbildung) |
| **Haupthand: Daumen + Zeigefinger als Kreis** | Linksklick *(halten zum Ziehen, wenn aktiviert)* |
| **Haupthand: Daumen + Mittelfinger als Kreis** | Rechtsklick |
| **Zweithand: Daumen + Zeigefinger-Pinch halten** | Schaltet die Haupthand bis zum Loslassen flüssig auf **2D-X-&-Y-Scrollen** um *(beendet aktives Ziehen sicher & setzt den Anker zurück)* |

### Fotoaufnahme-Modus *(Experimentell)*
| Geste | Aktion |
| :--- | :--- |
| **Hand öffnen → schließen** | Einstellbaren Countdown-Timer starten (`1`–`15s`, Standard `3s`) |
| **Hand senken & posieren** | Timer läuft freihändig weiter & speichert ein sauberes JPEG unter `<Pictures>/hand_mpris_<date>/hand_mpris_<date>_<HH-MM-SS>.jpg` |

---

## Systemarchitektur

Eine bearbeitbare draw.io-Version ist unter [`docs/architecture.drawio`](../../architecture.drawio) verfügbar.

```mermaid
flowchart LR
    subgraph UI["PySide6 (Qt 6) Hauptthread · Linux & Windows"]
        Win["HandMprisWindow\n(Widescreen-Dashboard mit mehreren Tabs)"]
        Dash["dashboard_widgets.py + media_card.py\n(Telemetrieleiste · Anzeigen · Now Playing · Lautstärkering · Auto-Scroll-Log)"]
        Themes["themes.py\n(Lavender · Soft Pink · Blue · Olive & Soft Purple · Dark)"]
        About["AboutDialog\n(Erkanntes OS · Credits · Rechtliches)"]
        Prev["QLabel-Vorschau\n(Theme-bewusstes HUD · Latest-Frame-Slot)"]
        Cfg["AppConfig\n(~/.config oder %APPDATA%)"]
    end

    subgraph Vision["Persistenter Vision-Worker-Thread (Wiederverwendbarer HandTracker)"]
        Cam["CameraCapture\n(V4L2 / DirectShow · Auto/MJPEG/YUYV/YUY2 FPS-First)"]
        Track["HandTracker\n(MediaPipe 2-Hand · Durchgehendes SHA-256 via resources.py)"]
        Router["GestureService\n(app_mode-Router + trim_process_memory bei Stopp)"]
        FSM["GestureRecognizer\n(Medien + Kreis-Lautstärke)"]
        MouseT["MouseGestureTracker\n(Zweihand-Hauptcursor + Zweithand-Pinch-X/Y-Scroll)"]
        PicT["PictureCaptureController\n(Open->Close-Countdown)"]
        Cam --> Track --> Router
        Router --> FSM
        Router --> MouseT
        Router --> PicT
    end

    subgraph Media["Plattformübergreifende Medien & Audio (asyncio)"]
        LinuxM["Linux: MprisController\n(dbus-next + wpctl / pactl)"]
        WinM["Windows: WindowsMediaController\n(GSMTC + pycaw WASAPI)"]
    end

    subgraph ExpOut["Experimentelle Ausgaben"]
        MouseOut["MouseInputController\n(Linux uinput/xdotool · Win32 SendInput · ΣΔ-Subpixel & Scroll)"]
        PicOut["save_picture()\n(XDG / Win32 Pictures/hand_mpris_date/)"]
    end

    subgraph Voice["Sprachassistent- & Tab-Bridge-Threads"]
        Mic["MicrophoneRecorder\n(pw-record / sounddevice)"]
        STT["Manuelles SpeechRecognition oder WhisperAutoSTT\n(8-Sprachen INT8 · Persistenter Loader · Auto-Unload bei Stopp)"]
        Intent["voice_intents.py\n(Mehrsprachiger Intent-Parser)"]
        Res["resolvers.py\n(ytmusicapi · YouTube · Wikidata P856 · Google)"]
        Tab["ManagedTabManager\n(FILO-Stack · Abgehärtete Bridge 127.0.0.1:38471)"]
        Mic --> STT --> Intent --> Res --> Tab
    end

    Win -->|"Start / Stopp / Live-Konfig & Modus"| Router
    Router -->|"Qt-Signal"| Prev
    Media -->|"Now Playing + Lautstärke"| Dash
    FSM --> Media
    MouseT --> MouseOut
    PicT -->|"Sauberer Roh-BGR-Frame"| PicOut
    Intent -.->|"Reine Sprach-Mediensteuerung"| Media
    FSM -->|"1-Finger-Sprache / 2-Finger-FILO-Schließen"| Voice
    Media -.->|"Spotify Web Connect"| Tab
    Tab <-->|"Long-Poll / Ack (Host/Origin geprüft)"| Ext["browser_extension/ (MV3 v1.1.1)\nFILO-Tabs & open.spotify.com"]
```

---

## Lebenszyklus, Speicher- & Sicherheitshärtung (v1.1.1)

- **Durchgehende MediaPipe-SHA-256-Verifizierung**: `HandTracker` erzwingt bei **jeder** Initialisierung die Verifizierung gegen den fest verankerten SHA-256-Hash über `resources.py` (sowohl für zwischengespeicherte als auch für neu heruntergeladene `hand_landmarker.task`-Dateien) und verweigert das Laden manipulierter oder beschädigter Modelle.
- **Persistenter Worker & stabiler RSS über EIN/AUS-Zyklen**: `GestureService` verwendet über `start()`/`stop()`-Zyklen hinweg einen einzigen dauerhaften Daemon-Vision-Thread und einen verzögert initialisierten `HandTracker` wieder (gibt `CameraCapture` bei `stop()` sofort frei und schließt `HandTracker` erst bei `shutdown()`), leert Vorschaupuffer & `QPixmapCache` und ruft `platform_info.trim_process_memory()` auf (`malloc_trim(0)` unter Linux / `EmptyWorkingSet` unter Windows).
- **Automatisches Entladen von Whisper & wettlauffreier Modellwechsel**: `WhisperAutoSTT` nutzt einen einzigen persistenten Loader-Thread mit monotonen Generations-Tokens und strikter Lock-Reihenfolge (`_load_lock` → `_state_lock`), entlädt Whisper jedes Mal, wenn der Dienst ausgeschaltet ist, und gibt das vorherige Modell frei und räumt es per Garbage Collection auf, bevor eine neue Größe (`base` ↔ `small`) allokiert wird.
- **Abgehärtete Localhost-Browser-Bridge**: Erzwingt reine Loopback-Bindung (`127.0.0.1:38471`), `Host`-Prüfungen gegen DNS-Rebinding, `Origin`-Validierung ausschließlich für Browser-Erweiterungen (kein Wildcard-CORS), ein `64 KB`-Body-Limit sowie strikte `http(s)`-URL-Validierung.

---

## Projektstruktur

```text
Hand-MPRIS/
├── LICENSE                          # MIT-Lizenz
├── pyproject.toml                   # Plattformübergreifendes Packaging, PyPI-Metadaten & OS-Marker
├── README.md                        # Besucherfreundlicher Überblick & Schnellinstallation
├── CONTRIBUTING.md                  # Entwicklungsumgebung & PR-Richtlinien
├── CHANGELOG.md                     # Versionshistorie
├── SECURITY.md                      # Datenschutz- & Schwachstellen-Melderichtlinie
├── .github/
│   ├── workflows/ci.yml             # Plattformübergreifende CI (ubuntu-latest & windows-latest)
│   ├── workflows/release.yml        # Automatisierte GitHub-Release-Binärpakete & PyPI-Build
│   └── ISSUE_TEMPLATE/              # Formulare für Fehlerberichte & Feature-Anfragen
├── docs/
│   ├── ARCHITECTURE.md              # Diese technische Referenz
│   ├── NERD_MATH.md                 # Mathematischer Tiefenblick (EN)
│   ├── NERD_MATH_pt-br.md           # Mathematischer Tiefenblick (PT-BR)
│   ├── i18n/                        # Lokalisierte Dokumentation für 7 Sprachen (pt-br, es, de, fr, ja, zh, ru)
│   ├── architecture.drawio          # Bearbeitbares draw.io-Systemarchitekturdiagramm
│   └── screenshots/                 # README-Demo-GIF & 5-Themes-Showcase
├── browser_extension/               # Quellkopie der Manifest-V3-Begleiterweiterung
├── src/
│   └── hand_mpris/
│       ├── __init__.py              # Paketversion (__version__ = "1.1.1")
│       ├── main.py                  # CLI- & GUI-Einstiegspunkt
│       ├── resources.py             # Gebündelte Wheel-Assets & durchgehende SHA-256-Modellverifizierung
│       ├── platform_info.py         # OS-Erkennung & natives Speicher-Trimming (malloc_trim / EmptyWorkingSet)
│       ├── config.py                # Typisierte AppConfig & JSON-Persistenz
│       ├── camera.py                # Linux V4L2 / Windows DirectShow Mehrfachkamera-Erfassung & Auto/MJPEG/YUYV/YUY2-Aushandlung
│       ├── tracker.py               # MediaPipe-2-Hand-HandLandmarker-Wrapper -> HandFrame (SHA-256 erzwungen)
│       ├── gestures.py              # Skaleninvariante Medien-FSM + Kreis-Lautstärke
│       ├── mouse_gestures.py        # Zweihand-Hauptcursor-Anker + Zweithand-Pinch-X/Y-Scroll-Tracker
│       ├── mouse_controller.py      # Linux uinput/xdotool + Win32 SendInput-Backend mit ΣΔ-Subpixel- & Scroll-Akkumulatoren
│       ├── picture_mode.py          # Countdown-Auslöser + XDG/Win32-Bilder-Schreiber
│       ├── mpris.py                 # Linux D-Bus MPRIS2 + wpctl/pactl + Factory
│       ├── windows_media.py         # Windows GSMTC + WASAPI (pycaw) + Tasten-Fallback
│       ├── voice_intents.py         # 8-sprachiger LLM-freier Intent-Parser
│       ├── resolvers.py             # YouTube Music, YouTube, Wikidata P856, Suche
│       ├── voice_search.py          # Plattformübergreifende Mikrofonaufnahme & Sprach-Pipeline
│       ├── whisper_stt.py           # Offline 8-Sprachen faster-whisper INT8 (persistenter Loader + Auto-Unload bei Stopp)
│       ├── tab_manager.py           # Abgehärtete Localhost-HTTP-Bridge (FILO-Stack + Spotify Web Connect)
│       ├── service.py               # Multi-Mode-Lebenszyklus-Koordinator (persistenter Worker + wiederverwendbarer HandTracker)
│       ├── data/                    # Im Wheel gebündelt (icon.png & browser_extension/)
│       └── ui/
│           ├── app.py               # PySide6-QApplication-Bootstrap
│           ├── themes.py            # 5 umschaltbare QSS-Themes (Lavender, Soft Pink, Blue, Olive & Soft Purple, Dark)
│           ├── widgets.py           # Animierter ToggleSwitch & Karten-Einstellungszeilen
│           ├── dashboard_widgets.py # Obere Telemetrieleiste, Seitenleiste, Live-Anzeigen, Auto-Scroll-Log & Theme-Galeriekarten
│           ├── media_card.py        # Live-Karte Audio- & Medienstatus + leuchtender kreisförmiger Lautstärkeregler
│           ├── window.py            # Widescreen-PySide6-QMainWindow mit mehreren Tabs
│           ├── about_dialog.py      # OS-bewusster Über-Dialog (Über, Credits, Rechtliches)
│           └── overlay.py           # Theme- & modusabhängiger OpenCV-HUD-Overlay-Renderer
└── tests/                           # 112 Unit-Tests über 18 Testsuiten
```

---

## CLI-Nutzung & Konfiguration

```bash
# Desktop-UI starten
hand-mpris

# Direkt in einem experimentellen Modus starten
hand-mpris --mode mouse
hand-mpris --mode picture

# Verwendbare Webcams auflisten oder headless ausführen
hand-mpris --list-cameras
hand-mpris --headless --camera /dev/video2 --player chrome --debug
```

Einstellungen werden automatisch in `~/.config/hand-mpris/config.json` (Linux) bzw. `%APPDATA%\hand-mpris\config.json` (Windows) gespeichert:
- **Erscheinungsbild**: `ui_theme` (`"lavender"`, `"pink"`, `"blue"`, `"olive"`, `"dark"`)
- **Modus & Kamera**: `app_mode` (`"mpris"`, `"mouse"`, `"picture"`), `service_enabled`, `camera_device`, `camera_format` (`"auto"`, `"mjpeg"`, `"yuyv"`), `mirror_video`, `show_preview`, `show_tracking_overlay`, `frame_width`, `frame_height`, `target_fps`
- **Medien-Empfindlichkeit**: `swipe_sensitivity`, `volume_sensitivity`, `volume_step_percent`, `pose_responsiveness`, `swipe_cooldown_sec`, `entry_grace_sec`, `open_close_window_sec`, `bottom_edge_guard`, `require_open_for_motion`, `preferred_player`, `fallback_system_volume`
- **Sprachassistent**: `experimental_voice_search`, `voice_browser`, `voice_language`, `voice_auto_language`, `voice_whisper_model` (`"base"` / `"small"`), `voice_default_music_service` (`"ytmusic"` / `"youtube"`), `voice_search_engine` (`"google"` / `"duckduckgo"`), `voice_site_shortcuts`
- **Experimentelle Modi**: `experimental_circular_volume`, `mouse_primary_hand` (`"right"` / `"left"`), `mouse_tracking_mode` (`"relative"` / `"absolute"`), `mouse_sensitivity`, `mouse_smoothing`, `mouse_pinch_sensitivity`, `mouse_active_margin`, `mouse_drag_enabled`, `picture_countdown_sec` (`1`–`15`), `picture_date_format` (Standard `"dd-MM-yy"`)

---

## Browser-Begleiterweiterung (Hintergrund-FILO-Tabs & Spotify Web Connect)

Direkt im Paket gebündelt (`hand_mpris/data/browser_extension/`) und per Klick über **Voice Assistant → Extension Folder** erreichbar:
- **Chrome / Edge / Brave**: `chrome://extensions` (oder `edge://extensions`) öffnen → **Entwicklermodus** aktivieren → **Entpackte Erweiterung laden** anklicken → Erweiterungsordner auswählen.
- **Firefox**: `about:debugging#/runtime/this-firefox` öffnen → **Temporäres Add-on laden…** anklicken → `manifest.json` auswählen.
