"""Unit tests for MPRIS player priority selection and PipeWire system volume fallback."""

from __future__ import annotations

import subprocess

import pytest

from hand_mpris.mpris import (
    MediaTrackStatus,
    PlayerInfo,
    SystemVolumeController,
    parse_mpris_metadata,
    sanitize_art_url,
    select_target_player,
)


def test_select_target_player_prefers_playing_then_paused() -> None:
    players = [
        PlayerInfo("org.mpris.MediaPlayer2.vlc", "VLC", "Stopped"),
        PlayerInfo("org.mpris.MediaPlayer2.spotify", "Spotify", "Paused"),
        PlayerInfo("org.mpris.MediaPlayer2.firefox.instance1", "Mozilla firefox", "Playing"),
    ]
    chosen = select_target_player(players)
    assert chosen is not None
    assert chosen.bus_name == "org.mpris.MediaPlayer2.firefox.instance1"


def test_select_target_player_respects_preference() -> None:
    players = [
        PlayerInfo("org.mpris.MediaPlayer2.spotify", "Spotify", "Paused"),
        PlayerInfo("org.mpris.MediaPlayer2.vlc", "VLC", "Playing"),
    ]
    chosen = select_target_player(players, preferred_player="spotify")
    assert chosen is not None
    assert chosen.identity == "Spotify"


@pytest.mark.io
def test_system_volume_controller_uses_wpctl() -> None:
    calls: list[list[str]] = []

    def fake_run(cmd, **_kwargs):
        calls.append(cmd)
        if "get-volume" in cmd:
            return subprocess.CompletedProcess(cmd, 0, stdout="Volume: 0.75\n", stderr="")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    ctrl = SystemVolumeController(
        runner=fake_run,
        which=lambda name: "/usr/bin/wpctl" if name == "wpctl" else None,
    )
    ok, level, backend = ctrl.adjust_volume(5)
    assert ok is True
    assert backend == "PipeWire"
    assert level == 0.75
    assert calls[0] == [
        "wpctl",
        "set-volume",
        "-l",
        "1.0",
        "@DEFAULT_AUDIO_SINK@",
        "5%+",
    ]


@pytest.mark.io
def test_readonly_chrome_volume_1_falls_back_consistently_for_up_and_down() -> None:
    """A browser returning static Volume=1.0 and ignoring Set() must fall back to PipeWire for BOTH + and -."""
    import asyncio
    from hand_mpris.mpris import MprisController

    wpctl_calls: list[list[str]] = []

    def fake_run(cmd, **_kwargs):
        wpctl_calls.append(cmd)
        if "get-volume" in cmd:
            return subprocess.CompletedProcess(cmd, 0, stdout="Volume: 0.65\n", stderr="")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    sys_vol = SystemVolumeController(
        runner=fake_run,
        which=lambda name: "/usr/bin/wpctl" if name == "wpctl" else None,
    )
    ctrl = MprisController(system_volume=sys_vol)
    try:
        chrome = PlayerInfo("org.mpris.MediaPlayer2.chromium.instance1", "Chrome", "Playing")

        async def fake_list():
            return [chrome]

        async def fake_get(_bus, _iface, prop):
            assert prop == "Volume"
            return 1.0  # Static read-only 1.0

        async def fake_set(_bus, _iface, _prop, _variant):
            return None  # Silently ignored by Chromium

        ctrl._list_players_async = fake_list  # type: ignore[method-assign]
        ctrl._get_property = fake_get  # type: ignore[method-assign]
        ctrl._set_property = fake_set  # type: ignore[method-assign]

        up_res = asyncio.run(ctrl._adjust_volume_async(+5, fallback_system=True))
        down_res = asyncio.run(ctrl._adjust_volume_async(-5, fallback_system=True))

        assert up_res.ok is True
        assert up_res.volume_backend == "PipeWire"
        assert down_res.ok is True
        assert down_res.volume_backend == "PipeWire"
        assert ctrl._volume_writable_cache[chrome.bus_name] is False
    finally:
        ctrl.close()


@pytest.mark.io
def test_writable_mpris_player_stays_on_mpris_at_max_bound() -> None:
    """A player that genuinely supports MPRIS Volume writes should stay on MPRIS even at 100%."""
    import asyncio
    from hand_mpris.mpris import MprisController

    sys_vol = SystemVolumeController(
        runner=lambda *_a, **_kw: (_ for _ in ()).throw(AssertionError("Should not call wpctl")),
        which=lambda name: "/usr/bin/wpctl" if name == "wpctl" else None,
    )
    ctrl = MprisController(system_volume=sys_vol)
    try:
        vlc = PlayerInfo("org.mpris.MediaPlayer2.vlc", "VLC", "Playing")
        state = {"vol": 1.0}

        async def fake_list():
            return [vlc]

        async def fake_get(_bus, _iface, _prop):
            return state["vol"]

        async def fake_set(_bus, _iface, _prop, variant):
            state["vol"] = float(variant.value)

        ctrl._list_players_async = fake_list  # type: ignore[method-assign]
        ctrl._get_property = fake_get  # type: ignore[method-assign]
        ctrl._set_property = fake_set  # type: ignore[method-assign]

        up_res = asyncio.run(ctrl._adjust_volume_async(+5, fallback_system=True))
        assert up_res.ok is True
        assert up_res.volume_backend == "MPRIS"
        assert state["vol"] == 1.0
        assert ctrl._volume_writable_cache[vlc.bus_name] is True
    finally:
        ctrl.close()


def test_parse_mpris_metadata_and_sanitize_art_url() -> None:
    class _FakeVariant:
        def __init__(self, value):
            self.value = value

    # Rename class to Variant to simulate dbus_next.Variant without D-Bus installed
    _FakeVariant.__name__ = "Variant"

    raw = {
        "xesam:title": _FakeVariant("Neon Horizons"),
        "xesam:artist": _FakeVariant([_FakeVariant("Masty Music"), _FakeVariant("Synth")]),
        "xesam:album": _FakeVariant("Midnight Drive"),
        "mpris:artUrl": _FakeVariant("https://example.com/cover.jpg"),
        "mpris:length": _FakeVariant(230_000_000),
    }
    title, artist, album, art_url, duration = parse_mpris_metadata(raw)
    assert title == "Neon Horizons"
    assert artist == "Masty Music, Synth"
    assert album == "Midnight Drive"
    assert art_url == "https://example.com/cover.jpg"
    assert duration == pytest.approx(230.0)

    assert sanitize_art_url("file:///tmp/art.png") == "file:///tmp/art.png"
    assert sanitize_art_url("javascript:alert(1)") == ""
    assert sanitize_art_url("data:image/png;base64,AAA") == ""


def test_system_volume_get_volume_wpctl_and_pactl() -> None:
    def fake_wpctl(cmd, **_kw):
        return subprocess.CompletedProcess(cmd, 0, stdout="Volume: 0.78\n", stderr="")

    ctrl = SystemVolumeController(
        runner=fake_wpctl,
        which=lambda name: "/usr/bin/wpctl" if name == "wpctl" else None,
    )
    lvl, backend = ctrl.get_volume()
    assert backend == "PipeWire"
    assert lvl == pytest.approx(0.78)

    def fake_pactl(cmd, **_kw):
        return subprocess.CompletedProcess(
            cmd, 0, stdout="Volume: front-left: 41943 /  64% / -11.63 dB\n", stderr=""
        )

    ctrl_pa = SystemVolumeController(
        runner=fake_pactl,
        which=lambda name: "/usr/bin/pactl" if name == "pactl" else None,
    )
    lvl_pa, backend_pa = ctrl_pa.get_volume()
    assert backend_pa == "PulseAudio"
    assert lvl_pa == pytest.approx(0.64)


def test_mpris_get_media_status_async_combines_metadata_and_volume() -> None:
    import asyncio
    from hand_mpris.mpris import MprisController

    def fake_wpctl(cmd, **_kw):
        return subprocess.CompletedProcess(cmd, 0, stdout="Volume: 0.72\n", stderr="")

    sys_vol = SystemVolumeController(
        runner=fake_wpctl,
        which=lambda name: "/usr/bin/wpctl" if name == "wpctl" else None,
    )
    ctrl = MprisController(system_volume=sys_vol)
    try:
        spotify = PlayerInfo("org.mpris.MediaPlayer2.spotify", "Spotify", "Playing")

        async def fake_list():
            return [spotify]

        async def fake_get(_bus, _iface, prop):
            if prop == "Metadata":
                return {
                    "xesam:title": "Mr. Brightside",
                    "xesam:artist": ["The Killers"],
                    "xesam:album": "Hot Fuss",
                    "mpris:artUrl": "https://i.scdn.co/image/test",
                    "mpris:length": 222_000_000,
                }
            if prop == "Position":
                return 62_000_000
            if prop == "Volume":
                return 0.85
            raise RuntimeError(prop)

        ctrl._list_players_async = fake_list  # type: ignore[method-assign]
        ctrl._get_property = fake_get  # type: ignore[method-assign]

        status: MediaTrackStatus = asyncio.run(ctrl._get_media_status_async())
        assert status.player_name == "Spotify"
        assert status.playback_status == "Playing"
        assert status.title == "Mr. Brightside"
        assert status.artist == "The Killers"
        assert status.album == "Hot Fuss"
        assert status.position_sec == pytest.approx(62.0)
        assert status.duration_sec == pytest.approx(222.0)
        assert status.volume_percent == 72
        assert status.volume_backend == "PipeWire"
    finally:
        ctrl.close()

