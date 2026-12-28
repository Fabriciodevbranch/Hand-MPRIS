"""Backward-compatible shim for the bundled Voice Assistant intent parser.

The canonical implementation now lives in
``hand_mpris.plugins.bundled.voice_assistant.intents``.
"""

from __future__ import annotations

from hand_mpris.plugins.bundled.voice_assistant.intents import (
    VoiceCommand,
    VoiceIntent,
    parse_voice_command,
)

__all__ = ["VoiceCommand", "VoiceIntent", "parse_voice_command"]
