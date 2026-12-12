"""Target resolvers for Hand MPRIS flexible voice commands.

Resolves parsed VoiceCommands into direct playback / browser URLs consistently:
  - YouTube Music (artist radio/shuffle playlist, song, album, playlist via ytmusicapi)
  - YouTube Video (best-match watch URL via ytInitialData)
  - Spotify Web (when explicitly requested)
  - Websites (direct domain -> optional user shortcuts -> Wikidata P856 official website API -> search fallback)
  - Web Search (Google default or DuckDuckGo)
"""

from __future__ import annotations

import json
import locale
import logging
import re
import unicodedata
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any

from hand_mpris import __version__
from hand_mpris.voice_intents import VoiceCommand, VoiceIntent

logger = logging.getLogger(__name__)

SEARCH_ENGINES: tuple[tuple[str, str], ...] = (
    ("google", "Google"),
    ("duckduckgo", "DuckDuckGo"),
)

DEFAULT_MUSIC_PLATFORMS: tuple[tuple[str, str], ...] = (
    ("ytmusic", "YouTube Music (Default)"),
    ("youtube", "YouTube Video"),
)

_DOMAIN_RE = re.compile(
    r"^(?:https?://)?(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)*[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
    r"(?:\.[a-z]{2,})(?:/[^\s]*)?$",
    re.IGNORECASE,
)

_WIKIDATA_HEADERS = {
    "User-Agent": f"HandMPRIS/{__version__} (https://github.com/Fabriciodevbranch/Hand-MPRIS)",
    "Accept": "application/json",
}

# In-memory cache for resolved Wikidata official websites: (norm_query, lang) -> url
_WEBSITE_CACHE: dict[tuple[str, str], str] = {}


@dataclass(frozen=True)
class ResolvedTarget:
    url: str
    title: str
    kind: str  # "playlist", "song", "video", "website", "search"
    source: str  # "YouTube Music", "YouTube", "Spotify", "Website", "Google", "DuckDuckGo"


def _normalize_key(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text.strip().lower())
    no_accents = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", no_accents).strip(" .,!?;:\"'")


def _system_lang_code() -> str:
    try:
        loc = locale.getlocale()[0] or ""
        if loc:
            return loc.split("_", 1)[0].split("-", 1)[0].lower()
    except Exception:
        pass
    return "en"


def _build_lookup_languages(language: str = "") -> tuple[str, ...]:
    """Build ordered, deduplicated language codes for Wikidata entity lookup."""
    candidates: list[str] = []
    if language:
        code = language.split("-", 1)[0].split("_", 1)[0].strip().lower()
        if code:
            candidates.append(code)
    sys_code = _system_lang_code()
    if sys_code:
        candidates.append(sys_code)
    candidates.append("en")

    ordered: list[str] = []
    for c in candidates:
        if c and c not in ordered:
            ordered.append(c)
    return tuple(ordered)


def resolve_web_search(query: str, engine: str = "google") -> ResolvedTarget:
    """Build a direct Google or DuckDuckGo search URL."""
    clean = query.strip()
    if engine == "duckduckgo":
        encoded = urllib.parse.urlencode({"q": clean})
        return ResolvedTarget(
            url=f"https://duckduckgo.com/?{encoded}",
            title=clean,
            kind="search",
            source="DuckDuckGo",
        )
    encoded = urllib.parse.urlencode({"q": clean})
    return ResolvedTarget(
        url=f"https://www.google.com/search?{encoded}",
        title=clean,
        kind="search",
        source="Google",
    )


def resolve_spotify_web(query: str) -> ResolvedTarget:
    """Open Spotify Web search for the requested music query."""
    clean = query.strip()
    encoded = urllib.parse.quote(clean)
    return ResolvedTarget(
        url=f"https://open.spotify.com/search/{encoded}",
        title=clean,
        kind="song",
        source="Spotify",
    )


def _pick_official_url_from_entities(
    ordered_ids: list[str],
    entities: dict[str, Any],
) -> str | None:
    """Pick the best official website URL (P856) from Wikidata entities, preferring HTTPS."""
    for eid in ordered_ids:
        claims = (entities.get(eid) or {}).get("claims") or {}
        p856 = claims.get("P856") or []
        urls: list[str] = []
        for claim in p856:
            val = (
                (claim.get("mainsnak") or {})
                .get("datavalue", {})
                .get("value")
            )
            if isinstance(val, str) and val.startswith(("http://", "https://")):
                urls.append(val)
        if not urls:
            continue
        for u in urls:
            if u.startswith("https://"):
                return u
        return urls[0]
    return None


def _lookup_wikidata_official_website(
    query: str,
    language: str = "",
    timeout: float = 5.0,
) -> str | None:
    """Look up a site's official URL (P856) via the public Wikidata API.

    Treats all sites uniformly (no hardcoded special cases like G1 vs R7).
    Tries the spoken language first, then the system locale language, then English.
    """
    norm_q = _normalize_key(query)
    langs = _build_lookup_languages(language)
    cache_key = (norm_q, langs[0] if langs else "en")
    if cache_key in _WEBSITE_CACHE:
        return _WEBSITE_CACHE[cache_key]

    for lang in langs:
        try:
            qs = urllib.parse.urlencode(
                {
                    "action": "wbsearchentities",
                    "search": query.strip(),
                    "language": lang,
                    "limit": 5,
                    "format": "json",
                }
            )
            req = urllib.request.Request(
                f"https://www.wikidata.org/w/api.php?{qs}",
                headers=_WIKIDATA_HEADERS,
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                search_data = json.loads(resp.read().decode("utf-8", errors="ignore"))

            ids = [
                str(item["id"])
                for item in (search_data.get("search") or [])
                if item.get("id")
            ]
            if not ids:
                continue

            qs2 = urllib.parse.urlencode(
                {
                    "action": "wbgetentities",
                    "ids": "|".join(ids),
                    "props": "claims",
                    "format": "json",
                }
            )
            req2 = urllib.request.Request(
                f"https://www.wikidata.org/w/api.php?{qs2}",
                headers=_WIKIDATA_HEADERS,
            )
            with urllib.request.urlopen(req2, timeout=timeout) as resp2:
                ent_data = json.loads(resp2.read().decode("utf-8", errors="ignore"))

            url = _pick_official_url_from_entities(ids, ent_data.get("entities") or {})
            if url:
                _WEBSITE_CACHE[cache_key] = url
                return url
        except Exception as exc:
            logger.debug("Wikidata lookup (%s) failed for %r: %s", lang, query, exc)

    return None


def resolve_website(
    target: str,
    custom_shortcuts: dict[str, str] | None = None,
    search_engine: str = "google",
    language: str = "",
    allow_live_lookup: bool = True,
) -> ResolvedTarget:
    """Resolve any website name or domain uniformly into a direct HTTPS URL.

    1. Direct domain / URL (e.g. "r7.com", "g1.globo.com")
    2. Optional user-configured custom shortcuts in config.json
    3. Public Wikidata official-website API (uniform for G1, R7, UOL, BBC, GitHub, etc.)
    4. Fallback to configured web search engine (Google / DuckDuckGo)
    """
    clean = target.strip()

    # 1. Explicit URL or domain name
    if _DOMAIN_RE.match(clean):
        url = clean if clean.startswith(("http://", "https://")) else f"https://{clean}"
        host = urllib.parse.urlparse(url).netloc or clean
        return ResolvedTarget(url=url, title=host, kind="website", source="Website")

    # 2. Optional user-defined custom shortcuts (no hardcoded site special cases)
    if custom_shortcuts:
        norm_map = {
            _normalize_key(k): v.strip()
            for k, v in custom_shortcuts.items()
            if _normalize_key(k) and v.strip()
        }
        norm_target = _normalize_key(clean)
        if norm_target in norm_map:
            url = norm_map[norm_target]
            host = urllib.parse.urlparse(url).netloc or clean
            return ResolvedTarget(url=url, title=host, kind="website", source="Website")

    # 3. Uniform official-website lookup via Wikidata P856 API
    if allow_live_lookup:
        found_url = _lookup_wikidata_official_website(clean, language=language)
        if found_url:
            host = urllib.parse.urlparse(found_url).netloc or clean
            return ResolvedTarget(
                url=found_url, title=host, kind="website", source="Website"
            )

    # 4. Graceful fallback to web search
    return resolve_web_search(clean, engine=search_engine)


def resolve_youtube_music(
    query: str,
    ytm_client: Any | None = None,
) -> ResolvedTarget:
    """Resolve a music query on YouTube Music into an auto-playing watch/playlist URL.

    - Artist match   -> top artist song + official artist shuffle/radio playlist
    - Playlist/Album -> track #1 + playlistId so playback begins immediately
    - Song / Video   -> direct music.youtube.com/watch?v=<videoId>
    """
    clean = query.strip()
    fallback_url = (
        f"https://music.youtube.com/search?{urllib.parse.urlencode({'q': clean})}"
    )

    try:
        if ytm_client is None:
            from ytmusicapi import YTMusic

            ytm_client = YTMusic()

        results = ytm_client.search(clean, limit=6) or []
    except Exception as exc:
        logger.warning("ytmusicapi search failed (%s); falling back to YTMusic search URL", exc)
        return ResolvedTarget(
            url=fallback_url,
            title=clean,
            kind="search",
            source="YouTube Music",
        )

    if not results:
        return ResolvedTarget(
            url=fallback_url,
            title=clean,
            kind="search",
            source="YouTube Music",
        )

    top = results[0]
    rtype = str(top.get("resultType", "")).lower()

    # Case 1: Artist / Band -> play artist's official playlist / radio mix
    if rtype == "artist":
        artists_list = top.get("artists") or []
        artist_name = (
            (artists_list[0].get("name") if artists_list else None)
            or top.get("artist")
            or clean
        )
        artist_id = (
            (artists_list[0].get("id") if artists_list else None)
            or top.get("browseId")
        )

        first_vid = None
        playlist_id = None

        for r in results[1:]:
            if r.get("videoId"):
                first_vid = str(r["videoId"])
                break

        if artist_id:
            try:
                art_info = ytm_client.get_artist(artist_id) or {}
                playlist_id = art_info.get("shuffleId") or art_info.get("radioId")
                art_songs = (art_info.get("songs") or {}).get("results") or []
                if art_songs and art_songs[0].get("videoId"):
                    first_vid = str(art_songs[0]["videoId"])
            except Exception as exc:
                logger.debug("ytmusicapi get_artist failed for %s: %s", artist_id, exc)

        if first_vid and playlist_id:
            return ResolvedTarget(
                url=f"https://music.youtube.com/watch?v={first_vid}&list={playlist_id}",
                title=f"{artist_name} (Playlist)",
                kind="playlist",
                source="YouTube Music",
            )
        if first_vid:
            return ResolvedTarget(
                url=f"https://music.youtube.com/watch?v={first_vid}&list=RDAMVM{first_vid}",
                title=f"{artist_name} (Mix)",
                kind="playlist",
                source="YouTube Music",
            )
        if artist_id:
            return ResolvedTarget(
                url=f"https://music.youtube.com/channel/{artist_id}",
                title=str(artist_name),
                kind="playlist",
                source="YouTube Music",
            )

    # Case 2: Playlist or Album -> play track #1 inside the playlist immediately
    if rtype in ("playlist", "album"):
        title = str(top.get("title") or clean)
        playlist_id = top.get("playlistId")
        if not playlist_id and rtype == "album" and top.get("browseId"):
            try:
                alb = ytm_client.get_album(top["browseId"]) or {}
                playlist_id = alb.get("audioPlaylistId")
            except Exception as exc:
                logger.debug("ytmusicapi get_album failed: %s", exc)

        if playlist_id:
            first_vid = None
            try:
                wp = ytm_client.get_watch_playlist(playlistId=playlist_id, limit=2) or {}
                tracks = wp.get("tracks") or []
                if tracks and tracks[0].get("videoId"):
                    first_vid = str(tracks[0]["videoId"])
            except Exception as exc:
                logger.debug("ytmusicapi get_watch_playlist failed: %s", exc)

            if first_vid:
                return ResolvedTarget(
                    url=f"https://music.youtube.com/watch?v={first_vid}&list={playlist_id}",
                    title=title,
                    kind="playlist",
                    source="YouTube Music",
                )
            return ResolvedTarget(
                url=f"https://music.youtube.com/playlist?list={playlist_id}",
                title=title,
                kind="playlist",
                source="YouTube Music",
            )

    # Case 3: Song or Video -> direct watch URL
    chosen = top
    if not chosen.get("videoId"):
        for r in results:
            if r.get("resultType") == "song" and r.get("videoId"):
                chosen = r
                break
        else:
            for r in results:
                if r.get("videoId"):
                    chosen = r
                    break

    vid = chosen.get("videoId")
    if vid:
        title = str(chosen.get("title") or clean)
        return ResolvedTarget(
            url=f"https://music.youtube.com/watch?v={vid}",
            title=title,
            kind="song",
            source="YouTube Music",
        )

    return ResolvedTarget(
        url=fallback_url,
        title=clean,
        kind="search",
        source="YouTube Music",
    )


def resolve_voice_command(
    cmd: VoiceCommand,
    youtube_video_resolver,
    search_engine: str = "google",
    custom_site_shortcuts: dict[str, str] | None = None,
    language: str = "",
    ytm_client: Any | None = None,
) -> ResolvedTarget | None:
    """Resolve a non-MPRIS VoiceCommand into a ResolvedTarget URL."""
    if cmd.intent == VoiceIntent.MEDIA_CONTROL or not cmd.query:
        return None

    if cmd.intent == VoiceIntent.PLAY_MUSIC:
        if cmd.platform_hint == "spotify":
            return resolve_spotify_web(cmd.query)
        return resolve_youtube_music(cmd.query, ytm_client=ytm_client)

    if cmd.intent == VoiceIntent.PLAY_VIDEO:
        match = youtube_video_resolver(cmd.query)
        return ResolvedTarget(
            url=match.url,
            title=match.title,
            kind="video",
            source="YouTube",
        )

    if cmd.intent == VoiceIntent.OPEN_WEBSITE:
        return resolve_website(
            cmd.query,
            custom_shortcuts=custom_site_shortcuts,
            search_engine=search_engine,
            language=language,
        )

    if cmd.intent == VoiceIntent.WEB_SEARCH:
        engine = (
            cmd.platform_hint
            if cmd.platform_hint in ("google", "duckduckgo")
            else search_engine
        )
        return resolve_web_search(cmd.query, engine=engine)

    return None
