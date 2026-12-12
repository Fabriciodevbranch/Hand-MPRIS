"""Main Lavender-themed GTK4 + Libadwaita window for Hand MPRIS."""

from __future__ import annotations

import logging
import platform
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, GLib, Gtk, Pango  # noqa: E402

import numpy as np

from hand_mpris import __version__
from hand_mpris.camera import CameraDevice, list_cameras
from hand_mpris.config import AppConfig
from hand_mpris.gestures import GestureEvent
from hand_mpris.mouse_controller import probe_mouse_backend
from hand_mpris.mpris import ActionResult, MprisController, PlayerInfo
from hand_mpris.picture_mode import build_picture_folder, build_picture_path
from hand_mpris.resolvers import DEFAULT_MUSIC_PLATFORMS, SEARCH_ENGINES
from hand_mpris.service import AnySnapshot, GestureService, ServiceStatus
from hand_mpris.tracker import HandFrame
from hand_mpris.ui.overlay import render_preview_overlay
from hand_mpris.voice_search import VOICE_LANGUAGES, BrowserOption, list_browsers
from hand_mpris.whisper_stt import WHISPER_MODELS

logger = logging.getLogger(__name__)

_MOUSE_TRACKING_MODES: tuple[tuple[str, str], ...] = (
    ("relative", "Relative (Trackpad)"),
    ("absolute", "Absolute (Screen Map)"),
)


class HandMprisWindow(Adw.ApplicationWindow):
    """Desktop control center adapting dynamically to MPRIS, Mouse, and Picture modes."""

    def __init__(
        self,
        application: Adw.Application,
        config: AppConfig,
        config_path: Path | None = None,
    ) -> None:
        super().__init__(application=application, title="Hand MPRIS")
        self.set_default_size(560, 780)
        self.set_size_request(460, 560)

        self._config = config.clamp()
        self._config_path = config_path
        self._mpris = MprisController()
        self._cameras: list[CameraDevice] = []
        self._players: list[PlayerInfo] = []
        self._browsers: list[BrowserOption] = list_browsers()
        self._updating_ui = False

        # Latest-frame slot to avoid flooding GTK main thread
        self._frame_lock = threading.Lock()
        self._pending_rgb: np.ndarray | None = None
        self._frame_scheduled = False
        self._last_action_text: str = ""
        self._last_action_ts: float = 0.0

        self._service = GestureService(
            config=self._config,
            mpris=self._mpris,
            on_status=self._on_service_status,
            on_frame=self._on_service_frame,
            on_action=self._on_service_action,
        )

        self._build_ui()
        self._service.ensure_bridge_started()
        self._refresh_cameras(initial=True)
        self._refresh_players()
        self._sync_widgets_from_config()

        # Periodically refresh active MPRIS players without blocking UI
        self._player_timer_id = GLib.timeout_add_seconds(3, self._schedule_player_poll)

        self.connect("close-request", self._on_close_request)

        # Auto-start service if persisted as enabled
        if self._config.service_enabled:
            self._service.start()

    # ------------------------------------------------------------------
    # UI Construction
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        toolbar_view = Adw.ToolbarView()

        # Header Bar
        header = Adw.HeaderBar()
        self._title_widget = Adw.WindowTitle(
            title="Hand MPRIS",
            subtitle="Gesture Media Controller",
        )
        header.set_title_widget(self._title_widget)

        self._about_btn = Gtk.Button(
            icon_name="help-about-symbolic",
            tooltip_text="About Hand MPRIS",
        )
        self._about_btn.connect("clicked", self._on_about_clicked)
        header.pack_end(self._about_btn)

        self._status_pill = Gtk.Label(label="Stopped")
        self._status_pill.add_css_class("status-pill")
        self._status_pill.add_css_class("status-stopped")
        header.pack_end(self._status_pill)

        self._preview_toggle_btn = Gtk.ToggleButton(
            icon_name="camera-web-symbolic",
            tooltip_text="Show / Hide Live Camera Preview",
        )
        self._preview_toggle_btn.set_active(self._config.show_preview)
        self._preview_toggle_btn.connect("toggled", self._on_preview_toggled)
        header.pack_start(self._preview_toggle_btn)

        toolbar_view.add_top_bar(header)

        # Scrollable main content clamped nicely for clean proportions
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)

        clamp = Adw.Clamp(maximum_size=620, tightening_threshold=500)
        main_box = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=16,
            margin_top=16,
            margin_bottom=20,
            margin_start=16,
            margin_end=16,
        )

        # Shared Hero + Preview + Video Source
        main_box.append(self._build_service_hero_card())
        main_box.append(self._build_preview_section())
        main_box.append(self._build_video_and_media_group())

        # MPRIS Mode sections
        self._mpris_sensitivity_group = self._build_sensitivity_group()
        self._voice_group = self._build_voice_assistant_group()
        main_box.append(self._mpris_sensitivity_group)
        main_box.append(self._voice_group)

        # Mouse Mode section (shown only in experimental Mouse Mode)
        self._mouse_group = self._build_mouse_group()
        main_box.append(self._mouse_group)

        # Picture Mode section (shown only in experimental Picture Mode)
        self._picture_group = self._build_picture_group()
        main_box.append(self._picture_group)

        # Experimental Features (always visible for toggling v0.3.0 experimental modes/features)
        main_box.append(self._build_experimental_group())

        # Mode-specific Gesture Guides
        self._mpris_legend = self._build_mpris_gesture_legend()
        self._mouse_legend = self._build_mouse_gesture_legend()
        self._picture_legend = self._build_picture_gesture_legend()
        main_box.append(self._mpris_legend)
        main_box.append(self._mouse_legend)
        main_box.append(self._picture_legend)

        clamp.set_child(main_box)
        scrolled.set_child(clamp)
        toolbar_view.set_content(scrolled)
        self.set_content(toolbar_view)

    def _build_service_hero_card(self) -> Gtk.Widget:
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        card.add_css_class("lavender-hero-card")

        top_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        title_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        title_box.set_hexpand(True)

        self._hero_heading = Gtk.Label(label="Gesture Control Service", xalign=0.0)
        self._hero_heading.add_css_class("title-3")
        self._service_subtitle = Gtk.Label(
            label="Disabled — webcam is released",
            xalign=0.0,
        )
        self._service_subtitle.add_css_class("dim-label")
        title_box.append(self._hero_heading)
        title_box.append(self._service_subtitle)

        self._service_switch = Gtk.Switch()
        self._service_switch.set_valign(Gtk.Align.CENTER)
        self._service_switch.connect("state-set", self._on_service_switch_changed)

        top_row.append(title_box)
        top_row.append(self._service_switch)
        card.append(top_row)

        # Experimental mode quick banner (hidden in default MPRIS mode)
        self._mode_banner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self._mode_banner.add_css_class("mode-banner")
        self._mode_banner_label = Gtk.Label(label="", xalign=0.0)
        self._mode_banner_label.add_css_class("mode-banner-label")
        self._mode_banner_label.set_hexpand(True)

        return_btn = Gtk.Button(label="Return to MPRIS")
        return_btn.add_css_class("lavender-reset-btn")
        return_btn.set_valign(Gtk.Align.CENTER)
        return_btn.connect("clicked", self._on_return_to_mpris)

        self._mode_banner.append(self._mode_banner_label)
        self._mode_banner.append(return_btn)
        self._mode_banner.set_visible(False)
        card.append(self._mode_banner)

        # Telemetry row (labels & values adapt per mode)
        stats_row = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL,
            spacing=8,
            homogeneous=True,
        )
        self._chip1_label, self._player_value = self._make_telemetry_chip(
            stats_row, "MEDIA PLAYER", "None"
        )
        self._chip2_label, self._pose_value = self._make_telemetry_chip(
            stats_row, "HAND POSE", "Idle"
        )
        self._chip3_label, self._action_value = self._make_telemetry_chip(
            stats_row, "LAST ACTION", "—"
        )
        card.append(stats_row)

        return card

    def _make_telemetry_chip(
        self, parent: Gtk.Box, label_text: str, initial_value: str
    ) -> tuple[Gtk.Label, Gtk.Label]:
        chip = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        chip.add_css_class("telemetry-chip")

        lbl = Gtk.Label(label=label_text, xalign=0.0)
        lbl.add_css_class("telemetry-label")

        val = Gtk.Label(
            label=initial_value,
            xalign=0.0,
            ellipsize=Pango.EllipsizeMode.END,
        )
        val.add_css_class("telemetry-value")

        chip.append(lbl)
        chip.append(val)
        parent.append(chip)
        return lbl, val

    def _build_preview_section(self) -> Gtk.Widget:
        self._preview_revealer = Gtk.Revealer()
        self._preview_revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        self._preview_revealer.set_reveal_child(self._config.show_preview)

        frame_box = Gtk.Overlay()
        frame_box.add_css_class("preview-frame")
        frame_box.set_size_request(-1, 260)
        frame_box.set_overflow(Gtk.Overflow.HIDDEN)

        self._preview_picture = Gtk.Picture()
        self._preview_picture.set_can_shrink(True)
        self._preview_picture.set_content_fit(Gtk.ContentFit.CONTAIN)
        self._preview_picture.set_size_request(-1, 260)

        self._preview_placeholder = Gtk.Label(
            label="Enable the service above to start live hand tracking preview",
            wrap=True,
            justify=Gtk.Justification.CENTER,
        )
        self._preview_placeholder.add_css_class("preview-placeholder")
        self._preview_placeholder.set_halign(Gtk.Align.CENTER)
        self._preview_placeholder.set_valign(Gtk.Align.CENTER)

        frame_box.set_child(self._preview_picture)
        frame_box.add_overlay(self._preview_placeholder)

        self._preview_revealer.set_child(frame_box)
        return self._preview_revealer

    def _build_video_and_media_group(self) -> Gtk.Widget:
        self._video_group = Adw.PreferencesGroup(
            title="Video Source &amp; Media",
            description="Select which webcam to track and how media volume is controlled",
        )

        # Camera Source ComboRow + Refresh Button
        self._camera_model = Gtk.StringList()
        self._camera_row = Adw.ComboRow(
            title="Video Source",
            subtitle="Switch between installed webcams live",
            model=self._camera_model,
        )
        self._camera_row.connect("notify::selected", self._on_camera_selected)

        refresh_cam_btn = Gtk.Button(
            icon_name="view-refresh-symbolic",
            valign=Gtk.Align.CENTER,
            tooltip_text="Rescan connected cameras",
        )
        refresh_cam_btn.add_css_class("flat")
        refresh_cam_btn.connect("clicked", lambda _btn: self._refresh_cameras(initial=False))
        self._camera_row.add_suffix(refresh_cam_btn)
        self._video_group.add(self._camera_row)

        # Mirror video toggle
        self._mirror_row = Adw.SwitchRow(
            title="Mirror Camera Horizontally",
            subtitle="Matches physical left/right hand direction to screen preview",
        )
        self._mirror_row.connect("notify::active", self._on_setting_changed)
        self._video_group.add(self._mirror_row)

        # Target MPRIS player ComboRow (MPRIS mode only)
        self._player_model = Gtk.StringList()
        self._player_row = Adw.ComboRow(
            title="Target Media Player",
            subtitle="Auto selects whichever MPRIS player is currently playing",
            model=self._player_model,
        )
        self._player_row.connect("notify::selected", self._on_player_selected)
        self._video_group.add(self._player_row)

        # System volume fallback toggle (MPRIS mode only)
        self._fallback_vol_row = Adw.SwitchRow(
            title="System Volume Fallback (PipeWire)",
            subtitle="Adjusts system audio if the active player does not support MPRIS volume",
        )
        self._fallback_vol_row.connect("notify::active", self._on_setting_changed)
        self._video_group.add(self._fallback_vol_row)

        return self._video_group

    def _build_sensitivity_group(self) -> Adw.PreferencesGroup:
        group = Adw.PreferencesGroup(
            title="Gesture Sensitivity",
            description="Fine-tune thresholds live while testing gestures",
        )

        reset_btn = Gtk.Button(label="Reset Defaults")
        reset_btn.add_css_class("lavender-reset-btn")
        reset_btn.set_valign(Gtk.Align.CENTER)
        reset_btn.connect("clicked", self._on_reset_defaults)
        group.set_header_suffix(reset_btn)

        self._swipe_sens_scale, self._swipe_sens_badge, _ = self._add_slider_row(
            group,
            title="Swipe Sensitivity (Left / Right)",
            subtitle="Higher = triggers Next/Previous with shorter hand motion",
            min_val=10,
            max_val=100,
            step=5,
            fmt=lambda v: f"{int(round(v))}%",
        )

        self._vol_sens_scale, self._vol_sens_badge, self._vol_sens_row = self._add_slider_row(
            group,
            title="Volume Sensitivity (Up / Down)",
            subtitle="Higher = faster continuous stepwise volume response",
            min_val=10,
            max_val=100,
            step=5,
            fmt=lambda v: f"{int(round(v))}%",
        )

        self._vol_step_scale, self._vol_step_badge, _ = self._add_slider_row(
            group,
            title="Volume Step Size",
            subtitle="Percentage raised or lowered per volume step",
            min_val=2,
            max_val=15,
            step=1,
            fmt=lambda v: f"{int(round(v))}%",
        )

        self._pose_resp_scale, self._pose_resp_badge, _ = self._add_slider_row(
            group,
            title="Open / Close Responsiveness",
            subtitle="Higher = faster Play/Pause trigger; lower = stricter against jitter",
            min_val=10,
            max_val=100,
            step=5,
            fmt=lambda v: f"{int(round(v))}%",
        )

        self._cooldown_scale, self._cooldown_badge, _ = self._add_slider_row(
            group,
            title="Swipe Cooldown",
            subtitle="Pause after Left/Right swipe so returning your hand doesn't re-trigger",
            min_val=0.3,
            max_val=2.0,
            step=0.1,
            fmt=lambda v: f"{v:.1f}s",
        )

        self._require_open_row = Adw.SwitchRow(
            title="Require Open Hand for Swipes &amp; Volume",
            subtitle="Prevents moving a closed fist from skipping tracks or changing volume",
        )
        self._require_open_row.connect("notify::active", self._on_setting_changed)
        group.add(self._require_open_row)

        return group

    def _build_voice_assistant_group(self) -> Adw.PreferencesGroup:
        """Established Voice Assistant section (graduated out of experimental in v0.3.0)."""
        group = Adw.PreferencesGroup(
            title="Voice Assistant",
            description="Multilingual voice commands for music, video, websites, search &amp; MPRIS",
        )

        self._voice_enable_row = Adw.SwitchRow(
            title="One-Finger Voice Assistant",
            subtitle="Raise 1 finger upright to speak, close to play music/videos, open sites, or control MPRIS",
        )
        self._voice_enable_row.connect("notify::active", self._on_setting_changed)
        group.add(self._voice_enable_row)

        # Default "Play" platform selector (YouTube Music default vs YouTube Video)
        self._music_platform_model = Gtk.StringList()
        for _key, label in DEFAULT_MUSIC_PLATFORMS:
            self._music_platform_model.append(label)
        self._music_platform_row = Adw.ComboRow(
            title='Default "Play" Platform',
            subtitle='Say "at/on/no YouTube" anytime to switch explicitly to YouTube Video',
            model=self._music_platform_model,
        )
        self._music_platform_row.connect("notify::selected", self._on_music_platform_selected)
        group.add(self._music_platform_row)

        # Web search engine selector (Google default vs DuckDuckGo)
        self._search_engine_model = Gtk.StringList()
        for _key, label in SEARCH_ENGINES:
            self._search_engine_model.append(label)
        self._search_engine_row = Adw.ComboRow(
            title="Web Search Engine",
            subtitle='Used for "search / pesquisar ..." and fallback site queries',
            model=self._search_engine_model,
        )
        self._search_engine_row.connect("notify::selected", self._on_search_engine_selected)
        group.add(self._search_engine_row)

        # Browser selector for playback & websites
        self._browser_model = Gtk.StringList()
        for opt in self._browsers:
            self._browser_model.append(opt.label)
        self._browser_row = Adw.ComboRow(
            title="Browser for Voice Actions",
            subtitle="Browser used for YouTube Music, YouTube, websites, and web searches",
            model=self._browser_model,
        )
        self._browser_row.connect("notify::selected", self._on_browser_selected)
        group.add(self._browser_row)

        # Auto-detect speech language toggle (local faster-whisper)
        self._auto_lang_row = Adw.SwitchRow(
            title="Auto-Detect Language (Local Whisper)",
            subtitle="Offline language ID for PT, EN, ES, DE, FR, JA, ZH, RU — no manual switching",
        )
        self._auto_lang_row.connect("notify::active", self._on_setting_changed)
        group.add(self._auto_lang_row)

        # Whisper model size selector (base vs small)
        self._whisper_model_list = Gtk.StringList()
        for _size, label in WHISPER_MODELS:
            self._whisper_model_list.append(label)
        self._whisper_model_row = Adw.ComboRow(
            title="Whisper Model Size",
            subtitle="Choose speed (base) or higher multilingual accuracy (small)",
            model=self._whisper_model_list,
        )
        self._whisper_model_row.connect("notify::selected", self._on_whisper_model_selected)
        group.add(self._whisper_model_row)

        # Speech recognition language selector (used when auto-detect is OFF)
        self._lang_model = Gtk.StringList()
        for _code, label in VOICE_LANGUAGES:
            self._lang_model.append(label)
        self._lang_row = Adw.ComboRow(
            title="Speech Language (Manual)",
            subtitle="Used when Auto-Detect Language is disabled",
            model=self._lang_model,
        )
        self._lang_row.connect("notify::selected", self._on_language_selected)
        group.add(self._lang_row)

        # Tab control mode status & companion extension folder shortcut
        self._tab_bridge_row = Adw.ActionRow(
            title="Background Tab Control",
            subtitle="Managed Window mode (load browser_extension/ in Chrome/Firefox for in-browser tabs)",
        )
        open_ext_btn = Gtk.Button(
            label="Extension Folder",
            valign=Gtk.Align.CENTER,
            tooltip_text="Open browser_extension/ folder to load in chrome://extensions or about:debugging",
        )
        open_ext_btn.add_css_class("lavender-reset-btn")
        open_ext_btn.connect("clicked", self._on_open_extension_folder)
        self._tab_bridge_row.add_suffix(open_ext_btn)
        group.add(self._tab_bridge_row)

        return group

    def _build_mouse_group(self) -> Adw.PreferencesGroup:
        """Mouse Control settings shown when Experimental Mouse Mode is active."""
        group = Adw.PreferencesGroup(
            title="Mouse Control Settings",
            description="Tune virtual pointer motion and thumb-finger circle clicks",
        )

        reset_btn = Gtk.Button(label="Reset Mouse Defaults")
        reset_btn.add_css_class("lavender-reset-btn")
        reset_btn.set_valign(Gtk.Align.CENTER)
        reset_btn.connect("clicked", self._on_reset_mouse_defaults)
        group.set_header_suffix(reset_btn)

        # Relative vs Absolute tracking selector
        self._mouse_mode_model = Gtk.StringList()
        for _key, label in _MOUSE_TRACKING_MODES:
            self._mouse_mode_model.append(label)
        self._mouse_mode_row = Adw.ComboRow(
            title="Pointer Tracking Style",
            subtitle="Relative moves like a smooth trackpad; Absolute maps frame corners to screen",
            model=self._mouse_mode_model,
        )
        self._mouse_mode_row.connect("notify::selected", self._on_mouse_tracking_mode_selected)
        group.add(self._mouse_mode_row)

        self._mouse_sens_scale, self._mouse_sens_badge, self._mouse_sens_row = self._add_slider_row(
            group,
            title="Cursor Sensitivity",
            subtitle="Pointer travel speed in Relative trackpad mode",
            min_val=10,
            max_val=100,
            step=5,
            fmt=lambda v: f"{int(round(v))}%",
        )

        self._mouse_smooth_scale, self._mouse_smooth_badge, _ = self._add_slider_row(
            group,
            title="Cursor Smoothing",
            subtitle="Higher = steadier cursor on small buttons; lower = snappier response",
            min_val=0,
            max_val=100,
            step=5,
            fmt=lambda v: f"{int(round(v))}%",
        )

        self._mouse_pinch_scale, self._mouse_pinch_badge, _ = self._add_slider_row(
            group,
            title="Pinch Click Sensitivity",
            subtitle="Higher = triggers Left (Thumb+Index) &amp; Right (Thumb+Middle) circles more easily",
            min_val=10,
            max_val=100,
            step=5,
            fmt=lambda v: f"{int(round(v))}%",
        )

        self._mouse_margin_scale, self._mouse_margin_badge, self._mouse_margin_row = (
            self._add_slider_row(
                group,
                title="Active Zone Margin",
                subtitle="Frame inset in Absolute mode so screen corners stay comfortably reachable",
                min_val=5,
                max_val=30,
                step=1,
                fmt=lambda v: f"{int(round(v))}%",
            )
        )

        self._mouse_drag_row = Adw.SwitchRow(
            title="Hold Pinch to Drag",
            subtitle="Keep Thumb + Index circle closed to drag windows or sliders; release to drop",
        )
        self._mouse_drag_row.connect("notify::active", self._on_setting_changed)
        group.add(self._mouse_drag_row)

        ok, backend_msg = probe_mouse_backend()
        self._mouse_backend_row = Adw.ActionRow(
            title="Virtual Mouse Backend",
            subtitle=backend_msg if ok else f"Unavailable: {backend_msg}",
        )
        group.add(self._mouse_backend_row)

        return group

    def _build_picture_group(self) -> Adw.PreferencesGroup:
        """Picture Capture settings shown when Experimental Picture Mode is active."""
        group = Adw.PreferencesGroup(
            title="Picture Capture Settings",
            description="Close an open hand in front of the camera to start a hands-free photo timer",
        )

        self._pic_countdown_scale, self._pic_countdown_badge, _ = self._add_slider_row(
            group,
            title="Countdown Timer",
            subtitle="Seconds to wait after Open → Closed hand before taking the photo",
            min_val=1,
            max_val=15,
            step=1,
            fmt=lambda v: f"{int(round(v))}s",
        )

        self._pic_date_entry = Adw.EntryRow(
            title="Date Format (dd, MM, yyyy, yy)",
        )
        self._pic_date_entry.set_text(self._config.picture_date_format)
        self._pic_date_entry.connect("changed", self._on_picture_date_format_changed)
        group.add(self._pic_date_entry)

        self._pic_path_preview_row = Adw.ActionRow(
            title="Output Path Preview",
            subtitle="",
        )
        open_pic_btn = Gtk.Button(
            label="Open Folder",
            valign=Gtk.Align.CENTER,
            tooltip_text="Open today's Hand MPRIS capture folder in your file manager",
        )
        open_pic_btn.add_css_class("lavender-reset-btn")
        open_pic_btn.connect("clicked", self._on_open_pictures_folder)
        self._pic_path_preview_row.add_suffix(open_pic_btn)
        group.add(self._pic_path_preview_row)

        self._pic_resp_scale, self._pic_resp_badge, _ = self._add_slider_row(
            group,
            title="Shutter Trigger Responsiveness",
            subtitle="Higher = faster Open → Closed detection; lower = stricter against accidental snaps",
            min_val=10,
            max_val=100,
            step=5,
            fmt=lambda v: f"{int(round(v))}%",
        )

        return group

    def _build_experimental_group(self) -> Adw.PreferencesGroup:
        """v0.3.0 Experimental Features (all opt-in / disabled by default)."""
        group = Adw.PreferencesGroup(
            title="Experimental Features",
            description="Disabled by default — opt in to try new v0.3.0 modes &amp; volume controls",
        )

        self._exp_mouse_mode_row = Adw.SwitchRow(
            title="Mouse Control Mode",
            subtitle="Switch the entire app into a virtual hand-tracked mouse controller (pinch circles to click)",
        )
        self._exp_mouse_mode_row.connect("notify::active", self._on_mouse_mode_toggled)
        group.add(self._exp_mouse_mode_row)

        self._exp_picture_mode_row = Adw.SwitchRow(
            title="Picture Capture Mode",
            subtitle="Hands-free camera timer triggered by Open → Closed hand, saved to your Pictures folder",
        )
        self._exp_picture_mode_row.connect("notify::active", self._on_picture_mode_toggled)
        group.add(self._exp_picture_mode_row)

        self._exp_circular_vol_row = Adw.SwitchRow(
            title="Circular Index-Finger Volume",
            subtitle="Replaces Up/Down volume in MPRIS mode: point index finger at screen and circle CW (+) / CCW (−)",
        )
        self._exp_circular_vol_row.connect("notify::active", self._on_setting_changed)
        group.add(self._exp_circular_vol_row)

        return group

    def _add_slider_row(
        self,
        group: Adw.PreferencesGroup,
        title: str,
        subtitle: str,
        min_val: float,
        max_val: float,
        step: float,
        fmt,
    ) -> tuple[Gtk.Scale, Gtk.Label, Adw.ActionRow]:
        row = Adw.ActionRow(title=title, subtitle=subtitle)

        controls = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL,
            spacing=8,
            valign=Gtk.Align.CENTER,
        )

        adjustment = Gtk.Adjustment(
            value=min_val,
            lower=min_val,
            upper=max_val,
            step_increment=step,
            page_increment=step * 2,
        )
        scale = Gtk.Scale(
            orientation=Gtk.Orientation.HORIZONTAL,
            adjustment=adjustment,
            draw_value=False,
        )
        scale.set_size_request(140, -1)

        badge = Gtk.Label(label=fmt(min_val))
        badge.add_css_class("slider-value-badge")
        badge.set_xalign(0.5)

        def _on_changed(s: Gtk.Scale) -> None:
            badge.set_label(fmt(s.get_value()))
            self._on_setting_changed(s)

        scale.connect("value-changed", _on_changed)

        controls.append(scale)
        controls.append(badge)
        row.add_suffix(controls)
        group.add(row)
        return scale, badge, row

    def _build_mpris_gesture_legend(self) -> Gtk.Widget:
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        card.add_css_class("lavender-card")

        title = Gtk.Label(label="MPRIS Gesture Guide", xalign=0.0)
        title.add_css_class("heading")
        card.append(title)

        grid = Gtk.Grid(column_spacing=8, row_spacing=8, column_homogeneous=True)
        items = [
            ("Open → Close", "Pause"),
            ("Closed → Open", "Play"),
            ("Slide Left", "Next Track"),
            ("Slide Right", "Previous Track"),
            ("Move Up", "Volume + (Stepwise)"),
            ("Move Down", "Volume − (Stepwise)"),
            ("1 Finger Upright", "Voice Listen"),
            ("1 Finger → Close", "Run Voice Command"),
            ("2 Fingers Open", "Close App Tab"),
        ]
        self._mpris_vol_up_chip: Gtk.Label | None = None
        self._mpris_vol_down_chip: Gtk.Label | None = None
        for idx, (gesture, action) in enumerate(items):
            chip = Gtk.Label(label=f"{gesture}  →  {action}", xalign=0.0)
            chip.add_css_class("gesture-legend-chip")
            if idx == 4:
                self._mpris_vol_up_chip = chip
            elif idx == 5:
                self._mpris_vol_down_chip = chip
            grid.attach(chip, idx % 2, idx // 2, 1, 1)

        card.append(grid)
        return card

    def _build_mouse_gesture_legend(self) -> Gtk.Widget:
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        card.add_css_class("lavender-card")

        title = Gtk.Label(label="Mouse Gesture Guide", xalign=0.0)
        title.add_css_class("heading")
        card.append(title)

        grid = Gtk.Grid(column_spacing=8, row_spacing=8, column_homogeneous=True)
        items = [
            ("Move Hand", "Move Cursor"),
            ("Thumb + Index Circle", "Left Click (Hold to Drag)"),
            ("Thumb + Middle Circle", "Right Click"),
            ("Steady Palm", "Hover Precisely"),
        ]
        for idx, (gesture, action) in enumerate(items):
            chip = Gtk.Label(label=f"{gesture}  →  {action}", xalign=0.0)
            chip.add_css_class("gesture-legend-chip")
            grid.attach(chip, idx % 2, idx // 2, 1, 1)

        card.append(grid)
        return card

    def _build_picture_gesture_legend(self) -> Gtk.Widget:
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        card.add_css_class("lavender-card")

        title = Gtk.Label(label="Picture Capture Guide", xalign=0.0)
        title.add_css_class("heading")
        card.append(title)

        grid = Gtk.Grid(column_spacing=8, row_spacing=8, column_homogeneous=True)
        items = [
            ("Open → Close Hand", "Start Countdown Timer"),
            ("Drop Hand & Pose", "Timer Captures Hands-Free"),
        ]
        for idx, (gesture, action) in enumerate(items):
            chip = Gtk.Label(label=f"{gesture}  →  {action}", xalign=0.0)
            chip.add_css_class("gesture-legend-chip")
            grid.attach(chip, idx % 2, idx // 2, 1, 1)

        card.append(grid)
        return card

    # ------------------------------------------------------------------
    # Dynamic Mode Layout Switching
    # ------------------------------------------------------------------

    def _apply_mode_layout(self) -> None:
        """Dynamically adapt the entire window interface to the active operating mode."""
        mode = self._config.app_mode
        is_mpris = mode == "mpris"
        is_mouse = mode == "mouse"
        is_picture = mode == "picture"

        # Headerbar + Hero title + mode banner
        if is_mouse:
            self._title_widget.set_subtitle("Mouse Control Mode (Experimental)")
            self._hero_heading.set_label("Mouse Control Service")
            self._mode_banner_label.set_label("Experimental Mode: Virtual Mouse Controller")
            self._mode_banner.set_visible(True)
            self._chip1_label.set_label("INPUT BACKEND")
            self._chip2_label.set_label("CURSOR STATE")
            self._chip3_label.set_label("LAST ACTION")
            ok, backend_msg = probe_mouse_backend()
            if self._service.is_running:
                self._player_value.set_label(self._service.mouse_backend_label)
            else:
                self._player_value.set_label(backend_msg if ok else "uinput unavailable")
        elif is_picture:
            self._title_widget.set_subtitle("Picture Capture Mode (Experimental)")
            self._hero_heading.set_label("Picture Capture Service")
            self._mode_banner_label.set_label("Experimental Mode: Hands-Free Picture Timer")
            self._mode_banner.set_visible(True)
            self._chip1_label.set_label("SAVE FOLDER")
            self._chip2_label.set_label("HAND POSE")
            self._chip3_label.set_label("LAST CAPTURE")
            folder = build_picture_folder(date_format=self._config.picture_date_format)
            self._player_value.set_label(folder.name)
        else:
            self._title_widget.set_subtitle("Gesture Media Controller")
            self._hero_heading.set_label("Gesture Control Service")
            self._mode_banner.set_visible(False)
            self._chip1_label.set_label("MEDIA PLAYER")
            self._chip2_label.set_label("HAND POSE")
            self._chip3_label.set_label("LAST ACTION")

        # Video & Media group adaptation
        if is_mpris:
            self._video_group.set_title("Video Source &amp; Media")
            self._video_group.set_description(
                "Select which webcam to track and how media volume is controlled"
            )
        else:
            self._video_group.set_title("Video Source")
            self._video_group.set_description("Select which webcam to use and mirror orientation")

        self._player_row.set_visible(is_mpris)
        self._fallback_vol_row.set_visible(is_mpris)

        # Mode-specific preference groups & guides
        self._mpris_sensitivity_group.set_visible(is_mpris)
        self._voice_group.set_visible(is_mpris)
        self._mpris_legend.set_visible(is_mpris)

        self._mouse_group.set_visible(is_mouse)
        self._mouse_legend.set_visible(is_mouse)

        self._picture_group.set_visible(is_picture)
        self._picture_legend.set_visible(is_picture)

        # Circular volume switch applies to MPRIS mode
        self._exp_circular_vol_row.set_visible(is_mpris)

        # Adapt MPRIS volume labels when circular index-finger volume is toggled
        circ_on = self._config.experimental_circular_volume
        if circ_on:
            self._vol_sens_row.set_title("Volume Sensitivity (Circular Dial)")
            self._vol_sens_row.set_subtitle(
                "Higher = smaller clockwise/counterclockwise finger circle per volume step"
            )
            if self._mpris_vol_up_chip is not None:
                self._mpris_vol_up_chip.set_label("Point & Circle CW  →  Volume + (Exp.)")
            if self._mpris_vol_down_chip is not None:
                self._mpris_vol_down_chip.set_label("Point & Circle CCW  →  Volume − (Exp.)")
        else:
            self._vol_sens_row.set_title("Volume Sensitivity (Up / Down)")
            self._vol_sens_row.set_subtitle(
                "Higher = faster continuous stepwise volume response"
            )
            if self._mpris_vol_up_chip is not None:
                self._mpris_vol_up_chip.set_label("Move Up  →  Volume + (Stepwise)")
            if self._mpris_vol_down_chip is not None:
                self._mpris_vol_down_chip.set_label("Move Down  →  Volume − (Stepwise)")

        # Mouse tracking mode dependent sensitivity
        is_abs = self._config.mouse_tracking_mode == "absolute"
        self._mouse_sens_row.set_sensitive(not is_abs)
        self._mouse_margin_row.set_sensitive(is_abs)

        self._update_picture_path_preview()

    # ------------------------------------------------------------------
    # Config <-> Widget Synchronization
    # ------------------------------------------------------------------

    def _sync_widgets_from_config(self) -> None:
        self._updating_ui = True
        try:
            self._service_switch.set_active(self._config.service_enabled)
            self._preview_toggle_btn.set_active(self._config.show_preview)
            self._preview_revealer.set_reveal_child(self._config.show_preview)
            self._mirror_row.set_active(self._config.mirror_video)
            self._fallback_vol_row.set_active(self._config.fallback_system_volume)
            self._require_open_row.set_active(self._config.require_open_for_motion)

            self._swipe_sens_scale.set_value(self._config.swipe_sensitivity * 100.0)
            self._vol_sens_scale.set_value(self._config.volume_sensitivity * 100.0)
            self._vol_step_scale.set_value(float(self._config.volume_step_percent))
            self._pose_resp_scale.set_value(self._config.pose_responsiveness * 100.0)
            self._cooldown_scale.set_value(self._config.swipe_cooldown_sec)

            # Voice Assistant controls (established)
            voice_on = self._config.experimental_voice_search
            auto_on = self._config.voice_auto_language
            self._voice_enable_row.set_active(voice_on)
            self._auto_lang_row.set_active(auto_on)
            self._music_platform_row.set_sensitive(voice_on)
            self._search_engine_row.set_sensitive(voice_on)
            self._browser_row.set_sensitive(voice_on)
            self._auto_lang_row.set_sensitive(voice_on)
            self._whisper_model_row.set_sensitive(voice_on and auto_on)
            self._lang_row.set_sensitive(voice_on and not auto_on)
            self._tab_bridge_row.set_sensitive(voice_on)

            plat_idx = 0
            for idx, (key, _lbl) in enumerate(DEFAULT_MUSIC_PLATFORMS):
                if key == self._config.voice_default_music_service:
                    plat_idx = idx
                    break
            self._music_platform_row.set_selected(plat_idx)

            eng_idx = 0
            for idx, (key, _lbl) in enumerate(SEARCH_ENGINES):
                if key == self._config.voice_search_engine:
                    eng_idx = idx
                    break
            self._search_engine_row.set_selected(eng_idx)

            whisper_idx = 0
            for idx, (size, _lbl) in enumerate(WHISPER_MODELS):
                if size == self._config.voice_whisper_model:
                    whisper_idx = idx
                    break
            self._whisper_model_row.set_selected(whisper_idx)

            browser_idx = 0
            for idx, opt in enumerate(self._browsers):
                if opt.command == self._config.voice_browser:
                    browser_idx = idx
                    break
            self._browser_row.set_selected(browser_idx)

            lang_idx = 0
            for idx, (code, _lbl) in enumerate(VOICE_LANGUAGES):
                if code == self._config.voice_language:
                    lang_idx = idx
                    break
            self._lang_row.set_selected(lang_idx)

            # Experimental v0.3.0 controls
            self._exp_mouse_mode_row.set_active(self._config.app_mode == "mouse")
            self._exp_picture_mode_row.set_active(self._config.app_mode == "picture")
            self._exp_circular_vol_row.set_active(self._config.experimental_circular_volume)

            # Mouse Mode controls
            m_idx = 0
            for idx, (key, _lbl) in enumerate(_MOUSE_TRACKING_MODES):
                if key == self._config.mouse_tracking_mode:
                    m_idx = idx
                    break
            self._mouse_mode_row.set_selected(m_idx)
            self._mouse_sens_scale.set_value(self._config.mouse_sensitivity * 100.0)
            self._mouse_smooth_scale.set_value(self._config.mouse_smoothing * 100.0)
            self._mouse_pinch_scale.set_value(self._config.mouse_pinch_sensitivity * 100.0)
            self._mouse_margin_scale.set_value(self._config.mouse_active_margin * 100.0)
            self._mouse_drag_row.set_active(self._config.mouse_drag_enabled)

            # Picture Mode controls
            self._pic_countdown_scale.set_value(float(self._config.picture_countdown_sec))
            if self._pic_date_entry.get_text() != self._config.picture_date_format:
                self._pic_date_entry.set_text(self._config.picture_date_format)
            self._pic_resp_scale.set_value(self._config.pose_responsiveness * 100.0)

            self._apply_mode_layout()
            self._update_voice_subtitles()
        finally:
            self._updating_ui = False

        if self._config.experimental_voice_search or self._config.app_mode != "mpris":
            self._service.update_config(self._config)

    def _apply_and_save_config(self) -> None:
        self._config.clamp()
        self._service.update_config(self._config)
        try:
            self._config.save(self._config_path)
        except OSError as exc:
            logger.warning("Failed to save config: %s", exc)

    def _update_picture_path_preview(self) -> None:
        if not hasattr(self, "_pic_path_preview_row"):
            return
        sample = build_picture_path(
            dt=datetime.now(),
            date_format=self._config.picture_date_format,
        )
        # Compact display replacing home prefix with ~
        home = str(Path.home())
        display = str(sample)
        if display.startswith(home):
            display = "~" + display[len(home) :]
        self._pic_path_preview_row.set_subtitle(GLib.markup_escape_text(display))
        if self._config.app_mode == "picture":
            self._player_value.set_label(sample.parent.name)

    # ------------------------------------------------------------------
    # Camera & Player Discovery
    # ------------------------------------------------------------------

    def _refresh_cameras(self, initial: bool = False) -> None:
        self._cameras = list_cameras()
        self._updating_ui = True
        try:
            while self._camera_model.get_n_items() > 0:
                self._camera_model.remove(0)

            if not self._cameras:
                self._camera_model.append("No webcam detected")
                self._camera_row.set_selected(0)
                self._camera_row.set_sensitive(False)
                return

            self._camera_row.set_sensitive(True)
            selected_idx = 0
            for idx, cam in enumerate(self._cameras):
                self._camera_model.append(cam.label)
                if cam.path == self._config.camera_device:
                    selected_idx = idx

            self._camera_row.set_selected(selected_idx)
            if not self._config.camera_device or (
                not any(c.path == self._config.camera_device for c in self._cameras)
            ):
                self._config.camera_device = self._cameras[selected_idx].path
                if not initial:
                    self._apply_and_save_config()
        finally:
            self._updating_ui = False

    def _schedule_player_poll(self) -> bool:
        threading.Thread(target=self._poll_players_bg, daemon=True).start()
        return True

    def _poll_players_bg(self) -> None:
        players = self._mpris.list_players()
        GLib.idle_add(self._apply_players_update, players)

    def _refresh_players(self) -> None:
        self._apply_players_update(self._mpris.list_players())

    def _apply_players_update(self, players: list[PlayerInfo]) -> bool:
        self._players = players
        self._update_voice_subtitles()

        if self._config.app_mode == "mpris":
            active = None
            if players:
                from hand_mpris.mpris import select_target_player

                active = select_target_player(players, self._config.preferred_player)

            if active is not None:
                self._player_value.set_label(f"{active.short_name} ({active.playback_status})")
            elif self._service.has_spotify_web_tab:
                self._player_value.set_label("Spotify Web (Connect)")
            else:
                self._player_value.set_label("No player active")

        # Update dropdown items only when player list changes
        new_labels = ["Auto (Active Player)"] + [p.short_name for p in players]
        cur_labels = [
            self._player_model.get_string(i)
            for i in range(self._player_model.get_n_items())
        ]
        if new_labels != cur_labels:
            self._updating_ui = True
            try:
                while self._player_model.get_n_items() > 0:
                    self._player_model.remove(0)
                for lbl in new_labels:
                    self._player_model.append(lbl)

                selected = 0
                if self._config.preferred_player:
                    for idx, p in enumerate(players, start=1):
                        if (
                            p.bus_name == self._config.preferred_player
                            or p.short_name == self._config.preferred_player
                        ):
                            selected = idx
                            break
                self._player_row.set_selected(selected)
            finally:
                self._updating_ui = False

        return False

    # ------------------------------------------------------------------
    # User Interaction Handlers
    # ------------------------------------------------------------------

    def _on_service_switch_changed(self, _switch: Gtk.Switch, state: bool) -> bool:
        if self._updating_ui:
            return False
        self._config.service_enabled = state
        self._apply_and_save_config()
        self._service.set_enabled(state)
        if not state:
            self._preview_picture.set_paintable(None)
            self._preview_placeholder.set_visible(True)
        return False

    def _on_preview_toggled(self, btn: Gtk.ToggleButton) -> None:
        if self._updating_ui:
            return
        show = btn.get_active()
        self._preview_revealer.set_reveal_child(show)
        self._config.show_preview = show
        self._service.set_preview_enabled(show)
        self._apply_and_save_config()

    def _on_camera_selected(self, row: Adw.ComboRow, _pspec) -> None:
        if self._updating_ui or not self._cameras:
            return
        idx = row.get_selected()
        if 0 <= idx < len(self._cameras):
            self._config.camera_device = self._cameras[idx].path
            self._apply_and_save_config()

    def _on_player_selected(self, row: Adw.ComboRow, _pspec) -> None:
        if self._updating_ui:
            return
        idx = row.get_selected()
        if idx == 0 or idx > len(self._players):
            self._config.preferred_player = ""
        else:
            self._config.preferred_player = self._players[idx - 1].bus_name
        self._apply_and_save_config()

    def _on_music_platform_selected(self, row: Adw.ComboRow, _pspec) -> None:
        if self._updating_ui:
            return
        idx = row.get_selected()
        if 0 <= idx < len(DEFAULT_MUSIC_PLATFORMS):
            self._config.voice_default_music_service = DEFAULT_MUSIC_PLATFORMS[idx][0]
            self._apply_and_save_config()

    def _on_search_engine_selected(self, row: Adw.ComboRow, _pspec) -> None:
        if self._updating_ui:
            return
        idx = row.get_selected()
        if 0 <= idx < len(SEARCH_ENGINES):
            self._config.voice_search_engine = SEARCH_ENGINES[idx][0]
            self._apply_and_save_config()

    def _on_browser_selected(self, row: Adw.ComboRow, _pspec) -> None:
        if self._updating_ui:
            return
        idx = row.get_selected()
        if 0 <= idx < len(self._browsers):
            self._config.voice_browser = self._browsers[idx].command
            self._apply_and_save_config()

    def _on_whisper_model_selected(self, row: Adw.ComboRow, _pspec) -> None:
        if self._updating_ui:
            return
        idx = row.get_selected()
        if 0 <= idx < len(WHISPER_MODELS):
            self._config.voice_whisper_model = WHISPER_MODELS[idx][0]
            self._apply_and_save_config()
            self._update_voice_subtitles()

    def _on_language_selected(self, row: Adw.ComboRow, _pspec) -> None:
        if self._updating_ui:
            return
        idx = row.get_selected()
        if 0 <= idx < len(VOICE_LANGUAGES):
            self._config.voice_language = VOICE_LANGUAGES[idx][0]
            self._apply_and_save_config()

    def _on_mouse_tracking_mode_selected(self, row: Adw.ComboRow, _pspec) -> None:
        if self._updating_ui:
            return
        idx = row.get_selected()
        if 0 <= idx < len(_MOUSE_TRACKING_MODES):
            self._config.mouse_tracking_mode = _MOUSE_TRACKING_MODES[idx][0]
            self._apply_mode_layout()
            self._apply_and_save_config()

    def _on_mouse_mode_toggled(self, row: Adw.SwitchRow, _pspec) -> None:
        if self._updating_ui:
            return
        active = row.get_active()
        self._updating_ui = True
        try:
            if active:
                self._config.app_mode = "mouse"
                self._exp_picture_mode_row.set_active(False)
            elif self._config.app_mode == "mouse":
                self._config.app_mode = "mpris"
        finally:
            self._updating_ui = False

        self._last_action_text = ""
        self._action_value.set_label("—")
        self._apply_mode_layout()
        self._apply_and_save_config()
        if self._config.app_mode == "mpris":
            self._apply_players_update(self._players)

    def _on_picture_mode_toggled(self, row: Adw.SwitchRow, _pspec) -> None:
        if self._updating_ui:
            return
        active = row.get_active()
        self._updating_ui = True
        try:
            if active:
                self._config.app_mode = "picture"
                self._exp_mouse_mode_row.set_active(False)
            elif self._config.app_mode == "picture":
                self._config.app_mode = "mpris"
        finally:
            self._updating_ui = False

        self._last_action_text = ""
        self._action_value.set_label("—")
        self._apply_mode_layout()
        self._apply_and_save_config()
        if self._config.app_mode == "mpris":
            self._apply_players_update(self._players)

    def _on_return_to_mpris(self, _btn: Gtk.Button) -> None:
        self._updating_ui = True
        try:
            self._config.app_mode = "mpris"
            self._exp_mouse_mode_row.set_active(False)
            self._exp_picture_mode_row.set_active(False)
        finally:
            self._updating_ui = False

        self._last_action_text = ""
        self._action_value.set_label("—")
        self._apply_mode_layout()
        self._apply_and_save_config()
        self._apply_players_update(self._players)

    def _on_picture_date_format_changed(self, entry: Adw.EntryRow) -> None:
        if self._updating_ui:
            return
        raw = entry.get_text().strip()
        self._config.picture_date_format = raw or "dd-MM-yy"
        self._update_picture_path_preview()
        self._apply_and_save_config()

    def _on_open_pictures_folder(self, _btn: Gtk.Button) -> None:
        folder = build_picture_folder(date_format=self._config.picture_date_format)
        folder.mkdir(parents=True, exist_ok=True)
        try:
            subprocess.Popen(
                ["xdg-open", str(folder)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        except Exception as exc:
            logger.warning("Could not open pictures folder: %s", exc)

    def _update_voice_subtitles(self) -> None:
        if hasattr(self, "_tab_bridge_row"):
            if self._service.is_extension_connected:
                ext_ver = self._service.extension_version
                if ext_ver and ext_ver >= "0.2.1":
                    self._tab_bridge_row.set_subtitle(
                        f"Extension v{ext_ver} connected — FILO tab stack &amp; Spotify Web Connect ready"
                    )
                elif ext_ver and ext_ver >= "0.2.0":
                    self._tab_bridge_row.set_subtitle(
                        f"Extension v{ext_ver} connected — reload in chrome://extensions for Spotify Web Connect"
                    )
                else:
                    self._tab_bridge_row.set_subtitle(
                        "Extension connected (outdated — click Reload in chrome://extensions)"
                    )
            else:
                self._tab_bridge_row.set_subtitle(
                    "Managed window mode — load browser_extension/ in Chrome/Firefox for in-browser tabs"
                )
        if hasattr(self, "_whisper_model_row"):
            if self._config.experimental_voice_search and self._config.voice_auto_language:
                self._whisper_model_row.set_subtitle(
                    GLib.markup_escape_text(f"Status: {self._service.whisper_status}")
                )
            else:
                self._whisper_model_row.set_subtitle(
                    "Choose speed (base) or higher multilingual accuracy (small)"
                )

    def _on_about_clicked(self, _btn: Gtk.Button) -> None:
        cam_list = ", ".join(c.label for c in self._cameras) or "None detected"
        ext_state = (
            "Connected" if self._service.is_extension_connected else "Managed Window Fallback"
        )
        ok_mouse, mouse_msg = probe_mouse_backend()
        debug_lines = [
            f"Hand MPRIS: {__version__}",
            f"Python: {platform.python_version()}",
            f"GTK: {Gtk.get_major_version()}.{Gtk.get_minor_version()}.{Gtk.get_micro_version()}",
            f"Libadwaita: {Adw.get_major_version()}.{Adw.get_minor_version()}.{Adw.get_micro_version()}",
            f"Active Mode: {self._config.app_mode}",
            f"Cameras: {cam_list}",
            f"Voice Assistant: {'Enabled' if self._config.experimental_voice_search else 'Disabled'}",
            f"Auto-Detect Language (Whisper): {'Enabled (' + self._config.voice_whisper_model + ')' if self._config.voice_auto_language else 'Disabled'}",
            f"Default Play Platform: {self._config.voice_default_music_service}",
            f"Web Search Engine: {self._config.voice_search_engine}",
            f"Circular Index Volume (Exp): {'Enabled' if self._config.experimental_circular_volume else 'Disabled'}",
            f"Mouse Backend: {mouse_msg if ok_mouse else 'Unavailable (' + mouse_msg + ')'}",
            f"Picture Countdown: {self._config.picture_countdown_sec}s ({self._config.picture_date_format})",
            f"Tab Control: {ext_state}"
            + (f" (v{self._service.extension_version})" if self._service.extension_version else ""),
            f"Spotify Web Connect Tab: {'Detected' if self._service.has_spotify_web_tab else 'Not detected'}",
        ]

        about = Adw.AboutDialog(
            application_name="Hand MPRIS",
            application_icon="io.github.handmpris.Controller",
            developer_name="Fabricio Henrique",
            version=__version__,
            copyright="© 2026 Fabricio Henrique",
            license_type=Gtk.License.MIT_X11,
            website="https://github.com/Fabriciodevbranch/Hand-MPRIS",
            issue_url="https://github.com/Fabriciodevbranch/Hand-MPRIS/issues",
            developers=[
                "Fabricio Henrique — Architect of questionable ideas, fueled by caffeine, chaos, and an alarming amount of free time"
            ],
            comments=(
                "Control Linux MPRIS2 media players using real-time webcam hand gestures.\n\n"
                "Includes Open/Close Play &amp; Pause, anchor-based Left/Right track slides, "
                "continuous stepwise volume with PipeWire fallback, Spotify Web Connect control, "
                "an established multilingual Voice Assistant (YouTube Music, YouTube, Wikidata "
                "websites, Google/DuckDuckGo search, voice MPRIS, offline 8-language Whisper "
                "auto-detection) with a FILO tab stack, plus experimental v0.3.0 Mouse Control "
                "Mode, Picture Capture Mode, and Circular Index-Finger Volume."
            ),
            debug_info="\n".join(debug_lines),
            debug_info_filename="hand-mpris-debug.txt",
        )

        # Separate Third-Party Software / Legal page (kept out of Credits)
        about.add_legal_section(
            "MediaPipe (HandLandmarker)",
            "Google LLC",
            Gtk.License.APACHE_2_0,
            None,
        )
        about.add_legal_section(
            "OpenCV (opencv-python-headless)",
            "OpenCV Team",
            Gtk.License.APACHE_2_0,
            None,
        )
        about.add_legal_section(
            "GTK 4 & Libadwaita",
            "The GNOME Project",
            Gtk.License.LGPL_2_1,
            None,
        )
        about.add_legal_section(
            "dbus-next",
            "Tony Crisci &amp; Contributors",
            Gtk.License.MIT_X11,
            None,
        )
        about.add_legal_section(
            "python-evdev",
            "Georgi Valkov &amp; Contributors",
            Gtk.License.BSD_3,
            None,
        )
        about.add_legal_section(
            "faster-whisper & CTranslate2",
            "SYSTRAN &amp; OpenNMT Contributors",
            Gtk.License.MIT_X11,
            None,
        )
        about.add_legal_section(
            "SpeechRecognition & sounddevice",
            "Anthony Zhang / Matthias Geier",
            Gtk.License.BSD_3,
            None,
        )
        about.add_legal_section(
            "ytmusicapi",
            "sigma67 &amp; Contributors",
            Gtk.License.MIT_X11,
            None,
        )
        about.present(self)

    def _on_open_extension_folder(self, _btn: Gtk.Button) -> None:
        ext_dir = Path(__file__).resolve().parents[3] / "browser_extension"
        try:
            subprocess.Popen(
                ["xdg-open", str(ext_dir)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        except Exception as exc:
            logger.warning("Could not open extension folder: %s", exc)

    def _on_setting_changed(self, *args) -> None:
        if self._updating_ui:
            return
        source = args[0] if args else None

        self._config.mirror_video = self._mirror_row.get_active()
        self._config.fallback_system_volume = self._fallback_vol_row.get_active()
        self._config.require_open_for_motion = self._require_open_row.get_active()
        self._config.experimental_voice_search = self._voice_enable_row.get_active()
        self._config.voice_auto_language = self._auto_lang_row.get_active()
        self._config.experimental_circular_volume = self._exp_circular_vol_row.get_active()

        voice_on = self._config.experimental_voice_search
        auto_on = self._config.voice_auto_language
        self._music_platform_row.set_sensitive(voice_on)
        self._search_engine_row.set_sensitive(voice_on)
        self._browser_row.set_sensitive(voice_on)
        self._auto_lang_row.set_sensitive(voice_on)
        self._whisper_model_row.set_sensitive(voice_on and auto_on)
        self._lang_row.set_sensitive(voice_on and not auto_on)
        self._tab_bridge_row.set_sensitive(voice_on)

        self._config.swipe_sensitivity = self._swipe_sens_scale.get_value() / 100.0
        self._config.volume_sensitivity = self._vol_sens_scale.get_value() / 100.0
        self._config.volume_step_percent = int(round(self._vol_step_scale.get_value()))
        self._config.swipe_cooldown_sec = round(self._cooldown_scale.get_value(), 2)

        # Keep MPRIS & Picture responsiveness sliders synchronized
        if source is self._pic_resp_scale:
            resp = self._pic_resp_scale.get_value() / 100.0
            self._config.pose_responsiveness = resp
            self._updating_ui = True
            try:
                self._pose_resp_scale.set_value(resp * 100.0)
            finally:
                self._updating_ui = False
        else:
            resp = self._pose_resp_scale.get_value() / 100.0
            self._config.pose_responsiveness = resp
            self._updating_ui = True
            try:
                self._pic_resp_scale.set_value(resp * 100.0)
            finally:
                self._updating_ui = False

        # Mouse settings
        self._config.mouse_sensitivity = self._mouse_sens_scale.get_value() / 100.0
        self._config.mouse_smoothing = self._mouse_smooth_scale.get_value() / 100.0
        self._config.mouse_pinch_sensitivity = self._mouse_pinch_scale.get_value() / 100.0
        self._config.mouse_active_margin = self._mouse_margin_scale.get_value() / 100.0
        self._config.mouse_drag_enabled = self._mouse_drag_row.get_active()

        # Picture settings
        self._config.picture_countdown_sec = int(round(self._pic_countdown_scale.get_value()))

        self._apply_mode_layout()
        self._apply_and_save_config()
        self._update_voice_subtitles()

    def _on_reset_defaults(self, _btn: Gtk.Button) -> None:
        defaults = AppConfig()
        # Preserve current service switch state, selected camera, preview, and active mode
        defaults.service_enabled = self._config.service_enabled
        defaults.camera_device = self._config.camera_device
        defaults.show_preview = self._config.show_preview
        defaults.app_mode = self._config.app_mode
        self._config = defaults.clamp()
        self._sync_widgets_from_config()
        self._apply_and_save_config()

    def _on_reset_mouse_defaults(self, _btn: Gtk.Button) -> None:
        defaults = AppConfig()
        self._config.mouse_tracking_mode = defaults.mouse_tracking_mode
        self._config.mouse_sensitivity = defaults.mouse_sensitivity
        self._config.mouse_smoothing = defaults.mouse_smoothing
        self._config.mouse_pinch_sensitivity = defaults.mouse_pinch_sensitivity
        self._config.mouse_active_margin = defaults.mouse_active_margin
        self._config.mouse_drag_enabled = defaults.mouse_drag_enabled
        self._sync_widgets_from_config()
        self._apply_and_save_config()

    # ------------------------------------------------------------------
    # Worker Thread Callbacks -> Main Thread UI Updates
    # ------------------------------------------------------------------

    def _on_service_status(self, status: ServiceStatus) -> None:
        GLib.idle_add(self._apply_status_ui, status)

    def _apply_status_ui(self, status: ServiceStatus) -> bool:
        for cls in (
            "status-active",
            "status-listening",
            "status-countdown",
            "status-starting",
            "status-stopped",
            "status-error",
        ):
            self._status_pill.remove_css_class(cls)

        pose_text = status.pose_label or status.hand_pose.value

        if status.state == "Listening":
            self._status_pill.set_label("Listening…")
            self._status_pill.add_css_class("status-listening")
            self._service_subtitle.set_label(
                "Microphone open — speak your command & close finger"
            )
            self._pose_value.set_label(pose_text)
        elif status.state == "Countdown":
            secs = max(1, int(round(status.countdown_sec + 0.49)))
            self._status_pill.set_label(f"Snap in {secs}s…")
            self._status_pill.add_css_class("status-countdown")
            self._service_subtitle.set_label("Strike your pose — capturing automatically!")
            self._pose_value.set_label(pose_text)
        elif status.state == "Active":
            self._status_pill.set_label("Active")
            self._status_pill.add_css_class("status-active")
            cam_text = status.camera_path or "camera"
            fps_str = f" • {status.fps:.0f} FPS" if status.fps > 0 else ""
            if status.app_mode == "mouse":
                self._service_subtitle.set_label(f"Mouse tracking on {cam_text}{fps_str}")
                if status.mouse_backend:
                    self._player_value.set_label(status.mouse_backend)
                    self._mouse_backend_row.set_subtitle(
                        GLib.markup_escape_text(f"Active: {status.mouse_backend}")
                    )
            elif status.app_mode == "picture":
                self._service_subtitle.set_label(
                    f"Ready on {cam_text}{fps_str} — close open hand to snap"
                )
            else:
                self._service_subtitle.set_label(f"Tracking on {cam_text}{fps_str}")
            self._pose_value.set_label(pose_text)
        elif status.state == "Starting":
            self._status_pill.set_label("Starting…")
            self._status_pill.add_css_class("status-starting")
            self._service_subtitle.set_label("Initializing webcam and MediaPipe model…")
        elif status.state == "Error":
            self._status_pill.set_label("Error")
            self._status_pill.add_css_class("status-error")
            self._service_subtitle.set_label(status.error or "Camera error")
            self._updating_ui = True
            self._service_switch.set_active(False)
            self._updating_ui = False
            self._preview_picture.set_paintable(None)
            self._preview_placeholder.set_visible(True)
        else:
            self._status_pill.set_label("Stopped")
            self._status_pill.add_css_class("status-stopped")
            self._service_subtitle.set_label("Disabled — webcam is released")
            self._pose_value.set_label("Idle")
            self._preview_picture.set_paintable(None)
            self._preview_placeholder.set_visible(True)

        return False

    def _on_service_action(self, event: GestureEvent | None, result: ActionResult) -> None:
        self._last_action_text = result.detail
        self._last_action_ts = time.monotonic()
        GLib.idle_add(self._apply_action_ui, event, result)

    def _apply_action_ui(self, _event: GestureEvent | None, result: ActionResult) -> bool:
        self._action_value.set_label(result.detail)
        if result.action == "picture_capture":
            self._update_picture_path_preview()
        return False

    def _on_service_frame(
        self,
        bgr_frame: np.ndarray,
        hand_frame: HandFrame,
        snapshot: AnySnapshot,
    ) -> None:
        # Show last action caption on preview overlay for 2.2 seconds
        action_caption = (
            self._last_action_text
            if (time.monotonic() - self._last_action_ts) < 2.2
            else ""
        )
        rgb = render_preview_overlay(
            bgr_frame,
            hand_frame,
            snapshot,
            bottom_edge_guard=self._config.bottom_edge_guard,
            last_action_text=action_caption,
            is_listening=self._service.is_listening,
            circular_volume=self._config.experimental_circular_volume,
            mouse_tracking_mode=self._config.mouse_tracking_mode,
            mouse_active_margin=self._config.mouse_active_margin,
        )
        with self._frame_lock:
            self._pending_rgb = rgb
            if not self._frame_scheduled:
                self._frame_scheduled = True
                GLib.idle_add(self._paint_pending_frame)

    def _paint_pending_frame(self) -> bool:
        with self._frame_lock:
            rgb = self._pending_rgb
            self._pending_rgb = None
            self._frame_scheduled = False

        if rgb is None or not self._service.is_running:
            return False

        h, w, _ = rgb.shape
        raw_bytes = GLib.Bytes.new(rgb.tobytes())
        texture = Gdk.MemoryTexture.new(
            w,
            h,
            Gdk.MemoryFormat.R8G8B8,
            raw_bytes,
            w * 3,
        )
        self._preview_picture.set_paintable(texture)
        self._preview_placeholder.set_visible(False)
        return False

    def _on_close_request(self, _window: Gtk.Window) -> bool:
        if self._player_timer_id:
            GLib.source_remove(self._player_timer_id)
            self._player_timer_id = 0
        self._service.shutdown()
        try:
            self._config.save(self._config_path)
        except OSError:
            pass
        self._mpris.close()
        return False
