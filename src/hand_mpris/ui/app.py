"""Cross-platform PySide6 (Qt 6) application bootstrap for Hand MPRIS."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from hand_mpris import __version__
from hand_mpris.config import AppConfig
from hand_mpris.resources import get_app_icon_path
from hand_mpris.ui.themes import build_stylesheet
from hand_mpris.ui.window import HandMprisWindow

logger = logging.getLogger(__name__)

APP_ID = "io.github.handmpris.Controller"


def run_gui(
    config_path: Path | None = None,
    mode_override: str = "",
) -> int:
    """Create the QApplication, load config + theme, and launch HandMprisWindow."""
    app = QApplication.instance()
    owns_app = app is None
    if app is None:
        app = QApplication(sys.argv[:1])

    app.setApplicationName("Hand MPRIS")
    app.setApplicationVersion(__version__)
    app.setOrganizationName("HandMPRIS")
    if hasattr(app, "setDesktopFileName"):
        app.setDesktopFileName(APP_ID)

    icon_path = get_app_icon_path()
    if icon_path is not None:
        app.setWindowIcon(QIcon(str(icon_path)))

    config = AppConfig.load(config_path)
    if mode_override in ("mpris", "mouse", "picture"):
        config.app_mode = mode_override
    elif mode_override == "io.handmpris.air-mouse":
        config.app_mode = "mouse"
    elif mode_override == "io.handmpris.picture-capture":
        config.app_mode = "picture"

    app.setStyleSheet(build_stylesheet(config.ui_theme))

    window = HandMprisWindow(config=config, config_path=config_path)
    window.show()

    if owns_app:
        return int(app.exec())
    return 0
