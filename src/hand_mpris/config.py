"""Configuration dataclass and JSON persistence for Hand MPRIS."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path


from hand_mpris.platform_info import is_windows

VALID_UI_THEMES: tuple[str, ...] = ("lavender", "pink", "blue", "olive", "dark")
VALID_CAMERA_FORMATS: tuple[str, ...] = ("auto", "mjpeg", "yuyv")


def default_config_path() -> Path:
    if is_windows():
        appdata = os.environ.get("APPDATA")
        base = Path(appdata) if appdata else Path.home() / "AppData" / "Roaming"
        return base / "hand-mpris" / "config.json"
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg) if xdg else Path.home() / ".config"
    return base / "hand-mpris" / "config.json"


def default_model_path() -> Path:
    """Locate the bundled MediaPipe hand_landmarker.task model."""
    # Check relative to project root (src/hand_mpris/config.py -> ../../assets)
    project_root = Path(__file__).resolve().parents[2]
    candidate = project_root / "assets" / "hand_landmarker.task"
    if candidate.exists():
        return candidate
    if is_windows():
        local_appdata = os.environ.get("LOCALAPPDATA")
        base = Path(local_appdata) if local_appdata else Path.home() / "AppData" / "Local"
        return base / "hand-mpris" / "hand_landmarker.task"
    xdg_data = os.environ.get("XDG_DATA_HOME")
    base = Path(xdg_data) if xdg_data else Path.home() / ".local" / "share"
    return base / "hand-mpris" / "hand_landmarker.task"


@dataclass
class AppConfig:
    """User-configurable settings for camera, MPRIS, Voice Assistant, and v0.3.0 experimental modes."""

    # Appearance
    ui_theme: str = "lavender"  # "lavender" (default), "pink", "blue", "olive", or "dark"

    # Service & camera
    service_enabled: bool = False
    camera_device: str = ""  # e.g., "/dev/video2" or "" for auto-select first available
    mirror_video: bool = True
    show_preview: bool = True
    show_tracking_overlay: bool = True
    frame_width: int = 640
    frame_height: int = 480
    target_fps: int = 30
    camera_format: str = "auto"  # "auto" (default), "mjpeg", or "yuyv" (YUY2 on Windows)

    # Sensitivity settings (0.1 = least sensitive / requires larger motion, 1.0 = most sensitive)
    swipe_sensitivity: float = 0.55
    volume_sensitivity: float = 0.60
    volume_step_percent: int = 5  # 2..15% per continuous step
    pose_responsiveness: float = 0.65  # Higher = fewer debounce frames for Open/Close
    swipe_cooldown_sec: float = 0.90  # Cooldown after Left/Right swipe to prevent return bounce

    # Gesture guards
    entry_grace_sec: float = 0.30
    open_close_window_sec: float = 1.00
    bottom_edge_guard: float = 0.85  # Ignore downward motion below 85% frame height
    require_open_for_motion: bool = True

    # Operating mode: "mpris" (default), "mouse" (experimental), "picture" (experimental)
    app_mode: str = "mpris"

    # Media control
    preferred_player: str = ""  # Empty = auto-pick playing/active player
    fallback_system_volume: bool = True

    # Voice Assistant (graduated out of experimental in v0.3.0)
    # Field name `experimental_voice_search` is preserved for backward-compatible config.json.
    experimental_voice_search: bool = False  # Opt-in toggle in Voice Assistant section
    voice_browser: str = ""  # Browser command (e.g. "google-chrome", "firefox") or "" for default
    voice_language: str = "en-US"  # BCP-47 speech recognition locale (when auto-detect is OFF)
    voice_auto_language: bool = False  # Optional local Whisper auto-language detection (OFF by default)
    voice_whisper_model: str = "base"  # "base" (fast) or "small" (accurate)
    voice_default_music_service: str = "ytmusic"  # "ytmusic" (default) or "youtube"
    voice_search_engine: str = "google"  # "google" (default) or "duckduckgo"
    voice_site_shortcuts: dict[str, str] = field(default_factory=dict)  # User custom site aliases

    # Experimental v0.3.0: Circular index-finger volume (replaces Up/Down volume when enabled)
    experimental_circular_volume: bool = False

    # Experimental v0.3.0: Mouse Control Mode settings
    mouse_primary_hand: str = "right"  # "right" (default) or "left"; secondary hand triggers scroll
    mouse_tracking_mode: str = "relative"  # "relative" (default trackpad) or "absolute" (screen map)
    mouse_sensitivity: float = 0.55  # 0.1..1.0 cursor speed (relative mode)
    mouse_smoothing: float = 0.55  # 0.0..1.0 pointer smoothing against jitter
    mouse_pinch_sensitivity: float = 0.55  # 0.1..1.0 thumb+index / thumb+middle pinch threshold
    mouse_active_margin: float = 0.15  # 0.05..0.30 frame edge inset for absolute screen mapping
    mouse_drag_enabled: bool = True  # Hold thumb+index circle to drag

    # Experimental v0.3.0: Picture Capture Mode settings
    picture_countdown_sec: int = 3  # 1..15 seconds countdown after Open -> Closed hand
    picture_date_format: str = "dd-MM-yy"  # Date token pattern for folder & filename

    def clamp(self) -> "AppConfig":
        """Ensure all numeric values stay within safe operational bounds."""
        if self.ui_theme not in VALID_UI_THEMES:
            self.ui_theme = "lavender"
        if self.app_mode not in ("mpris", "mouse", "picture"):
            self.app_mode = "mpris"
        self.swipe_sensitivity = max(0.1, min(1.0, float(self.swipe_sensitivity)))
        self.volume_sensitivity = max(0.1, min(1.0, float(self.volume_sensitivity)))
        self.volume_step_percent = max(2, min(15, int(round(self.volume_step_percent))))
        self.pose_responsiveness = max(0.1, min(1.0, float(self.pose_responsiveness)))
        self.swipe_cooldown_sec = max(0.3, min(2.0, float(self.swipe_cooldown_sec)))
        self.entry_grace_sec = max(0.0, min(1.0, float(self.entry_grace_sec)))
        self.open_close_window_sec = max(0.4, min(2.5, float(self.open_close_window_sec)))
        self.bottom_edge_guard = max(0.65, min(0.98, float(self.bottom_edge_guard)))
        self.frame_width = max(320, min(1920, int(self.frame_width)))
        self.frame_height = max(240, min(1080, int(self.frame_height)))
        self.target_fps = max(10, min(60, int(self.target_fps)))
        fmt_norm = str(self.camera_format or "auto").strip().lower()
        if fmt_norm == "mjpg":
            fmt_norm = "mjpeg"
        elif fmt_norm == "yuy2":
            fmt_norm = "yuyv"
        self.camera_format = fmt_norm if fmt_norm in VALID_CAMERA_FORMATS else "auto"
        self.show_tracking_overlay = bool(self.show_tracking_overlay)
        if self.voice_whisper_model not in ("base", "small"):
            self.voice_whisper_model = "base"
        if self.voice_default_music_service not in ("ytmusic", "youtube"):
            self.voice_default_music_service = "ytmusic"
        if self.voice_search_engine not in ("google", "duckduckgo"):
            self.voice_search_engine = "google"
        if not isinstance(self.voice_site_shortcuts, dict):
            self.voice_site_shortcuts = {}
        self.experimental_circular_volume = bool(self.experimental_circular_volume)
        if str(self.mouse_primary_hand or "right").strip().lower() not in ("right", "left"):
            self.mouse_primary_hand = "right"
        else:
            self.mouse_primary_hand = str(self.mouse_primary_hand).strip().lower()
        if self.mouse_tracking_mode not in ("relative", "absolute"):
            self.mouse_tracking_mode = "relative"
        self.mouse_sensitivity = max(0.1, min(1.0, float(self.mouse_sensitivity)))
        self.mouse_smoothing = max(0.0, min(1.0, float(self.mouse_smoothing)))
        self.mouse_pinch_sensitivity = max(0.1, min(1.0, float(self.mouse_pinch_sensitivity)))
        self.mouse_active_margin = max(0.05, min(0.30, float(self.mouse_active_margin)))
        self.mouse_drag_enabled = bool(self.mouse_drag_enabled)
        self.picture_countdown_sec = max(1, min(15, int(round(self.picture_countdown_sec))))
        if not isinstance(self.picture_date_format, str) or not self.picture_date_format.strip():
            self.picture_date_format = "dd-MM-yy"
        else:
            self.picture_date_format = self.picture_date_format.strip()
        return self

    # Derived thresholds computed from intuitive 0.1..1.0 sensitivity sliders
    @property
    def swipe_threshold_palm_units(self) -> float:
        """Normalized palm-size displacement required to trigger a left/right slide.
        Higher sensitivity -> smaller required displacement.
        """
        # sensitivity 0.1 -> 1.35 palm lengths, sensitivity 1.0 -> 0.40 palm lengths
        return 1.35 - ((self.swipe_sensitivity - 0.1) / 0.9) * 0.95

    @property
    def volume_step_palm_units(self) -> float:
        """Normalized vertical palm displacement per continuous volume step.
        Higher sensitivity -> smaller vertical travel per volume step.
        """
        # sensitivity 0.1 -> 0.60 palm lengths, sensitivity 1.0 -> 0.14 palm lengths
        return 0.60 - ((self.volume_sensitivity - 0.1) / 0.9) * 0.46

    @property
    def circular_volume_step_rad(self) -> float:
        """Signed radians of circular index-finger sweep per volume step.
        Higher volume_sensitivity -> smaller angular sweep per step.
        """
        # sensitivity 0.1 -> 4.7 rad (~270°), sensitivity 1.0 -> 1.25 rad (~72°)
        return 4.70 - ((self.volume_sensitivity - 0.1) / 0.9) * 3.45

    @property
    def mouse_pinch_threshold_palm_units(self) -> float:
        """Thumb-to-fingertip distance (in palm units) to engage a pinch click.
        Higher sensitivity -> slightly wider threshold (easier to click).
        """
        # sensitivity 0.1 -> 0.24 palm units, sensitivity 1.0 -> 0.48 palm units
        return 0.24 + ((self.mouse_pinch_sensitivity - 0.1) / 0.9) * 0.24

    @property
    def mouse_relative_gain(self) -> float:
        """Pixel multiplier per unit normalized hand motion in relative mouse mode."""
        # sensitivity 0.1 -> 800 px/frame-width, sensitivity 1.0 -> 3600 px/frame-width
        return 800.0 + ((self.mouse_sensitivity - 0.1) / 0.9) * 2800.0

    @property
    def pose_debounce_frames(self) -> int:
        """Consecutive frames needed to confirm OPEN/CLOSED pose.
        Higher responsiveness -> fewer frames (6 down to 2).
        """
        frames = round(6 - ((self.pose_responsiveness - 0.1) / 0.9) * 4)
        return max(2, min(6, int(frames)))

    def save(self, path: Path | None = None) -> Path:
        import tempfile

        target = path or default_config_path()
        target.parent.mkdir(parents=True, exist_ok=True)
        self.clamp()
        fd, tmp_name = tempfile.mkstemp(
            prefix=f".{target.name}.",
            suffix=".tmp",
            dir=str(target.parent),
        )
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(asdict(self), fh, indent=2)
                fh.write("\n")
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp_path, target)
            return target
        except Exception:
            try:
                if tmp_path.exists():
                    tmp_path.unlink()
            except OSError:
                pass
            raise

    @classmethod
    def load(cls, path: Path | None = None) -> "AppConfig":
        target = path or default_config_path()
        if not target.exists():
            return cls().clamp()
        try:
            with target.open("r", encoding="utf-8") as fh:
                raw = json.load(fh)
        except (OSError, json.JSONDecodeError):
            return cls().clamp()
        if not isinstance(raw, dict):
            return cls().clamp()
        # Support reading v2.0 structured config files transparently
        if raw.get("schema_version") == 2 and isinstance(raw.get("core"), dict):
            from hand_mpris.plugin_runtime.config_migration import VersionedConfig

            return VersionedConfig.from_dict(raw).to_legacy_app_config()
        valid_names = {f.name for f in fields(cls)}
        filtered = {k: v for k, v in raw.items() if k in valid_names}
        try:
            return cls(**filtered).clamp()
        except TypeError:
            return cls().clamp()
