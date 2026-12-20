🌐 **Sprachen:** [English](../../../CONTRIBUTING.md) · [Português (BR)](../pt-br/CONTRIBUTING.md) · [Español](../es/CONTRIBUTING.md) · **Deutsch** · [Français](../fr/CONTRIBUTING.md) · [日本語](../ja/CONTRIBUTING.md) · [中文](../zh/CONTRIBUTING.md) · [Русский](../ru/CONTRIBUTING.md)

# Mitwirken an Hand MPRIS

Vielen Dank, dass du in Betracht ziehst, zu **Hand MPRIS** beizutragen! Fehlerberichte, Verbesserungen am Gestengefühl, Theme-Ideen, Plattform-Backends für Windows/macOS und Pull Requests sind jederzeit willkommen.

## Entwicklungsumgebung einrichten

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

> Das MediaPipe-Modell `hand_landmarker.task` wird beim ersten Start automatisch heruntergeladen, falls es noch nicht in `assets/` vorhanden ist.

## Tests ausführen

```bash
# Vollständige Testsuite
.venv/bin/pytest -v           # Linux
.\.venv\Scripts\pytest -v     # Windows

# Schnelle Bytecode-Syntaxprüfung
.venv/bin/python -m compileall -q src
```

## Richtlinien für Beiträge

1. **Von `master` abzweigen**: Verwende einen aussagekräftigen Branch-Namen (z. B. `fix/mouse-smoothing` oder `feat/macos-media`).
2. **Kernlogik offline testbar halten**: Gesten-Zustandsautomaten, Sprach-Intent-Parser, Resolver und Plattform-Adapter sollten sich sauber per Unit-Tests prüfen lassen, ohne dass eine physische Webcam oder eine aktive Internetverbindung benötigt wird.
3. **Plattformübergreifende Kompatibilität wahren**: Schütze betriebssystemspezifische Importe (`dbus_next`, `evdev`, `fcntl`, `pycaw`, `winrt`), damit sich das Paket sowohl unter Linux als auch unter Windows fehlerfrei importieren lässt.
4. **Dokumentation bei Verhaltensänderungen aktualisieren**: Halte `README.md` und `docs/architecture.drawio` synchron, wenn neue Modi, Gesten oder Einstellungen hinzukommen.
5. **Pull Request gegen `master` öffnen**: Stelle sicher, dass die GitHub-Actions-CI sowohl auf `ubuntu-latest` als auch auf `windows-latest` erfolgreich durchläuft.

## Ideen & Roadmap
- **macOS-Unterstützung** (CoreAudio, Medienwiedergabe, virtuelle Maus, AVFoundation-Kameraerkennung)
- Weitere gemütliche Themes & Verbesserungen bei der Barrierefreiheit
- Feinabstimmung der Gestengenauigkeit bei unterschiedlichen Lichtverhältnissen und Webcam-Setups
