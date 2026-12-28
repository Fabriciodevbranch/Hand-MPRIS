# Hand-MPRIS v2.0 — Target Architecture & Migration Plan

## 1. Architectural Overview

Hand-MPRIS v2.0 separates the application into four clear layers while preserving 100% of core gesture-based media control when all optional plugins are disabled:

```mermaid
flowchart TB
    subgraph Core["Mandatory Core (hand_mpris)"]
        Vision["Shared Vision Pipeline\nCameraCapture + Reusable HandTracker\n(SHA-256 Verified · Persistent Worker)"]
        MediaG["Core Media Gestures\nPlay · Pause · Next · Prev · Volume"]
        MediaCtrl["Cross-Platform Media Controller\nLinux MPRIS2/PipeWire · Win GSMTC/WASAPI"]
        Bridge["Core Browser Bridge Service\n127.0.0.1:38471 · Spotify Web Connect"]
        Config["Versioned Config & Migration\nv1.x -> v2.0 Atomic Persistence"]
        Shell["PySide6 Dashboard Shell\nDynamic Tabs · Plugin Manager · Themes"]
    end

    subgraph Runtime["Plugin Runtime (hand_mpris.plugin_runtime)"]
        Disc["Static Manifest Discovery\n(JSON-only, zero code import)"]
        Reg["Plugin Registry & Dependency Resolver"]
        Mgr["Lifecycle Manager & Fault Isolation"]
        Perm["Capability Enforcer & Scoped Context"]
        VHub["Low-Latency VisionPipelineHub"]
        EBus["Discrete EventBus"]
        Modes["Exclusive InteractionModeManager"]
    end

    subgraph SDK["Public Plugin SDK (hand_mpris_sdk)"]
        Contracts["Protocols & ABCs\nHandMprisPlugin · PluginContext\nInteractionModeHandler · VisionSubscriber"]
        Models["Immutable Models & Capabilities\nVisionFrame · PluginState · Capability"]
    end

    subgraph Plugins["Plugins (Same Public Contracts)"]
        Bundled["Bundled First-Party Plugins\nPicture Capture · Air-Mouse · Voice Assistant"]
        ThirdParty["Third-Party Local Plugins\nExample Telemetry · Community Packages"]
    end

    Vision --> MediaG --> MediaCtrl
    MediaCtrl -.-> Bridge
    Vision --> VHub
    Runtime --> SDK
    Plugins --> SDK
    Bundled --> Perm
    ThirdParty --> Perm
    Perm --> VHub
    Perm --> EBus
    Perm --> Modes
    Perm --> MediaCtrl
    Shell --> Mgr
    Shell --> Modes
```

---

## 2. Evolutionary Directory Layout

Rather than disrupting all existing imports in a single big-bang move, v2.0 adopts an incremental layout under `src/`:

```text
src/
  hand_mpris_sdk/                  # Public, zero-heavy-dependency Plugin SDK (v1.0)
    __init__.py
    capabilities.py                # Capability enum, descriptions, CapabilityDeniedError
    models.py                      # Immutable VisionFrame, PluginState, PluginHealth, Specs
    events.py                      # PluginEvent, standard topics, Subscription
    contracts.py                   # HandMprisPlugin, PluginContext, InteractionModeHandler, Protocols

  hand_mpris/
    plugin_runtime/                # Internal plugin host & lifecycle engine
      __init__.py
      manifest.py                  # Static plugin.json schema, SemVer/API/platform validation
      permissions.py               # Capability grants & boundary enforcement
      dependencies.py              # Dependency constraint parsing & topological cycle detection
      events.py                    # Thread-safe discrete EventBus with fault isolation
      vision_hub.py                # Low-latency VisionPipelineHub (no unbounded queues / zero-copy default)
      modes.py                     # Exclusive InteractionModeManager (core media always available)
      discovery.py                 # Safe static directory scanning (no import, no path traversal)
      loader.py                    # Lazy entrypoint import at activation time only
      registry.py                  # PluginRecord & PluginRegistry (unique IDs, bundled protections)
      context.py                   # ScopedPluginContext + deterministic revoke_all() cleanup
      manager.py                   # PluginManager lifecycle orchestrator & failure recovery
      config_migration.py          # Versioned v2 config schema, v1->v2 lossless migration, atomic writes

    plugins/
      examples/
        gesture_telemetry/         # Phase 1 reference plugin validating all contracts
          plugin.json
          plugin.py
      bundled/                     # Populated incrementally in Phases 2, 3, 4
        # picture_capture/         (Phase 2)
        # air_mouse/               (Phase 3)
        # voice_assistant/         (Phase 4)

    # Existing core modules preserved in place and evolved incrementally
    service.py
    config.py
    camera.py
    tracker.py
    gestures.py
    mpris.py
    windows_media.py
    tab_manager.py
    resources.py
    platform_info.py
    main.py
    ui/
```

**Rationale:** Keeping existing `hand_mpris.*` module paths intact during Phases 1–4 ensures every existing test, CLI entrypoint, and downstream import remains unbroken while new modular boundaries are built and validated step by step. Empty placeholder directories are intentionally avoided until each phase populates them.

---

## 3. Core Architectural Contracts

### 3.1 Dual-Channel Data Flow
1. **High-Frequency Vision Channel (`VisionPipelineHub`):**
   - Exclusively fed by the core persistent vision worker (`GestureService`).
   - Converts `HandFrame` into an immutable `VisionFrame` (tuple of `HandLandmarkData`, handedness, confidence, timestamp, pose hint).
   - **Zero-copy raw frame policy:** `raw_frame` is `None` unless the subscriber explicitly requested `include_raw_frame=True` **and** holds the `camera.frames.read` capability.
   - Direct synchronous dispatch with fault isolation and slow-subscriber telemetry — no unbounded queues.
2. **Discrete Event Channel (`EventBus`):**
   - Used for lifecycle transitions (`plugin.state.changed`), mode switches (`core.mode.changed`), service status, action execution, and plugin-defined events.
   - Thread-safe with isolated exception handling and owner-scoped bulk cleanup.

### 3.2 Plugin Lifecycle State Machine

```mermaid
stateDiagram-v2
    [*] --> INCOMPATIBLE: Static manifest/platform/API check fails
    [*] --> INSTALLED: Discovered (manifest valid, code NOT imported)
    INSTALLED --> ENABLED: enable() (deps & config validated)
    DISABLED --> ENABLED: enable()
    ENABLED --> ACTIVE: activate() (lazy import + initialize + activate)
    ACTIVE --> ENABLED: deactivate() (resources & subscriptions revoked)
    ENABLED --> DISABLED: disable() (shutdown + drop instance)
    ACTIVE --> DISABLED: disable() (deactivate + shutdown + drop instance)
    INSTALLED --> DISABLED: disable()
    ENABLED --> FAILED: initialize()/activate() error (cleanup executed)
    ACTIVE --> FAILED: runtime fault / recovery trigger (cleanup executed)
    FAILED --> DISABLED: disable()
    FAILED --> ENABLED: recover()
```

Key invariants:
- **Discovery never executes plugin code** (`plugin.json` is parsed purely as JSON).
- **Enabled ≠ Active:** An enabled plugin does not consume vision frames or hold hardware handles until activated.
- **Deterministic Cleanup:** `ScopedPluginContext.revoke_all()` automatically unsubscribes all event/vision listeners, unregisters interaction modes/actions/UI contributions, and executes all registered resource cleanup callbacks on `deactivate()`, `disable()`, activation failure, or `shutdown()`.
- **Idempotency:** Repeated `enable()`, `disable()`, `activate()`, `deactivate()`, and `shutdown()` calls are safe no-ops when already in the target state.

### 3.3 Exclusive Interaction Mode Management
- Core Media Mode (`core.media`, alias `"mpris"`) is built-in, always available, and cannot be unregistered or disabled.
- Optional plugins dynamically register exclusive interaction modes via `PluginContext.register_interaction_mode()`.
- Switching modes atomically calls `reset()` and `on_exit()` on the outgoing mode before invoking `on_enter()` on the incoming mode, without restarting the camera or MediaPipe `HandTracker`.
- If a plugin owning the active mode is deactivated, disabled, or fails, `InteractionModeManager` automatically restores `core.media`.
- Background plugins (non-exclusive subscribers) can coexist alongside the active mode without interfering with gesture consumption.

### 3.4 Versioned Configuration Schema (v2.0)

```json
{
  "schema_version": 2,
  "core": {
    "ui_theme": "lavender",
    "service_enabled": false,
    "camera_device": "",
    "active_mode": "core.media",
    "...": "..."
  },
  "plugins": {
    "enabled": {
      "io.handmpris.picture-capture": false,
      "io.handmpris.air-mouse": false,
      "io.handmpris.voice-assistant": false
    },
    "configs": {
      "io.handmpris.picture-capture": { "countdown_sec": 3, "date_format": "dd-MM-yy" },
      "io.handmpris.air-mouse": { "primary_hand": "right", "tracking_mode": "relative" },
      "io.handmpris.voice-assistant": { "auto_language": false, "whisper_model": "base" }
    },
    "grants": {
      "io.handmpris.picture-capture": ["vision.landmarks.read", "camera.frames.read", "filesystem.pictures.write"]
    },
    "installed": {}
  }
}
```

- **Atomic writes:** Write to sibling `.tmp` file, flush + `fsync`, and `os.replace()` into place.
- **Recoverable v1.x migration:** Automatically backs up the original v1 `config.json` to `config.v1.backup.json` before persisting v2, preserving every user preference without loss.

---

## 4. Incremental Migration Plan (Phases 0–7)

| Phase | Objective | Exit Criteria |
| :--- | :--- | :--- |
| **Phase 0** *(Completed)* | Repository assessment, performance baseline, ADRs, target architecture. | Assessment, ADRs, and baseline measurements documented. |
| **Phase 1** *(Completed — Checkpoint)* | Public `hand_mpris_sdk`, `plugin_runtime`, versioned config migration foundation, optional `GestureService` hooks, minimal example plugin (`gesture_telemetry`), comprehensive tests. | All 112 legacy tests + new Phase 1 unit/integration tests pass; example plugin validated end-to-end; core unaffected with plugins disabled. |
| **Phase 2** | Extract **Picture Capture** into `plugins/bundled/picture_capture/`. | Dynamic mode registration, config section, UI tab/card contribution, overlay hook, deterministic cleanup, v1 config migration verified. |
| **Phase 3** | Extract **Air-Mouse** into `plugins/bundled/air_mouse/`. | Linux `uinput`/`xdotool` and Win32 `SendInput` preserved, dual-hand X/Y scroll preserved, held buttons guaranteed released on deactivation/failure. |
| **Phase 4** | Extract shared Browser Bridge service; migrate **Voice Assistant** into `plugins/bundled/voice_assistant/`. | Core Spotify Web Connect fallback works with Voice Assistant disabled; Whisper/mic lazy-loaded & released on disable; voice playback commands use `MediaControlService`. |
| **Phase 5** | Implement **Plugin Manager UI** and dynamic UI contribution host in `HandMprisWindow`. | Enable/disable, install/update/remove local third-party packages, compatibility/permission display, error recovery, zero sidebar/settings clutter from disabled plugins. |
| **Phase 6** | Stabilize & publish `hand_mpris_sdk` v1.0, developer documentation, packaging guide, and standalone third-party plugin example. | Developer guide and standalone example plugin tested end-to-end. |
| **Phase 7** | Stabilization, cross-platform validation, performance comparison vs. Phase 0 baseline, security boundary audit, release notes. | Full regression pass, zero material performance regression, documented security limitations and hardware test checklist. |
