"""End-to-end validation of the Phase 6 standalone third-party plugin example and CLI."""

from __future__ import annotations

import ast
import zipfile
from pathlib import Path

from hand_mpris.main import main as cli_main
from hand_mpris.plugin_runtime.manager import PluginManager
from hand_mpris.plugins.bundled import BUNDLED_PLUGINS_DIR
from hand_mpris_sdk.models import HandLandmarkData, HealthStatus, PluginState, VisionFrame

EXAMPLE_ROOT = (
    Path(__file__).resolve().parents[2]
    / "examples"
    / "third_party_plugin"
    / "wave_counter"
)


def _hand_at_x(cx: float) -> HandLandmarkData:
    lm = [(cx, 0.5, 0.0) for _ in range(21)]
    lm[0] = (cx, 0.65, 0.0)
    lm[5] = (cx - 0.05, 0.50, 0.0)
    lm[9] = (cx, 0.48, 0.0)
    lm[13] = (cx + 0.05, 0.50, 0.0)
    lm[17] = (cx + 0.08, 0.53, 0.0)
    return HandLandmarkData(landmarks=tuple(lm), handedness="Right", confidence=0.95)


def test_third_party_example_uses_only_public_sdk() -> None:
    for py_file in EXAMPLE_ROOT.glob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith("hand_mpris")
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                assert not node.module.startswith("hand_mpris.")


def test_third_party_wave_counter_package_install_run_and_remove(tmp_path: Path) -> None:
    # Package examples/third_party_plugin/wave_counter into a standard .zip archive
    zpath = tmp_path / "wave-counter.zip"
    with zipfile.ZipFile(zpath, "w") as zf:
        for file_path in sorted(EXAMPLE_ROOT.rglob("*")):
            if file_path.is_file() and "__pycache__" not in file_path.parts:
                arcname = Path("wave_counter") / file_path.relative_to(EXAMPLE_ROOT)
                zf.write(file_path, arcname=str(arcname))

    ext_dir = tmp_path / "installed_plugins"
    pm = PluginManager(
        bundled_dirs=[BUNDLED_PLUGINS_DIR],
        external_dirs=[ext_dir],
        current_platform="linux",
    )
    pm.discover()

    rec = pm.install_plugin_package(zpath, grant_declared_capabilities=True)
    assert rec.plugin_id == "com.example.wave-counter"
    assert rec.state == PluginState.INSTALLED

    pm.activate("com.example.wave-counter")
    assert rec.state == PluginState.ACTIVE

    wave_events = []
    pm.event_bus.subscribe("com.example.wave-counter.wave", wave_events.append)

    # Simulate horizontal hand reversals: center -> right -> left -> right (2 waves)
    for idx, x in enumerate((0.50, 0.70, 0.35, 0.70)):
        pm.vision_hub.publish_frame(VisionFrame(timestamp=float(idx), hands=(_hand_at_x(x),)))

    stats = pm.invoke_action("com.example.wave-counter.stats")
    assert stats["waves"] == 2
    assert stats["frames"] == 4
    assert len(wave_events) == 2
    assert pm.health_report()["com.example.wave-counter"].status == HealthStatus.HEALTHY

    # Remove cleanly
    pm.remove_plugin("com.example.wave-counter")
    assert pm.get_plugin("com.example.wave-counter") is None
    assert pm.vision_hub.subscriber_count == 0
    pm.shutdown_all()


def test_cli_list_plugins_runs_statically(capsys) -> None:
    code = cli_main(["--list-plugins"])
    assert code == 0
    out = capsys.readouterr().out
    assert "io.handmpris.air-mouse" in out
    assert "io.handmpris.picture-capture" in out
    assert "io.handmpris.voice-assistant" in out
