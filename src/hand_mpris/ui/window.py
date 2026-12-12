"""Main Lavender-themed GTK4 + Libadwaita window for Hand MPRIS."""

from __future__ import annotations

import logging
import platform
import subprocess
import threading
import time
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, GLib, Gtk, Pango  # noqa: E402

import numpy as np

from hand_mpris import __version__
from hand_mpris.camera import CameraDevice, list_cameras
from hand_mpris.config import AppConfig
from hand_mpris.gestures import GestureEvent, GestureSnapshot
from hand_mpris.mpris import ActionResult, MprisController, PlayerInfo
from hand_mpris.resolvers import DEFAULT_MUSIC_PLATFORMS, SEARCH_ENGINES
from hand_mpris.service import GestureService, ServiceStatus
from hand_mpris.tracker import HandFrame
from hand_mpris.ui.overlay import render_preview_overlay
from hand_mpris.voice_search import VOICE_LANGUAGES, BrowserOption, list_browsers
from hand_mpris.whisper_stt import WHISPER_MODELS

logger = logging.getLogger(__name__)


class HandMprisWindow(Adw.ApplicationWindow):
    """Desktop control center with Service Switch, Camera Selector, Sensitivity & Preview."""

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
        title_widget = Adw.WindowTitle(
            title="Hand MPRIS",
            subtitle="Gesture Media Controller",
        )
        header.set_title_widget(title_widget)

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

        main_box.append(self._build_service_hero_card())
        main_box.append(self._build_preview_section())
        main_box.append(self._build_video_and_media_group())
        main_box.append(self._build_sensitivity_group())
        main_box.append(self._build_experimental_group())
        main_box.append(self._build_gesture_legend())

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

        heading = Gtk.Label(label="Gesture Control Service", xalign=0.0)
        heading.add_css_class("title-3")
        self._service_subtitle = Gtk.Label(
            label="Disabled — webcam is released",
            xalign=0.0,
        )
        self._service_subtitle.add_css_class("dim-label")
        title_box.append(heading)
        title_box.append(self._service_subtitle)

        self._service_switch = Gtk.Switch()
        self._service_switch.set_valign(Gtk.Align.CENTER)
        self._service_switch.connect("state-set", self._on_service_switch_changed)

        top_row.append(title_box)
        top_row.append(self._service_switch)
        card.append(top_row)

        # Telemetry row: Active Player | Hand Pose | Last Action
        stats_row = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL,
            spacing=8,
            homogeneous=True,
        )
        self._player_value = self._make_telemetry_chip(stats_row, "MEDIA PLAYER", "None")
        self._pose_value = self._make_telemetry_chip(stats_row, "HAND POSE", "Idle")
        self._action_value = self._make_telemetry_chip(stats_row, "LAST ACTION", "—")
        card.append(stats_row)

        return card

    def _make_telemetry_chip(
        self, parent: Gtk.Box, label_text: str, initial_value: str
    ) -> Gtk.Label:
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
        return val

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
        group = Adw.PreferencesGroup(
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
        group.add(self._camera_row)

        # Mirror video toggle
        self._mirror_row = Adw.SwitchRow(
            title="Mirror Camera Horizontally",
            subtitle="Matches physical left/right hand direction to screen preview",
        )
        self._mirror_row.connect("notify::active", self._on_setting_changed)
        group.add(self._mirror_row)

        # Target MPRIS player ComboRow
        self._player_model = Gtk.StringList()
        self._player_row = Adw.ComboRow(
            title="Target Media Player",
            subtitle="Auto selects whichever MPRIS player is currently playing",
            model=self._player_model,
        )
        self._player_row.connect("notify::selected", self._on_player_selected)
        group.add(self._player_row)

        # System volume fallback toggle
        self._fallback_vol_row = Adw.SwitchRow(
            title="System Volume Fallback (PipeWire)",
            subtitle="Adjusts system audio if the active player does not support MPRIS volume",
        )
        self._fallback_vol_row.connect("notify::active", self._on_setting_changed)
        group.add(self._fallback_vol_row)

        return group

    def _build_sensitivity_group(self) -> Gtk.Widget:
        group = Adw.PreferencesGroup(
            title="Gesture Sensitivity",
            description="Fine-tune thresholds live while testing gestures",
        )

        reset_btn = Gtk.Button(label="Reset Defaults")
        reset_btn.add_css_class("lavender-reset-btn")
        reset_btn.set_valign(Gtk.Align.CENTER)
        reset_btn.connect("clicked", self._on_reset_defaults)
        group.set_header_suffix(reset_btn)

        self._swipe_sens_scale, self._swipe_sens_badge = self._add_slider_row(
            group,
            title="Swipe Sensitivity (Left / Right)",
            subtitle="Higher = triggers Next/Previous with shorter hand motion",
            min_val=10,
            max_val=100,
            step=5,
            fmt=lambda v: f"{int(round(v))}%",
        )

        self._vol_sens_scale, self._vol_sens_badge = self._add_slider_row(
            group,
            title="Volume Sensitivity (Up / Down)",
            subtitle="Higher = faster continuous stepwise volume response",
            min_val=10,
            max_val=100,
            step=5,
            fmt=lambda v: f"{int(round(v))}%",
        )

        self._vol_step_scale, self._vol_step_badge = self._add_slider_row(
            group,
            title="Volume Step Size",
            subtitle="Percentage raised or lowered per continuous vertical step",
            min_val=2,
            max_val=15,
            step=1,
            fmt=lambda v: f"{int(round(v))}%",
        )

        self._pose_resp_scale, self._pose_resp_badge = self._add_slider_row(
            group,
            title="Open / Close Responsiveness",
            subtitle="Higher = faster Play/Pause trigger; lower = stricter against jitter",
            min_val=10,
            max_val=100,
            step=5,
            fmt=lambda v: f"{int(round(v))}%",
        )

        self._cooldown_scale, self._cooldown_badge = self._add_slider_row(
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

    def _add_slider_row(
        self,
        group: Adw.PreferencesGroup,
        title: str,
        subtitle: str,
        min_val: float,
        max_val: float,
        step: float,
        fmt,
    ) -> tuple[Gtk.Scale, Gtk.Label]:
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
            self._on_setting_changed()

        scale.connect("value-changed", _on_changed)

        controls.append(scale)
        controls.append(badge)
        row.add_suffix(controls)
        group.add(row)
        return scale, badge

    def _build_experimental_group(self) -> Gtk.Widget:
        group = Adw.PreferencesGroup(
            title="Experimental Features",
            description="Disabled by default — opt in to enable flexible voice commands &amp; tab control",
        )

        self._voice_enable_row = Adw.SwitchRow(
            title="One-Finger Voice Assistant",
            subtitle="Play music (YT Music), videos (YouTube), open websites, search Google, or control MPRIS",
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

        # Auto-detect speech language toggle (local faster-whisper, OFF by default)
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

    def _build_gesture_legend(self) -> Gtk.Widget:
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        card.add_css_class("lavender-card")

        title = Gtk.Label(label="Gesture Guide", xalign=0.0)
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
            ("1 Finger Open", "Voice Listen (Exp.)"),
            ("1 Finger → Close", "Run Voice Command (Exp.)"),
            ("2 Fingers Open", "Close Voice Tab (Exp.)"),
        ]
        for idx, (gesture, action) in enumerate(items):
            chip = Gtk.Label(label=f"{gesture}  →  {action}", xalign=0.0)
            chip.add_css_class("gesture-legend-chip")
            grid.attach(chip, idx % 2, idx // 2, 1, 1)

        card.append(grid)
        return card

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

            # Experimental voice assistant controls
            exp_on = self._config.experimental_voice_search
            auto_on = self._config.voice_auto_language
            self._voice_enable_row.set_active(exp_on)
            self._auto_lang_row.set_active(auto_on)
            self._music_platform_row.set_sensitive(exp_on)
            self._search_engine_row.set_sensitive(exp_on)
            self._browser_row.set_sensitive(exp_on)
            self._auto_lang_row.set_sensitive(exp_on)
            self._whisper_model_row.set_sensitive(exp_on and auto_on)
            self._lang_row.set_sensitive(exp_on and not auto_on)
            self._tab_bridge_row.set_sensitive(exp_on)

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

            if exp_on:
                self._service.update_config(self._config)
            self._update_experimental_subtitles()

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
        finally:
            self._updating_ui = False

    def _apply_and_save_config(self) -> None:
        self._config.clamp()
        self._service.update_config(self._config)
        try:
            self._config.save(self._config_path)
        except OSError as exc:
            logger.warning("Failed to save config: %s", exc)

    # ------------------------------------------------------------------
    # Camera & Player Discovery
    # ------------------------------------------------------------------

    def _refresh_cameras(self, initial: bool = False) -> None:
        self._cameras = list_cameras()
        self._updating_ui = True
        try:
            # Rebuild StringList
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
        self._update_experimental_subtitles()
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
            self._update_experimental_subtitles()

    def _on_language_selected(self, row: Adw.ComboRow, _pspec) -> None:
        if self._updating_ui:
            return
        idx = row.get_selected()
        if 0 <= idx < len(VOICE_LANGUAGES):
            self._config.voice_language = VOICE_LANGUAGES[idx][0]
            self._apply_and_save_config()

    def _update_experimental_subtitles(self) -> None:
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
                    f"Status: {self._service.whisper_status}"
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
        debug_lines = [
            f"Hand MPRIS: {__version__}",
            f"Python: {platform.python_version()}",
            f"GTK: {Gtk.get_major_version()}.{Gtk.get_minor_version()}.{Gtk.get_micro_version()}",
            f"Libadwaita: {Adw.get_major_version()}.{Adw.get_minor_version()}.{Adw.get_micro_version()}",
            f"Cameras: {cam_list}",
            f"Experimental Voice Search: {'Enabled' if self._config.experimental_voice_search else 'Disabled'}",
            f"Auto-Detect Language (Whisper): {'Enabled (' + self._config.voice_whisper_model + ')' if self._config.voice_auto_language else 'Disabled'}",
            f"Tab Control: {ext_state}",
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
                "Supports Open/Close Play &amp; Pause, anchor-based Left/Right track slides, "
                "continuous stepwise volume with PipeWire fallback, and optional "
                "one-finger voice YouTube search (with local 8-language Whisper auto-detection) "
                "plus two-finger targeted tab closing."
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

    def _on_setting_changed(self, *_args) -> None:
        if self._updating_ui:
            return
        self._config.mirror_video = self._mirror_row.get_active()
        self._config.fallback_system_volume = self._fallback_vol_row.get_active()
        self._config.require_open_for_motion = self._require_open_row.get_active()
        self._config.experimental_voice_search = self._voice_enable_row.get_active()
        self._config.voice_auto_language = self._auto_lang_row.get_active()
        exp_on = self._config.experimental_voice_search
        auto_on = self._config.voice_auto_language
        self._music_platform_row.set_sensitive(exp_on)
        self._search_engine_row.set_sensitive(exp_on)
        self._browser_row.set_sensitive(exp_on)
        self._auto_lang_row.set_sensitive(exp_on)
        self._whisper_model_row.set_sensitive(exp_on and auto_on)
        self._lang_row.set_sensitive(exp_on and not auto_on)
        self._tab_bridge_row.set_sensitive(exp_on)
        self._config.swipe_sensitivity = self._swipe_sens_scale.get_value() / 100.0
        self._config.volume_sensitivity = self._vol_sens_scale.get_value() / 100.0
        self._config.volume_step_percent = int(round(self._vol_step_scale.get_value()))
        self._config.pose_responsiveness = self._pose_resp_scale.get_value() / 100.0
        self._config.swipe_cooldown_sec = round(self._cooldown_scale.get_value(), 2)
        self._apply_and_save_config()
        self._update_experimental_subtitles()

    def _on_reset_defaults(self, _btn: Gtk.Button) -> None:
        defaults = AppConfig()
        # Preserve current service switch state and selected camera
        defaults.service_enabled = self._config.service_enabled
        defaults.camera_device = self._config.camera_device
        defaults.show_preview = self._config.show_preview
        self._config = defaults.clamp()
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
            "status-starting",
            "status-stopped",
            "status-error",
        ):
            self._status_pill.remove_css_class(cls)

        if status.state == "Listening":
            self._status_pill.set_label("Listening…")
            self._status_pill.add_css_class("status-listening")
            self._service_subtitle.set_label(
                "Microphone open — speak your YouTube search & close finger"
            )
            self._pose_value.set_label(status.hand_pose.value)
        elif status.state == "Active":
            self._status_pill.set_label("Active")
            self._status_pill.add_css_class("status-active")
            cam_text = status.camera_path or "camera"
            fps_str = f" • {status.fps:.0f} FPS" if status.fps > 0 else ""
            self._service_subtitle.set_label(f"Tracking on {cam_text}{fps_str}")
            self._pose_value.set_label(status.hand_pose.value)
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

    def _on_service_action(self, event: GestureEvent, result: ActionResult) -> None:
        self._last_action_text = result.detail
        self._last_action_ts = time.monotonic()
        GLib.idle_add(self._apply_action_ui, event, result)

    def _apply_action_ui(self, _event: GestureEvent, result: ActionResult) -> bool:
        self._action_value.set_label(result.detail)
        return False

    def _on_service_frame(
        self,
        bgr_frame: np.ndarray,
        hand_frame: HandFrame,
        snapshot: GestureSnapshot,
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
