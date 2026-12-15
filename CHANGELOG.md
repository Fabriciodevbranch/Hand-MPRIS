# Changelog

All notable changes to **Hand MPRIS** are documented in this file.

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
