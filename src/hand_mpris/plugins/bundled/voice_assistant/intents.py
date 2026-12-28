"""Multilingual LLM-free voice intent parser for the bundled Voice Assistant plugin."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from enum import Enum


class VoiceIntent(str, Enum):
    PLAY_MUSIC = "play_music"
    PLAY_VIDEO = "play_video"
    OPEN_WEBSITE = "open_website"
    WEB_SEARCH = "web_search"
    MEDIA_CONTROL = "media_control"


@dataclass(frozen=True)
class VoiceCommand:
    intent: VoiceIntent
    query: str
    platform_hint: str = ""
    media_action: str = ""
    raw_text: str = ""


_SOLO_MEDIA_COMMANDS: dict[str, tuple[str, ...]] = {
    "pause": (
        "pause", "pause music", "pause video", "stop", "stop music",
        "pausar", "pausa", "pausar musica", "pausar video", "parar", "parar musica",
        "pausa la musica", "pausar musica", "detener",
        "pausieren", "stopp", "anhalten",
        "mettre en pause", "arreter",
        "一時停止", "停止", "暂停", "пауза", "стоп",
    ),
    "play": (
        "play", "resume", "continue", "unpause", "resume music", "continue playing",
        "continuar", "retomar", "despausar", "continuar tocando", "tocar",
        "reanudar", "seguir",
        "fortsetzen", "weiterspielen",
        "continuer", "reprendre",
        "再生", "继续", "продолжить",
    ),
    "next": (
        "next", "next song", "next track", "next video", "skip", "skip song",
        "proxima", "proxima musica", "proximo", "proximo video", "pular", "pular musica", "avancar",
        "siguiente", "siguiente cancion", "saltar",
        "nachster", "nachstes lied", "uberspringen",
        "suivant", "chanson suivante", "passer",
        "次", "次の曲", "下一首", "следующий", "следующая",
    ),
    "previous": (
        "previous", "previous song", "previous track", "go back", "back",
        "anterior", "musica anterior", "voltar", "voltar musica",
        "cancion anterior", "volver",
        "vorheriger", "vorheriges lied", "zuruck",
        "precedent", "chanson precedente",
        "前", "前の曲", "上一首", "предыдущий", "предыдущая",
    ),
    "volume_up": (
        "volume up", "louder", "increase volume", "turn up", "turn up the volume", "raise volume",
        "aumentar volume", "aumentar o volume", "mais alto", "subir volume", "subir o volume",
        "subir volumen", "mas alto",
        "lauter", "lautstarke erhohen",
        "monter le volume", "plus fort",
        "音量上げて", "音量を上げる", "调大音量", "громче",
    ),
    "volume_down": (
        "volume down", "quieter", "lower volume", "decrease volume", "turn down", "turn down the volume",
        "diminuir volume", "diminuir o volume", "abaixar volume", "abaixar o volume", "mais baixo",
        "bajar volumen", "mas bajo",
        "leiser", "lautstarke verringern",
        "baisser le volume", "moins fort",
        "音量下げて", "音量を下げる", "调小音量", "тише",
    ),
}


def _strip_accents(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


_MEDIA_LOOKUP: dict[str, str] = {
    _strip_accents(phrase).lower(): action
    for action, phrases in _SOLO_MEDIA_COMMANDS.items()
    for phrase in phrases
}

_FILLER_PREFIX_RE = re.compile(
    r"^(?:(?:hey|ok|okay|please|could you|can you|por favor|ei|oi|hola|bitte|s'il te plait)\s+)+",
    re.IGNORECASE,
)

_PLATFORM_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "ytmusic",
        re.compile(
            r"(?:\b(?:on|at|in|from|via|no|na|em|pelo|en|auf|sur)\s+(?:the\s+|o\s+)?(?:youtube\s+music|yt\s+music)\b)",
            re.IGNORECASE,
        ),
    ),
    (
        "youtube",
        re.compile(
            r"(?:\b(?:on|at|in|from|via|no|na|em|pelo|en|auf|sur)\s+(?:the\s+|o\s+)?youtube\b(?!\s+music))",
            re.IGNORECASE,
        ),
    ),
    (
        "spotify",
        re.compile(
            r"(?:\b(?:on|at|in|from|via|no|na|em|pelo|en|auf|sur)\s+(?:the\s+|o\s+)?spotify\b)",
            re.IGNORECASE,
        ),
    ),
    (
        "google",
        re.compile(
            r"(?:\b(?:on|at|in|no|na|en|auf|sur)\s+(?:the\s+|o\s+)?google\b)",
            re.IGNORECASE,
        ),
    ),
    (
        "duckduckgo",
        re.compile(
            r"(?:\b(?:on|at|in|no|na|en|auf|sur)\s+duckduckgo\b)",
            re.IGNORECASE,
        ),
    ),
)

_SEARCH_VERB_RE = re.compile(
    r"^(?:(?:"
    r"search\s+for|search|google\s+for|google|look\s+up|find\s+info\s+about"
    r"|pesquisar\s+por|pesquisar\s+sobre|pesquisar|pesquisa\s+por|pesquisa"
    r"|buscar\s+por|buscar|procurar\s+por|procurar"
    r"|suche\s+nach|suchen|nachschlagen"
    r"|rechercher|chercher"
    r"|найти|поиск"
    r")(?:\s+|$)|(?:検索して|検索|搜索)\s*)(.*)$",
    re.IGNORECASE,
)

_OPEN_WEBSITE_VERB_RE = re.compile(
    r"^(?:(?:"
    r"open\s+the\s+website|open\s+website|open\s+site|open\s+the|open|go\s+to|visit|navigate\s+to"
    r"|abrir\s+o\s+site|abrir\s+site|abrir\s+a\s+p[aá]gina|abrir\s+o|abrir\s+a|abrir"
    r"|abre\s+o\s+site|abre\s+o|abre\s+a|abre|abra\s+o|abra\s+a|abra"
    r"|ir\s+para\s+o|ir\s+para\s+a|ir\s+para|acessar\s+o|acessar\s+a|acessar"
    r"|abre\s+la\s+p[aá]gina|ir\s+a|visitar"
    r"|[oö]ffne\s+die\s+webseite|[oö]ffne|[oö]ffnen|gehe\s+zu"
    r"|ouvrir\s+le\s+site|ouvrir|aller\s+sur"
    r"|открыть|открой"
    r")(?:\s+|$)|(?:開く|開いて|打开)\s*)(.*)$",
    re.IGNORECASE,
)

_WATCH_VIDEO_VERB_RE = re.compile(
    r"^(?:(?:"
    r"watch\s+the\s+video|watch\s+video|watch"
    r"|assistir\s+o\s+v[ií]deo|assistir\s+v[ií]deo|assistir\s+a|assistir\s+o|assistir"
    r"|ver\s+o\s+v[ií]deo|ver\s+v[ií]deo|ver\s+el\s+v[ií]deo"
    r"|anschauen|video\s+abspielen"
    r"|regarder\s+la\s+vid[eé]o|regarder"
    r"|смотреть"
    r")(?:\s+|$)|(?:動画を見る|看视频)\s*)(.*)$",
    re.IGNORECASE,
)

_PLAY_MUSIC_VERB_RE = re.compile(
    r"^(?:(?:"
    r"play\s+the\s+song|play\s+song|play\s+music|play\s+me|play|listen\s+to|put\s+on"
    r"|tocar\s+a\s+m[uú]sica|tocar\s+m[uú]sica|tocar\s+o|tocar\s+a|tocar"
    r"|toca\s+a\s+m[uú]sica|toca\s+a|toca\s+o|toca"
    r"|ouvir\s+a\s+m[uú]sica|ouvir\s+m[uú]sica|ouvir\s+o|ouvir\s+a|ouvir"
    r"|escutar\s+a|escutar\s+o|escutar|reproduzir"
    r"|pon\s+la\s+canci[oó]n|pon|poner|escuchar|reproducir"
    r"|spiele|spiel|abspielen|h[oö]ren"
    r"|jouer|joue|[eé]couter"
    r"|включи|включить|поставь"
    r")(?:\s+|$)|(?:再生して|再生|流して|播放)\s*)(.*)$",
    re.IGNORECASE,
)

_VIDEO_CUE_RE = re.compile(
    r"\b(?:video|v[ií]deo|tutorial|podcast|trailer|gameplay|review|unboxing|"
    r"documentary|document[aá]rio|entrevista|interview|aula|lecture|vlog|highlights)\b",
    re.IGNORECASE,
)

_DOMAIN_RE = re.compile(
    r"^(?:https?://)?(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)*[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
    r"(?:\.[a-z]{2,})(?:/[^\s]*)?$",
    re.IGNORECASE,
)


def _clean_text(text: str) -> str:
    cleaned = re.sub(r"\s+", " ", text.strip())
    return cleaned.strip(" .,!?;:\"'")


def _extract_platform_hint(text: str) -> tuple[str, str]:
    for platform, pattern in _PLATFORM_PATTERNS:
        if pattern.search(text):
            stripped = pattern.sub(" ", text)
            return _clean_text(stripped), platform
    return text, ""


def parse_voice_command(
    raw_text: str,
    default_music_service: str = "ytmusic",
) -> VoiceCommand:
    """Parse a transcribed spoken utterance into a structured VoiceCommand."""
    cleaned = _clean_text(raw_text)
    if not cleaned:
        return VoiceCommand(
            intent=VoiceIntent.PLAY_MUSIC,
            query="",
            platform_hint=default_music_service,
            raw_text=raw_text,
        )

    working = _clean_text(_FILLER_PREFIX_RE.sub("", cleaned))
    if not working:
        working = cleaned

    norm_solo = _strip_accents(working).lower()
    if norm_solo in _MEDIA_LOOKUP:
        return VoiceCommand(
            intent=VoiceIntent.MEDIA_CONTROL,
            query="",
            media_action=_MEDIA_LOOKUP[norm_solo],
            raw_text=raw_text,
        )

    without_platform, platform_hint = _extract_platform_hint(working)

    if platform_hint in ("google", "duckduckgo"):
        m_search = _SEARCH_VERB_RE.match(without_platform)
        query = _clean_text(m_search.group(1)) if m_search else without_platform
        return VoiceCommand(
            intent=VoiceIntent.WEB_SEARCH,
            query=query or working,
            platform_hint=platform_hint,
            raw_text=raw_text,
        )

    m_search = _SEARCH_VERB_RE.match(without_platform)
    if m_search and _clean_text(m_search.group(1)):
        return VoiceCommand(
            intent=VoiceIntent.WEB_SEARCH,
            query=_clean_text(m_search.group(1)),
            platform_hint=platform_hint,
            raw_text=raw_text,
        )

    m_open = _OPEN_WEBSITE_VERB_RE.match(working)
    if m_open and _clean_text(m_open.group(1)):
        target = _clean_text(m_open.group(1))
        return VoiceCommand(
            intent=VoiceIntent.OPEN_WEBSITE,
            query=target,
            platform_hint="",
            raw_text=raw_text,
        )

    if _DOMAIN_RE.match(working):
        return VoiceCommand(
            intent=VoiceIntent.OPEN_WEBSITE,
            query=working,
            platform_hint="",
            raw_text=raw_text,
        )

    m_watch = _WATCH_VIDEO_VERB_RE.match(without_platform)
    if m_watch and _clean_text(m_watch.group(1)):
        query = _clean_text(m_watch.group(1))
        if platform_hint in ("ytmusic", "spotify"):
            return VoiceCommand(
                intent=VoiceIntent.PLAY_MUSIC,
                query=query,
                platform_hint=platform_hint,
                raw_text=raw_text,
            )
        return VoiceCommand(
            intent=VoiceIntent.PLAY_VIDEO,
            query=query,
            platform_hint="youtube",
            raw_text=raw_text,
        )

    m_play = _PLAY_MUSIC_VERB_RE.match(without_platform)
    query = _clean_text(m_play.group(1)) if m_play and _clean_text(m_play.group(1)) else without_platform

    if platform_hint == "youtube":
        return VoiceCommand(
            intent=VoiceIntent.PLAY_VIDEO,
            query=query,
            platform_hint="youtube",
            raw_text=raw_text,
        )
    if platform_hint in ("ytmusic", "spotify"):
        return VoiceCommand(
            intent=VoiceIntent.PLAY_MUSIC,
            query=query,
            platform_hint=platform_hint,
            raw_text=raw_text,
        )

    if _VIDEO_CUE_RE.search(query):
        return VoiceCommand(
            intent=VoiceIntent.PLAY_VIDEO,
            query=query,
            platform_hint="youtube",
            raw_text=raw_text,
        )

    if default_music_service == "youtube":
        return VoiceCommand(
            intent=VoiceIntent.PLAY_VIDEO,
            query=query,
            platform_hint="youtube",
            raw_text=raw_text,
        )

    return VoiceCommand(
        intent=VoiceIntent.PLAY_MUSIC,
        query=query,
        platform_hint="ytmusic",
        raw_text=raw_text,
    )
