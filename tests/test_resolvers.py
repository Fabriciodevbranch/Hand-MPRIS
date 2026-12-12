"""Unit tests for YouTube Music, Website (uniform Wikidata P856), and Web Search resolvers."""

from __future__ import annotations

from hand_mpris.resolvers import (
    _pick_official_url_from_entities,
    resolve_web_search,
    resolve_website,
    resolve_youtube_music,
)


class _FakeYTMusicArtist:
    def search(self, _query: str, limit: int = 6):
        return [
            {
                "resultType": "artist",
                "artists": [{"name": "The Killers", "id": "UCneQ7UWyu9USLDgMya6T7IA"}],
            },
            {
                "resultType": "song",
                "title": "Mr. Brightside",
                "videoId": "m2zUrruKjDQ",
            },
        ]

    def get_artist(self, _artist_id: str):
        return {
            "name": "The Killers",
            "shuffleId": "RDAOCa4ZRwGHEx7YkdtvgaZ0qQ",
            "radioId": "RDEMCa4ZRwGHEx7YkdtvgaZ0qQ",
            "songs": {
                "results": [{"title": "Mr. Brightside", "videoId": "m2zUrruKjDQ"}]
            },
        }


class _FakeYTMusicSong:
    def search(self, _query: str, limit: int = 6):
        return [
            {
                "resultType": "song",
                "title": "Mr. Brightside",
                "videoId": "m2zUrruKjDQ",
            }
        ]


class _FakeYTMusicPlaylist:
    def search(self, _query: str, limit: int = 6):
        return [
            {
                "resultType": "playlist",
                "title": "Living Room Lofi",
                "playlistId": "RDCLAK5uy_lRr70m6uTvLpxAG3G6Yuc41cJBIXODAws",
            }
        ]

    def get_watch_playlist(self, playlistId: str, limit: int = 2):
        return {"tracks": [{"title": "Water & Sand", "videoId": "96DLCNRMj0A"}]}


def test_resolve_youtube_music_artist_opens_artist_playlist() -> None:
    res = resolve_youtube_music("The Killers", ytm_client=_FakeYTMusicArtist())
    assert res.source == "YouTube Music"
    assert res.kind == "playlist"
    assert (
        res.url
        == "https://music.youtube.com/watch?v=m2zUrruKjDQ&list=RDAOCa4ZRwGHEx7YkdtvgaZ0qQ"
    )


def test_resolve_youtube_music_song_opens_direct_watch_url() -> None:
    res = resolve_youtube_music("Mr Brightside", ytm_client=_FakeYTMusicSong())
    assert res.source == "YouTube Music"
    assert res.kind == "song"
    assert res.url == "https://music.youtube.com/watch?v=m2zUrruKjDQ"


def test_resolve_youtube_music_playlist_autoplays_first_track() -> None:
    res = resolve_youtube_music("lo-fi playlist", ytm_client=_FakeYTMusicPlaylist())
    assert res.kind == "playlist"
    assert (
        res.url
        == "https://music.youtube.com/watch?v=96DLCNRMj0A&list=RDCLAK5uy_lRr70m6uTvLpxAG3G6Yuc41cJBIXODAws"
    )


def test_resolve_website_treats_sites_uniformly_without_special_cases() -> None:
    # With live lookup disabled, G1 and R7 are treated identically (both fall back to search)
    g1 = resolve_website("G1", allow_live_lookup=False)
    r7 = resolve_website("R7", allow_live_lookup=False)
    assert g1.kind == "search"
    assert r7.kind == "search"
    assert g1.source == "Google"
    assert r7.source == "Google"

    # Optional user custom shortcuts and direct domains work immediately
    custom = resolve_website(
        "meu painel",
        custom_shortcuts={"meu painel": "https://dashboard.example.com"},
        allow_live_lookup=False,
    )
    assert custom.url == "https://dashboard.example.com"

    direct = resolve_website("github.com/Fabriciodevbranch", allow_live_lookup=False)
    assert direct.url == "https://github.com/Fabriciodevbranch"


def test_pick_official_url_from_wikidata_entities_prefers_https() -> None:
    entities = {
        "Q1": {"claims": {}},
        "Q2": {
            "claims": {
                "P856": [
                    {"mainsnak": {"datavalue": {"value": "http://www.uol.com.br/"}}},
                    {"mainsnak": {"datavalue": {"value": "https://www.uol.com.br/"}}},
                ]
            }
        },
    }
    url = _pick_official_url_from_entities(["Q1", "Q2"], entities)
    assert url == "https://www.uol.com.br/"


def test_resolve_web_search_google_and_duckduckgo() -> None:
    g = resolve_web_search("python gtk4", engine="google")
    assert g.url == "https://www.google.com/search?q=python+gtk4"
    assert g.source == "Google"

    d = resolve_web_search("python gtk4", engine="duckduckgo")
    assert d.url == "https://duckduckgo.com/?q=python+gtk4"
    assert d.source == "DuckDuckGo"


def test_resolve_website_subdomains_and_multipart_suffixes() -> None:
    for domain in ("g1.globo.com", "google.co.uk", "a.b.example.com/path"):
        assert resolve_website(domain, allow_live_lookup=False).url == f"https://{domain}"
