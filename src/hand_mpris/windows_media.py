"""Windows native media (GSMTC) and system volume (WASAPI / pycaw) controller.

Provides the exact same thread-safe interface as Linux's ``MprisController`` so
``GestureService`` and the PySide6 UI run identically on both operating systems.
"""

from __future__ import annotations

import asyncio
import logging
import threading
from typing import Any, Callable

from hand_mpris.mpris import (
    ActionResult,
    MediaTrackStatus,
    PlayerInfo,
    select_target_player,
)

logger = logging.getLogger(__name__)

# Win32 Virtual-Key codes for media & volume fallback
_VK_VOLUME_DOWN = 0xAE
_VK_VOLUME_UP = 0xAF
_VK_MEDIA_NEXT_TRACK = 0xB0
_VK_MEDIA_PREV_TRACK = 0xB1
_VK_MEDIA_PLAY_PAUSE = 0xB3
_KEYEVENTF_EXTENDEDKEY = 0x0001
_KEYEVENTF_KEYUP = 0x0002

# Map GSMTC GlobalSystemMediaTransportControlsSessionPlaybackStatus ints -> MPRIS strings
_GSMTC_STATUS_MAP: dict[int, str] = {
    0: "Stopped",   # Closed
    1: "Stopped",   # Opened
    2: "Paused",    # Changing
    3: "Stopped",   # Stopped
    4: "Playing",   # Playing
    5: "Paused",    # Paused
}

_FRIENDLY_APP_NAMES: dict[str, str] = {
    "chrome": "Chrome",
    "msedge": "Microsoft Edge",
    "firefox": "Firefox",
    "spotify": "Spotify",
    "vlc": "VLC",
    "brave": "Brave",
    "opera": "Opera",
    "vivaldi": "Vivaldi",
    "itunes": "iTunes",
    "music.ui": "Media Player",
    "microsoft.zunemusic": "Media Player",
}


def prettify_windows_app_id(app_id: str) -> str:
    """Turn a Windows AUMID or executable path into a friendly player name."""
    raw = (app_id or "").strip()
    if not raw:
        return "Windows Media"
    # Strip trailing !AppId or directory segments
    base = raw.split("!")[0].replace("\\", "/").rsplit("/", 1)[-1]
    if base.lower().endswith(".exe"):
        base = base[:-4]
    low = base.lower()
    for needle, pretty in _FRIENDLY_APP_NAMES.items():
        if needle in low:
            return pretty
    # UWP packages often look like "SpotifyAB.SpotifyMusic_zpdnekdrzrea0"
    clean = base.split("_")[0].split(".")[-1]
    return clean.capitalize() if clean else raw


def _send_win32_vk(vk_code: int) -> bool:
    """Tap a single Win32 virtual key via keybd_event (zero external deps)."""
    try:
        import ctypes

        user32 = ctypes.windll.user32
        user32.keybd_event(vk_code, 0, _KEYEVENTF_EXTENDEDKEY, 0)
        user32.keybd_event(vk_code, 0, _KEYEVENTF_EXTENDEDKEY | _KEYEVENTF_KEYUP, 0)
        return True
    except Exception as exc:
        logger.debug("Win32 keybd_event(0x%X) failed: %s", vk_code, exc)
        return False


class WindowsSystemVolumeController:
    """Controls Windows master volume via WASAPI (pycaw), falling back to Win32 keys."""

    def __init__(
        self,
        endpoint_factory: Callable[[], Any] | None = None,
        vk_sender: Callable[[int], bool] = _send_win32_vk,
    ) -> None:
        self._endpoint_factory = endpoint_factory
        self._vk_sender = vk_sender

    @property
    def backend_name(self) -> str:
        if self._endpoint_factory is not None:
            return "Windows WASAPI"
        try:
            import pycaw  # noqa: F401

            return "Windows WASAPI"
        except ImportError:
            return "Win32 Volume Keys"

    def _get_endpoint(self) -> Any | None:
        if self._endpoint_factory is not None:
            return self._endpoint_factory()
        try:
            from ctypes import POINTER, cast
            import comtypes
            from comtypes import CLSCTX_ALL
            from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume

            try:
                comtypes.CoInitialize()
            except Exception:
                pass
            devices = AudioUtilities.GetSpeakers()
            interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
            return cast(interface, POINTER(IAudioEndpointVolume))
        except Exception as exc:
            logger.debug("pycaw WASAPI endpoint unavailable: %s", exc)
            return None

    def get_volume(self) -> tuple[float | None, str]:
        """Read current Windows master volume as a 0.0..1.0 scalar."""
        endpoint = self._get_endpoint()
        if endpoint is not None:
            try:
                level = float(endpoint.GetMasterVolumeLevelScalar())
                return max(0.0, min(1.0, level)), "Windows WASAPI"
            except Exception as exc:
                logger.debug("WASAPI get_volume failed: %s", exc)
        return None, self.backend_name

    def adjust_volume(self, delta_percent: int) -> tuple[bool, float | None, str]:
        """Adjust Windows master volume by delta_percent (+/-)."""
        step = int(delta_percent)
        if step == 0:
            return True, None, self.backend_name

        endpoint = self._get_endpoint()
        if endpoint is not None:
            try:
                current = float(endpoint.GetMasterVolumeLevelScalar())
                target = max(0.0, min(1.0, current + (step / 100.0)))
                endpoint.SetMasterVolumeLevelScalar(target, None)
                return True, target, "Windows WASAPI"
            except Exception as exc:
                logger.warning("WASAPI volume adjustment failed (%s); using key fallback", exc)

        # Fallback: Win32 VK_VOLUME_UP / VK_VOLUME_DOWN (~2% per tap)
        vk = _VK_VOLUME_UP if step > 0 else _VK_VOLUME_DOWN
        taps = max(1, round(abs(step) / 2))
        ok = all(self._vk_sender(vk) for _ in range(taps))
        return ok, None, "Win32 Volume Keys"


class WindowsMediaController:
    """Thread-safe Windows GSMTC media controller with Win32 media-key & WASAPI fallback."""

    def __init__(
        self,
        system_volume: WindowsSystemVolumeController | None = None,
        vk_sender: Callable[[int], bool] = _send_win32_vk,
        session_manager_provider: Callable[[], Any] | None = None,
    ) -> None:
        self._system_volume = system_volume or WindowsSystemVolumeController()
        self._vk_sender = vk_sender
        self._session_manager_provider = session_manager_provider
        self._loop = asyncio.new_event_loop()
        self._lock = threading.Lock()
        self._closed = False
        self._thread = threading.Thread(
            target=self._run_loop,
            name="hand-mpris-winrt",
            daemon=True,
        )
        self._thread.start()

    def _run_loop(self) -> None:
        asyncio.set_event_loop(self._loop)
        self._loop.run_forever()

    def _submit(self, coro, timeout: float = 2.5):
        if self._closed:
            raise RuntimeError("WindowsMediaController is closed")
        fut = asyncio.run_coroutine_threadsafe(coro, self._loop)
        return fut.result(timeout=timeout)

    async def _get_manager(self) -> Any | None:
        if self._session_manager_provider is not None:
            res = self._session_manager_provider()
            if asyncio.iscoroutine(res):
                return await res
            return res
        try:
            from winrt.windows.media.control import (
                GlobalSystemMediaTransportControlsSessionManager as SessionManager,
            )

            return await SessionManager.request_async()
        except Exception as exc:
            logger.debug("Windows GSMTC unavailable: %s", exc)
            return None

    async def _get_sessions(self) -> list[tuple[PlayerInfo, Any]]:
        mgr = await self._get_manager()
        if mgr is None:
            return []
        out: list[tuple[PlayerInfo, Any]] = []
        try:
            raw_sessions = list(mgr.get_sessions() or [])
        except Exception:
            raw_sessions = []
        for sess in raw_sessions:
            try:
                app_id = str(getattr(sess, "source_app_user_model_id", "") or "")
                pb_info = sess.get_playback_info()
                raw_status = int(getattr(pb_info, "playback_status", 3))
                status = _GSMTC_STATUS_MAP.get(raw_status, "Stopped")
                info = PlayerInfo(
                    bus_name=app_id or "windows.media",
                    identity=prettify_windows_app_id(app_id),
                    playback_status=status,
                )
                out.append((info, sess))
            except Exception:
                continue
        return out

    async def _list_players_async(self) -> list[PlayerInfo]:
        return [info for info, _ in await self._get_sessions()]

    async def _call_session_action_async(
        self,
        action: str,
        method_name: str,
        fallback_vk: int,
        preferred_player: str,
    ) -> ActionResult:
        sessions = await self._get_sessions()
        infos = [info for info, _ in sessions]
        target_info = select_target_player(infos, preferred_player)

        if target_info is not None:
            for info, sess in sessions:
                if info.bus_name == target_info.bus_name:
                    try:
                        fn = getattr(sess, method_name, None)
                        if fn is not None:
                            ok = bool(await fn())
                            if ok:
                                return ActionResult(
                                    True,
                                    action,
                                    info.short_name,
                                    f"{action.capitalize()} -> {info.short_name}",
                                )
                    except Exception as exc:
                        logger.debug("GSMTC %s failed on %s: %s", method_name, info.short_name, exc)
                    break

        # Fallback: Win32 media key so global players still respond even without GSMTC
        if self._vk_sender(fallback_vk):
            return ActionResult(
                True,
                action,
                "Windows Media",
                f"{action.capitalize()} -> Windows Media Key",
            )
        return ActionResult(False, action, "", "No active Windows media session")

    async def _get_media_status_async(
        self,
        preferred_player: str = "",
        fallback_system: bool = True,
    ) -> MediaTrackStatus:
        sessions = await self._get_sessions()
        infos = [info for info, _ in sessions]
        target_info = select_target_player(infos, preferred_player)

        title = artist = album = ""
        art_bytes: bytes | None = None
        position_sec: float | None = None
        duration_sec: float | None = None

        if target_info is not None:
            target_sess = next(
                (sess for info, sess in sessions if info.bus_name == target_info.bus_name),
                None,
            )
            if target_sess is not None:
                try:
                    fn = getattr(target_sess, "try_get_media_properties_async", None)
                    if fn is not None:
                        props = await fn()
                        if props is not None:
                            title = str(getattr(props, "title", "") or "").strip()
                            artist = str(getattr(props, "artist", "") or "").strip()
                            album = str(getattr(props, "album_title", "") or "").strip()
                            thumb = getattr(props, "thumbnail", None)
                            if thumb is not None and hasattr(thumb, "open_read_async"):
                                try:
                                    stream = await thumb.open_read_async()
                                    size = int(getattr(stream, "size", 0) or 0)
                                    if 0 < size <= 2_000_000:
                                        from winrt.windows.storage.streams import DataReader

                                        reader = DataReader(stream)
                                        await reader.load_async(size)
                                        buf = bytearray(size)
                                        reader.read_bytes(buf)
                                        art_bytes = bytes(buf)
                                except Exception:
                                    art_bytes = None
                except Exception as exc:
                    logger.debug("GSMTC media properties failed: %s", exc)

                try:
                    tl_fn = getattr(target_sess, "get_timeline_properties", None)
                    if tl_fn is not None:
                        tl = tl_fn()
                        if tl is not None:
                            pos = getattr(tl, "position", None)
                            end = getattr(tl, "end_time", None)
                            if pos is not None and hasattr(pos, "total_seconds"):
                                p_sec = float(pos.total_seconds())
                                if p_sec >= 0.0:
                                    position_sec = p_sec
                            if end is not None and hasattr(end, "total_seconds"):
                                e_sec = float(end.total_seconds())
                                if e_sec > 0.0:
                                    duration_sec = e_sec
                except Exception as exc:
                    logger.debug("GSMTC timeline properties failed: %s", exc)

        vol_pct: int | None = None
        vol_backend = ""
        if fallback_system:
            level, backend = self._system_volume.get_volume()
            if level is not None:
                vol_pct = max(0, min(100, int(round(level * 100))))
                vol_backend = backend

        return MediaTrackStatus(
            player_name=target_info.short_name if target_info else "",
            bus_name=target_info.bus_name if target_info else "",
            playback_status=target_info.playback_status if target_info else "Stopped",
            title=title,
            artist=artist,
            album=album,
            art_bytes=art_bytes,
            position_sec=position_sec,
            duration_sec=duration_sec,
            volume_percent=vol_pct,
            volume_backend=vol_backend,
        )

    # ------------------------------------------------------------------
    # Public thread-safe API (mirrors MprisController)
    # ------------------------------------------------------------------

    def list_players(self) -> list[PlayerInfo]:
        try:
            return self._submit(self._list_players_async())
        except Exception as exc:
            logger.debug("Windows list_players failed: %s", exc)
            return []

    def get_media_status(
        self,
        preferred_player: str = "",
        fallback_system: bool = True,
    ) -> MediaTrackStatus:
        try:
            return self._submit(
                self._get_media_status_async(preferred_player, fallback_system)
            )
        except Exception as exc:
            logger.debug("Windows get_media_status failed: %s", exc)
            return MediaTrackStatus()

    def play(self, preferred_player: str = "") -> ActionResult:
        try:
            return self._submit(
                self._call_session_action_async(
                    "play", "try_play_async", _VK_MEDIA_PLAY_PAUSE, preferred_player
                )
            )
        except Exception as exc:
            return ActionResult(False, "play", "", f"Play failed: {exc}")

    def pause(self, preferred_player: str = "") -> ActionResult:
        try:
            return self._submit(
                self._call_session_action_async(
                    "pause", "try_pause_async", _VK_MEDIA_PLAY_PAUSE, preferred_player
                )
            )
        except Exception as exc:
            return ActionResult(False, "pause", "", f"Pause failed: {exc}")

    def next_track(self, preferred_player: str = "") -> ActionResult:
        try:
            return self._submit(
                self._call_session_action_async(
                    "next", "try_skip_next_async", _VK_MEDIA_NEXT_TRACK, preferred_player
                )
            )
        except Exception as exc:
            return ActionResult(False, "next", "", f"Next failed: {exc}")

    def previous_track(self, preferred_player: str = "") -> ActionResult:
        try:
            return self._submit(
                self._call_session_action_async(
                    "previous",
                    "try_skip_previous_async",
                    _VK_MEDIA_PREV_TRACK,
                    preferred_player,
                )
            )
        except Exception as exc:
            return ActionResult(False, "previous", "", f"Previous failed: {exc}")

    def adjust_volume(
        self,
        delta_percent: int,
        preferred_player: str = "",
        fallback_system_volume: bool = True,
    ) -> ActionResult:
        ok, level, backend = self._system_volume.adjust_volume(delta_percent)
        if ok:
            pct = f" ({int(round(level * 100))}%)" if level is not None else ""
            sign = "+" if delta_percent > 0 else ""
            return ActionResult(
                True,
                "volume",
                backend,
                f"Volume {sign}{delta_percent}%{pct} [{backend}]",
                volume_backend=backend,
                volume_level=level,
            )
        return ActionResult(False, "volume", "", f"Volume adjustment failed ({backend})")

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            self._loop.call_soon_threadsafe(self._loop.stop)
        except Exception:
            pass
        if self._thread.is_alive():
            self._thread.join(timeout=1.5)
