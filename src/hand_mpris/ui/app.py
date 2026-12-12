"""Libadwaita Application wrapper loading the Lavender CSS theme."""

from __future__ import annotations

import logging
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, Gtk  # noqa: E402

from hand_mpris.config import AppConfig
from hand_mpris.ui.window import HandMprisWindow

logger = logging.getLogger(__name__)


def _lavender_css_path() -> Path:
    project_root = Path(__file__).resolve().parents[3]
    return project_root / "assets" / "lavender.css"


def _icons_dir_path() -> Path:
    project_root = Path(__file__).resolve().parents[3]
    return project_root / "assets" / "icons"


APP_ID = "io.github.handmpris.Controller"


class HandMprisApplication(Adw.Application):
    """Main GTK4 + Libadwaita application with Lavender theme."""

    def __init__(self, config_path: Path | None = None, mode_override: str = "") -> None:
        super().__init__(
            application_id=APP_ID,
            flags=Gio.ApplicationFlags.DEFAULT_FLAGS,
        )
        self._config_path = config_path
        self._mode_override = mode_override
        self._window: HandMprisWindow | None = None

    def do_startup(self) -> None:
        Adw.Application.do_startup(self)

        # Ensure crisp light lavender surface regardless of system dark default
        style_manager = Adw.StyleManager.get_default()
        style_manager.set_color_scheme(Adw.ColorScheme.FORCE_LIGHT)

        self._register_app_icon()
        self._load_lavender_css()

    def _register_app_icon(self) -> None:
        icons_dir = _icons_dir_path()
        display = Gdk.Display.get_default()
        if display is not None and icons_dir.exists():
            icon_theme = Gtk.IconTheme.get_for_display(display)
            icon_theme.add_search_path(str(icons_dir))
        Gtk.Window.set_default_icon_name(APP_ID)

    def _load_lavender_css(self) -> None:
        css_path = _lavender_css_path()
        if not css_path.exists():
            logger.warning("Lavender CSS file not found at %s", css_path)
            return

        provider = Gtk.CssProvider()
        provider.load_from_path(str(css_path))
        display = Gdk.Display.get_default()
        if display is not None:
            Gtk.StyleContext.add_provider_for_display(
                display,
                provider,
                Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
            )

    def do_activate(self) -> None:
        if self._window is None:
            config = AppConfig.load(self._config_path)
            if self._mode_override in ("mpris", "mouse", "picture"):
                config.app_mode = self._mode_override
            self._window = HandMprisWindow(
                application=self,
                config=config,
                config_path=self._config_path,
            )
        self._window.present()
