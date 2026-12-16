"""MPRIS2 D-Bus controller with automatic PipeWire / PulseAudio system volume fallback.

Uses direct D-Bus Message calls (without relying on XML introspection) so players
whose Introspect() XML omits standard interfaces (such as Chromium, Chrome,
Spotify, and Electron apps) are discovered and controlled reliably.
"""

from __future__ import annotations

import asyncio
import logging
import re
import shutil
import subprocess
import threading
from dataclasses import dataclass
from typing import Any, Callable, Sequence

try:
    from dbus_next import BusType, Message, MessageType, Variant
    from dbus_next.aio import MessageBus
except ImportError:  # pragma: no cover - Windows / non-D-Bus environments
    BusType = None  # type: ignore[assignment]
    Message = None  # type: ignore[assignment]
    MessageType = None  # type: ignore[assignment]
    Variant = None  # type: ignore[assignment]
    MessageBus = None  # type: ignore[assignment]

logger = logging.getLogger(__name__)

MPRIS_PREFIX = "org.mpris.MediaPlayer2."
MPRIS_OBJECT_PATH = "/org/mpris/MediaPlayer2"
MPRIS_ROOT_IFACE = "org.mpris.MediaPlayer2"
MPRIS_PLAYER_IFACE = "org.mpris.MediaPlayer2.Player"
DBUS_PROPS_IFACE = "org.freedesktop.DBus.Properties"


@dataclass(frozen=True)
class PlayerInfo:
    bus_name: str
    identity: str
    playback_status: str

    @property
    def short_name(self) -> str:
        if self.identity:
            return self.identity
        return self.bus_name.removeprefix(MPRIS_PREFIX).split(".")[0].capitalize()


@dataclass(frozen=True)
class ActionResult:
    ok: bool
    action: str
    player_name: str
    detail: str
    volume_backend: str = ""
    volume_level: float | None = None


@dataclass(frozen=True)
class MediaTrackStatus:
    """Current playback metadata, timeline, and volume snapshot for UI display."""

    player_name: str = ""
    bus_name: str = ""
    playback_status: str = "Stopped"
    title: str = ""
    artist: str = ""
    album: str = ""
    art_url: str = ""
    art_bytes: bytes | None = None
    position_sec: float | None = None
    duration_sec: float | None = None
    volume_percent: int | None = None
    volume_backend: str = ""


def _unwrap_variant(value: Any) -> Any:
    """Unwrap dbus_next Variant objects safely."""
    if Variant is not None and isinstance(value, Variant):
        return value.value
    if hasattr(value, "value") and type(value).__name__ == "Variant":
        return value.value
    return value


def sanitize_art_url(url: str) -> str:
    """Allow only safe local file:// or web http(s):// artwork URLs."""
    cleaned = (url or "").strip()
    low = cleaned.lower()
    if low.startswith(("file://", "https://", "http://")):
        return cleaned
    return ""


def parse_mpris_metadata(raw_metadata: Any) -> tuple[str, str, str, str, float | None]:
    """Extract (title, artist, album, art_url, duration_sec) from MPRIS Metadata dict."""
    meta = _unwrap_variant(raw_metadata)
    if not isinstance(meta, dict):
        return "", "", "", "", None

    def _get(key: str) -> Any:
        return _unwrap_variant(meta.get(key))

    title = str(_get("xesam:title") or "").strip()
    raw_artist = _get("xesam:artist")
    if isinstance(raw_artist, (list, tuple)):
        artist = ", ".join(str(_unwrap_variant(a)).strip() for a in raw_artist if str(_unwrap_variant(a)).strip())
    elif raw_artist:
        artist = str(raw_artist).strip()
    else:
        artist = ""

    album = str(_get("xesam:album") or "").strip()
    art_url = sanitize_art_url(str(_get("mpris:artUrl") or ""))

    duration_sec: float | None = None
    raw_len = _get("mpris:length")
    if raw_len is not None:
        try:
            length_us = float(raw_len)
            if length_us > 0:
                duration_sec = length_us / 1_000_000.0
        except (TypeError, ValueError):
            duration_sec = None

    return title, artist, album, art_url, duration_sec


def select_target_player(
    players: Sequence[PlayerInfo],
    preferred_player: str = "",
) -> PlayerInfo | None:
    """Choose the best MPRIS player based on user preference and playback state."""
    if not players:
        return None

    if preferred_player:
        needle = preferred_player.strip().lower()
        for p in players:
            if p.bus_name.lower() == needle or p.identity.lower() == needle:
                return p
        for p in players:
            if needle in p.bus_name.lower() or needle in p.identity.lower():
                return p

    for status in ("Playing", "Paused"):
        for p in players:
            if p.playback_status == status:
                return p

    return players[0]


class SystemVolumeController:
    """Fallback system volume control via PipeWire (wpctl) or PulseAudio (pactl)."""

    def __init__(
        self,
        runner: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
        which: Callable[[str], str | None] = shutil.which,
    ) -> None:
        self._runner = runner
        self._which = which

    @property
    def backend_name(self) -> str:
        if self._which("wpctl"):
            return "PipeWire"
        if self._which("pactl"):
            return "PulseAudio"
        return "None"

    def adjust_volume(self, delta_percent: int) -> tuple[bool, float | None, str]:
        """Adjust default audio sink volume by delta_percent (+/-)."""
        step = abs(int(delta_percent))
        if step == 0:
            return True, None, self.backend_name

        sign = "+" if delta_percent > 0 else "-"

        if self._which("wpctl"):
            try:
                res = self._runner(
                    [
                        "wpctl",
                        "set-volume",
                        "-l",
                        "1.0",
                        "@DEFAULT_AUDIO_SINK@",
                        f"{step}%{sign}",
                    ],
                    capture_output=True,
                    text=True,
                    check=False,
                    timeout=2.0,
                )
                if res.returncode != 0:
                    return False, None, "PipeWire"
                level = self._read_wpctl_volume()
                return True, level, "PipeWire"
            except Exception as exc:
                logger.warning("wpctl volume adjustment failed: %s", exc)
                return False, None, "PipeWire"

        if self._which("pactl"):
            try:
                res = self._runner(
                    [
                        "pactl",
                        "set-sink-volume",
                        "@DEFAULT_SINK@",
                        f"{sign}{step}%",
                    ],
                    capture_output=True,
                    text=True,
                    check=False,
                    timeout=2.0,
                )
                return res.returncode == 0, None, "PulseAudio"
            except Exception as exc:
                logger.warning("pactl volume adjustment failed: %s", exc)
                return False, None, "PulseAudio"

        return False, None, "None"

    def get_volume(self) -> tuple[float | None, str]:
        """Read current system audio sink volume as a 0.0..1.0 scalar."""
        if self._which("wpctl"):
            return self._read_wpctl_volume(), "PipeWire"
        if self._which("pactl"):
            return self._read_pactl_volume(), "PulseAudio"
        return None, "None"

    def _read_wpctl_volume(self) -> float | None:
        try:
            res = self._runner(
                ["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"],
                capture_output=True,
                text=True,
                check=False,
                timeout=2.0,
            )
            if res.returncode != 0:
                return None
            match = re.search(r"Volume:\s*([0-9]+(?:\.[0-9]+)?)", res.stdout)
            if match:
                return max(0.0, min(1.0, float(match.group(1))))
        except Exception:
            return None
        return None

    def _read_pactl_volume(self) -> float | None:
        try:
            res = self._runner(
                ["pactl", "get-sink-volume", "@DEFAULT_SINK@"],
                capture_output=True,
                text=True,
                check=False,
                timeout=2.0,
            )
            if res.returncode != 0:
                return None
            match = re.search(r"(\d+)%", res.stdout)
            if match:
                return max(0.0, min(1.0, int(match.group(1)) / 100.0))
        except Exception:
            return None
        return None


class MprisController:
    """Thread-safe MPRIS2 controller backed by a dedicated asyncio D-Bus loop."""

    def __init__(
        self,
        system_volume: SystemVolumeController | None = None,
    ) -> None:
        self._system_volume = system_volume or SystemVolumeController()
        self._loop = asyncio.new_event_loop()
        self._bus: MessageBus | None = None
        self._lock = threading.Lock()
        self._closed = False
        self._volume_writable_cache: dict[str, bool] = {}
        self._thread = threading.Thread(
            target=self._run_loop,
            name="hand-mpris-dbus",
            daemon=True,
        )
        self._thread.start()

    def _run_loop(self) -> None:
        asyncio.set_event_loop(self._loop)
        self._loop.run_forever()

    def _submit(self, coro: Any, timeout: float = 3.0) -> Any:
        if self._closed:
            raise RuntimeError("MprisController is closed")
        fut = asyncio.run_coroutine_threadsafe(coro, self._loop)
        return fut.result(timeout=timeout)

    async def _ensure_bus(self) -> MessageBus:
        if MessageBus is None or BusType is None:
            raise RuntimeError("dbus-next is only available on Linux D-Bus sessions")
        if self._bus is None or not self._bus.connected:
            self._bus = await MessageBus(bus_type=BusType.SESSION).connect()
        return self._bus

    async def _call_dbus(
        self,
        destination: str,
        path: str,
        interface: str,
        member: str,
        signature: str = "",
        body: list[Any] | None = None,
    ) -> Message:
        bus = await self._ensure_bus()
        msg = Message(
            destination=destination,
            path=path,
            interface=interface,
            member=member,
            signature=signature,
            body=body or [],
        )
        reply = await bus.call(msg)
        if reply is None:
            raise RuntimeError(f"No reply for {destination} {interface}.{member}")
        if reply.message_type == MessageType.ERROR:
            err_detail = reply.body[0] if reply.body else reply.error_name
            raise RuntimeError(f"{reply.error_name}: {err_detail}")
        return reply

    async def _get_property(
        self, bus_name: str, interface: str, prop_name: str
    ) -> Any:
        reply = await self._call_dbus(
            destination=bus_name,
            path=MPRIS_OBJECT_PATH,
            interface=DBUS_PROPS_IFACE,
            member="Get",
            signature="ss",
            body=[interface, prop_name],
        )
        val = reply.body[0]
        return val.value if isinstance(val, Variant) else val

    async def _set_property(
        self, bus_name: str, interface: str, prop_name: str, variant: Variant
    ) -> None:
        await self._call_dbus(
            destination=bus_name,
            path=MPRIS_OBJECT_PATH,
            interface=DBUS_PROPS_IFACE,
            member="Set",
            signature="ssv",
            body=[interface, prop_name, variant],
        )

    async def _list_players_async(self) -> list[PlayerInfo]:
        reply = await self._call_dbus(
            destination="org.freedesktop.DBus",
            path="/org/freedesktop/DBus",
            interface="org.freedesktop.DBus",
            member="ListNames",
        )
        names: list[str] = reply.body[0] if reply.body else []
        mpris_names = sorted(n for n in names if n.startswith(MPRIS_PREFIX))

        players: list[PlayerInfo] = []
        for bus_name in mpris_names:
            fallback_name = bus_name.removeprefix(MPRIS_PREFIX).split(".")[0].capitalize()
            identity = fallback_name
            status = "Unknown"

            try:
                raw_ident = await self._get_property(
                    bus_name, MPRIS_ROOT_IFACE, "Identity"
                )
                if raw_ident:
                    identity = str(raw_ident)
            except Exception as exc:
                logger.debug("Could not read Identity on %s: %s", bus_name, exc)

            try:
                raw_status = await self._get_property(
                    bus_name, MPRIS_PLAYER_IFACE, "PlaybackStatus"
                )
                if raw_status:
                    status = str(raw_status)
            except Exception as exc:
                logger.debug("Could not read PlaybackStatus on %s: %s", bus_name, exc)

            players.append(
                PlayerInfo(
                    bus_name=bus_name,
                    identity=identity,
                    playback_status=status,
                )
            )
        return players

    async def _invoke_method_async(
        self,
        member_name: str,
        preferred_player: str = "",
    ) -> ActionResult:
        try:
            players = await self._list_players_async()
        except Exception as exc:
            return ActionResult(False, member_name, "", f"D-Bus error: {exc}")

        target = select_target_player(players, preferred_player)
        if target is None:
            return ActionResult(
                False, member_name, "", "No active MPRIS media player found"
            )

        try:
            await self._call_dbus(
                destination=target.bus_name,
                path=MPRIS_OBJECT_PATH,
                interface=MPRIS_PLAYER_IFACE,
                member=member_name,
            )
            return ActionResult(
                True,
                member_name,
                target.short_name,
                f"{member_name} → {target.short_name}",
            )
        except Exception as exc:
            return ActionResult(
                False,
                member_name,
                target.short_name,
                f"MPRIS {member_name} failed: {exc}",
            )

    async def _try_mpris_volume(
        self,
        target: PlayerInfo,
        delta: float,
        action_label: str,
    ) -> ActionResult | None:
        """Attempt MPRIS Volume adjustment; return None if player does not support writes."""
        if self._volume_writable_cache.get(target.bus_name) is False:
            return None

        try:
            current = float(
                await self._get_property(
                    target.bus_name, MPRIS_PLAYER_IFACE, "Volume"
                )
            )
            # Some players report negative or invalid volume when unsupported
            if not (0.0 <= current <= 1.5):
                self._volume_writable_cache[target.bus_name] = False
                return None

            desired = round(max(0.0, min(1.0, current + delta)), 3)
            at_bound = (
                (delta > 0 and current >= 0.995)
                or (delta < 0 and current <= 0.005)
            )

            # Browsers (e.g. Chrome/Chromium) often report a static Volume=1.0
            # and ignore Set(). If we haven't confirmed writability yet and are
            # at a bound (e.g. raising from 1.0), probe once to verify support.
            if at_bound and target.bus_name not in self._volume_writable_cache:
                probe_val = 0.98 if current >= 0.5 else 0.02
                await self._set_property(
                    target.bus_name,
                    MPRIS_PLAYER_IFACE,
                    "Volume",
                    Variant("d", probe_val),
                )
                after_probe = float(
                    await self._get_property(
                        target.bus_name, MPRIS_PLAYER_IFACE, "Volume"
                    )
                )
                if abs(after_probe - current) > 0.002:
                    # Player genuinely supports MPRIS volume; restore bound immediately
                    await self._set_property(
                        target.bus_name,
                        MPRIS_PLAYER_IFACE,
                        "Volume",
                        Variant("d", current),
                    )
                    self._volume_writable_cache[target.bus_name] = True
                else:
                    logger.debug(
                        "Player %s ignores MPRIS Volume writes (static %.3f); caching fallback",
                        target.short_name,
                        current,
                    )
                    self._volume_writable_cache[target.bus_name] = False
                    return None

            if at_bound:
                pct = int(round(current * 100))
                return ActionResult(
                    True,
                    action_label,
                    target.short_name,
                    f"Volume {pct}% ({target.short_name})",
                    volume_backend="MPRIS",
                    volume_level=current,
                )

            await self._set_property(
                target.bus_name,
                MPRIS_PLAYER_IFACE,
                "Volume",
                Variant("d", desired),
            )
            actual = float(
                await self._get_property(
                    target.bus_name, MPRIS_PLAYER_IFACE, "Volume"
                )
            )
            if abs(actual - current) > 0.002:
                self._volume_writable_cache[target.bus_name] = True
                pct = int(round(actual * 100))
                return ActionResult(
                    True,
                    action_label,
                    target.short_name,
                    f"Volume {pct}% ({target.short_name})",
                    volume_backend="MPRIS",
                    volume_level=actual,
                )

            logger.debug(
                "Player %s ignored MPRIS Volume write (%.3f -> %.3f); caching fallback",
                target.short_name,
                current,
                actual,
            )
            self._volume_writable_cache[target.bus_name] = False
            return None
        except Exception as exc:
            logger.debug(
                "MPRIS Volume unsupported on %s (%s); falling back",
                target.short_name,
                exc,
            )
            self._volume_writable_cache[target.bus_name] = False
            return None

    async def _adjust_volume_async(
        self,
        delta_percent: int,
        preferred_player: str = "",
        fallback_system: bool = True,
    ) -> ActionResult:
        action_label = "Volume Up" if delta_percent > 0 else "Volume Down"
        delta = delta_percent / 100.0
        target: PlayerInfo | None = None

        try:
            players = await self._list_players_async()
            target = select_target_player(players, preferred_player)
        except Exception as exc:
            logger.debug("MPRIS listing failed during volume adjust: %s", exc)

        if target is not None:
            mpris_res = await self._try_mpris_volume(target, delta, action_label)
            if mpris_res is not None:
                return mpris_res

        if fallback_system:
            ok, level, backend = self._system_volume.adjust_volume(delta_percent)
            if ok:
                pct_str = f" {int(round(level * 100))}%" if level is not None else ""
                return ActionResult(
                    True,
                    action_label,
                    target.short_name if target else "System",
                    f"Volume{pct_str} ({backend})",
                    volume_backend=backend,
                    volume_level=level,
                )
            return ActionResult(
                False,
                action_label,
                target.short_name if target else "System",
                f"System volume fallback ({backend}) failed",
                volume_backend=backend,
            )

        return ActionResult(
            False,
            action_label,
            target.short_name if target else "",
            "MPRIS volume unavailable",
            volume_backend="MPRIS",
        )

    async def _get_media_status_async(
        self,
        preferred_player: str = "",
        fallback_system: bool = True,
    ) -> MediaTrackStatus:
        players: list[PlayerInfo] = []
        try:
            players = await self._list_players_async()
        except Exception as exc:
            logger.debug("MPRIS listing failed during status poll: %s", exc)

        target = select_target_player(players, preferred_player)
        title = artist = album = art_url = ""
        position_sec: float | None = None
        duration_sec: float | None = None
        vol_pct: int | None = None
        vol_backend = ""

        if target is not None:
            try:
                raw_meta = await self._get_property(
                    target.bus_name, MPRIS_PLAYER_IFACE, "Metadata"
                )
                title, artist, album, art_url, duration_sec = parse_mpris_metadata(raw_meta)
            except Exception as exc:
                logger.debug("Could not read Metadata on %s: %s", target.short_name, exc)

            try:
                raw_pos = await self._get_property(
                    target.bus_name, MPRIS_PLAYER_IFACE, "Position"
                )
                if raw_pos is not None:
                    pos_val = float(raw_pos) / 1_000_000.0
                    if pos_val >= 0.0:
                        position_sec = pos_val
            except Exception as exc:
                logger.debug("Could not read Position on %s: %s", target.short_name, exc)

            if self._volume_writable_cache.get(target.bus_name) is True:
                try:
                    raw_vol = float(
                        await self._get_property(
                            target.bus_name, MPRIS_PLAYER_IFACE, "Volume"
                        )
                    )
                    if 0.0 <= raw_vol <= 1.5:
                        vol_pct = max(0, min(100, int(round(raw_vol * 100))))
                        vol_backend = "MPRIS"
                except Exception:
                    pass

        if vol_pct is None and fallback_system:
            level, backend = self._system_volume.get_volume()
            if level is not None:
                vol_pct = max(0, min(100, int(round(level * 100))))
                vol_backend = backend

        if vol_pct is None and target is not None and self._volume_writable_cache.get(target.bus_name) is not False:
            try:
                raw_vol = float(
                    await self._get_property(
                        target.bus_name, MPRIS_PLAYER_IFACE, "Volume"
                    )
                )
                if 0.0 <= raw_vol <= 1.5:
                    vol_pct = max(0, min(100, int(round(raw_vol * 100))))
                    vol_backend = "MPRIS"
            except Exception:
                pass

        return MediaTrackStatus(
            player_name=target.short_name if target else "",
            bus_name=target.bus_name if target else "",
            playback_status=target.playback_status if target else "Stopped",
            title=title,
            artist=artist,
            album=album,
            art_url=art_url,
            position_sec=position_sec,
            duration_sec=duration_sec,
            volume_percent=vol_pct,
            volume_backend=vol_backend,
        )

    # ---- Public synchronous thread-safe API ----

    def list_players(self) -> list[PlayerInfo]:
        try:
            return self._submit(self._list_players_async(), timeout=2.5)
        except Exception as exc:
            logger.debug("list_players failed: %s", exc)
            return []

    def get_active_player(self, preferred_player: str = "") -> PlayerInfo | None:
        return select_target_player(self.list_players(), preferred_player)

    def get_media_status(
        self,
        preferred_player: str = "",
        fallback_system: bool = True,
    ) -> MediaTrackStatus:
        try:
            return self._submit(
                self._get_media_status_async(preferred_player, fallback_system),
                timeout=2.5,
            )
        except Exception as exc:
            logger.debug("get_media_status failed: %s", exc)
            return MediaTrackStatus()

    def play(self, preferred_player: str = "") -> ActionResult:
        return self._submit(self._invoke_method_async("Play", preferred_player))

    def pause(self, preferred_player: str = "") -> ActionResult:
        return self._submit(self._invoke_method_async("Pause", preferred_player))

    def next_track(self, preferred_player: str = "") -> ActionResult:
        return self._submit(self._invoke_method_async("Next", preferred_player))

    def previous_track(self, preferred_player: str = "") -> ActionResult:
        return self._submit(self._invoke_method_async("Previous", preferred_player))

    def adjust_volume(
        self,
        delta_percent: int,
        preferred_player: str = "",
        fallback_system: bool = True,
    ) -> ActionResult:
        return self._submit(
            self._adjust_volume_async(delta_percent, preferred_player, fallback_system)
        )

    def close(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True

        async def _shutdown() -> None:
            if self._bus is not None and self._bus.connected:
                self._bus.disconnect()

        try:
            fut = asyncio.run_coroutine_threadsafe(_shutdown(), self._loop)
            fut.result(timeout=1.0)
        except Exception:
            pass
        self._loop.call_soon_threadsafe(self._loop.stop)
        self._thread.join(timeout=1.5)


def create_media_controller():
    """Return the native media controller for the active OS (Linux MPRIS2 or Windows GSMTC)."""
    from hand_mpris.platform_info import is_windows

    if is_windows():
        from hand_mpris.windows_media import WindowsMediaController

        return WindowsMediaController()
    return MprisController()
