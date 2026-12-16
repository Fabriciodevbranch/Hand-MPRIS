# Hand MPRIS — Architecture & Technical Reference

This document contains the complete technical reference for developers and power users: platform compatibility, gesture reference tables, threading & architecture diagram, project structure, CLI options, and configuration keys.

---

## Supported Platforms

| Platform | Status | Media & Volume Stack | Virtual Mouse |
| :--- | :--- | :--- | :--- |
| **Linux** *(Wayland & X11)* | **Supported** | Direct D-Bus MPRIS2 (`dbus-next`) + PipeWire (`wpctl`) / PulseAudio (`pactl`) | `evdev.UInput` (`/dev/uinput`) / `xdotool` (X11) |
| **Windows** *(Windows 10 & 11)* | **Supported** | Windows GSMTC (`winrt-Windows.Media.Control`) + Core Audio WASAPI (`pycaw`) / Win32 keys | Native Win32 `user32.SendInput` |
| **macOS** | **Planned (Future)** | Planned for a future release | Planned for a future release |

---

## Gesture Reference

### Media Mode (Default)
| Gesture | Requirement | Action |
| :--- | :--- | :--- |
| **Open hand → Close fist** | Confirmed `OPEN → CLOSED` within `1.0s` | `Pause()` *(Linux MPRIS2 / Windows GSMTC / Spotify Web Connect)* |
| **Closed fist → Open hand** | Confirmed `CLOSED → OPEN` within `1.0s` | `Play()` *(Linux MPRIS2 / Windows GSMTC / Spotify Web Connect)* |
| **Slide Left** | Open hand, horizontal anchor displacement > threshold | `Next()` *(with return-bounce cooldown)* |
| **Slide Right** | Open hand, horizontal anchor displacement > threshold | `Previous()` *(with return-bounce cooldown)* |
| **Move Up / Down** | Open hand *(when Circular Volume is OFF)* | Volume `+step%` / `-step%` *(guarded in bottom 15%)* |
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
| **Open → Close Hand** | Start adjustable countdown timer (`1`–`15s`, default `3s`) |
| **Drop Hand & Pose** | Timer continues hands-free & saves clean JPEG into `<Pictures>/hand_mpris_<date>/hand_mpris_<date>_<HH-MM-SS>.jpg` |

---

## System Architecture

An editable draw.io version is available at [`docs/architecture.drawio`](architecture.drawio).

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
    Tab <-->|"Long-Poll / Ack (127.0.0.1:38471)"| Ext["browser_extension/ (MV3 v1.1.1)\nFILO Tabs & open.spotify.com"]
```

---

## Project Structure

```text
Hand-MPRIS/
├── LICENSE                          # MIT License
├── pyproject.toml                   # Cross-platform packaging, PyPI metadata & OS markers
├── README.md                        # Visitor-first overview & quick install
├── CONTRIBUTING.md                  # Dev setup & PR guidelines
├── CHANGELOG.md                     # Release history
├── SECURITY.md                      # Privacy & vulnerability reporting policy
├── .github/
│   ├── workflows/ci.yml             # Cross-platform CI (ubuntu-latest & windows-latest)
│   ├── workflows/release.yml        # Automated GitHub Release binaries & PyPI build
│   └── ISSUE_TEMPLATE/              # Bug report & feature request forms
├── docs/
│   ├── ARCHITECTURE.md              # This technical reference
│   ├── architecture.drawio          # Editable draw.io system architecture diagram
│   └── screenshots/                 # README demo GIF & 4-theme showcase
├── browser_extension/               # Source copy of Manifest V3 companion extension
├── src/
│   └── hand_mpris/
│       ├── __init__.py              # Package version (__version__ = "1.1.1")
│       ├── main.py                  # CLI & GUI entry point
│       ├── resources.py             # Bundled wheel asset lookup & auto-download model
│       ├── platform_info.py         # OS detection (Linux distro/session, Windows 10/11)
│       ├── config.py                # Typed AppConfig & JSON persistence
│       ├── camera.py                # Linux V4L2 / Windows DirectShow multi-camera capture
│       ├── tracker.py               # MediaPipe HandLandmarker wrapper -> HandFrame
│       ├── gestures.py              # Scale-invariant Media FSM + Circular Volume
│       ├── mouse_gestures.py        # Smooth upper-palm anchor + pinch-circle tracker
│       ├── mouse_controller.py      # Linux uinput/xdotool + Win32 SendInput backend
│       ├── picture_mode.py          # Countdown shutter + XDG/Win32 Pictures writer
│       ├── mpris.py                 # Linux D-Bus MPRIS2 + wpctl/pactl + factory
│       ├── windows_media.py         # Windows GSMTC + WASAPI (pycaw) + key fallback
│       ├── voice_intents.py         # 8-language LLM-free intent parser
│       ├── resolvers.py             # YouTube Music, YouTube, Wikidata P856, Search
│       ├── voice_search.py          # Cross-platform mic capture & voice pipeline
│       ├── whisper_stt.py           # Offline 8-language faster-whisper INT8 loader
│       ├── tab_manager.py           # Localhost HTTP bridge (FILO stack + Spotify)
│       ├── service.py               # Multi-mode lifecycle coordinator
│       ├── data/                    # Bundled inside wheel (icon.png & browser_extension/)
│       └── ui/
│           ├── app.py               # PySide6 QApplication bootstrap
│           ├── themes.py            # 4 switchable QSS themes (Lavender, Pink, Blue, Dark)
│           ├── widgets.py           # Animated ToggleSwitch & card preference rows
│           ├── window.py            # Dynamic mode-aware PySide6 QMainWindow
│           ├── about_dialog.py      # OS-aware About dialog (About, Credits, Legal)
│           └── overlay.py           # Theme- & mode-aware OpenCV HUD overlay renderer
└── tests/                           # 81 unit tests across 14 test suites
```

---

## CLI Usage & Configuration

```bash
# Launch desktop UI
hand-mpris

# Launch directly in an experimental mode
hand-mpris --mode mouse
hand-mpris --mode picture

# List usable webcams or run headless
hand-mpris --list-cameras
hand-mpris --headless --camera /dev/video2 --player chrome --debug
```

Settings are saved automatically to `~/.config/hand-mpris/config.json` (Linux) or `%APPDATA%\hand-mpris\config.json` (Windows):
- **Appearance**: `ui_theme` (`"lavender"`, `"pink"`, `"blue"`, `"dark"`)
- **Mode & Camera**: `app_mode` (`"mpris"`, `"mouse"`, `"picture"`), `service_enabled`, `camera_device`, `mirror_video`, `show_preview`, `frame_width`, `frame_height`, `target_fps`
- **Media Sensitivity**: `swipe_sensitivity`, `volume_sensitivity`, `volume_step_percent`, `pose_responsiveness`, `swipe_cooldown_sec`, `entry_grace_sec`, `open_close_window_sec`, `bottom_edge_guard`, `require_open_for_motion`, `preferred_player`, `fallback_system_volume`
- **Voice Assistant**: `experimental_voice_search`, `voice_browser`, `voice_language`, `voice_auto_language`, `voice_whisper_model` (`"base"` / `"small"`), `voice_default_music_service` (`"ytmusic"` / `"youtube"`), `voice_search_engine` (`"google"` / `"duckduckgo"`), `voice_site_shortcuts`
- **Experimental Modes**: `experimental_circular_volume`, `mouse_tracking_mode` (`"relative"` / `"absolute"`), `mouse_sensitivity`, `mouse_smoothing`, `mouse_pinch_sensitivity`, `mouse_active_margin`, `mouse_drag_enabled`, `picture_countdown_sec` (`1`–`15`), `picture_date_format` (default `"dd-MM-yy"`)

---

## Companion Browser Extension (Background FILO Tabs & Spotify Web Connect)

Bundled directly inside the package (`hand_mpris/data/browser_extension/`) and click-accessible via **Voice Assistant → Extension Folder**:
- **Chrome / Edge / Brave**: Open `chrome://extensions` (or `edge://extensions`) → enable **Developer mode** → click **Load unpacked** → select the extension folder.
- **Firefox**: Open `about:debugging#/runtime/this-firefox` → click **Load Temporary Add-on…** → select `manifest.json`.
