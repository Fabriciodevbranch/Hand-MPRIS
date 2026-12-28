"""Backward-compatible shim for the bundled Voice Assistant URL resolvers.

The canonical implementation now lives in
``hand_mpris.plugins.bundled.voice_assistant.resolvers``.
"""

from __future__ import annotations

from hand_mpris.plugins.bundled.voice_assistant.resolvers import (
    DEFAULT_MUSIC_PLATFORMS,
    SEARCH_ENGINES,
    ResolvedTarget,
    _pick_official_url_from_entities,
    resolve_spotify_web,
    resolve_voice_command,
    resolve_web_search,
    resolve_website,
    resolve_youtube_music,
)

__all__ = [
    "DEFAULT_MUSIC_PLATFORMS",
    "SEARCH_ENGINES",
    "ResolvedTarget",
    "_pick_official_url_from_entities",
    "resolve_spotify_web",
    "resolve_voice_command",
    "resolve_web_search",
    "resolve_website",
    "resolve_youtube_music",
]
