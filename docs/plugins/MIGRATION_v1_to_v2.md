# Migrating from Hand-MPRIS v1.1.x to v2.0

## What Stays Identical

- **Core Gesture Media Control** remains mandatory, always available, and fully functional with every optional plugin disabled (Play/Pause, Next/Previous, Volume Up/Down, Circular Volume, Linux MPRIS2/PipeWire, Windows GSMTC/WASAPI, camera format negotiation, persistent vision worker, and SHA-256 MediaPipe model verification).
- **Spotify Web Connect Fallback** continues working via the core localhost browser bridge (`127.0.0.1:38471`) even when the Voice Assistant plugin is disabled.
- **Visual Identity & Themes**: All 5 themes (Lavender, Soft Pink & White, Cozy Blue, Olive & Soft Purple, Twilight Dark) and dashboard layouts are preserved.
- **CLI Options**: `--headless`, `--camera`, `--player`, `--mode`, `--config`, `--list-cameras`, and `--debug` remain compatible. New in v2.0: `--list-plugins` and support for plugin mode IDs in `--mode`.

## What Changed in v2.0

1. **Bundled Optional Plugins:**
   - **Picture Capture** (`io.handmpris.picture-capture`), **Air-Mouse** (`io.handmpris.air-mouse`), and **Voice Assistant** (`io.handmpris.voice-assistant`) now run on top of the public `hand_mpris_sdk` v1.0 plugin API.
   - All three are bundled with Hand-MPRIS and can be enabled or disabled live in the new **Plugins** sidebar tab (they cannot be physically uninstalled in v2.0).
   - Disabling a plugin releases its controllers, timers, microphone/Whisper models, event/vision subscriptions, and hides its sidebar tab.
2. **Third-Party Local Plugins:**
   - Install, update, inspect, recover, or remove trusted local `.zip` plugins from the **Plugins** tab without modifying Hand-MPRIS source code.
3. **Configuration Schema & Atomic Writes:**
   - `AppConfig.save()` now performs crash-safe atomic writes (`tempfile` + `fsync` + `os.replace`).
   - Existing v1.x `config.json` files continue loading seamlessly. When migrating to `VersionedConfig` v2 (`schema_version: 2`), Hand-MPRIS automatically backs up your v1 settings to `config.v1.backup.json` and preserves all camera, theme, sensitivity, media, mouse, picture, and voice preferences.
4. **Backward-Compatible Python Imports:**
   - Legacy module paths (`hand_mpris.picture_mode`, `hand_mpris.mouse_gestures`, `hand_mpris.mouse_controller`, `hand_mpris.voice_search`, `hand_mpris.voice_intents`, `hand_mpris.resolvers`, `hand_mpris.whisper_stt`) remain available as compatibility shims in v2.0.
