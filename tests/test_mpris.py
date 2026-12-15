"""Unit tests for MPRIS player priority selection and PipeWire system volume fallback."""

from __future__ import annotations

import subprocess

import pytest

from hand_mpris.mpris import (
    PlayerInfo,
    SystemVolumeController,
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

