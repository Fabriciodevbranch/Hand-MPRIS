"""Unit tests for the multilingual v0.2.0 voice intent parser."""

from __future__ import annotations

from hand_mpris.voice_intents import VoiceIntent, parse_voice_command


def test_play_artist_routes_to_youtube_music_by_default() -> None:
    cmd = parse_voice_command("play the killers")
    assert cmd.intent == VoiceIntent.PLAY_MUSIC
    assert cmd.platform_hint == "ytmusic"
    assert cmd.query.lower() == "the killers"

    cmd_pt = parse_voice_command("tocar Legião Urbana")
    assert cmd_pt.intent == VoiceIntent.PLAY_MUSIC
    assert cmd_pt.platform_hint == "ytmusic"
    assert cmd_pt.query == "Legião Urbana"


def test_explicit_youtube_override_routes_to_youtube_video() -> None:
    cmd = parse_voice_command("play the killers Mr Brightside at youtube")
    assert cmd.intent == VoiceIntent.PLAY_VIDEO
    assert cmd.platform_hint == "youtube"
    assert cmd.query == "the killers Mr Brightside"

    cmd_pt = parse_voice_command("tocar The Killers Mr Brightside no YouTube")
    assert cmd_pt.intent == VoiceIntent.PLAY_VIDEO
    assert cmd_pt.platform_hint == "youtube"
    assert cmd_pt.query == "The Killers Mr Brightside"


def test_explicit_youtube_music_and_spotify_overrides() -> None:
    cmd_ytm = parse_voice_command(
        "play Daft Punk on YouTube Music",
        default_music_service="youtube",
    )
    assert cmd_ytm.intent == VoiceIntent.PLAY_MUSIC
    assert cmd_ytm.platform_hint == "ytmusic"
    assert cmd_ytm.query == "Daft Punk"

    cmd_sp = parse_voice_command("tocar Coldplay no Spotify")
    assert cmd_sp.intent == VoiceIntent.PLAY_MUSIC
    assert cmd_sp.platform_hint == "spotify"
    assert cmd_sp.query == "Coldplay"


def test_video_verbs_and_cues_route_to_youtube_video() -> None:
    cmd_watch = parse_voice_command("watch Veritasium")
    assert cmd_watch.intent == VoiceIntent.PLAY_VIDEO
    assert cmd_watch.query == "Veritasium"

    cmd_tut = parse_voice_command("play Python GTK4 tutorial")
    assert cmd_tut.intent == VoiceIntent.PLAY_VIDEO
    assert cmd_tut.query == "Python GTK4 tutorial"


def test_open_website_multilingual_and_direct_domain() -> None:
    cmd_en = parse_voice_command("open G1")
    assert cmd_en.intent == VoiceIntent.OPEN_WEBSITE
    assert cmd_en.query == "G1"

    cmd_pt = parse_voice_command("abrir o G1")
    assert cmd_pt.intent == VoiceIntent.OPEN_WEBSITE
    assert cmd_pt.query == "G1"

    cmd_de = parse_voice_command("öffne Wikipedia")
    assert cmd_de.intent == VoiceIntent.OPEN_WEBSITE
    assert cmd_de.query == "Wikipedia"

    cmd_dom = parse_voice_command("reddit.com/r/linux")
    assert cmd_dom.intent == VoiceIntent.OPEN_WEBSITE
    assert cmd_dom.query == "reddit.com/r/linux"


def test_web_search_multilingual() -> None:
    cmd_en = parse_voice_command("search Python GTK4")
    assert cmd_en.intent == VoiceIntent.WEB_SEARCH
    assert cmd_en.query == "Python GTK4"

    cmd_pt = parse_voice_command("pesquisar receita de bolo")
    assert cmd_pt.intent == VoiceIntent.WEB_SEARCH
    assert cmd_pt.query == "receita de bolo"

    cmd_ddg = parse_voice_command("search arch linux on duckduckgo")
    assert cmd_ddg.intent == VoiceIntent.WEB_SEARCH
    assert cmd_ddg.platform_hint == "duckduckgo"
    assert cmd_ddg.query == "arch linux"


def test_solo_mpris_voice_commands() -> None:
    cases = [
        ("pause", "pause"),
        ("pausar", "pause"),
        ("resume", "play"),
        ("continuar", "play"),
        ("next song", "next"),
        ("próxima música", "next"),
        ("previous track", "previous"),
        ("anterior", "previous"),
        ("volume up", "volume_up"),
        ("aumentar volume", "volume_up"),
        ("volume down", "volume_down"),
        ("diminuir o volume", "volume_down"),
    ]
    for phrase, expected_action in cases:
        cmd = parse_voice_command(phrase)
        assert cmd.intent == VoiceIntent.MEDIA_CONTROL, f"Failed for {phrase!r}"
        assert cmd.media_action == expected_action, f"Failed for {phrase!r}"
