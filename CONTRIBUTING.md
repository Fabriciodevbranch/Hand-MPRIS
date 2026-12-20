🌐 **Languages:** **English** · [Português (BR)](docs/i18n/pt-br/CONTRIBUTING.md) · [Español](docs/i18n/es/CONTRIBUTING.md) · [Deutsch](docs/i18n/de/CONTRIBUTING.md) · [Français](docs/i18n/fr/CONTRIBUTING.md) · [日本語](docs/i18n/ja/CONTRIBUTING.md) · [中文](docs/i18n/zh/CONTRIBUTING.md) · [Русский](docs/i18n/ru/CONTRIBUTING.md)

# Contributing to Hand MPRIS

Thank you for considering contributing to **Hand MPRIS**! Bug reports, gesture feel improvements, theme ideas, Windows/macOS platform backends, and pull requests are all welcome.

## Development Setup

### Linux
```bash
git clone https://github.com/Fabriciodevbranch/Hand-MPRIS.git
cd Hand-MPRIS
python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -e ".[dev]"
```

### Windows (PowerShell)
```powershell
git clone https://github.com/Fabriciodevbranch/Hand-MPRIS.git
cd Hand-MPRIS
python -m venv .venv
.\.venv\Scripts\pip install --upgrade pip
.\.venv\Scripts\pip install -e ".[dev]"
```

> The MediaPipe `hand_landmarker.task` model downloads automatically on first run if not already present in `assets/`.

## Running Tests

```bash
# Full test suite
.venv/bin/pytest -v           # Linux
.\.venv\Scripts\pytest -v     # Windows

# Quick bytecode syntax check
.venv/bin/python -m compileall -q src
```

## Contribution Guidelines

1. **Branch from `master`**: Use a descriptive branch name (e.g., `fix/mouse-smoothing` or `feat/macos-media`).
2. **Keep core logic testable offline**: Gesture state machines, voice intent parsing, resolvers, and platform adapters should stay cleanly unit-testable without requiring a physical webcam or live network.
3. **Preserve cross-platform compatibility**: Guard OS-specific imports (`dbus_next`, `evdev`, `fcntl`, `pycaw`, `winrt`) so the package imports cleanly on both Linux and Windows.
4. **Update docs when behavior changes**: Keep `README.md` and `docs/architecture.drawio` in sync when adding modes, gestures, or settings.
5. **Open a Pull Request against `master`**: Make sure GitHub Actions CI passes on both `ubuntu-latest` and `windows-latest`.

## Ideas & Roadmap
- **macOS support** (CoreAudio, media playback, virtual mouse, AVFoundation camera discovery)
- Additional cozy themes & accessibility improvements
- Gesture accuracy tuning across varied lighting and webcam setups
