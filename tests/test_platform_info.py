"""Unit tests for cross-platform OS detection and process helper utilities."""

from __future__ import annotations

from pathlib import Path

from hand_mpris.platform_info import (
    detect_linux_distro,
    detect_system_info,
    detect_windows_display_name,
    detached_popen_kwargs,
    get_os_family,
    trim_process_memory,
)


def test_os_family_detection() -> None:
    assert get_os_family("linux") == "linux"
    assert get_os_family("linux2") == "linux"
    assert get_os_family("win32") == "windows"
    assert get_os_family("darwin") == "macos"
    assert get_os_family("freebsd14") == "other"


def test_linux_distro_and_session_detection(tmp_path: Path) -> None:
    os_rel = tmp_path / "os-release"
    os_rel.write_text('NAME="Ubuntu"\nPRETTY_NAME="Ubuntu 24.04.1 LTS"\n', encoding="utf-8")

    assert detect_linux_distro(os_rel) == "Ubuntu 24.04.1 LTS"

    info = detect_system_info(
        sys_platform="linux",
        env={"XDG_SESSION_TYPE": "wayland"},
        os_release_path=os_rel,
    )
    assert info.os_family == "linux"
    assert info.display_session == "Wayland"
    assert "Ubuntu 24.04.1 LTS" in info.os_name
    assert info.os_badge.startswith("Linux · ")
    assert "MPRIS2" in info.media_backend_hint


def test_windows_10_and_11_detection() -> None:
    assert "Windows 11" in detect_windows_display_name(build=26100)
    assert "Windows 10" in detect_windows_display_name(build=19045)

    info = detect_system_info(sys_platform="win32", win_build=26100)
    assert info.os_family == "windows"
    assert "Windows 11" in info.os_name
    assert info.os_badge.startswith("Windows · ")
    assert info.display_session == "Win32"
    assert "GSMTC" in info.media_backend_hint


def test_detached_popen_kwargs_per_os() -> None:
    assert detached_popen_kwargs("linux") == {"start_new_session": True}
    win_kw = detached_popen_kwargs("win32")
    assert "creationflags" in win_kw
    assert "start_new_session" not in win_kw
    trim_process_memory()
