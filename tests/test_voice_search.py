"""Unit tests for experimental voice-to-YouTube search helpers."""

from __future__ import annotations

import json
import threading

import hand_mpris.voice_search as voice_search
from hand_mpris.voice_search import (
    VoiceSearchController,
    list_browsers,
    open_url_in_browser,
    parse_youtube_search_html,
)


def test_list_browsers_discovers_installed_and_deduplicates() -> None:
    available = {
        "google-chrome": "/usr/bin/google-chrome",
        "google-chrome-stable": "/usr/bin/google-chrome-stable",
        "firefox": "/usr/bin/firefox",
    }
    browsers = list_browsers(which=lambda name: available.get(name))
    labels = [b.label for b in browsers]
    assert labels == ["System Default", "Google Chrome", "Firefox"]


def test_parse_youtube_search_html_from_yt_initial_data() -> None:
    payload = {
        "contents": {
            "twoColumnSearchResultsRenderer": {
                "primaryContents": {
                    "sectionListRenderer": {
                        "contents": [
                            {
                                "videoRenderer": {
                                    "videoId": "dQw4w9WgXcQ",
                                    "title": {"runs": [{"text": "Rick Astley - Never Gonna Give You Up"}]},
                                }
                            }
                        ]
                    }
                }
            }
        }
    }
    html = f"<html><script>var ytInitialData = {json.dumps(payload)};</script></html>"
    match = parse_youtube_search_html(html, "rick astley")
    assert match.video_id == "dQw4w9WgXcQ"
    assert match.title == "Rick Astley - Never Gonna Give You Up"
    assert match.url == "https://www.youtube.com/watch?v=dQw4w9WgXcQ"


def test_parse_youtube_search_html_falls_back_to_search_url() -> None:
    match = parse_youtube_search_html("<html>empty</html>", "lofi hip hop")
    assert match.video_id == ""
    assert match.url == "https://www.youtube.com/results?search_query=lofi+hip+hop"


def test_open_url_in_browser_uses_configured_browser() -> None:
    launched: list[list[str]] = []

    def fake_popen(argv, **_kwargs):
        launched.append(argv)
        return None

    ok, used = open_url_in_browser(
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        browser_cmd="firefox",
        which=lambda name: f"/usr/bin/{name}" if name in ("firefox", "xdg-open") else None,
        popen=fake_popen,
    )
    assert ok is True
    assert used == "firefox"
    assert launched == [["/usr/bin/firefox", "https://www.youtube.com/watch?v=dQw4w9WgXcQ"]]


def test_media_callback_exception_reports_failure(monkeypatch) -> None:
    class Recorder:
        sample_rate = 16000

        def stop(self):
            return b"audio"

    monkeypatch.setattr(voice_search, "transcribe_pcm", lambda *args, **kwargs: ("pause", ""))
    controller = VoiceSearchController(recorder=Recorder())
    completed = threading.Event()
    results = []

    def fail(_action):
        raise TimeoutError("MPRIS timed out")

    def complete(result):
        results.append(result)
        completed.set()

    controller.stop_and_search_async("", "en", on_media_command=fail, on_complete=complete)
    assert completed.wait(2)
    assert results[0].ok is False
    assert results[0].transcript == "pause"
    assert "MPRIS timed out" in results[0].detail
