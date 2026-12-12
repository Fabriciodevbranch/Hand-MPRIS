# Hand MPRIS

Control Linux **MPRIS2** media players (Chrome/Chromium, Spotify, YouTube Music, Firefox, VLC, MPV, etc.) using real-time webcam hand gestures, wrapped in a **Lavender-themed GTK4 + Libadwaita** desktop application.

---

## Capabilities

### Core Media Control
- **Play & Pause via Hand Pose**: Close an open hand to pause; open a closed fist to play.
- **Track Navigation**: Anchor-based horizontal open-hand slides to skip to the next or previous track, with turnaround wind-up handling and configurable return-bounce cooldown.
- **Continuous Stepwise Volume Control**: Smoothly raise or lower volume in configurable percentage steps as you move an open hand up or down, with a bottom-edge guard so lowering your hand out of frame does not drop volume.
- **Consistent MPRIS2 + System Volume Fallback**: Controls MPRIS2 directly over the D-Bus session bus (compatible with Chromium/Chrome/Electron players whose introspection XML omits standard interfaces). Probes and caches per-player MPRIS `Volume` writability so players that ignore volume writes (such as Chrome reporting a static `1.0`) consistently route both Volume Up and Volume Down to **PipeWire (`wpctl`)** or **PulseAudio (`pactl`)**.

### Lavender GTK4 + Libadwaita Desktop Interface
- **Master Service Switch**: Enable or disable gesture tracking at any time; disabling immediately releases the webcam device (`/dev/videoX`).
- **Multi-Camera Selector**: Pure-Python V4L2 capability probing enumerates usable video capture streams (filtering out metadata nodes) with a refresh button and live hot-switching between installed webcams.
- **Live Sensitivity Tuning**: Real-time sliders for swipe sensitivity, volume sensitivity, volume step size, open/close responsiveness, swipe cooldown, mirror toggle, and open-hand motion gating — all applied live without restarting and persisted to `~/.config/hand-mpris/config.json`.
- **Collapsible Live Camera Preview**: Embedded `Gtk.Picture` overlay showing the mirrored webcam feed, lavender hand skeleton, palm centroid, motion trail, bottom-edge guard line, active pose badge, and microphone listening indicator.
- **Headless Mode**: Full CLI support (`--headless`) for running without the GUI window.

### Experimental Voice YouTube Search & Targeted Tab Closing *(Opt-In)*
Disabled by default and manually enabled under **Experimental Features** in the UI:
- **One-Finger Voice Search**: Raise **1 finger** (other 3 fingers curled) to open the microphone via PipeWire (`pw-record`, with `sounddevice` fallback); close that finger to release the mic, convert speech to text, search YouTube for the best matching video (no API key required), and play it in your selected browser.
- **Auto-Detect Language Mode (Local Offline Whisper — No LLM)**: Optional switch powered by `faster-whisper` (`ctranslate2` INT8 on CPU) with selectable **`base`** (fast, ~145 MB) and **`small`** (higher accuracy, ~460 MB) models. Automatically identifies speech strictly within **Portuguese (`pt`), English (`en`), Spanish (`es`), German (`de`), French (`fr`), Japanese (`ja`), Chinese (`zh`), and Russian (`ru`)** without manually changing languages or restarting the service.
- **Two-Finger Targeted Tab Close**: Raise **2 fingers** to close **only** the specific YouTube tab/window opened by the last voice search — even if you have switched to another tab — and do nothing if it was already closed. Works out of the box in Managed Window mode, or inside your existing logged-in Chrome/Firefox window using the bundled Manifest V3 companion extension (`browser_extension/`).

---

## Gesture Reference

| Gesture | Requirement | Action |
| :--- | :--- | :--- |
| **Open hand → Close fist** | Confirmed `OPEN → CLOSED` within `1.0s` | MPRIS `Pause()` |
| **Closed fist → Open hand** | Confirmed `CLOSED → OPEN` within `1.0s` | MPRIS `Play()` |
| **Slide Left** | Open hand, horizontal displacement > threshold | MPRIS `Next()` (with cooldown) |
| **Slide Right** | Open hand, horizontal displacement > threshold | MPRIS `Previous()` (with cooldown) |
| **Move Up** | Open hand, continuous vertical upward travel | Volume `+step%` (MPRIS or PipeWire/PulseAudio) |
| **Move Down** | Open hand, above bottom-edge guard (`85%` frame height) | Volume `-step%` (MPRIS or PipeWire/PulseAudio) |
| **1 Finger Open** *(Exp.)* | Experimental Voice Search enabled | Open microphone & start recording |
| **1 Finger → Close** *(Exp.)* | While recording voice | Stop mic, transcribe, play top YouTube match |
| **2 Fingers Open** *(Exp.)* | Experimental Voice Search enabled | Close ONLY the last opened YouTube tab/window |

---

## Architecture

The application is built as a decoupled multi-threaded pipeline so vision inference, D-Bus I/O, speech transcription, and the GTK4 UI never block each other, and pure gesture/tab/MPRIS logic can be unit-tested offline.

```mermaid
flowchart LR
    subgraph UI["GTK4 + Libadwaita Main Thread"]
        Win["HandMprisWindow\n(Lavender CSS Theme)"]
        Prev["Gtk.Picture Preview\n(Latest-Frame Slot)"]
        Cfg["AppConfig\n(~/.config/hand-mpris/config.json)"]
    end

    subgraph Vision["Vision & Gesture Worker Thread"]
        Cam["CameraCapture\n(OpenCV + V4L2 ioctl)"]
        Track["HandTracker\n(MediaPipe HandLandmarker)"]
        FSM["GestureRecognizer\n(Pure-Python State Machine)"]
        Cam --> Track --> FSM
    end

    subgraph Media["Media Control Thread (asyncio)"]
        MPRIS["MprisController\n(Direct dbus-next Messages)"]
        SysVol["SystemVolumeController\n(wpctl / pactl Fallback)"]
        MPRIS -.->|"if volume read-only"| SysVol
    end

    subgraph Voice["Experimental Voice & Tab Threads"]
        Mic["MicrophoneRecorder\n(pw-record / sounddevice)"]
        STT["SpeechRecognition (Manual)\nor WhisperAutoSTT (8-Lang INT8)"]
        YT["YouTube Best-Match\nHTML/JSON Extractor"]
        Tab["ManagedTabManager\n(HTTP Bridge :38471 or Managed Window)"]
        Mic --> STT --> YT --> Tab
    end

    Win -->|"Start / Stop / Live Config"| Vision
    Vision -->|"GLib.idle_add"| Prev
    FSM -->|"Play/Pause/Next/Prev/Vol"| Media
    FSM -->|"Voice Start/Stop / 2-Finger Close"| Voice
    Tab <-->|"Long-Poll / Ack\n(127.0.0.1:38471)"| Ext["browser_extension/\n(Chrome & Firefox MV3)"]
```

### Threading & Concurrency Model
1. **GTK4 Main Thread (`ui/app.py`, `ui/window.py`)**: Renders the Lavender UI, handles user settings, polls active MPRIS players every 3s, and paints camera preview frames from a single latest-frame slot via `GLib.idle_add` (preventing UI queue buildup).
2. **Vision & Gesture Worker (`service.py`)**: Captures mirrored frames (`CameraCapture`), runs MediaPipe `HandLandmarker` in `VIDEO` mode (`HandTracker`), feeds 21 normalized landmarks into `GestureRecognizer`, and dispatches `GestureEvent`s. Releases the camera immediately when stopped.
3. **D-Bus Asyncio Thread (`mpris.py`)**: Runs a dedicated `asyncio` event loop for `dbus-next` using direct D-Bus `Message` calls (`ListNames`, `Properties.Get`/`Set`, `Play`/`Pause`/`Next`/`Previous`) without relying on XML introspection.
4. **Voice & Tab Bridge Threads (`voice_search.py`, `whisper_stt.py`, `tab_manager.py`)**:
   - Recording streams raw 16 kHz mono 16-bit PCM in a lightweight reader thread and stops immediately when the finger closes.
   - Transcription (local `faster-whisper` or Google Web Speech) and YouTube lookup run in a background worker thread so video tracking never stalls.
   - `BrowserTabBridge` serves a localhost-only HTTP long-poll server (`127.0.0.1:38471`) while Experimental Voice Search is active, routing tab closures to the extension instance that opened each tab. Reload the companion extension after updating the application so it uses the matching bridge protocol.

### Project Structure

```text
controling/
├── pyproject.toml                   # Package metadata, CLI entry point, and Python dependencies
├── README.md
├── assets/
│   ├── lavender.css                 # Custom GTK4 + Libadwaita Lavender stylesheet
│   └── hand_landmarker.task         # MediaPipe 21-landmark hand model (downloaded during setup)
├── browser_extension/
│   ├── manifest.json                # Manifest V3 companion extension (Chrome, Chromium, Brave, Firefox)
│   └── background.js                # Tracks exact opened tabId; closes background tab on demand
├── src/
│   └── hand_mpris/
│       ├── main.py                  # CLI & GUI entry point (--headless, --list-cameras, --camera, --player)
│       ├── config.py                # Typed AppConfig dataclass, sensitivity math, and JSON persistence
│       ├── camera.py                # V4L2 VIDIOC_QUERYCAP multi-camera discovery & OpenCV capture
│       ├── tracker.py               # MediaPipe Tasks HandLandmarker wrapper -> HandFrame
│       ├── gestures.py              # Scale-invariant pose classifier + anchor-based motion state machine
│       ├── mpris.py                 # Direct D-Bus MPRIS2 client + writability probe + wpctl/pactl fallback
│       ├── voice_search.py          # Mic recorder, manual/auto STT routing, YouTube search, browser discovery
│       ├── whisper_stt.py           # Local faster-whisper INT8 loader & 8-language constrained LID
│       ├── tab_manager.py           # Localhost extension HTTP bridge + managed browser window fallback
│       ├── service.py               # Lifecycle coordinator (start, stop, hot-switch camera, voice dispatch)
│       └── ui/
│           ├── app.py               # Adw.Application bootstrap & Lavender CSS provider
│           ├── window.py            # Main control window (service switch, preview, cameras, tuning, experimental)
│           └── overlay.py           # Lavender skeleton, trail, edge guard & MIC LISTENING frame renderer
└── tests/
    ├── test_config.py               # Config persistence, clamping, and sensitivity threshold scaling
    ├── test_gestures.py             # Synthetic 21-landmark tests for all 9 gestures & false-positive guards
    ├── test_mpris.py                # Player priority selection, Chrome static-volume probe, PipeWire fallback
    ├── test_tab_manager.py          # Loopback HTTP extension bridge & managed browser window close behavior
    ├── test_voice_search.py         # Browser discovery, YouTube HTML/JSON parser, browser launch
    └── test_whisper_stt.py          # 8-language restriction, PCM normalization, constrained Whisper decode
```

---

## Dependencies

### 1. System / OS Dependencies (Linux)
Because GTK4 and Libadwaita bindings (`gi`) are provided by your Linux distribution, the project uses a virtual environment created with `--system-site-packages`.

| Component | Purpose | Required? |
| :--- | :--- | :--- |
| **Python 3.11+** (`python3`, `python3-venv`) | Runtime & virtual environment | Required |
| **GTK 4 + Libadwaita 1 + PyGObject** (`python3-gi`, `gir1.2-gtk-4.0`, `gir1.2-adw-1`) | Lavender desktop GUI | Required for GUI (`--headless` works without it) |
| **V4L2 webcam** (`/dev/video*`) | Video input | Required |
| **D-Bus session bus** (`DBUS_SESSION_BUS_ADDRESS`) | MPRIS2 communication | Required |
| **PipeWire utilities** (`wpctl`, `pw-record`) | System volume fallback & mic capture | Recommended (or PulseAudio `pactl` + PortAudio) |
| **PortAudio** (`libportaudio2`) | Fallback mic capture for `sounddevice` | Optional fallback |
| **`xdg-open`** (`xdg-utils`) | Default browser launch & opening extension folder | Recommended |
| **`curl`** | Downloading `hand_landmarker.task` during setup | Setup only |

#### Install System Packages

**Debian / Ubuntu:**
```bash
sudo apt update
sudo apt install -y \
  python3 python3-venv python3-gi gir1.2-gtk-4.0 gir1.2-adw-1 \
  wireplumber pipewire-bin libportaudio2 xdg-utils curl
```

**Fedora:**
```bash
sudo dnf install -y \
  python3 python3-gobject gtk4 libadwaita \
  wireplumber pipewire-utils portaudio xdg-utils curl
```

**Arch Linux:**
```bash
sudo pacman -S --needed \
  python python-gobject gtk4 libadwaita \
  wireplumber pipewire portaudio xdg-utils curl
```

### 2. Python Dependencies (installed in `.venv`)

Defined in `pyproject.toml`:

| Package | Version | Purpose |
| :--- | :--- | :--- |
| `mediapipe` | `>=0.10.14` | Real-time 21-point hand landmark detection (`HandLandmarker` Tasks API) |
| `opencv-python-headless` | `>=4.10.0` | V4L2 camera capture, mirroring, and preview overlay rendering (headless avoids GTK3/Qt conflicts with GTK4) |
| `dbus-next` | `>=0.2.3` | Pure-Python async D-Bus client for direct MPRIS2 control |
| `SpeechRecognition` | `>=3.10.0` | Manual fixed-language speech-to-text for experimental voice search |
| `sounddevice` | `>=0.5.0` | Fallback microphone audio capture when `pw-record` is unavailable |
| `faster-whisper` | `>=1.1.0` | Local offline CTranslate2 INT8 Whisper engine for 8-language auto-detection |
| `pytest` *(dev)* | `>=8.0` | Automated test suite |

### 3. Model Assets
- **MediaPipe Hand Landmarker (`assets/hand_landmarker.task`, ~7.5 MB)**: Downloaded once into `assets/` during installation.
- **Whisper Models (`base` ~145 MB / `small` ~460 MB)**: Downloaded automatically from HuggingFace into `~/.cache/huggingface/` **only** when you enable **Auto-Detect Language (Local Whisper)**.

---

## Installation & Setup

```bash
# 1. Create a virtual environment with access to system GTK4 + Libadwaita (gi)
python3 -m venv --system-site-packages .venv

# 2. Install the project and all Python dependencies (including dev/test tools)
.venv/bin/pip install --upgrade pip
.venv/bin/pip install -e ".[dev]"

# 3. Download the MediaPipe hand landmarker model
mkdir -p assets
curl -fsSL -o assets/hand_landmarker.task \
  https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task
```

---

## Usage

```bash
# Launch the Lavender GTK4 desktop application
.venv/bin/hand-mpris

# List usable V4L2 capture cameras (excludes metadata nodes)
.venv/bin/hand-mpris --list-cameras

# Run headless in the terminal (no GUI window)
.venv/bin/hand-mpris --headless

# Override camera, target MPRIS player, or config path
.venv/bin/hand-mpris --headless --camera /dev/video2 --player chrome --debug
.venv/bin/hand-mpris --config /path/to/custom-config.json
```

### Configuration File
Settings are automatically saved to `~/.config/hand-mpris/config.json`:
- `service_enabled`, `camera_device`, `mirror_video`, `show_preview`
- `swipe_sensitivity`, `volume_sensitivity`, `volume_step_percent`, `pose_responsiveness`, `swipe_cooldown_sec`, `require_open_for_motion`
- `preferred_player`, `fallback_system_volume`
- `experimental_voice_search` *(default `false`)*, `voice_browser`, `voice_language`, `voice_auto_language` *(default `false`)*, `voice_whisper_model` (`"base"` or `"small"`)

---

## Optional Companion Browser Extension (In-Browser Background Tab Control)

By default, the experimental voice search opens YouTube in a managed browser window so the 2-finger close gesture works immediately with zero setup.

To open and close **real tabs inside your existing logged-in Chrome or Firefox window** (keeping your YouTube account, cookies, and other tabs):

- **Chrome / Chromium / Brave / Edge**:
  1. Open `chrome://extensions`
  2. Enable **Developer mode**
  3. Click **Load unpacked** and select the `browser_extension/` folder
  4. *(Optional)* You can toggle **Developer mode** back off after loading on Linux
- **Firefox**:
  1. Open `about:debugging#/runtime/this-firefox`
  2. Click **Load Temporary Add-on…** and select `browser_extension/manifest.json`

Once loaded and Experimental Voice Search is enabled, the **Background Tab Control** row in the Hand MPRIS window will automatically update to **Extension connected**.

---

## Running Tests

```bash
.venv/bin/pytest -v
```

---

## Architecture Diagram

An editable draw.io diagram of the full architecture is available in [`docs/architecture.drawio`](docs/architecture.drawio).

---

## License

This project is licensed under the **MIT License** — see the [LICENSE](LICENSE) file for details.

