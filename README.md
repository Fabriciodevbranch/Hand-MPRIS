<div align="center">

🌐 **Languages:** **English** · [Português (BR)](docs/i18n/pt-br/README.md) · [Español](docs/i18n/es/README.md) · [Deutsch](docs/i18n/de/README.md) · [Français](docs/i18n/fr/README.md) · [日本語](docs/i18n/ja/README.md) · [中文](docs/i18n/zh/README.md) · [Русский](docs/i18n/ru/README.md)

# Hand MPRIS

### Control your computer without touching it.

**v1.1.1 · Open source · Linux & Windows · Privacy-first & Accessible** *(macOS planned)*

[![CI](https://github.com/Fabriciodevbranch/Hand-MPRIS/actions/workflows/ci.yml/badge.svg)](https://github.com/Fabriciodevbranch/Hand-MPRIS/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/Fabriciodevbranch/Hand-MPRIS?color=7E57C2)](https://github.com/Fabriciodevbranch/Hand-MPRIS/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-7E57C2.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3B82F6.svg)](https://www.python.org/)

<br />

<img src="docs/screenshots/demo.gif" alt="Hand MPRIS demonstration: widescreen dashboard, live Audio & Media Status card, circular volume dial, 1-finger voice assistant, dual-hand virtual mouse X/Y scroll, and 5 switchable themes" width="800" />

</div>

---

### What You Can Do With a Wave of Your Hand

- **Gesture control & live media status** — Close your hand to pause, open to play, slide left/right to skip tracks, and move up/down (or draw circles with your index finger) to adjust volume on Spotify, Chrome, Edge, Firefox, VLC, and **Spotify Web Connect**. See what's playing right inside the app's **Audio & Media Status** card with album art, progress bar, clickable controls, and a glowing circular volume gauge.
- **Voice commands** — Raise 1 finger to speak naturally in **8 languages** (Portuguese, English, Spanish, German, French, Japanese, Chinese, Russian) with offline local Whisper auto-detection. Play artists on YouTube Music, open YouTube videos or any website, search Google, or control playback — then raise **2 fingers** to close only the tabs Hand MPRIS opened.
- **Dual-hand virtual mouse & photo timer** *(opt-in Experimental Modes)* — Pick **Right or Left primary hand** for smooth virtual mouse control (Thumb + Index circle = Left Click / Drag, Thumb + Middle = Right Click) and **pinch Thumb + Index on your secondary hand** to turn your primary hand into a smooth **2D X & Y scroll wheel**. Or switch to **Picture Capture Mode** for a hands-free photo countdown saved by date into your Pictures folder.

---

## Privacy & Accessibility by Design

An app that uses your **webcam, microphone, and system input** should earn your trust from line one:

- **100% Local Vision & Zero Telemetry** — Every webcam frame is processed strictly in memory on your PC via MediaPipe. No images, video, analytics, or crash telemetry ever leave your machine. Flip the master switch off and your camera hardware releases immediately (camera LED turns off).
- **Offline Voice Recognition** — Enable **Auto-Detect Language (Local Whisper)** to transcribe speech in 8 languages completely offline on your CPU — no cloud AI account or API key required.
- **Hardened Localhost Browser Bridge** — The optional companion extension talks strictly to `127.0.0.1:38471` with DNS-rebinding `Host` checks, extension-only `Origin` validation (no wildcard `*` CORS), strict `http(s)` URL checks, and tracked-only tab closing (your own tabs are never touched).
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
| **Hand tracking, media gestures, circular volume, virtual mouse, photo timer** | ✅ 100% | Never |
| **Voice speech-to-text (Auto-Detect / Local Whisper)** | ✅ 100% | Never *(after optional model download)* |
| **Voice speech-to-text (Manual Language mode)** | — | Sends short voice clip to Google STT via `SpeechRecognition` |
| **Voice playback actions** *(“pause”, “next”, “volume up”)* | ✅ 100% | Never *(when using Local Whisper)* |
| **Voice media / web lookup** *(“play The Killers”, “open R7”, “search …”)* | — | Queries YouTube Music, YouTube, Wikidata, or Google / DuckDuckGo to open the requested link in your browser |
| **Companion browser extension** | ✅ 100% | Localhost only (`127.0.0.1:38471`) |

**First-Run Model Downloads & Memory Lifecycle:**
- **Hand Landmarker (`~7.5 MB`, required once):** On first launch (if not bundled locally), Hand MPRIS downloads `hand_landmarker.task` from Google MediaPipe storage into your local app data folder and **enforces pinned SHA-256 checksum verification on every initialization** (for both cached and newly downloaded files).
- **Local Whisper (`~145 MB` `base` or `~460 MB` `small`, optional):** Downloaded from HuggingFace Hub **only** if you turn on the Voice Assistant with **Auto-Detect Language (Local Whisper)**. Whisper automatically **unloads from RAM whenever the service is switched off**, and switching model sizes releases the previous model before loading the new one.

See **[SECURITY.md](SECURITY.md)** for the pinned SHA-256 hash and browser bridge security architecture.

---

## Features & Screenshots

<p align="center">
  <img src="docs/screenshots/themes_showcase.png" alt="Hand MPRIS v1.1.1 — Multi-tab widescreen dashboard across Lavender, Olive &amp; Soft Purple, Twilight Dark (Dual-Hand Air-Mouse Scroll), and the 5-Theme Gallery" width="100%" />
</p>

- **Widescreen Multi-Tab Dashboard**: Dedicated sidebar views for **Home**, **Gestures**, **Air-Mouse**, **Picture**, **Voice**, **Themes**, **Settings**, and **About**, complete with live top status pills (`Webcam`, `MPRIS / Mode`, `Voice`, `FPS`), live gesture meters, an auto-scrolling timestamped action log, and CPU/RAM telemetry.
- **Live Audio & Media Status Card**: Displays Now Playing artwork, track title & artist, clickable Previous / Play-Pause / Next controls, playback progress, and a circular volume ring synced with MPRIS2, PipeWire/PulseAudio, and Windows GSMTC/WASAPI.
- **5 Live-Switchable Themes**: **Lavender** (default), **Soft Pink & White**, **Cozy Blue**, **Olive & Soft Purple**, and **Twilight Dark** — powered by a unified **PySide6 (Qt 6)** interface that looks identical on Linux and Windows.
- **Smart FPS-First Camera Negotiation**: Pick **Auto**, **MJPEG**, or **YUYV** (Linux V4L2) / **YUY2** (Windows DirectShow) right next to Resolution — `Auto` negotiates directly with your webcam driver, preferring MJPEG whenever uncompressed YUV limits resolution or frame rate.
- **Dual-Hand Mouse Scrolling**: Choose **Right** or **Left** primary hand in Air-Mouse settings, then hold a **Thumb + Index pinch on your secondary hand** to scroll smoothly on both X and Y axes with your primary hand.
- **Bundled Browser Extension**: Click **Voice → Extension Folder** inside the app to load the included Chrome/Edge/Firefox extension for background tab closing and **Spotify Web Connect** playback control.

---

## How It Works (App Flow)

```mermaid
flowchart LR
    Cam["Webcam Input\nV4L2 / DirectShow\nAuto · MJPEG · YUYV/YUY2"] --> Track["MediaPipe 2-Hand Tracker\n21 3D Landmarks\nAlways-On SHA-256 Verified"]
    Track --> Router{"Active App Mode\n(GestureService)"}

    Router -->|"Media Mode"| MediaFSM["Gesture Recognizer\nOpen/Close · Swipes · Vol\nCircular Index-Finger Vol"]
    Router -->|"Air-Mouse Mode"| MouseFSM["Dual-Hand Mouse Tracker\nPrimary Cursor & Pinches\nSecondary Pinch → 2D Scroll"]
    Router -->|"Picture Mode"| PicFSM["Photo Countdown Shutter\nOpen → Closed Timer (1–15s)"]

    MediaFSM -->|"Play · Pause · Skip · Vol"| OS_Media["Media & Audio Backend\nLinux MPRIS2 / PipeWire\nWindows GSMTC / WASAPI"]
    MediaFSM -->|"1-Finger Voice"| Voice["Local Whisper (8-Lang)\nIntent Parser & Resolvers\n(Auto-Unloads on Stop)"]
    MediaFSM -->|"2-Finger Close"| Bridge["Hardened Localhost Bridge\n127.0.0.1:38471 · FILO Stack\nMV3 Browser Extension"]
    Voice -->|"Music · Video · Site · Search"| Bridge
    Voice -.->|"Voice Playback Cmds"| OS_Media
    OS_Media -.->|"Spotify Web Connect"| Bridge

    MouseFSM -->|"ΣΔ Sub-Pixel & Scroll"| OS_Mouse["Virtual Mouse Output\nLinux uinput / xdotool\nWindows Win32 SendInput"]
    PicFSM -->|"Clean Raw Frame"| OS_Pic["Pictures Folder\nhand_mpris_date/*.jpg"]

    Router -.->|"HUD Preview · Meters · Log"| UI["PySide6 Dashboard (5 Themes)\nLive Media Status & Vol Ring"]
    OS_Media -.->|"Now Playing & Volume"| UI
```

*For the full thread-level diagram, module map, and configuration reference, see [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) or open [docs/architecture.drawio](docs/architecture.drawio).*

---

## Distribution Roadmap

| Distribution | Status |
| :--- | :--- |
| **GitHub Releases (Windows `.exe` & Linux bundle)** | Automated on `release/*` branches via [`.github/workflows/release.yml`](.github/workflows/release.yml) |
| **Python Wheel / PyPI (`hand-mpris`)** | Wheel-ready (`icon.png` + `browser_extension/` bundled) |
| **Linux AppImage / Snap / AUR / Microsoft Store** | Planned |
| **macOS** | Planned for a future release |

---

## Contributing & Documentation

- **[Architecture & Technical Reference](docs/ARCHITECTURE.md)** — Platform compatibility matrix, full gesture tables (including Dual-Hand Air-Mouse Scroll), Mermaid pipeline diagram, v1.1.1 lifecycle & memory architecture, CLI options, and configuration keys.
- **[The Nerd Math Behind Hand MPRIS](docs/NERD_MATH.md)** — Deep dive into OpenCV tensor/color math, USB YUYV vs. MJPEG DCT bandwidth, weak-perspective palm-unit scaling, `atan2(cross, dot)` angular accumulation, time-varying EMA filtering, and sigma-delta sub-pixel quantization.
- **[Editable Architecture Diagram](docs/architecture.drawio)** — Open directly in draw.io / diagrams.net.
- **8-Language Documentation (`docs/i18n/`)** — Every documentation file is available in English, Português (BR), Español, Deutsch, Français, 日本語, 中文, and Русский via the `🌐` switcher bar at the top of each page.
- **[Contributing Guide](CONTRIBUTING.md)** — Dev setup, testing, and PR checklist.
- **[Changelog](CHANGELOG.md)** · **[Security & Privacy](SECURITY.md)** · **[MIT License](LICENSE)**
