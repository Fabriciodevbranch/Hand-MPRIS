# Wave Counter — Example Third-Party Hand-MPRIS Plugin

This standalone directory demonstrates how independent developers can build,
package, and install a Hand-MPRIS v2.0 plugin without modifying Hand-MPRIS
source code.

## Contents

- `plugin.json` — Static manifest (`api_version: "1.0"`, `bundled: false`, declares `vision.landmarks.read`).
- `plugin.py` — `WaveCounterPlugin(HandMprisPlugin)` importing **only** `hand_mpris_sdk`.

## Packaging Locally

```bash
cd examples/third_party_plugin
zip -r wave-counter.zip wave_counter/
```

## Installing in Hand-MPRIS

1. Open Hand-MPRIS and select **Plugins** in the left sidebar.
2. Click **Install Local Plugin…** and choose `wave-counter.zip`.
3. Review the declared permissions (`vision.landmarks.read`) and confirm.
4. Toggle **Wave Counter** on to activate it live (no restart needed).

## Security Note

Hand-MPRIS never runs `pip install` or arbitrary install-time scripts when
installing a local `.zip` package. Local third-party plugins run in-process
under an explicitly trusted installation model in v2.0.
