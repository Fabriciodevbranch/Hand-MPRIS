<div align="center">

🌐 **Languages:** **English** · [Português (BR)](docs/i18n/pt-br/README.md) · [Español](docs/i18n/es/README.md) · [Deutsch](docs/i18n/de/README.md) · [Français](docs/i18n/fr/README.md) · [日本語](docs/i18n/ja/README.md) · [中文](docs/i18n/zh/README.md) · [Русский](docs/i18n/ru/README.md)

# Hand MPRIS

### Control your computer without touching it.

**v2.0.0 · Modular Core & Plugin System · Open source · Linux & Windows · Privacy-first & Accessible** *(macOS planned)*

[![CI](https://github.com/Fabriciodevbranch/Hand-MPRIS/actions/workflows/ci.yml/badge.svg)](https://github.com/Fabriciodevbranch/Hand-MPRIS/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/Fabriciodevbranch/Hand-MPRIS?color=7E57C2)](https://github.com/Fabriciodevbranch/Hand-MPRIS/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-7E57C2.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3B82F6.svg)](https://www.python.org/)

<br />

<img src="docs/screenshots/demo.gif" alt="Hand MPRIS demonstration: widescreen dashboard, live Audio & Media Status card, circular volume dial, 1-finger voice assistant, dual-hand virtual mouse X/Y scroll, and 5 switchable themes" width="800" />

</div>

---

### What You Can Do With a Wave of Your Hand

- **Mandatory core media controller** — Close your hand to pause, open to play, slide left/right to skip tracks, and move up/down (or draw circles with your index finger) to adjust volume on Spotify, Chrome, Edge, Firefox, VLC, and **Spotify Web Connect**. Works completely standalone even with every optional plugin disabled. See what's playing right inside the app's **Audio & Media Status** card with album art, progress bar, clickable controls, and a glowing circular volume gauge.
- **Bundled first-party plugins (built on the public SDK)** — Enable or disable optional capabilities live from the **Plugins** tab without restarting:
  - **Voice Assistant** (`io.handmpris.voice-assistant`) — Raise 1 finger to speak naturally in **8 languages** (Portuguese, English, Spanish, German, French, Japanese, Chinese, Russian) with offline local Whisper auto-detection, or raise **2 fingers** to close only the tabs Hand MPRIS opened.
  - **Air-Mouse** (`io.handmpris.air-mouse`) — Pick **Right or Left primary hand** for smooth virtual pointer control (Thumb + Index circle = Left Click / Drag, Thumb + Middle = Right Click) and **pinch Thumb + Index on your secondary hand** for **2D X & Y scrolling**.
  - **Picture Capture** (`io.handmpris.picture-capture`) — Hands-free photo countdown saved by date into your Pictures folder.
- **Extensible Plugin System & Public SDK (`hand_mpris_sdk` v1.0)** — Independent developers can build, package (`.zip`), and install trusted local third-party plugins via the integrated **Plugin Manager** without modifying Hand MPRIS source code.

---

## Privacy & Accessibility by Design

An app that uses your **webcam, microphone, and system input** should earn your trust from line one:

- **100% Local Vision & Zero Telemetry** — Every webcam frame is processed strictly in memory on your PC via a single core MediaPipe pipeline. No images, video, analytics, or crash telemetry ever leave your machine. Flip the master switch off and your camera hardware releases immediately (camera LED turns off).
- **Offline Voice Recognition** — Enable the Voice Assistant plugin with **Auto-Detect Language (Local Whisper)** to transcribe speech in 8 languages completely offline on your CPU — no cloud AI account or API key required. Disabling the plugin immediately cancels microphone capture and unloads Whisper from RAM.
- **Hardened Localhost Browser Bridge** — The core companion bridge talks strictly to `127.0.0.1:38471` with DNS-rebinding `Host` checks, extension-only `Origin` validation (no wildcard `*` CORS), strict `http(s)` URL checks, and tracked-only tab closing (your own tabs are never touched). Core Spotify Web Connect fallback keeps working even when Voice Assistant is disabled.
- **Transparent Plugin Security & Trust Boundaries** — Plugin manifests (`plugin.json`) are discovered and validated statically as pure JSON without executing plugin code, local `.zip` installation blocks path traversal/symlinks and never auto-runs `pip install`, and capabilities are gated at host API boundaries. Local third-party plugins run in-process under an explicitly trusted installation model (documented in [docs/plugins/DEVELOPER_GUIDE.md](docs/plugins/DEVELOPER_GUIDE.md)).
- **Accessible & Hands-Free Comfort** — Designed for touchless control from a desk, kitchen, couch, or assistive workflow: gentle gestures, left- or right-handed dual-hand virtual mouse with X/Y scroll, voice playback control, configurable sensitivity/debounce, and **5 eye-friendly themes** (including Olive & Soft Purple and Twilight Dark).

---

## Quick Installation

### Option 1: Standalone Downloads *(Recommended — No Python Setup)*
Download the latest prebuilt archive from **[GitHub Releases](https://github.com/Fabriciodevbranch/Hand-MPRIS/releases)**:
- **Windows (10 & 11)**: Download `hand-mpris-windows-x64.zip`, extract, and launch **`HandMPRIS.exe`**.
- **Linux (x64)**: Download `hand-mpris-linux-x64.tar.gz`, extract, and run **`./hand-mpris`**.

### Option 2: Install with `pip`
```bash
pip install git+https://github.com/Fabriciodevbranch/Hand-MPRIS.git
hand-mpris
```

### Option 3: From Source *(For Development)*
<details>
<summary>Show Linux &amp; Windows source commands</summary>

**Linux:**
```bash
git clone https://github.com/Fabriciodevbranch/Hand-MPRIS.git
cd Hand-MPRIS
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/hand-mpris
```

**Windows (PowerShell):**
```powershell
git clone https://github.com/Fabriciodevbranch/Hand-MPRIS.git
cd Hand-MPRIS
python -m venv .venv
.\.venv\Scripts\pip install -e ".[dev]"
.\.venv\Scripts\hand-mpris
```

*(On Linux, ensure `wireplumber` / `pipewire-bin` and `libportaudio2` are installed for system volume fallback and voice capture.)*

</details>

---

## Offline vs. Online & First-Run Downloads

We believe in being completely transparent about what stays on your PC and what touches the network:

| Capability | Runs Offline (Local) | Uses Network (Online) |
| :--- | :---: | :--- |
| **Hand tracking, media gestures, circular volume, Air-Mouse, Picture Capture** | ✅ 100% | Never |
| **Voice speech-to-text (Auto-Detect / Local Whisper)** | ✅ 100% | Never *(after optional model download)* |
| **Voice speech-to-text (Manual Language mode)** | — | Sends short voice clip to Google STT via `SpeechRecognition` |
| **Voice playback actions** *(“pause”, “next”, “volume up”)* | ✅ 100% | Never *(when using Local Whisper)* |
| **Voice media / web lookup** *(“play The Killers”, “open R7”, “search …”)* | — | Queries YouTube Music, YouTube, Wikidata, or Google / DuckDuckGo to open the requested link in your browser |
| **Companion browser extension** | ✅ 100% | Localhost only (`127.0.0.1:38471`) |

**First-Run Model Downloads & Memory Lifecycle:**
- **Hand Landmarker (`~7.5 MB`, required once):** On first launch (if not bundled locally), Hand MPRIS downloads `hand_landmarker.task` from Google MediaPipe storage into your local app data folder and **enforces pinned SHA-256 checksum verification on every initialization** (for both cached and newly downloaded files).
- **Local Whisper (`~145 MB` `base` or `~460 MB` `small`, optional):** Downloaded from HuggingFace Hub **only** if you enable the Voice Assistant plugin with **Auto-Detect Language (Local Whisper)**. Whisper automatically **unloads from RAM whenever the service is stopped or the plugin is disabled**, and switching model sizes releases the previous model before loading the new one.

See **[SECURITY.md](SECURITY.md)** for the pinned SHA-256 hash and browser bridge security architecture.

---

## Features & Screenshots

<p align="center">
  <img src="docs/screenshots/themes_showcase.png" alt="Hand MPRIS v2.0.0 — Multi-tab widescreen dashboard across Lavender, Olive &amp; Soft Purple, Twilight Dark (Dual-Hand Air-Mouse Scroll), and the 5-Theme Gallery" width="100%" />
</p>

- **Widescreen Multi-Tab Dashboard & Plugin Manager**: Dedicated sidebar views for **Home**, **Gestures**, **Plugins**, **Themes**, **Settings**, and **About**, plus dynamically mounted views for enabled bundled plugins (**Air-Mouse**, **Picture**, **Voice**) and third-party plugin contributions. Includes live top status pills (`Webcam`, `MPRIS / Mode`, `Voice`, `FPS`), live gesture meters, an auto-scrolling timestamped action log, and CPU/RAM telemetry.
- **Live Audio & Media Status Card**: Displays Now Playing artwork, track title & artist, clickable Previous / Play-Pause / Next controls, playback progress, and a circular volume ring synced with MPRIS2, PipeWire/PulseAudio, and Windows GSMTC/WASAPI.
- **5 Live-Switchable Themes**: **Lavender** (default), **Soft Pink & White**, **Cozy Blue**, **Olive & Soft Purple**, and **Twilight Dark** — powered by a unified **PySide6 (Qt 6)** interface that looks identical on Linux and Windows.
- **Smart FPS-First Camera Negotiation**: Pick **Auto**, **MJPEG**, or **YUYV** (Linux V4L2) / **YUY2** (Windows DirectShow) right next to Resolution — `Auto` negotiates directly with your webcam driver, preferring MJPEG whenever uncompressed YUV limits resolution or frame rate.
- **Dual-Hand Air-Mouse Scrolling (Bundled Plugin)**: Choose **Right** or **Left** primary hand in Air-Mouse settings, then hold a **Thumb + Index pinch on your secondary hand** to scroll smoothly on both X and Y axes with your primary hand. Held mouse buttons are deterministically released on mode switch or deactivation.
- **Bundled Browser Extension**: Click **Voice → Extension Folder** inside the app to load the included Chrome/Edge/Firefox extension for background tab closing and **Spotify Web Connect** playback control.

---

## How It Works (v2.0.0 Modular Flow)

```mermaid
flowchart LR
    Cam["Webcam Input\nV4L2 / DirectShow\nAuto · MJPEG · YUYV/YUY2"] --> Track["Core MediaPipe 2-Hand Tracker\n21 3D Landmarks\nAlways-On SHA-256 Verified"]
    Track --> Svc["Core GestureService\nPersistent Vision Worker"]

    Svc -->|"Core Media Mode (Mandatory)"| MediaFSM["Core GestureRecognizer\nOpen/Close · Swipes · Vol\nCircular Index-Finger Vol"]
    MediaFSM -->|"Play · Pause · Skip · Vol"| OS_Media["Core Media & Audio Backend\nLinux MPRIS2 / PipeWire\nWindows GSMTC / WASAPI"]
    OS_Media -.->|"Spotify Web Connect"| Bridge["Core Localhost Bridge\n127.0.0.1:38471 · FILO Stack\nMV3 Browser Extension"]

    Svc -->|"Zero-Copy VisionFrame & Modes"| Runtime["Plugin Runtime & hand_mpris_sdk v1.0\nPluginManager · VisionPipelineHub\nEventBus · InteractionModeManager\nPermissionPolicy · Safe Zip Installer"]

    Runtime -->|"Exclusive Mode"| AirMouse["Bundled Plugin: Air-Mouse\nDual-Hand Cursor & 2D Scroll\nuinput / xdotool / Win32 SendInput"]
    Runtime -->|"Exclusive Mode + Raw Frame"| PicPlug["Bundled Plugin: Picture Capture\nOpen→Close Countdown Timer\nPictures/hand_mpris_date/*.jpg"]
    Runtime -->|"Background + Core Proxies"| VoicePlug["Bundled Plugin: Voice Assistant\n8-Lang Local Whisper · Intents\nMedia & Browser Capabilities"]
    Runtime -->|"Public SDK Contracts"| ThirdParty["Third-Party Local Plugins\ne.g. Wave Counter (.zip)\nDynamic Modes · Actions · UI"]

    VoicePlug -.->|"MediaControlService"| OS_Media
    VoicePlug -.->|"BrowserTabService"| Bridge

    Svc -.->|"Dynamic Overlays · Status · Log"| UI["PySide6 Dashboard (5 Themes)\nLive Media Card & Plugin Manager"]
    Runtime -.->|"Dynamic Tabs & Cards"| UI
    OS_Media -.->|"Now Playing & Volume"| UI
```

*For the full thread-level diagram, module map, SDK overview, and configuration reference, see [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) or open [docs/architecture.drawio](docs/architecture.drawio).*

---

## Distribution Roadmap

| Distribution | Status |
| :--- | :--- |
| **GitHub Releases (Windows `.exe` & Linux bundle)** | Automated on `release/*` branches via [`.github/workflows/release.yml`](.github/workflows/release.yml) |
| **Python Wheel / PyPI (`hand-mpris` + `hand_mpris_sdk`)** | Wheel-ready (`icon.png`, `browser_extension/`, and bundled `plugin.json` manifests included) |
| **Linux AppImage / Snap / AUR / Microsoft Store** | Planned |
| **macOS** | Planned for a future release |

---

## Contributing & Documentation

- **[Architecture & Technical Reference](docs/ARCHITECTURE.md)** — v2.0.0 modular core + plugin runtime architecture, platform compatibility matrix, gesture tables, Mermaid pipeline diagram, lifecycle & memory architecture, CLI options, and configuration keys.
- **[Plugin Developer Guide (`hand_mpris_sdk` v1.0)](docs/plugins/DEVELOPER_GUIDE.md)** — Public SDK contracts, `plugin.json` manifest schema, capabilities, lifecycle states, UI contribution rules, local `.zip` packaging, and security boundaries.
- **[v1.1.x to v2.0 Migration Guide](docs/plugins/MIGRATION_v1_to_v2.md)** — Automatic config backup & migration, bundled plugin controls, and backward compatibility details.
- **[Example Third-Party Plugin (`Wave Counter`)](examples/third_party_plugin/)** — Standalone installable `.zip` plugin using only `hand_mpris_sdk`.
- **[Performance & Security Review Report](docs/architecture/v2-performance-and-security-report.md)** — Measured v2.0.0 benchmarks vs. v1.1.1 baseline and security boundary audit.
- **[The Nerd Math Behind Hand MPRIS](docs/NERD_MATH.md)** — Deep dive into OpenCV tensor/color math, USB YUYV vs. MJPEG DCT bandwidth, weak-perspective palm-unit scaling, `atan2(cross, dot)` angular accumulation, time-varying EMA filtering, and sigma-delta sub-pixel quantization.
- **[Editable Architecture Diagram](docs/architecture.drawio)** — Open directly in draw.io / diagrams.net.
- **8-Language Documentation (`docs/i18n/`)** — Localized documentation in English, Português (BR), Español, Deutsch, Français, 日本語, 中文, and Русский.
- **[Contributing Guide](CONTRIBUTING.md)** · **[Changelog](CHANGELOG.md)** · **[Security & Privacy](SECURITY.md)** · **[MIT License](LICENSE)**
