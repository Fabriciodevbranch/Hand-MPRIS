# Hand MPRIS

Control Linux **MPRIS2** media players (Chrome/Chromium, Spotify, YouTube Music, Firefox, VLC, MPV, etc.) using real-time webcam hand gestures, wrapped in a **Lavender-themed GTK4 + Libadwaita** desktop application with a multilingual **Voice Assistant**, **Spotify Web Connect** fallback, and opt-in **v0.3.0 Experimental Modes** (**Mouse Control Mode**, **Picture Capture Mode**, and **Circular Index-Finger Volume**).

---

## Capabilities

### Core Media Control (MPRIS Mode)
- **Play & Pause via Hand Pose**: Close an open hand to pause; open a closed fist to play.
- **Track Navigation**: Anchor-based horizontal open-hand slides to skip to the next or previous track, with turnaround wind-up detection and configurable return-bounce cooldown.
- **Continuous Stepwise Volume Control**: Smoothly raise or lower volume in configurable percentage steps as you move an open hand up or down, guarded at the bottom 15% of the frame so lowering your hand out of view does not drop volume.
- **Direct D-Bus MPRIS2 + Consistent PipeWire Fallback**: Sends direct `dbus-next` messages without relying on XML introspection (compatible with Chromium/Chrome/Electron players). Probes and caches per-player MPRIS `Volume` writability so players that ignore volume writes (e.g., Chrome reporting a static `1.0`) consistently route both Volume Up and Volume Down to **PipeWire (`wpctl`)** or **PulseAudio (`pactl`)**.
- **Spotify Web Connect Fallback**: When Spotify Web (`open.spotify.com`) streams to another device via Spotify Connect and Chrome/Firefox unregisters its D-Bus MPRIS2 player, the companion MV3 extension automatically detects the Spotify Web tab (`Spotify Web (Connect)` in the UI) and controls Play, Pause, Next, and Previous directly via on-demand tab scripting.

### Voice Assistant & FILO Targeted Tab Control
Graduated from Experimental into its own established **Voice Assistant** section in v0.3.0:
- **One-Finger Voice Assistant**: Raise **1 finger upright** (other 3 fingers curled) to open the microphone via PipeWire (`pw-record`, with `sounddevice` fallback); close that finger to transcribe and execute natural multilingual commands without any LLM:
  - **Music (YouTube Music default via `ytmusicapi`)**: *"play The Killers"* / *"tocar Legião Urbana"* resolves artist queries to their official auto-playing playlist/radio mix (`music.youtube.com/watch?v=...&list=...`), and specific songs/playlists directly. Say *"on/no Spotify"* for Spotify Web.
  - **YouTube Video**: Explicit overrides (*"play The Killers Mr Brightside at YouTube"*, *"tocar ... no YouTube"*) or video verbs/cues (`watch`, `assistir`, `tutorial`, `podcast`, `trailer`, `video`) open the best-matching `youtube.com/watch?v=...` video.
  - **Uniform Website Opening**: *"open G1"*, *"open R7"*, *"abrir UOL"*, *"open Arch Wiki"*, or direct domains (`reddit.com`) resolve uniformly via direct domain check → optional user `voice_site_shortcuts` → public **Wikidata Official Website (`P856`) API** (no hardcoded site special cases, with in-memory caching and HTTPS preference).
  - **Web Search**: *"search Python GTK4"* / *"pesquisar receita"* opens **Google** (default) or **DuckDuckGo** (selectable in UI).
  - **Direct Voice MPRIS Control**: Solo spoken commands (*"pause" / "pausar"*, *"resume" / "continuar"*, *"next" / "próxima"*, *"previous" / "anterior"*, *"volume up / down"*) control MPRIS (and Spotify Web Connect fallback) directly without opening a tab.
- **Auto-Detect Language Mode (Local Offline Whisper — No LLM)**: Powered by `faster-whisper` (`ctranslate2` INT8 on CPU) with selectable **`base`** (~145 MB, ~0.5s CPU) and **`small`** (~460 MB, higher accuracy) models. Automatically identifies speech strictly within **Portuguese (`pt`), English (`en`), Spanish (`es`), German (`de`), French (`fr`), Japanese (`ja`), Chinese (`zh`), and Russian (`ru`)** without stopping or restarting the service. When disabled, falls back to your selected **Speech Language (Manual)**.
- **Two-Finger FILO Tab Stack**: Raise **2 fingers** to close **only** tabs/windows opened by Hand MPRIS in **First-In, Last-Out (FILO)** order — even if you switched to another tab — skipping manually closed tabs and never touching tabs you opened yourself. Works out of the box in Managed Window mode, or inside your main Chrome/Firefox window via the bundled MV3 extension (`browser_extension/` with per-instance `X-Instance-ID` tracking).

### Lavender GTK4 + Libadwaita Desktop Interface
- **Dynamic Mode-Aware UI**: Automatically transforms the header bar, hero telemetry chips, settings panels, camera HUD overlays, and gesture guide whenever you switch between **MPRIS Mode**, **Mouse Control Mode**, and **Picture Capture Mode**, with a one-click **Return to MPRIS** pill banner inside the hero card.
- **Master Service Switch**: Enable or disable tracking at any time; disabling immediately releases `/dev/video*` (turning off the camera LED) and closes any virtual mouse device.
- **Multi-Camera Selector**: Pure-Python V4L2 `VIDIOC_QUERYCAP` probing lists usable capture streams (filtering out metadata nodes) with a refresh button and live hot-switching.
- **Live Sensitivity Tuning**: Real-time sliders persisted to `~/.config/hand-mpris/config.json`.
- **Collapsible Live Camera Preview**: Embedded `Gtk.Picture` rendering via a single latest-frame slot (`GLib.idle_add`) with mode-specific Lavender overlays (hand skeleton, motion trail, circular volume dial, pinch click rings, or hands-free countdown ring & shutter flash).
- **Custom App Icon & About Dialog**: Bundled Lavender icon (`assets/icon.png` + `hicolor` sizes), desktop launcher entry (`assets/io.github.handmpris.Controller.desktop`), and a Libadwaita `Adw.AboutDialog` with Credits, separate Third-Party Legal licenses, and copyable Debug Info.
- **Headless & CLI Mode**: Full CLI support (`--headless`, `--mode mpris|mouse|picture`, `--camera`, `--player`, `--list-cameras`).

### Experimental Features (v0.3.0 — Disabled by Default)
All new v0.3.0 capabilities live under **Experimental Features** and are opt-in:
- **Mouse Control Mode**:
  - Switches the entire application into a hands-free virtual mouse controller with a tailored Mouse Control UI.
  - Tracks a pinch-stable upper-palm anchor with velocity-adaptive smoothing so clicking does not nudge the cursor off target buttons.
  - **Pointer Tracking Style**: switchable between **Relative (Trackpad)** *(default — smooth across multi-monitor setups)* and **Absolute (Screen Map)** *(maps an adjustable active frame margin directly to screen corners)*.
  - **Pinch Circle Clicks**: Form a circle with **Thumb + Index** for **Left Click** (hold to drag, release to drop — configurable), or **Thumb + Middle** for **Right Click**.
  - **Native Wayland & X11 Backend**: Uses Linux kernel `evdev.UInput` with sub-pixel fractional accumulation and safe button release on dropout/exit, falling back automatically to `xdotool` on X11 when `/dev/uinput` is unavailable.
- **Picture Capture Mode**:
  - Turns Hand MPRIS into a hands-free photo shutter with a tailored Picture Capture UI.
  - Transitioning from **Open → Closed hand** triggers an adjustable countdown timer (`1s`–`15s`, default `3s`) with a centered Lavender countdown ring on the live preview; the timer continues even after you lower your hand to strike a pose, then flashes and saves the clean un-annotated frame.
  - **Automatic XDG Pictures Organization**: Saves into your localized Pictures folder (`xdg-user-dir PICTURES`, e.g., `~/Pictures` or `~/Imagens`) under `hand_mpris_<date>/hand_mpris_<date>_<HH-MM-SS>.jpg`, with a configurable **Date Format** (`dd-MM-yy` by default; supports `dd`, `MM`, `yyyy`, `yy`) and live output path preview.
- **Circular Index-Finger Volume (MPRIS Mode)**:
  - Additive alternative to open-hand Up/Down volume in MPRIS mode.
  - Point your index finger toward the screen and draw circles: **Clockwise** raises volume (`+step%`), **Counterclockwise** lowers volume (`-step%`).
  - Smart separation preserves **One-Finger Voice Assistant** when holding one finger upright and still, while pointing toward the screen or circling controls volume without triggering the mic.

---

## Gesture Reference

### MPRIS Mode (Default)
| Gesture | Requirement | Action |
| :--- | :--- | :--- |
| **Open hand → Close fist** | Confirmed `OPEN → CLOSED` within `1.0s` | MPRIS `Pause()` *(or Spotify Web Connect)* |
| **Closed fist → Open hand** | Confirmed `CLOSED → OPEN` within `1.0s` | MPRIS `Play()` *(or Spotify Web Connect)* |
| **Slide Left** | Open hand, horizontal anchor displacement > threshold | MPRIS `Next()` *(with cooldown)* |
| **Slide Right** | Open hand, horizontal anchor displacement > threshold | MPRIS `Previous()` *(with cooldown)* |
| **Move Up / Down** | Open hand *(when Circular Volume is OFF)* | Volume `+step%` / `-step%` *(bottom-edge guarded)* |
| **Point Index & Circle CW / CCW** *(Exp.)* | Circular Index-Finger Volume enabled | Volume `+step%` (CW) / `-step%` (CCW) |
| **1 Finger Upright** | Voice Assistant enabled *(held still)* | Open PipeWire mic & start recording |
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

The application runs as a decoupled multi-thread pipeline so vision inference, OS input/photo dispatch, D-Bus I/O, speech transcription, and the GTK4 UI never block each other, while all gesture, mouse, picture, intent, resolver, MPRIS, and tab-stack modules stay unit-testable offline.

```mermaid
flowchart LR
    subgraph UI["GTK4 + Libadwaita Main Thread"]
        Win["HandMprisWindow\n(Dynamic MPRIS / Mouse / Picture UI)"]
        Prev["Gtk.Picture Preview\n(Mode-Aware Lavender HUD)"]
        Cfg["AppConfig\n(~/.config/hand-mpris/config.json)"]
    end

    subgraph Vision["Vision & Multi-Mode Worker Thread"]
        Cam["CameraCapture\n(OpenCV Headless + V4L2 ioctl)"]
        Track["HandTracker\n(MediaPipe HandLandmarker)"]
        Router["GestureService\n(app_mode Router)"]
        FSM["GestureRecognizer\n(MPRIS + Circular Vol)"]
        MouseT["MouseGestureTracker\n(Smooth Anchor + Pinch Circles)"]
        PicT["PictureCaptureController\n(Open->Close Countdown)"]
        Cam --> Track --> Router
        Router --> FSM
        Router --> MouseT
        Router --> PicT
    end

    subgraph Media["Media Control Thread (asyncio)"]
        MPRIS["MprisController\n(Direct dbus-next Messages)"]
        SysVol["SystemVolumeController\n(Volume Probe -> wpctl / pactl)"]
        MPRIS -.->|"if volume read-only"| SysVol
    end

    subgraph ExpOut["Experimental Outputs"]
        MouseOut["MouseInputController\n(evdev.UInput / xdotool)"]
        PicOut["save_picture()\n(XDG Pictures/hand_mpris_date/)"]
    end

    subgraph Voice["Voice Assistant & Tab Bridge Threads"]
        Mic["MicrophoneRecorder\n(pw-record / sounddevice)"]
        STT["Manual SpeechRecognition\nor WhisperAutoSTT (8-Lang INT8)"]
        Intent["voice_intents.py\n(Multilingual Intent Parser)"]
        Res["resolvers.py\n(ytmusicapi · YouTube · Wikidata P856 · Google)"]
        Tab["ManagedTabManager\n(FILO Stack · HTTP Bridge :38471 · Managed Fallback)"]
        Mic --> STT --> Intent --> Res --> Tab
    end

    Win -->|"Start / Stop / Live Config & Mode"| Router
    Router -->|"GLib.idle_add"| Prev
    FSM -->|"Play/Pause/Next/Prev/Vol"| Media
    MouseT --> MouseOut
    PicT -->|"Raw Clean BGR Frame"| PicOut
    Intent -.->|"Solo Voice MPRIS"| Media
    FSM -->|"1-Finger Voice / 2-Finger FILO Close"| Voice
    Media -.->|"Spotify Web Connect\n(if no D-Bus player)"| Tab
    Tab <-->|"Long-Poll / Ack\n(127.0.0.1:38471 · X-Instance-ID)"| Ext["browser_extension/ (MV3)\nFILO Tabs & open.spotify.com Scripting"]
```

### Threading & Concurrency Model
1. **GTK4 Main Thread (`ui/app.py`, `ui/window.py`)**: Renders the mode-aware Lavender UI, manages live settings, polls MPRIS players + extension/Whisper status every 3s, and paints camera frames from a single lock-protected latest-frame slot via `GLib.idle_add`.
2. **Vision & Multi-Mode Worker (`service.py`)**: Captures frames (`CameraCapture`), runs MediaPipe `HandLandmarker` in `VIDEO` mode (`HandTracker`), and routes each `HandFrame` according to `app_mode`:
   - `mpris`: `GestureRecognizer` (pose transitions, anchor slides, stepwise or circular index-finger volume, voice triggers).
   - `mouse`: `MouseGestureTracker` → `MouseInputController` (`evdev.UInput` / `xdotool`).
   - `picture`: `PictureCaptureController` → `save_picture()` (clean raw JPEG into XDG Pictures).
3. **D-Bus Asyncio Thread (`mpris.py`)**: Runs a dedicated `asyncio` event loop for `dbus-next` using direct D-Bus `Message` calls without XML introspection.
4. **Voice, Resolver & Tab Bridge Threads (`voice_search.py`, `whisper_stt.py`, `voice_intents.py`, `resolvers.py`, `tab_manager.py`)**:
   - Captures 16 kHz mono 16-bit PCM on a reader thread and releases the mic immediately when the finger closes.
   - Runs transcription (`faster-whisper` INT8 or `SpeechRecognition`), intent parsing, and target resolution asynchronously without stalling video tracking.
   - `BrowserTabBridge` hosts a localhost-only HTTP long-poll server (`127.0.0.1:38471`) with per-instance `X-Instance-ID` tracking for both the authoritative Python FILO `tabId` stack and on-demand `open.spotify.com` Connect playback control.

### Project Structure

```text
controling/
├── LICENSE                          # MIT License
├── pyproject.toml                   # Package metadata, CLI entry point, and Python dependencies
├── README.md
├── docs/
│   └── architecture.drawio          # Editable draw.io system architecture diagram (v0.3.0)
├── assets/
│   ├── lavender.css                 # Custom GTK4 + Libadwaita Lavender stylesheet
│   ├── icon.png                     # 512x512 transparent Lavender app icon
│   ├── icons/hicolor/*/apps/        # 48, 64, 128, 256px GTK hicolor app icons
│   ├── io.github.handmpris.Controller.desktop  # Freedesktop application launcher entry
│   └── hand_landmarker.task         # MediaPipe 21-landmark model (downloaded during setup)
├── browser_extension/
│   ├── manifest.json                # Manifest V3 companion extension (Chrome, Chromium, Brave, Firefox)
│   └── background.js                # FILO tab stack, X-Instance-ID, and open.spotify.com scripting control
├── src/
│   └── hand_mpris/
│       ├── __init__.py              # Package version (__version__ = "0.3.0")
│       ├── main.py                  # CLI & GUI entry point (--headless, --mode, --camera, --player, --list-cameras)
│       ├── config.py                # Typed AppConfig dataclass, sensitivity math, and JSON persistence
│       ├── camera.py                # V4L2 VIDIOC_QUERYCAP multi-camera discovery & OpenCV capture
│       ├── tracker.py               # MediaPipe Tasks HandLandmarker wrapper -> HandFrame
│       ├── gestures.py              # Scale-invariant MPRIS FSM + experimental Circular Index-Finger Volume
│       ├── mouse_gestures.py        # Pure-Python Mouse Mode tracker (smooth anchor, Relative/Absolute, pinch circles)
│       ├── mouse_controller.py      # OS virtual mouse backend (evdev.UInput on Wayland/X11 + xdotool fallback)
│       ├── picture_mode.py          # Hands-free countdown shutter, date-format engine, XDG Pictures JPEG writer
│       ├── mpris.py                 # Direct D-Bus MPRIS2 client + volume writability probe + wpctl/pactl
│       ├── voice_intents.py         # Multilingual intent parser (Music, Video, Site, Search, Voice MPRIS)
│       ├── resolvers.py             # YouTube Music (ytmusicapi), YouTube, Spotify Web, Wikidata P856, Search
│       ├── voice_search.py          # PipeWire/sounddevice recorder & VoiceSearchController pipeline
│       ├── whisper_stt.py           # Local faster-whisper INT8 loader & 8-language constrained LID
│       ├── tab_manager.py           # Localhost HTTP bridge (FILO stack + Spotify media) & managed fallback
│       ├── service.py               # Multi-mode lifecycle coordinator (MPRIS, Mouse, Picture, hot camera switch)
│       └── ui/
│           ├── app.py               # Adw.Application bootstrap, hicolor icon registration & Lavender CSS
│           ├── window.py            # Dynamic mode-aware GTK4 window (MPRIS, Voice, Mouse, Picture, Experimental, About)
│           └── overlay.py           # Lavender HUD renderer (skeleton, circular dial, pinch rings, countdown & flash)
└── tests/
    ├── test_browser_extension.py    # MV3 background.js logic & Spotify control verification
    ├── test_circular_volume.py      # Circular index-finger CW/CCW volume & Voice Assistant coexistence
    ├── test_config.py               # Config persistence, v0.3.0 defaults, clamping, and sensitivity scaling
    ├── test_gestures.py             # Synthetic 21-landmark tests for MPRIS & Voice gestures + guards
    ├── test_mouse_mode.py           # Mouse Relative/Absolute tracking, pinch clicks, dropout release, uinput mock
    ├── test_mpris.py                # Player priority, Chrome static-volume probe, PipeWire fallback
    ├── test_picture_mode.py         # Date formatting, XDG path building, JPEG saving, hands-free countdown
    ├── test_resolvers.py            # YouTube Music playlists/songs, uniform Wikidata P856, Google/DDG
    ├── test_tab_manager.py          # Loopback HTTP bridge, FILO stack, Spotify Connect fallback, managed fallback
    ├── test_voice_intents.py        # Multilingual intent parsing (Music, Video, Websites, Search, Voice MPRIS)
    ├── test_voice_search.py         # Browser discovery, YouTube HTML/JSON parser, voice pipeline
    └── test_whisper_stt.py          # 8-language restriction, PCM normalization, constrained Whisper decode
```

---

## Dependencies

### 1. System / OS Dependencies (Linux)
Because GTK4 and Libadwaita bindings (`gi`) are provided by your Linux distribution, create the virtual environment with `--system-site-packages`.

| Component | Purpose | Required? |
| :--- | :--- | :--- |
| **Python 3.11+** (`python3`, `python3-venv`) | Runtime & virtual environment | Required |
| **GTK 4 + Libadwaita 1 + PyGObject** (`python3-gi`, `gir1.2-gtk-4.0`, `gir1.2-adw-1`) | Lavender desktop GUI | Required for GUI (`--headless` works without it) |
| **V4L2 webcam** (`/dev/video*`) | Video input | Required |
| **D-Bus session bus** (`DBUS_SESSION_BUS_ADDRESS`) | MPRIS2 communication | Required |
| **PipeWire utilities** (`wpctl`, `pw-record`) | System volume fallback & mic capture | Recommended (or PulseAudio `pactl` + PortAudio) |
| **PortAudio** (`libportaudio2`) | Fallback mic capture for `sounddevice` | Optional fallback |
| **`/dev/uinput` write access** *(or `xdotool` on X11)* | Virtual pointer & clicks for Experimental Mouse Mode | Optional (Mouse Mode only) |
| **`xdg-utils` & `xdg-user-dirs`** (`xdg-open`, `xdg-user-dir`) | Default browser launch, Pictures folder resolution & folder shortcuts | Recommended |
| **`curl`** | Downloading `hand_landmarker.task` during setup | Setup only |

#### Install System Packages

**Debian / Ubuntu:**
```bash
sudo apt update
sudo apt install -y \
  python3 python3-venv python3-gi gir1.2-gtk-4.0 gir1.2-adw-1 \
  wireplumber pipewire-bin libportaudio2 xdg-utils xdg-user-dirs curl
```

**Fedora:**
```bash
sudo dnf install -y \
  python3 python3-gobject gtk4 libadwaita \
  wireplumber pipewire-utils portaudio xdg-utils xdg-user-dirs curl
```

**Arch Linux:**
```bash
sudo pacman -S --needed \
  python python-gobject gtk4 libadwaita \
  wireplumber pipewire portaudio xdg-utils xdg-user-dirs curl
```

*(Note for **Mouse Control Mode**: most modern desktops grant your active user ACL write access to `/dev/uinput`. If your distro does not, grant access via a udev rule or `input` group so `evdev.UInput` can create the virtual mouse.)*

### 2. Python Dependencies (installed in `.venv`)

Defined in `pyproject.toml`:

| Package | Version | Purpose |
| :--- | :--- | :--- |
| `mediapipe` | `>=0.10.14` | Real-time 21-point hand landmark detection (`HandLandmarker` Tasks API) |
| `opencv-python-headless` | `>=4.10.0` | V4L2 camera capture, mirroring, JPEG photo saving, and HUD overlay rendering (headless avoids GTK3/Qt conflicts with GTK4) |
| `dbus-next` | `>=0.2.3` | Pure-Python async D-Bus client for direct MPRIS2 control |
| `evdev` | `>=1.7.0` | Linux kernel `uinput` virtual mouse backend for Experimental Mouse Control Mode (Wayland & X11) |
| `SpeechRecognition` | `>=3.10.0` | Manual fixed-language speech-to-text for the Voice Assistant |
| `sounddevice` | `>=0.5.0` | Fallback microphone audio capture when `pw-record` is unavailable |
| `faster-whisper` | `>=1.1.0` | Local offline CTranslate2 INT8 Whisper engine for 8-language auto-detection |
| `ytmusicapi` | `>=1.10.0` | Unauthenticated YouTube Music search for artist playlists/radio mixes, songs, and albums |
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

# Launch directly into an experimental mode (mpris | mouse | picture)
.venv/bin/hand-mpris --mode mouse
.venv/bin/hand-mpris --mode picture

# List usable V4L2 capture cameras (excludes metadata nodes)
.venv/bin/hand-mpris --list-cameras

# Run headless in the terminal (no GUI window)
.venv/bin/hand-mpris --headless

# Override camera, target MPRIS player, mode, or config path
.venv/bin/hand-mpris --headless --camera /dev/video2 --player chrome --debug
.venv/bin/hand-mpris --config /path/to/custom-config.json
```

### Configuration File
Settings are automatically saved to `~/.config/hand-mpris/config.json`:
- **Service, Mode & Camera**: `app_mode` (`"mpris"`, `"mouse"`, `"picture"`), `service_enabled`, `camera_device`, `mirror_video`, `show_preview`, `frame_width`, `frame_height`, `target_fps`
- **MPRIS Sensitivity & Guards**: `swipe_sensitivity`, `volume_sensitivity`, `volume_step_percent`, `pose_responsiveness`, `swipe_cooldown_sec`, `entry_grace_sec`, `open_close_window_sec`, `bottom_edge_guard`, `require_open_for_motion`, `preferred_player`, `fallback_system_volume`
- **Voice Assistant**: `experimental_voice_search` *(preserved config key, default `false`)*, `voice_browser`, `voice_language`, `voice_auto_language` *(default `false`)*, `voice_whisper_model` (`"base"` or `"small"`), `voice_default_music_service` (`"ytmusic"` or `"youtube"`), `voice_search_engine` (`"google"` or `"duckduckgo"`), `voice_site_shortcuts` *(optional custom alias dictionary)*
- **Experimental Circular Volume**: `experimental_circular_volume` *(default `false`)*
- **Experimental Mouse Mode**: `mouse_tracking_mode` (`"relative"` or `"absolute"`), `mouse_sensitivity`, `mouse_smoothing`, `mouse_pinch_sensitivity`, `mouse_active_margin`, `mouse_drag_enabled`
- **Experimental Picture Mode**: `picture_countdown_sec` (`1`–`15`, default `3`), `picture_date_format` *(default `"dd-MM-yy"`)*

---

## Companion Browser Extension (FILO Background Tabs & Spotify Web Connect)

Loading the bundled Manifest V3 extension unlocks two capabilities inside your existing logged-in Chrome or Firefox window:
1. **FILO Background Tab Control**: Opens voice-command results as real browser tabs and closes **only** app-opened tabs in FILO order on a 2-finger gesture (never touching your own tabs).
2. **Spotify Web Connect Fallback**: Automatically controls `open.spotify.com` (Play, Pause, Next, Previous) even when Spotify Connect streams to another device and the browser unregisters D-Bus MPRIS2.

### Load the Extension
- **Chrome / Chromium / Brave / Edge**:
  1. Open `chrome://extensions`
  2. Enable **Developer mode**
  3. Click **Load unpacked** and select the `browser_extension/` folder
  4. *(Optional)* You can toggle **Developer mode** back off after loading on Linux
- **Firefox**:
  1. Open `about:debugging#/runtime/this-firefox`
  2. Click **Load Temporary Add-on…** and select `browser_extension/manifest.json`

Once loaded, the **Background Tab Control** row in Hand MPRIS confirms the connected extension version (`Extension v0.3.0 connected — FILO tab stack & Spotify Web Connect ready`).

---

## Running Tests

```bash
.venv/bin/pytest -v
```

---

## Architecture Diagram

An editable draw.io diagram of the full v0.3.0 architecture is available in [`docs/architecture.drawio`](docs/architecture.drawio).

---

## License

This project is licensed under the **MIT License** — see the [LICENSE](LICENSE) file for details.
