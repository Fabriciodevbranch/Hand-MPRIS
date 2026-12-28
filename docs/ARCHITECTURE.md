🌐 **Languages:** **English** · [Português (BR)](i18n/pt-br/ARCHITECTURE.md) · [Español](i18n/es/ARCHITECTURE.md) · [Deutsch](i18n/de/ARCHITECTURE.md) · [Français](i18n/fr/ARCHITECTURE.md) · [日本語](i18n/ja/ARCHITECTURE.md) · [中文](i18n/zh/ARCHITECTURE.md) · [Русский](i18n/ru/ARCHITECTURE.md)

# Hand MPRIS v2.0.0 — Architecture & Technical Reference

This document contains the complete technical reference for developers and power users: the v2.0.0 modular core and plugin architecture, platform compatibility matrix, gesture reference tables, threading & pipeline diagram, project structure, CLI options, and configuration keys.

For deeper v2.0.0 design documentation, see also:
- [v2.0 Target Architecture & Migration Plan](architecture/v2-target-architecture.md)
- [v2.0 Performance & Security Report](architecture/v2-performance-and-security-report.md)
- [Plugin Developer Guide (`hand_mpris_sdk` v1.0)](plugins/DEVELOPER_GUIDE.md)
- [v1.1.x to v2.0 Migration Guide](plugins/MIGRATION_v1_to_v2.md)

---

## Architectural Layers (v2.0.0)

Hand MPRIS v2.0.0 cleanly distinguishes three component categories:

1. **Mandatory Core (`hand_mpris`)** — Always active and fully functional with every optional plugin disabled:
   - Single camera acquisition (`camera.py`) and persistent SHA-256-verified MediaPipe 2-hand tracking worker (`tracker.py`, `resources.py`).
   - Core media gesture recognition (`gestures.py`: Play, Pause, Next, Previous, Volume Up/Down, Circular Volume).
   - Cross-platform media & audio backends (`mpris.py` on Linux, `windows_media.py` on Windows) plus the hardened core localhost browser bridge (`tab_manager.py`, `127.0.0.1:38471`) providing Spotify Web Connect playback fallback.
   - PySide6 desktop shell (`ui/window.py`), integrated Plugin Manager (`ui/plugin_manager.py`), atomic configuration persistence & v1→v2 migration (`config.py`, `plugin_runtime/config_migration.py`), and the plugin runtime host (`plugin_runtime/`).
2. **Public Plugin SDK (`hand_mpris_sdk` v1.0)** — Zero-heavy-dependency public package (`src/hand_mpris_sdk/`) defining strongly typed contracts (`HandMprisPlugin`, `PluginContext`, `InteractionModeHandler`, `VisionSubscriber`, `MediaControlService`, `BrowserTabService`), immutable models (`VisionFrame`, `PluginState`, `PluginHealth`, `ModeFrameResult`), pure-Python 21-landmark geometry (`geometry.py`), and the 10 capability identifiers.
3. **Plugins (All Using `hand_mpris_sdk` Exclusively)**:
   - **Bundled First-Party Plugins** (`src/hand_mpris/plugins/bundled/`): **Picture Capture** (`io.handmpris.picture-capture`), **Air-Mouse** (`io.handmpris.air-mouse`), and **Voice Assistant** (`io.handmpris.voice-assistant`). Bundled plugins can be enabled/disabled live (cannot be uninstalled in v2.0) and receive zero privileged access to private core internals.
   - **Third-Party Local Plugins**: Independently authored `.zip` packages or directories installed safely into the user plugins directory (`~/.local/share/hand-mpris/plugins` or `%LOCALAPPDATA%\hand-mpris\plugins`) with static `plugin.json` validation, path-traversal/symlink guards, capability gating, independent versioning, error recovery, and removal.

---

## Supported Platforms

| Platform | Status | Media & Volume Stack | Virtual Mouse (Air-Mouse Plugin) |
| :--- | :--- | :--- | :--- |
| **Linux** *(Wayland & X11)* | **Supported** | Direct D-Bus MPRIS2 (`dbus-next`) + PipeWire (`wpctl`) / PulseAudio (`pactl`) | `evdev.UInput` (`/dev/uinput`) / `xdotool` (X11) |
| **Windows** *(Windows 10 & 11)* | **Supported** | Windows GSMTC (`winrt-Windows.Media.Control`) + Core Audio WASAPI (`pycaw`) / Win32 keys | Native Win32 `user32.SendInput` |
| **macOS** | **Planned (Future)** | Planned for a future release | Planned for a future release |

---

## Gesture Reference

### Core Media Mode (Mandatory)
| Gesture | Requirement | Action |
| :--- | :--- | :--- |
| **Open hand → Close fist** | Confirmed `OPEN → CLOSED` within `1.0s` | `Pause()` *(Linux MPRIS2 / Windows GSMTC / Core Spotify Web Connect)* |
| **Closed fist → Open hand** | Confirmed `CLOSED → OPEN` within `1.0s` | `Play()` *(Linux MPRIS2 / Windows GSMTC / Core Spotify Web Connect)* |
| **Slide Left** | Open hand, horizontal anchor displacement > threshold | `Next()` *(with return-bounce cooldown)* |
| **Slide Right** | Open hand, horizontal anchor displacement > threshold | `Previous()` *(with return-bounce cooldown)* |
| **Move Up / Down** | Open hand *(when Circular Volume is OFF)* | Volume `+step%` / `-step%` *(guarded in bottom 15%)* |
| **Point Index & Circle CW / CCW** *(Opt-in)* | Circular Index-Finger Volume enabled | Volume `+step%` (CW) / `-step%` (CCW) |

### Voice Assistant *(Bundled Plugin — `io.handmpris.voice-assistant`)*
| Gesture | Requirement | Action |
| :--- | :--- | :--- |
| **1 Finger Upright** | Voice Assistant plugin active *(held still)* | Open mic & start recording *(suppresses core Pause)* |
| **1 Finger → Close** | While recording voice | Transcribe (offline 8-lang Whisper or Google STT), parse intent & execute via core Media/Browser SDK services |
| **2 Fingers Open** | Voice Assistant plugin active | Pop & close top app-opened tab/window (FILO) via core `BrowserTabService` |

### Air-Mouse Mode *(Bundled Plugin — `io.handmpris.air-mouse`)*
| Gesture | Action |
| :--- | :--- |
| **Move Primary Hand** *(Right or Left)* | Move cursor (Relative trackpad or Absolute screen map) |
| **Primary Thumb + Index Circle** | Left Click *(hold to drag when enabled; guaranteed release on mode switch/disable)* |
| **Primary Thumb + Middle Circle** | Right Click |
| **Hold Secondary Thumb + Index Pinch** | Smoothly switches Primary Hand into **2D X & Y Scroll** until released *(safely ends active drag & resets anchor)* |

### Picture Capture Mode *(Bundled Plugin — `io.handmpris.picture-capture`)*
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
        Win["HandMprisWindow\n(Multi-Tab Widescreen Dashboard\n+ Dynamic Plugin UI Host)"]
        PMUI["ui/plugin_manager.py\n(Mandatory Core · Bundled & External\nInstall/Update/Remove/Recover)"]
        Dash["dashboard_widgets.py + media_card.py\n(Telemetry · Meters · Now Playing · Vol Ring · Log)"]
        Overlay["ui/overlay.py\n(Core HUD + Plugin Overlay Delegation)"]
        Cfg["config.py + config_migration.py\n(Atomic Writes · v1→v2 Migration)"]
    end

    subgraph CoreVision["Core Persistent Vision Worker (Reusable HandTracker)"]
        Cam["CameraCapture\n(V4L2 / DirectShow · Auto/MJPEG/YUYV/YUY2)"]
        Track["HandTracker\n(MediaPipe 2-Hand · Always-On SHA-256)"]
        Svc["GestureService\n(Core Media + Plugin Host Coordinator)"]
        MediaFSM["GestureRecognizer\n(Core Media + Circular Vol)"]
        Cam --> Track --> Svc
        Svc --> MediaFSM
    end

    subgraph Runtime["Plugin Runtime + Public SDK (hand_mpris_sdk v1.0)"]
        PM["PluginManager & Registry\n(Static Discovery · Lazy Loader · Fault Isolation)"]
        VHub["VisionPipelineHub\n(Low-Latency Immutable VisionFrame)"]
        Modes["InteractionModeManager\n(Exclusive Modes · core.media Always Present)"]
        EBus["EventBus & PermissionPolicy\n(Discrete Events · Capability Gating)"]
        Inst["Safe Local Zip Installer\n(Path-Traversal / Symlink / Size Guards)"]
    end

    subgraph Plugins["Plugins (Public hand_mpris_sdk Contracts Only)"]
        PicP["Bundled: Picture Capture\n(Countdown + XDG/Win32 Pictures)"]
        MouseP["Bundled: Air-Mouse\n(Dual-Hand Scroll · uinput/xdotool/Win32)"]
        VoiceP["Bundled: Voice Assistant\n(Lazy Mic · 8-Lang Whisper · Intents · Resolvers)"]
        ExtP["Third-Party Local Plugins\n(e.g. Wave Counter .zip)"]
    end

    subgraph CoreBackends["Core Cross-Platform Media & Browser Bridge"]
        LinuxM["Linux: MprisController\n(dbus-next + wpctl / pactl)"]
        WinM["Windows: WindowsMediaController\n(GSMTC + pycaw WASAPI)"]
        Tab["Core ManagedTabManager\n(127.0.0.1:38471 · FILO + Spotify Web Connect)"]
        Ext["browser_extension/ (MV3 v2.0.0)\nFILO Tabs & open.spotify.com"]
        Tab <--> Ext
    end

    Win -->|"Start / Stop / Live Config"| Svc
    PMUI <-->|"Enable / Disable / Install / Recover"| PM
    Svc --> VHub
    Svc --> Modes
    Svc --> EBus
    Svc -->|"Qt Signal"| Overlay
    MediaFSM --> LinuxM
    MediaFSM --> WinM
    LinuxM -.->|"Spotify Web Connect"| Tab
    WinM -.->|"Spotify Web Connect"| Tab
    Modes --> PicP
    Modes --> MouseP
    VHub --> VoiceP
    VHub --> ExtP
    VoiceP -.->|"MediaControlService"| LinuxM
    VoiceP -.->|"BrowserTabService"| Tab
    LinuxM -->|"Now Playing + Volume"| Dash
    WinM -->|"Now Playing + Volume"| Dash
```

---

## Lifecycle, Memory & Security Architecture (v2.0.0)

- **Always-On MediaPipe SHA-256 Verification**: `HandTracker` enforces pinned SHA-256 verification via `resources.py` on **every** initialization (cached and newly downloaded `hand_landmarker.task` files).
- **Persistent Worker & Flat RSS Across ON/OFF Cycles**: `GestureService` reuses a single persistent daemon vision thread and lazily initialized `HandTracker` across `start()`/`stop()` cycles (releasing `CameraCapture` immediately on `stop()`, closing `HandTracker` only on `shutdown()`), clears preview buffers & `QPixmapCache`, and calls `platform_info.trim_process_memory()` (`malloc_trim(0)` on Linux / `EmptyWorkingSet` on Windows).
- **Lazy Plugin Loading & Deterministic Cleanup**: Disabled plugins are never imported or instantiated; when deactivated, disabled, or failing activation, `ScopedPluginContext.revoke_all()` deterministically unsubscribes all event/vision listeners, unregisters interaction modes/actions/UI items, releases core gesture suppression, and executes resource cleanup callbacks (such as releasing held Air-Mouse buttons and unloading Whisper).
- **Static Discovery & Hardened Local Package Installer**: `plugin.json` is parsed purely as JSON (never importing executable plugin code during discovery or installation). `installer.py` blocks path traversal, absolute paths, symlinks, zip bombs (`500` files / `50 MiB`), bundled spoofing, and ID collisions, and never runs remote `pip install` or install-time scripts.
- **Hardened Localhost Browser Bridge**: Retained in core (`127.0.0.1:38471`) with DNS-rebinding `Host` checks, extension-only `Origin` validation, `64 KB` body cap, and strict `http(s)` URL validation so Spotify Web Connect works even when Voice Assistant is disabled.
- **Explicit Trust Boundary**: Capability gating governs host API access at `PluginContext` boundaries. Local third-party plugins execute in-process under an explicitly trusted installation model in v2.0.0 (not an OS-enforced hostile-code sandbox).

---

## Project Structure

```text
Hand-MPRIS/
├── LICENSE                          # MIT License
├── pyproject.toml                   # Packaging for hand_mpris & hand_mpris_sdk (v2.0.0)
├── README.md                        # Overview & quick install
├── CONTRIBUTING.md                  # Dev setup & PR guidelines
├── CHANGELOG.md                     # Release history
├── SECURITY.md                      # Privacy & vulnerability reporting policy
├── examples/
│   └── third_party_plugin/          # Standalone installable third-party plugin example (Wave Counter)
├── docs/
│   ├── ARCHITECTURE.md              # This technical reference
│   ├── architecture.drawio          # Editable draw.io v2.0.0 system architecture diagram
│   ├── architecture/                # Assessment, target architecture & Phase 7 perf/security report
│   ├── plugins/                     # Plugin Developer Guide & v1→v2 Migration Guide
│   ├── NERD_MATH.md                 # Mathematical deep dive (EN & PT-BR)
│   ├── i18n/                        # Localized docs for 7 languages
│   └── screenshots/                 # README demo GIF & 5-theme showcase
├── browser_extension/               # Source copy of Manifest V3 companion extension (v2.0.0)
├── src/
│   ├── hand_mpris_sdk/              # Public Plugin SDK v1.0 (zero third-party runtime deps)
│   │   ├── __init__.py              # SDK_API_VERSION = "1.0", __version__ = "1.0.0"
│   │   ├── capabilities.py          # 10 Capability enums, descriptions & CapabilityDeniedError
│   │   ├── models.py                # Immutable VisionFrame, PluginState, PluginHealth, Specs
│   │   ├── geometry.py              # Pure-Python 21-landmark palm metrics & basic pose classifier
│   │   ├── events.py                # PluginEvent, standard topics & idempotent Subscription
│   │   └── contracts.py             # HandMprisPlugin, PluginContext, InteractionModeHandler, Protocols
│   └── hand_mpris/
│       ├── __init__.py              # Package version (__version__ = "2.0.0")
│       ├── main.py                  # CLI & GUI entry point (--list-plugins, dynamic --mode)
│       ├── resources.py             # Bundled wheel assets & always-on SHA-256 model verification
│       ├── platform_info.py         # OS detection & native memory trimming (malloc_trim / EmptyWorkingSet)
│       ├── config.py                # Typed AppConfig with atomic JSON persistence & v2 read support
│       ├── camera.py                # Linux V4L2 / Windows DirectShow multi-camera capture
│       ├── tracker.py               # MediaPipe 2-hand HandLandmarker wrapper -> HandFrame
│       ├── gestures.py              # Core scale-invariant Media FSM + Circular Volume
│       ├── mpris.py                 # Linux D-Bus MPRIS2 + wpctl/pactl + controller factory
│       ├── windows_media.py         # Windows GSMTC + WASAPI (pycaw) + key fallback
│       ├── tab_manager.py           # Core hardened localhost HTTP bridge (FILO + Spotify Web Connect)
│       ├── service.py               # Core persistent vision worker & PluginManager coordinator
│       ├── plugin_runtime/          # Manifest, discovery, loader, registry, permissions, deps,
│       │                            # EventBus, VisionPipelineHub, InteractionModeManager,
│       │                            # ScopedPluginContext, PluginManager, installer, v2 config migration
│       ├── plugins/
│       │   ├── bundled/
│       │   │   ├── picture_capture/ # Bundled Picture Capture plugin (plugin.json + SDK-only impl)
│       │   │   ├── air_mouse/       # Bundled Air-Mouse plugin (plugin.json + SDK-only impl)
│       │   │   └── voice_assistant/ # Bundled Voice Assistant plugin (plugin.json + SDK-only impl)
│       │   └── examples/
│       │       └── gesture_telemetry/ # Reference SDK telemetry plugin
│       ├── data/                    # Bundled inside wheel (icon.png & browser_extension/)
│       └── ui/
│           ├── app.py               # PySide6 QApplication bootstrap
│           ├── themes.py            # 5 switchable QSS themes
│           ├── widgets.py           # Animated ToggleSwitch & preference rows
│           ├── dashboard_widgets.py # Telemetry bar, sidebar rail, meters, log & theme cards
│           ├── media_card.py        # Live Audio & Media Status card + Circular Volume Gauge
│           ├── plugin_manager.py    # Integrated Plugin Manager UI (install/update/remove/recover)
│           ├── window.py            # Widescreen multi-tab dashboard + dynamic plugin UI host
│           ├── about_dialog.py      # OS-aware About dialog
│           └── overlay.py           # Core HUD + dynamic plugin overlay renderer delegation
└── tests/                           # 159 automated tests (112 legacy + 47 v2.0 plugin/SDK/UI tests)
```

*(Backward-compatible shims remain at `picture_mode.py`, `mouse_gestures.py`, `mouse_controller.py`, `voice_search.py`, `voice_intents.py`, `resolvers.py`, and `whisper_stt.py`.)*

---

## CLI Usage & Configuration

```bash
# Launch desktop UI
hand-mpris

# Statically inspect discovered bundled & third-party plugins (no plugin code imported)
hand-mpris --list-plugins

# Launch directly in a bundled or plugin interaction mode
hand-mpris --mode mouse
hand-mpris --mode picture
hand-mpris --mode io.handmpris.air-mouse

# List usable webcams or run headless
hand-mpris --list-cameras
hand-mpris --headless --camera /dev/video2 --player chrome --debug
```

Settings are saved atomically to `~/.config/hand-mpris/config.json` (Linux) or `%APPDATA%\hand-mpris\config.json` (Windows), with automatic v1.x→v2.0 migration support (`config.v1.backup.json`):
- **Appearance**: `ui_theme` (`"lavender"`, `"pink"`, `"blue"`, `"olive"`, `"dark"`)
- **Mode & Camera**: `app_mode` (`"mpris"`, `"mouse"`, `"picture"`, or plugin mode ID), `service_enabled`, `camera_device`, `camera_format` (`"auto"`, `"mjpeg"`, `"yuyv"`), `mirror_video`, `show_preview`, `show_tracking_overlay`, `frame_width`, `frame_height`, `target_fps`
- **Core Media Sensitivity**: `swipe_sensitivity`, `volume_sensitivity`, `volume_step_percent`, `pose_responsiveness`, `swipe_cooldown_sec`, `entry_grace_sec`, `open_close_window_sec`, `bottom_edge_guard`, `require_open_for_motion`, `preferred_player`, `fallback_system_volume`, `experimental_circular_volume`
- **Bundled Plugin Settings**:
  - **Voice Assistant**: `experimental_voice_search`, `voice_browser`, `voice_language`, `voice_auto_language`, `voice_whisper_model`, `voice_default_music_service`, `voice_search_engine`, `voice_site_shortcuts`
  - **Air-Mouse**: `mouse_primary_hand`, `mouse_tracking_mode`, `mouse_sensitivity`, `mouse_smoothing`, `mouse_pinch_sensitivity`, `mouse_active_margin`, `mouse_drag_enabled`
  - **Picture Capture**: `picture_countdown_sec`, `picture_date_format`

---

## Companion Browser Extension (Background FILO Tabs & Spotify Web Connect)

Bundled directly inside the package (`hand_mpris/data/browser_extension/`) and click-accessible via **Voice → Extension Folder**:
- **Chrome / Edge / Brave**: Open `chrome://extensions` (or `edge://extensions`) → enable **Developer mode** → click **Load unpacked** → select the extension folder.
- **Firefox**: Open `about:debugging#/runtime/this-firefox` → click **Load Temporary Add-on…** → select `manifest.json`.
