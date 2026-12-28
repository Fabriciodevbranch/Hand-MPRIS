"""CLI & GUI entry point for Hand MPRIS."""

from __future__ import annotations

import argparse
import logging
import signal
import sys
import time
from pathlib import Path

from hand_mpris.camera import list_cameras
from hand_mpris.config import AppConfig
from hand_mpris.mpris import create_media_controller
from hand_mpris.service import GestureService


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="hand-mpris",
        description="Control MPRIS media players (or experimental Mouse / Picture modes) using webcam hand gestures.",
    )
    parser.add_argument(
        "--headless",
        action="store_true",
        help="Run gesture tracking without opening the PySide6 desktop window.",
    )
    parser.add_argument(
        "--camera",
        type=str,
        default="",
        help="Override camera device path (e.g. /dev/video2).",
    )
    parser.add_argument(
        "--player",
        type=str,
        default="",
        help="Preferred MPRIS player name or bus name.",
    )
    parser.add_argument(
        "--mode",
        type=str,
        default="",
        help="Override operating mode (mpris, mouse, picture, or a plugin mode ID).",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Path to JSON config file.",
    )
    parser.add_argument(
        "--list-cameras",
        action="store_true",
        help="List detected video capture cameras and exit.",
    )
    parser.add_argument(
        "--list-plugins",
        action="store_true",
        help="Statically list discovered bundled and third-party plugins and exit.",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Enable debug logging.",
    )
    return parser.parse_args(argv)


def _run_headless(args: argparse.Namespace) -> int:
    config = AppConfig.load(args.config)
    if args.camera:
        config.camera_device = args.camera
    if args.player:
        config.preferred_player = args.player
    if args.mode:
        config.app_mode = args.mode
    config.show_preview = False

    media_ctrl = create_media_controller()
    service = GestureService(
        config=config,
        mpris=media_ctrl,
        on_status=lambda s: logging.info("Status [%s]: %s (%s)", s.app_mode, s.state, s.camera_path or s.error),
        on_action=lambda e, r: logging.info(
            "Action: %s -> %s",
            e.gesture.display_name if e is not None else r.action,
            r.detail,
        ),
    )

    stop_flag = False

    def _handle_sig(_sig, _frame) -> None:
        nonlocal stop_flag
        stop_flag = True

    signal.signal(signal.SIGINT, _handle_sig)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _handle_sig)

    service.start()
    try:
        while not stop_flag:
            time.sleep(0.2)
    finally:
        service.shutdown()
        media_ctrl.close()
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    if args.list_cameras:
        cams = list_cameras()
        if not cams:
            print("No usable video capture cameras found.")
        for cam in cams:
            print(f"{cam.path}\t{cam.name}")
        return 0

    if args.list_plugins:
        from hand_mpris.plugin_runtime.installer import default_external_plugins_dir
        from hand_mpris.plugin_runtime.manager import PluginManager
        from hand_mpris.plugins.bundled import BUNDLED_PLUGINS_DIR

        pm = PluginManager(
            bundled_dirs=[BUNDLED_PLUGINS_DIR],
            external_dirs=[default_external_plugins_dir()],
        )
        records = pm.discover()
        if not records:
            print("No plugins discovered.")
        for rec in records:
            m = rec.manifest
            src = "bundled" if rec.is_bundled else "external"
            compat = "compatible" if rec.compatibility.compatible else "incompatible"
            print(f"{m.id}\t{m.version}\t{src}\t{compat}\t{m.name}")
        return 0

    if args.headless:
        return _run_headless(args)

    # Launch cross-platform PySide6 desktop interface
    from hand_mpris.ui.app import run_gui

    return run_gui(config_path=args.config, mode_override=args.mode)


if __name__ == "__main__":
    sys.exit(main())
