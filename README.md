# Hand MPRIS

[![CI](https://github.com/Fabriciodevbranch/Hand-MPRIS/actions/workflows/ci.yml/badge.svg)](https://github.com/Fabriciodevbranch/Hand-MPRIS/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-7E57C2.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3B82F6.svg)](https://www.python.org/)
[![Platforms](https://img.shields.io/badge/Platforms-Linux%20%7C%20Windows-D84A8B.svg)](#supported-platforms)

> *Started as a Linux MPRIS2 controller — now cross-platform on **Linux** and **Windows** (with **macOS** planned next)!*

Control your media players on **Linux** and **Windows** (Chrome/Chromium, Edge, Spotify, YouTube Music, Firefox, VLC, MPV, etc.) using real-time webcam hand gestures, wrapped in a unified **PySide6 (Qt 6)** desktop application with **4 switchable themes** (**Lavender** default, **Soft Pink & White**, **Cozy Blue**, and **Twilight Dark**), a multilingual **Voice Assistant**, **Spotify Web Connect** fallback, and opt-in **Experimental Modes** (**Mouse Control Mode**, **Picture Capture Mode**, and **Circular Index-Finger Volume**).

<p align="center">
  <img src="docs/screenshots/themes_showcase.png" alt="Hand MPRIS v1.0.1 — Lavender, Soft Pink &amp; White, Cozy Blue (Mouse Mode), and Twilight Dark (Picture Mode)" width="100%" />
</p>

---

## Privacy & Local-First Design
- **100% Local Video Processing**: Webcam frames are analyzed strictly in memory on your PC via MediaPipe — no video ever leaves your machine (except photos you intentionally save locally in Picture Mode).
- **Offline Voice Option**: With **Auto-Detect Language (Local Whisper)** enabled, speech recognition runs 100% locally on CPU (`faster-whisper`). Only the optional manual speech mode sends voice clips to Google's speech endpoint via `SpeechRecognition`.
- **Loopback-Only Extension Bridge**: The optional browser extension communicates strictly over `127.0.0.1:38471` (localhost only) and closes only tabs opened by Hand MPRIS.
- **Zero Telemetry**: No analytics, tracking, or background reporting. See [SECURITY.md](SECURITY.md) for details.

---

## Supported Platforms

| Platform | Status | Media & Volume Stack | Virtual Mouse |
| :--- | :--- | :--- | :--- |
| **Linux** *(Wayland & X11)* | **Supported** | Direct D-Bus MPRIS2 (`dbus-next`) + PipeWire (`wpctl`) / PulseAudio (`pactl`) | `evdev.UInput` (`/dev/uinput`) / `xdotool` (X11) |
| **Windows** *(Windows 10 & 11)* | **Supported** | Windows GSMTC (`winrt-Windows.Media.Control`) + Core Audio WASAPI (`pycaw`) / Win32 keys | Native Win32 `user32.SendInput` |
| **macOS** | **Planned (Future Feature)** | Planned for a future release | Planned for a future release |

---

## Capabilities

### Core Media Control (MPRIS / Media Mode)
- **Play & Pause via Hand Pose**: Close an open hand to pause; open a closed fist to play.
- **Track Navigation**: Anchor-based horizontal open-hand slides to skip to the next or previous track, with turnaround wind-up detection and configurable return-bounce cooldown.
- **Continuous Stepwise Volume Control**: Smoothly raise or lower volume in configurable percentage steps as you move an open hand up or down, guarded at the bottom 15% of the frame so lowering your hand out of view does not drop volume.
- **Native Cross-Platform Media & Audio**:
  - **Linux**: Direct `dbus-next` messages without XML introspection (compatible with Chrome/Chromium/Electron) + per-player volume writability probing with consistent **PipeWire (`wpctl`)** / **PulseAudio (`pactl`)** fallback.
  - **Windows**: Native **GSMTC** (`GlobalSystemMediaTransportControlsSessionManager`) + **WASAPI (`pycaw`)** smooth master volume with zero-dependency Win32 media-key fallback.
- **Spotify Web Connect Fallback**: When Spotify Web (`open.spotify.com`) streams to another device via Spotify Connect and the browser unregisters its OS media session, the companion MV3 extension automatically detects the tab (`Spotify Web (Connect)`) and controls Play, Pause, Next, and Previous directly.

### Voice Assistant & FILO Targeted Tab Control
- **One-Finger Voice Assistant**: Raise **1 finger upright** (other 3 fingers curled) to record audio (`pw-record` on Linux, `sounddevice` on Windows & Linux fallback); close that finger to transcribe and execute natural multilingual commands without any LLM:
  - **Music (YouTube Music default via `ytmusicapi`)**: *"play The Killers"* / *"tocar Legião Urbana"* resolves artist queries to their official auto-playing playlist/radio mix (`music.youtube.com/watch?v=...&list=...`), and specific songs/playlists directly. Say *"on/no Spotify"* for Spotify Web.
  - **YouTube Video**: Explicit overrides (*"play The Killers Mr Brightside at YouTube"*, *"tocar ... no YouTube"*) or video verbs/cues (`watch`, `assistir`, `tutorial`, `podcast`, `trailer`, `video`) open the best-matching `youtube.com/watch?v=...` video.
  - **Uniform Website Opening**: *"open G1"*, *"open R7"*, *"abrir UOL"*, *"open Arch Wiki"*, or direct domains (`reddit.com`) resolve uniformly via direct domain check → optional user `voice_site_shortcuts` → public **Wikidata Official Website (`P856`) API** (no hardcoded site special cases, with in-memory caching and HTTPS preference).
  - **Web Search**: *"search Python Qt6"* / *"pesquisar receita"* opens **Google** (default) or **DuckDuckGo** (selectable in UI).
  - **Direct Voice Media Control**: Solo spoken commands (*"pause" / "pausar"*, *"resume" / "continuar"*, *"next" / "próxima"*, *"previous" / "anterior"*, *"volume up / down"*) control playback directly without opening a tab.
- **Auto-Detect Language Mode (Local Offline Whisper — No LLM)**: Powered by `faster-whisper` (`ctranslate2` INT8 on CPU) with selectable **`base`** (~145 MB, ~0.5s CPU) and **`small`** (~460 MB, higher accuracy) models. Automatically identifies speech strictly within **Portuguese (`pt`), English (`en`), Spanish (`es`), German (`de`), French (`fr`), Japanese (`ja`), Chinese (`zh`), and Russian (`ru`)**. When disabled, falls back to your selected **Speech Language (Manual)**.
- **Two-Finger FILO Tab Stack**: Raise **2 fingers** to close **only** tabs/windows opened by Hand MPRIS in **First-In, Last-Out (FILO)** order — even if you switched to another tab — skipping manually closed tabs and never touching tabs you opened yourself. Works out of the box in Managed Window mode, or inside your main Chrome/Edge/Firefox window via the bundled MV3 extension (`browser_extension/`).

### Unified Cross-Platform PySide6 (Qt 6) Interface & 4 Themes
- **Consistent Cozy Look on Linux & Windows**: Unified Qt 6 interface preserving the rounded card-based layout, smooth pill toggle switches, and live camera HUD across both OSes.
- **4 Switchable Themes** *(live switching, persisted to config)*:
  - **Lavender (Default)** — Soft lavender canvas, crisp white cards, violet accents.
  - **Soft Pink & White** — Delicate blush-pink canvas, pure-white cards, berry-rose accents.
  - **Cozy Blue** — Airy sky-blue canvas, crisp white cards, cobalt-blue accents.
  - **Twilight Dark** — Deep charcoal-plum dark mode with soft violet highlights.
- **Dynamic Mode-Aware UI**: Automatically transforms the header bar, hero telemetry chips, settings cards, camera HUD overlays, and gesture guide whenever you switch between **MPRIS Mode**, **Mouse Control Mode**, and **Picture Capture Mode**, with a one-click **Return to MPRIS** pill banner.
- **Master Service Switch & Multi-Camera Hot-Switch**: Disabling immediately releases your webcam (turning off the camera LED) and closes any virtual mouse device; discovers multiple cameras via V4L2 on Linux and DirectShow/MSMF on Windows.
- **OS-Aware About Dialog**: Automatically detects and displays the host operating system (e.g., `Linux · Ubuntu 24.04 (Wayland)` or `Windows · Windows 11`), with separate **About**, **Credits**, and **Third-Party Software** tabs plus copyable System & Debug Info.
- **Headless & CLI Mode**: Full CLI support (`--headless`, `--mode mpris|mouse|picture`, `--camera`, `--player`, `--list-cameras`).

### Experimental Features *(Disabled by Default)*
- **Mouse Control Mode**:
  - Switches the entire app into a hands-free virtual mouse controller with a tailored Mouse UI.
  - Tracks a pinch-stable upper-palm anchor with velocity-adaptive smoothing, switchable between **Relative (Trackpad)** *(default)* and **Absolute (Screen Map)**.
  - **Thumb + Index circle** → **Left Click** (hold to drag, release to drop); **Thumb + Middle circle** → **Right Click**.
  - Native `evdev.UInput` on Linux (Wayland & X11) and zero-dependency Win32 `SendInput` on Windows.
- **Picture Capture Mode**:
  - Transitioning from **Open → Closed hand** starts an adjustable countdown (`1s`–`15s`, default `3s`) with a centered preview ring & shutter flash; continues hands-free while you drop your hand and pose.
  - Saves clean un-annotated JPEGs into your OS Pictures folder (`xdg-user-dir PICTURES` on Linux, `SHGetKnownFolderPath(FOLDERID_Pictures)` on Windows) under `hand_mpris_<date>/hand_mpris_<date>_<HH-MM-SS>.jpg` with a configurable **Date Format** (`dd-MM-yy` default).
- **Circular Index-Finger Volume (MPRIS Mode)**:
  - Point your index finger toward the screen and draw circles: **Clockwise** raises volume (`+step%`), **Counterclockwise** lowers volume (`-step%`), while holding one finger upright and still continues to trigger the Voice Assistant.

---

## Gesture Reference

### MPRIS / Media Mode (Default)
| Gesture | Requirement | Action |
| :--- | :--- | :--- |
| **Open hand → Close fist** | Confirmed `OPEN → CLOSED` within `1.0s` | `Pause()` *(Linux MPRIS2 / Windows GSMTC / Spotify Web Connect)* |
| **Closed fist → Open hand** | Confirmed `CLOSED → OPEN` within `1.0s` | `Play()` *(Linux MPRIS2 / Windows GSMTC / Spotify Web Connect)* |
| **Slide Left** | Open hand, horizontal anchor displacement > threshold | `Next()` *(with cooldown)* |
| **Slide Right** | Open hand, horizontal anchor displacement > threshold | `Previous()` *(with cooldown)* |
| **Move Up / Down** | Open hand *(when Circular Volume is OFF)* | Volume `+step%` / `-step%` *(bottom-edge guarded)* |
| **Point Index & Circle CW / CCW** *(Exp.)* | Circular Index-Finger Volume enabled | Volume `+step%` (CW) / `-step%` (CCW) |
| **1 Finger Upright** | Voice Assistant enabled *(held still)* | Open mic & start recording |
| **1 Finger → Close** | While recording voice | Transcribe, parse intent & run action |
| **2 Fingers Open** | Voice Assistant enabled | Pop & close top app-opened tab/window (FILO) |

### Mouse Control Mode *(Experimental)*
| Gesture | Action |
| :--- | :--- |
| **Move Hand** | Move cursor (Relative trackpad or Absolute screen map) |
| **Thumb + Index Circle** | Left Click *(hold to drag when enabled)* |
| **Thumb + Middle Circle** | Right Click |

### Picture Capture Mode *(Experimental)*
| Gesture | Action |
| :--- | :--- |
| **Open → Close Hand** | Start adjustable countdown timer (`1`–`15s`) |
| **Drop Hand & Pose** | Timer continues hands-free & saves clean JPEG at `0s` |

---

## Architecture

```mermaid
flowchart LR
    subgraph UI["PySide6 (Qt 6) Main Thread · Linux & Windows"]
        Win["HandMprisWindow\n(Dynamic MPRIS / Mouse / Picture UI)"]
        Themes["themes.py\n(Lavender · Soft Pink · Blue · Dark)"]
        About["AboutDialog\n(Detected OS · Credits · Legal)"]
        Prev["QLabel Preview\n(Theme-Aware HUD · Latest-Frame Slot)"]
        Cfg["AppConfig\n(~/.config or %APPDATA%)"]
    end

    subgraph Vision["Vision & Multi-Mode Worker Thread"]
        Cam["CameraCapture\n(Linux V4L2 / Windows DirectShow)"]
        Track["HandTracker\n(MediaPipe HandLandmarker)"]
        Router["GestureService\n(app_mode Router)"]
        FSM["GestureRecognizer\n(Media + Circular Vol)"]
        MouseT["MouseGestureTracker\n(Smooth Anchor + Pinch Circles)"]
        PicT["PictureCaptureController\n(Open->Close Countdown)"]
        Cam --> Track --> Router
        Router --> FSM
        Router --> MouseT
        Router --> PicT
    end

    subgraph Media["Cross-Platform Media & Audio (asyncio)"]
        LinuxM["Linux: MprisController\n(dbus-next + wpctl / pactl)"]
        WinM["Windows: WindowsMediaController\n(GSMTC + pycaw WASAPI)"]
    end

    subgraph ExpOut["Experimental Outputs"]
        MouseOut["MouseInputController\n(Linux uinput / Win32 SendInput)"]
        PicOut["save_picture()\n(XDG / Win32 Pictures/hand_mpris_date/)"]
    end

    subgraph Voice["Voice Assistant & Tab Bridge Threads"]
        Mic["MicrophoneRecorder\n(pw-record / sounddevice)"]
        STT["Manual SpeechRecognition\nor WhisperAutoSTT (8-Lang INT8)"]
        Intent["voice_intents.py\n(Multilingual Intent Parser)"]
        Res["resolvers.py\n(ytmusicapi · YouTube · Wikidata P856 · Google)"]
        Tab["ManagedTabManager\n(FILO Stack · HTTP Bridge :38471)"]
        Mic --> STT --> Intent --> Res --> Tab
    end

    Win -->|"Start / Stop / Live Config & Mode"| Router
    Router -->|"Qt Signal"| Prev
    FSM --> Media
    MouseT --> MouseOut
    PicT -->|"Raw Clean BGR Frame"| PicOut
    Intent -.->|"Solo Voice Media"| Media
    FSM -->|"1-Finger Voice / 2-Finger FILO Close"| Voice
    Media -.->|"Spotify Web Connect"| Tab
    Tab <-->|"Long-Poll / Ack (127.0.0.1:38471)"| Ext["browser_extension/ (MV3 v1.0.1)\nFILO Tabs & open.spotify.com"]
```

### Project Structure

```text
controling/
├── LICENSE                          # MIT License
├── pyproject.toml                   # Cross-platform dependencies (PySide6-Essentials + OS markers)
├── README.md
├── docs/
│   └── architecture.drawio          # Editable draw.io system architecture diagram (v1.0.1)
├── assets/
│   ├── icon.png                     # 512x512 transparent Lavender app icon
│   ├── icons/hicolor/*/apps/        # Linux hicolor app icons
│   ├── io.github.handmpris.Controller.desktop  # Linux desktop launcher entry
│   └── hand_landmarker.task         # MediaPipe 21-landmark model (downloaded during setup)
├── browser_extension/
│   ├── manifest.json                # Manifest V3 companion extension (Chrome, Edge, Brave, Firefox)
│   └── background.js                # FILO tab stack, X-Instance-ID, and open.spotify.com scripting
├── src/
│   └── hand_mpris/
│       ├── __init__.py              # Package version (__version__ = "1.0.1")
│       ├── main.py                  # CLI & GUI entry point (--headless, --mode, --camera, --player)
│       ├── platform_info.py         # OS detection (Linux distro/session, Windows 10/11) & OS helpers
│       ├── config.py                # Typed AppConfig (ui_theme, app_mode, sensitivity) & JSON store
│       ├── camera.py                # Cross-platform camera discovery (Linux V4L2 / Windows DShow)
│       ├── tracker.py               # MediaPipe Tasks HandLandmarker wrapper -> HandFrame
│       ├── gestures.py              # Scale-invariant Media FSM + Circular Index-Finger Volume
│       ├── mouse_gestures.py        # Pure-Python Mouse Mode tracker (smooth anchor, pinch circles)
│       ├── mouse_controller.py      # Virtual mouse backend (Linux uinput/xdotool + Win32 SendInput)
│       ├── picture_mode.py          # Countdown shutter, date-format engine, XDG/Win32 Pictures writer
│       ├── mpris.py                 # Linux D-Bus MPRIS2 + wpctl/pactl + create_media_controller()
│       ├── windows_media.py         # Windows GSMTC + WASAPI (pycaw) + Win32 media-key fallback
│       ├── voice_intents.py         # Multilingual intent parser (Music, Video, Site, Search, Media)
│       ├── resolvers.py             # YouTube Music, YouTube, Spotify Web, Wikidata P856, Search
│       ├── voice_search.py          # Cross-platform mic capture, browser discovery & voice pipeline
│       ├── whisper_stt.py           # Local faster-whisper INT8 loader & 8-language constrained LID
│       ├── tab_manager.py           # Localhost HTTP bridge (FILO stack + Spotify) & managed fallback
│       ├── service.py               # Multi-mode lifecycle coordinator (MPRIS, Mouse, Picture)
│       └── ui/
│           ├── app.py               # PySide6 QApplication bootstrap & icon/theme wiring
│           ├── themes.py            # 4 switchable QSS themes (Lavender, Soft Pink, Blue, Dark)
│           ├── widgets.py           # Animated ToggleSwitch & card-based preference row widgets
│           ├── window.py            # Dynamic mode-aware PySide6 QMainWindow
│           ├── about_dialog.py      # Tabbed About dialog (OS detection, Credits, Legal, Debug Info)
│           └── overlay.py           # Theme- & mode-aware OpenCV HUD overlay renderer
└── tests/                           # Comprehensive cross-platform automated pytest suite
```

---

## Installation & Setup

### Linux (Ubuntu / Debian / Fedora / Arch)

Install lightweight system audio & utility tools *(no GTK4 system bindings needed anymore!)*:

**Debian / Ubuntu:**
```bash
sudo apt update
sudo apt install -y python3 python3-venv wireplumber pipewire-bin libportaudio2 xdg-utils xdg-user-dirs curl
```

**Fedora:**
```bash
sudo dnf install -y python3 wireplumber pipewire-utils portaudio xdg-utils xdg-user-dirs curl
```

**Arch Linux:**
```bash
sudo pacman -S --needed python wireplumber pipewire portaudio xdg-utils xdg-user-dirs curl
```

Create a virtual environment, install Hand MPRIS, and launch *(the ~7.5 MB MediaPipe hand tracking model downloads automatically on first run)*:
```bash
python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -e ".[dev]"
.venv/bin/hand-mpris
```

### Windows (Windows 10 / 11 — PowerShell)

Requires **Python 3.11+** *(the MediaPipe hand tracking model downloads automatically on first run)*:
```powershell
python -m venv .venv
.\.venv\Scripts\pip install --upgrade pip
.\.venv\Scripts\pip install -e ".[dev]"
.\.venv\Scripts\hand-mpris
```

> **Note**: Windows dependencies (`pycaw`, `comtypes`, `winrt-Windows.Media.Control`) and Linux dependencies (`dbus-next`, `evdev`) are installed automatically via platform markers in `pyproject.toml`.

### macOS *(Future Roadmap)*
macOS support (CoreAudio, `MediaRemote` / AppleScript media control, CoreGraphics virtual mouse, and AVFoundation camera naming) is planned for a future release.

---

## Usage

```bash
# Launch the PySide6 desktop application
.venv/bin/hand-mpris            # Linux
.\.venv\Scripts\hand-mpris      # Windows

# Launch directly into an experimental mode (mpris | mouse | picture)
.venv/bin/hand-mpris --mode mouse
.venv/bin/hand-mpris --mode picture

# List detected capture cameras
.venv/bin/hand-mpris --list-cameras

# Run headless in the terminal (no GUI window)
.venv/bin/hand-mpris --headless
```

### Configuration File
Automatically persisted to `~/.config/hand-mpris/config.json` (Linux) or `%APPDATA%\hand-mpris\config.json` (Windows):
- **Appearance**: `ui_theme` (`"lavender"` default, `"pink"`, `"blue"`, or `"dark"`)
- **Service, Mode & Camera**: `app_mode` (`"mpris"`, `"mouse"`, `"picture"`), `service_enabled`, `camera_device`, `mirror_video`, `show_preview`, `frame_width`, `frame_height`, `target_fps`
- **Media Sensitivity & Guards**: `swipe_sensitivity`, `volume_sensitivity`, `volume_step_percent`, `pose_responsiveness`, `swipe_cooldown_sec`, `entry_grace_sec`, `open_close_window_sec`, `bottom_edge_guard`, `require_open_for_motion`, `preferred_player`, `fallback_system_volume`
- **Voice Assistant**: `experimental_voice_search`, `voice_browser`, `voice_language`, `voice_auto_language`, `voice_whisper_model`, `voice_default_music_service`, `voice_search_engine`, `voice_site_shortcuts`
- **Experimental Modes**: `experimental_circular_volume`, `mouse_tracking_mode`, `mouse_sensitivity`, `mouse_smoothing`, `mouse_pinch_sensitivity`, `mouse_active_margin`, `mouse_drag_enabled`, `picture_countdown_sec`, `picture_date_format`

---

## Companion Browser Extension (FILO Background Tabs & Spotify Web Connect)

Works on **Chrome, Chromium, Edge, Brave, and Firefox** on both **Linux and Windows**:
1. **Chrome / Edge / Brave**: Open `chrome://extensions` (or `edge://extensions`) → enable **Developer mode** → click **Load unpacked** → select `browser_extension/`.
2. **Firefox**: Open `about:debugging#/runtime/this-firefox` → click **Load Temporary Add-on…** → select `browser_extension/manifest.json`.

---

## Running Tests

```bash
.venv/bin/pytest -v
```

---

## Architecture Diagram

An editable draw.io diagram of the v1.0.1 cross-platform architecture is available in [`docs/architecture.drawio`](docs/architecture.drawio).

---

## Contributing & Release History

- Want to help out? Read [CONTRIBUTING.md](CONTRIBUTING.md).
- Release history lives in [CHANGELOG.md](CHANGELOG.md).
- Privacy & security reporting policy: [SECURITY.md](SECURITY.md).

---

## License

This project is licensed under the **MIT License** — see the [LICENSE](LICENSE) file for details.
