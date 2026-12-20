🌐 **Languages:** **English** · [Português (BR)](docs/i18n/pt-br/CHANGELOG.md) · [Español](docs/i18n/es/CHANGELOG.md) · [Deutsch](docs/i18n/de/CHANGELOG.md) · [Français](docs/i18n/fr/CHANGELOG.md) · [日本語](docs/i18n/ja/CHANGELOG.md) · [中文](docs/i18n/zh/CHANGELOG.md) · [Русский](docs/i18n/ru/CHANGELOG.md)

# Changelog

All notable changes to **Hand MPRIS** are documented in this file.

## [1.1.1] - 2026-12-16
### Security
- **Always-On MediaPipe SHA-256 Verification**: `HandTracker` now enforces SHA-256 verification via `resources.py` on **every** initialization (both cached and newly downloaded `hand_landmarker.task` files) instead of only when the file is missing, bringing runtime loading into full compliance with `SECURITY.md`.
### Fixed
- **Whisper Lifecycle & Concurrency Races**:
  - Unloads local Whisper immediately whenever the tracking service is turned off (`stop()`, worker exit, or config updates while stopped).
  - Serialized model loading with generation tokens so `unload()` cancels/discards stale in-flight preloads, model switches (`base` ↔ `small`) drop and garbage-collect the previous model **before** allocating the new one (never keeping both in RAM), and duplicate/concurrent loads reuse a single model instance.
- **Memory Growth Across Service ON/OFF Cycles**:
  - Reuses a single persistent daemon vision worker thread + lazily initialized `HandTracker` (closing only on app `shutdown()`, while still releasing the webcam immediately on `stop()`), preventing MediaPipe LiteRT/XNNPACK teardown leaks and Linux glibc per-thread malloc arena proliferation.
  - Reuses a single persistent daemon loader thread in `WhisperAutoSTT`, clears Qt preview buffers / `QPixmapCache` on stop, and trims freed native allocator arenas (`malloc_trim(0)` on Linux / `EmptyWorkingSet` on Windows).

## [1.1.0] - 2026-12-16
### Added
- **Widescreen Multi-Tab Dashboard UI**: Redesigned PySide6 interface with a top live telemetry bar (`Webcam`, `MPRIS / Mode`, `Voice`, `FPS`, global Service switch), left icon+label navigation rail (`Home`, `Gestures`, `Air-Mouse`, `Picture`, `Voice`, `Themes`, `Settings`, `About`), mode-aware live gesture activity meters, auto-scrolling timestamped Action Log, and CPU/RAM telemetry strip.
- **Live Audio & Media Status Card**: Displays Now Playing album art, track title & artist, clickable `Previous` / `Play-Pause` / `Next` buttons, playback progress timeline, and a custom glowing **Circular Volume Gauge** synced with Linux MPRIS2 / PipeWire / PulseAudio and Windows GSMTC / WASAPI.
- **5th Theme — Olive & Soft Purple**: Added warm earthy olive surfaces paired with soft lavender-purple highlights alongside Lavender (Default), Soft Pink & White, Cozy Blue, and Twilight Dark, with an interactive visual **Themes** gallery tab.
- **FPS-First Camera Pixel Format Negotiation**: Added `Auto` / `MJPEG` / `YUYV` (Linux V4L2) and `Auto` / `MJPEG` / `YUY2` (Windows DirectShow) combobox beside Resolution. `Auto` negotiates directly with the camera driver, preferring MJPEG when uncompressed YUV limits resolution or FPS and prioritizing FPS over quality.
- **Dual-Hand Air-Mouse Mode (Primary Hand + Secondary-Pinch X/Y Scroll)**: Choose **Right** or **Left** primary hand in Air-Mouse settings; pinching Thumb + Index on your secondary hand smoothly switches the primary hand into 2D X/Y scrolling across Linux (`evdev.UInput` / `xdotool`) and Windows (`Win32 SendInput`) until released.
### Changed
- Action log now appends chronologically at the bottom and auto-scrolls to the newest entry.
- Camera preview HUD normalizes arrows/dashes cleanly for OpenCV fonts and keeps column widths stable across modes.

## [1.0.1] - 2026-12-15
### Added
- **Auto-Downloading MediaPipe Model**: Automatically fetches `hand_landmarker.task` on first run if missing (no manual download step required).
- **Wheel-Safe Packaging**: Bundled `icon.png` inside `hand_mpris/data/` with full PyPI metadata and classifiers in `pyproject.toml`.
- **Open-Source Community Infrastructure**: Cross-platform GitHub Actions CI (`ubuntu-latest` & `windows-latest`), Issue/PR templates, `CONTRIBUTING.md`, `CHANGELOG.md`, `SECURITY.md`, and README theme showcase & Privacy section.
### Removed
- Removed obsolete legacy GTK4 `assets/lavender.css`.

## [1.0.0] - 2026-12-15
### Added
- **Cross-Platform Linux & Windows Support** *(macOS marked as a planned future feature)*:
  - Native Windows media control via GSMTC (`winrt-Windows.Media.Control`) and WASAPI master volume via `pycaw` (with Win32 media/volume key fallback).
  - Native Win32 `user32.SendInput` virtual mouse backend (Relative & Absolute virtual desktop).
  - Windows DirectShow / Media Foundation webcam discovery, Known Folders (`FOLDERID_Pictures`), `%APPDATA%` config storage, and Windows browser discovery.
- **Unified PySide6 (Qt 6) Desktop Interface**:
  - Consistent cozy card-based UI on both Linux and Windows (no Linux system GTK4 bindings required).
  - **4 Live-Switchable Themes**: **Lavender (Default)**, **Soft Pink & White**, **Cozy Blue**, and **Twilight Dark**, with theme-harmonized camera preview overlays.
  - **OS-Aware About Dialog**: Automatically detects and displays the host OS (e.g., `Linux · Ubuntu ... (Wayland)` or `Windows · Windows 11`), copyable Debug Info, separate **Credits** tab, and **Third-Party Software** tab.

## [0.3.0] - 2026-12-12
### Changed
- Graduated **Voice Assistant** (one-finger voice commands, default play platform, search engine, browser selector, 8-language local Whisper auto-detection, Whisper model size, manual speech language, and FILO background tab control) out of Experimental into its own established section.
### Added
- **Experimental Mouse Control Mode**: Virtual hand-tracked pointer (`evdev.UInput` / `xdotool`), switchable Relative (trackpad) and Absolute (screen map) tracking, Thumb+Index Left Click / hold-to-drag, Thumb+Middle Right Click, and dynamic mode-adaptive UI.
- **Experimental Picture Capture Mode**: Open → Closed hand hands-free countdown shutter (`1–15s`), Lavender preview countdown ring & shutter flash, saving clean JPEGs under `<Pictures>/hand_mpris_<date>/hand_mpris_<date>_<HH-MM-SS>.jpg` with configurable date format (`dd-MM-yy` default).
- **Experimental Circular Index-Finger Volume**: Point index finger at screen and circle clockwise (Volume +) / counterclockwise (Volume −) in MPRIS mode, coexisting cleanly with upright 1-finger Voice Assistant.

## [0.2.1] - 2026-12-12
### Added
- **Spotify Web Connect Fallback**: MV3 extension (`browser_extension/`) detects `open.spotify.com` tabs and controls Play/Pause/Next/Previous when Spotify Connect streams to another device and the browser unregisters D-Bus MPRIS2.
- Multi-instance `X-Instance-ID` browser extension routing and verified tab ownership checks.

## [0.2.0] - 2026-12-08
### Added
- Multilingual LLM-free **Voice Intent Router** supporting YouTube Music playlists/songs (`ytmusicapi`), YouTube video overrides, uniform website lookup via the public Wikidata `P856` API, Google/DuckDuckGo search, and direct voice MPRIS commands.
- Authoritative Python **FILO (LIFO) Tab Stack** for two-finger tab closing.

## [0.1.0] - 2026-12-06
### Added
- Initial release: webcam hand-gesture MPRIS2 control (Open/Close Play & Pause, anchor-based Left/Right track slides, continuous stepwise Up/Down volume with PipeWire fallback), multi-camera V4L2 selector, Lavender GTK4 desktop UI, optional offline 8-language `faster-whisper` voice search, and MIT license.
