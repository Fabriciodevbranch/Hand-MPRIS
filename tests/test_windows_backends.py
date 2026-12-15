"""Mocked unit tests for Windows media (GSMTC/WASAPI), Win32 mouse & browser discovery."""

from __future__ import annotations

from hand_mpris.mouse_controller import (
    MouseInputController,
    _MOUSEEVENTF_ABSOLUTE,
    _MOUSEEVENTF_LEFTDOWN,
    _MOUSEEVENTF_LEFTUP,
    _MOUSEEVENTF_MOVE,
    _MOUSEEVENTF_RIGHTDOWN,
    _MOUSEEVENTF_RIGHTUP,
    _MOUSEEVENTF_VIRTUALDESK,
)
from hand_mpris.mouse_gestures import MouseEvent, MouseEventType
from hand_mpris.voice_search import list_browsers
from hand_mpris.windows_media import (
    WindowsMediaController,
    WindowsSystemVolumeController,
    prettify_windows_app_id,
)


def test_prettify_windows_app_id() -> None:
    assert prettify_windows_app_id("SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify") == "Spotify"
    assert prettify_windows_app_id(r"C:\Program Files\Google\Chrome\Application\chrome.exe") == "Chrome"
    assert prettify_windows_app_id("msedge.exe") == "Microsoft Edge"
    assert prettify_windows_app_id("vlc.exe") == "VLC"


def test_windows_wasapi_volume_and_key_fallback() -> None:
    class _FakeEndpoint:
        def __init__(self, level: float = 0.5) -> None:
            self.level = level

        def GetMasterVolumeLevelScalar(self) -> float:
            return self.level

        def SetMasterVolumeLevelScalar(self, val: float, _ctx) -> None:
            self.level = val

    ep = _FakeEndpoint(0.40)
    vol = WindowsSystemVolumeController(endpoint_factory=lambda: ep)
    ok, new_lvl, backend = vol.adjust_volume(+10)
    assert ok is True
    assert backend == "Windows WASAPI"
    assert new_lvl is not None and abs(new_lvl - 0.50) < 1e-6

    # Fallback to Win32 keys when WASAPI endpoint is unavailable
    sent_vks: list[int] = []
    vol_fb = WindowsSystemVolumeController(
        endpoint_factory=lambda: None,
        vk_sender=lambda vk: (sent_vks.append(vk), True)[1],
    )
    ok2, lvl2, backend2 = vol_fb.adjust_volume(-6)
    assert ok2 is True
    assert lvl2 is None
    assert backend2 == "Win32 Volume Keys"
    assert len(sent_vks) == 3  # 6% / 2% per tap


def test_windows_media_controller_gsmtc_and_fallback() -> None:
    class _FakePbInfo:
        def __init__(self, status: int) -> None:
            self.playback_status = status

    class _FakeSession:
        def __init__(self, app_id: str, status: int) -> None:
            self.source_app_user_model_id = app_id
            self._status = status
            self.calls: list[str] = []

        def get_playback_info(self):
            return _FakePbInfo(self._status)

        async def try_play_async(self) -> bool:
            self.calls.append("play")
            return True

        async def try_pause_async(self) -> bool:
            self.calls.append("pause")
            return True

        async def try_skip_next_async(self) -> bool:
            self.calls.append("next")
            return True

        async def try_skip_previous_async(self) -> bool:
            self.calls.append("prev")
            return True

    class _FakeManager:
        def __init__(self, sessions) -> None:
            self._sessions = sessions

        def get_sessions(self):
            return self._sessions

    spotify = _FakeSession("SpotifyAB.SpotifyMusic!Spotify", 4)  # Playing
    chrome = _FakeSession("chrome.exe", 5)  # Paused
    ctrl = WindowsMediaController(
        session_manager_provider=lambda: _FakeManager([chrome, spotify]),
        vk_sender=lambda _vk: False,
    )
    try:
        players = ctrl.list_players()
        assert len(players) == 2
        assert any(p.short_name == "Spotify" and p.playback_status == "Playing" for p in players)

        res_pause = ctrl.pause()
        assert res_pause.ok is True
        assert res_pause.player_name == "Spotify"
        assert spotify.calls == ["pause"]

        res_next = ctrl.next_track(preferred_player="Chrome")
        assert res_next.ok is True
        assert res_next.player_name == "Chrome"
        assert chrome.calls == ["next"]
    finally:
        ctrl.close()


def test_win32_mouse_controller_dispatch_and_safe_close() -> None:
    calls: list[tuple[int, int, int]] = []
    ctrl = MouseInputController(win32_sender=lambda dx, dy, f: (calls.append((dx, dy, f)), True)[1])
    ctrl._backend = "win32"
    ctrl._tracking_mode = "relative"

    # Relative sub-pixel accumulation
    ctrl.dispatch(MouseEvent(MouseEventType.MOVE_REL, 0.0, dx=0.4, dy=0.0))
    assert calls == []
    ctrl.dispatch(MouseEvent(MouseEventType.MOVE_REL, 0.03, dx=0.4, dy=0.0))
    assert calls[-1] == (1, 0, _MOUSEEVENTF_MOVE)

    # Absolute virtual desktop mapping
    ctrl.dispatch(MouseEvent(MouseEventType.MOVE_ABS, 0.06, abs_x=0.5, abs_y=1.0))
    ax, ay, flags = calls[-1]
    assert abs(ax - 32768) <= 1
    assert ay == 65535
    assert flags == (_MOUSEEVENTF_MOVE | _MOUSEEVENTF_ABSOLUTE | _MOUSEEVENTF_VIRTUALDESK)

    # Right click emits down + up
    emitted, desc = ctrl.dispatch(MouseEvent(MouseEventType.RIGHT_CLICK, 0.1))
    assert emitted is True and "Right" in desc
    assert calls[-2][2] == _MOUSEEVENTF_RIGHTDOWN
    assert calls[-1][2] == _MOUSEEVENTF_RIGHTUP

    # Left hold + close() must emit LEFTUP safely
    ctrl.dispatch(MouseEvent(MouseEventType.LEFT_DOWN, 0.2))
    assert calls[-1][2] == _MOUSEEVENTF_LEFTDOWN
    ctrl.close()
    assert calls[-1][2] == _MOUSEEVENTF_LEFTUP


def test_windows_browser_discovery() -> None:
    fake_bins = {"chrome.exe": r"C:\Chrome\chrome.exe", "msedge.exe": r"C:\Edge\msedge.exe"}
    opts = list_browsers(which=lambda exe: fake_bins.get(exe), windows_mode=True)
    labels = [o.label for o in opts]
    assert labels[0] == "System Default"
    assert "Google Chrome" in labels
    assert "Microsoft Edge" in labels
