# Hand-MPRIS v2.0 — Plugin Developer Guide

This guide documents the public **Hand-MPRIS Plugin SDK (`hand_mpris_sdk` v1.0)**,
manifest schema, lifecycle guarantees, capability model, UI contribution rules,
and local packaging workflow for both bundled and third-party plugins.

---

## 1. Public SDK Overview (`hand_mpris_sdk`)

Import **only** from `hand_mpris_sdk` (and Python standard library or your own
domain dependencies). Never import private `hand_mpris.*` internals.

```python
from hand_mpris_sdk import (
    ActionFeedback,
    ActionSpec,
    Capability,
    ConfigValidationResult,
    HandMprisPlugin,
    HealthStatus,
    InteractionModeHandler,
    InteractionModeSpec,
    ModeFrameResult,
    OverlayRenderContext,
    PluginContext,
    PluginEvent,
    PluginHealth,
    PluginMetadata,
    SDK_API_VERSION,
    UIContributionSpec,
    VisionFrame,
    compute_palm_metrics,
    classify_basic_hand_pose,
)
```

`hand_mpris_sdk` has **zero third-party runtime dependencies**, allowing fast
isolated unit testing without OpenCV, MediaPipe, or Qt.

---

## 2. Static Manifest Schema (`plugin.json`)

Every plugin directory must contain a `plugin.json` file at its root. Hand-MPRIS
reads `plugin.json` statically as pure JSON and **never executes plugin Python
code during discovery or installation**.

```json
{
  "schema_version": 1,
  "id": "com.example.wave-counter",
  "name": "Wave Counter",
  "version": "1.0.0",
  "api_version": "1.0",
  "description": "Counts horizontal hand waves using Hand-MPRIS SDK v1.0.",
  "author": "Your Name",
  "entrypoint": "wave_counter.plugin:WaveCounterPlugin",
  "platforms": ["linux", "windows"],
  "capabilities": ["vision.landmarks.read"],
  "dependencies": [],
  "bundled": false,
  "license": "MIT",
  "publisher": "com.example"
}
```

### Validation Rules
- **`id`**: Globally unique lowercase reverse-DNS identifier (`^[a-z0-9]+(\.[a-z0-9][a-z0-9_-]*)+$`).
- **`version`**: Strict Semantic Version (`MAJOR.MINOR.PATCH[-prerelease]`).
- **`api_version`**: `MAJOR.MINOR` (currently `"1.0"`). Major version must match host; minor must be `<=` host minor.
- **`entrypoint`**: `module.path:ClassName` pointing to a `HandMprisPlugin` subclass inside the plugin directory.
- **`platforms`**: Non-empty subset of `["linux", "windows", "macos"]`.
- **`capabilities`**: Subset of the 10 standard `Capability` identifiers.
- **`dependencies`**: Optional list of `plugin.id` or SemVer constraints (e.g., `"com.example.base>=1.0.0,<2.0.0"`).
- **`bundled`**: Must be `false` for third-party plugins.

---

## 3. Capabilities (Least Privilege)

| Capability | Purpose |
| :--- | :--- |
| `vision.landmarks.read` | Receive immutable 21-point `VisionFrame` hand landmarks (no raw camera pixels). |
| `camera.frames.read` | Request raw BGR webcam frames (`frame.raw_frame`) when explicitly needed. |
| `audio.microphone` | Open the system microphone. |
| `media.playback.control` | Invoke core `play()`, `pause()`, `next_track()`, `previous_track()`. |
| `media.volume.control` | Invoke core `adjust_volume(delta_percent)`. |
| `input.pointer.control` | Emit OS virtual pointer events. |
| `input.keyboard.control` | Emit OS virtual keyboard events. |
| `filesystem.pictures.write` | Write image captures to the user's Pictures folder. |
| `browser.tabs.control` | Open URLs and close app-tracked tabs via the core localhost browser bridge. |
| `network.access` | Perform outbound network requests. |

Attempting an undeclared or ungranted host operation raises `CapabilityDeniedError`.

---

## 4. Plugin Lifecycle & Deterministic Cleanup

States: `INSTALLED` → `ENABLED` → `ACTIVE` → `ENABLED` / `DISABLED` (plus `FAILED` and `INCOMPATIBLE`).

1. **`validate_config(config)`**: Validate and normalize plugin settings before activation or on live updates.
2. **`initialize(context)`**: Store `PluginContext` and apply configuration. Do **not** allocate hardware handles or background threads here.
3. **`activate()`**: Acquire resources (`context.acquire_resource(key, cleanup)`), subscribe to vision/events, and register modes/actions/UI contributions.
4. **`deactivate()`**: Release active handles, cancel timers/threads, and reset state machines. The runtime also calls `ScopedPluginContext.revoke_all()` automatically on deactivation, activation failure, or shutdown.
5. **`shutdown()`**: Final teardown prior to dropping the plugin instance.
6. **`health()`**: Return an immutable `PluginHealth` report.

All lifecycle methods must be **idempotent**.

---

## 5. Shared Vision Pipeline & Interaction Modes

- **Never instantiate `cv2.VideoCapture` or `MediaPipe HandLandmarker` inside a plugin.**
- Subscribe to passive frames via `context.subscribe_vision(handler, include_raw_frame=False)`.
- Register an exclusive gesture mode via `context.register_interaction_mode(handler)`:
  - `on_enter()`: Reset state machines.
  - `on_vision_frame(frame: VisionFrame) -> ModeFrameResult`: Process each frame and return pose/status/snapshot/actions.
  - `on_exit()` / `reset()`: **Must** release any held OS input states (such as held mouse buttons) and cancel pending timers.

---

## 6. UI Contributions & Qt Main-Thread Rules

Register declarative UI items with `context.register_ui_contribution(UIContributionSpec(...))`:
- Supported slots: `"sidebar_tab"`, `"dashboard_card"`, `"settings_section"`, `"overlay_renderer"`.
- `HandMprisWindow` invokes `spec.factory(parent)` strictly on the **Qt main thread** when mounting widgets and destroys (`deleteLater()`) them immediately when the plugin is deactivated or disabled.
- Never manipulate Qt widgets directly from `on_vision_frame` or background worker threads; publish discrete events or `ActionFeedback` instead.

---

## 7. Packaging & Security Limitations

Package your plugin directory as a standard `.zip` archive containing `plugin.json` at the root or inside a single top-level folder (see `examples/third_party_plugin/`).

- Archives are extracted safely with path-traversal, symlink, file-count (`500`), and size (`50 MiB`) guards.
- Hand-MPRIS **never** executes `pip install` or installation-time scripts automatically.
- **Trust Boundary:** In Hand-MPRIS v2.0, local third-party plugins execute in-process under an explicitly trusted installation model. Python API capability gating governs access to host contracts but does **not** constitute an OS-enforced sandbox against malicious native Python code.
