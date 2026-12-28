# Hand-MPRIS v2.0 — Performance Comparison & Security Review Report (Phase 7)

**Date:** 2026-12-28  
**Branch:** `feat/v2.0-plugin-architecture` (based on `v1.1.1` @ `a066c85`)  
**Environment:** Linux, Python `3.14.4`, `PySide6`, `QT_QPA_PLATFORM=offscreen`, `pytest 9.2.0`

---

## 1. Automated Verification Summary

| Suite | Count | Result |
| :--- | :---: | :--- |
| Legacy v1.1.1 regression suites (`tests/test_*.py`) | 112 | **112 passed, 0 failed** |
| New v2.0 modular & plugin suites (`tests/plugins/test_*.py`) | 47 | **47 passed, 0 failed** |
| **Total Automated Tests** | **159** | **159 passed, 0 failed** |
| Bytecode compilation (`python -m compileall -q src tests examples`) | — | **Exit code 0** |
| Setuptools package & manifest discovery (`find_packages(where="src")`) | 10 packages, 4 `plugin.json` manifests | **Verified** (`hand_mpris`, `hand_mpris_sdk`, `plugin_runtime`, 3 bundled plugins, example plugin) |

---

## 2. Performance Comparison: Phase 0 Baseline vs. Phase 7

> All numbers below were actually measured on this machine. No benchmark results have been invented or extrapolated.

| Metric | Phase 0 Baseline (`v1.1.1`) | Phase 7 (`v2.0` refactored) | Observation |
| :--- | :---: | :---: | :--- |
| Cold import: `hand_mpris.config` | 45.3 ms | 47.5–58.0 ms | Parity (within run-to-run noise) |
| Cold import: `hand_mpris.gestures` | 589.4 ms | **55.9–72.1 ms** | **~8–10× faster** after removing eager `tracker.py` → `cv2`/`mediapipe` import |
| Cold import: `hand_mpris_sdk` | N/A | **46.5–59.6 ms** | Pure stdlib, zero ML/Qt imports |
| Cold import: `hand_mpris.plugin_runtime` | N/A | **65.6–102.9 ms** | Zero `cv2`/`mediapipe`/`PySide6` imports |
| Idle RSS (`GestureService`, all plugins disabled, no Qt) | 130.7 MB | **130.1 MB** | Parity; zero optional plugin instances allocated |
| Idle RSS (`GestureService` + PySide6 imported, all disabled) | 170.6 MB | 181.8 MB | Includes PySide6 + PluginManager discovery metadata |
| Repeated 5× start/stop RSS delta (mocked camera/tracker) | +0.8 MB (170.6 → 171.4 MB) | **+0.4 MB** (181.9 → 182.3 MB) | Flat RSS preserved via persistent worker & `trim_process_memory()` |
| Headless `HandMprisWindow` RSS | 215.8 MB | 222.3 MB | +6.5 MB for integrated Plugin Manager page & cards |
| `GestureRecognizer.update` (n=2,000 synthetic frames) | 7.16 µs mean (p95 7.75 µs) | 8.30–9.28 µs mean | +1–2 µs (< 0.01% of 33.3 ms 30 FPS frame budget) |
| Vision hook with all plugins disabled (n=2,000) | N/A | **0.23 µs mean** | Zero `VisionFrame` allocation when no plugin is subscribed |
| `VisionPipelineHub` fan-out to 1 active plugin (n=2,000) | N/A | **3.20 µs mean** (p95 4.68 µs) | Low-latency zero-copy landmark delivery |
| `InteractionModeManager.switch_mode` (n=200) | N/A | **2.74 µs mean** | Fast atomic `reset()` + `on_exit()` → `on_enter()` |
| Full `GestureService` mode switch (`mpris ↔ mouse ↔ picture`) | 29.65 ms mean | 24.2–39.6 ms mean | Dominated by intentional `trim_process_memory()` (`gc.collect()` + `malloc_trim(0)`) on plugin disable |

### Measurements Requiring Physical Hardware / Manual Verification
The following cannot be measured in a headless/mocked environment and must be validated manually on target machines before cutting a v2.0 release:
- Physical webcam FPS under Linux V4L2 (`Auto`, `MJPEG`, `YUYV`) and Windows DirectShow (`YUY2`).
- End-to-end MediaPipe `HandLandmarker` frame latency and sustained CPU usage with live webcam input.
- Real-world Whisper `base`/`small` RAM reclamation after toggling Voice Assistant off on physical microphones.
- Physical `evdev.UInput` (Wayland/X11), `xdotool` (X11), and Windows Win32 `SendInput` pointer responsiveness and drag-button release.
- Native Windows 10/11 test suite run, GSMTC/WASAPI verification, and Windows wheel/PyInstaller bundle testing.

---

## 3. Security Architecture & Limitations Review

### Controls Enforced in v2.0
1. **Static Manifest Discovery & Installation:** `plugin.json` is parsed purely as JSON; executable plugin code is **never** imported during discovery, `--list-plugins`, or local `.zip` installation.
2. **Hardened Local Package Installer (`installer.py`):**
   - Rejects `..` path traversal, absolute paths, drive-letter paths, and symlinks inside `.zip` archives or local directories.
   - Enforces archive caps (max `500` files, max `50 MiB` uncompressed).
   - Rejects external packages attempting `"bundled": true` or colliding with bundled/existing plugin IDs.
   - Never runs `pip install`, `setup.py`, or arbitrary install-time scripts.
   - Records SHA-256 package digests and supports `publisher` / `signature` manifest metadata.
3. **Capability-Based API Mediation (`PermissionPolicy` & `ScopedPluginContext`):**
   - Prevents capability escalation beyond manifest declarations.
   - Gates `vision.landmarks.read`, `camera.frames.read` (raw pixels stripped unless explicitly granted & requested), `media.playback.control`, `media.volume.control`, `browser.tabs.control`, `audio.microphone`, `input.pointer.control`, `filesystem.pictures.write`, and `network.access` at host API boundaries.
4. **Core Security Controls Preserved:**
   - Always-on MediaPipe `hand_landmarker.task` SHA-256 verification.
   - Hardened localhost browser bridge (`127.0.0.1:38471`, `Host` DNS-rebinding check, extension-only `Origin` check, 64 KB cap, strict `http(s)` URL validation).
   - Zero telemetry or external data collection.

### Honest Limitations & Outstanding Risks
1. **Not an OS-Level Hostile-Code Sandbox:**
   - In v2.0, both bundled and local third-party plugins execute **in-process** under an explicitly trusted installation model with user confirmation.
   - Python API gating, capability checks, and isolated synthetic module namespaces do **not** prevent malicious Python code from directly invoking OS syscalls or mutating Python memory.
   - **Future Mitigation:** Introduce an OS-enforced sandboxed supervisor (Linux `seccomp-bpf`/namespaces/Flatpak portals, Windows AppContainer/Job Objects) with bounded shared-memory/IPC transport for untrusted third-party plugins.
2. **Cryptographic Signature Verification Not Yet Enforced:**
   - Manifest `publisher`, `signature`, and `manifest_sha256` fields are parsed and stored, but public-key verification against a trusted-publisher keyring is deferred to a future release (out of scope alongside online marketplaces in v2.0).
3. **Python Module Unloading Memory Semantics:**
   - Disabling a plugin revokes all subscriptions, closes hardware handles/threads/models, drops instance references, and triggers `trim_process_memory()`, but CPython does not guarantee complete reclamation of imported C-extension shared objects (`faster-whisper`, `evdev`) until process exit.
4. **Windows CI & Hardware Verification Pending:**
   - All Windows-compatible code paths avoid Linux-only top-level imports, and mocked Windows tests pass on Linux, but native Windows execution has not yet been run in this environment.
