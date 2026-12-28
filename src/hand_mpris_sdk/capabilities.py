"""Capability definitions and least-privilege access errors for Hand-MPRIS plugins."""

from __future__ import annotations

from enum import Enum


class Capability(str, Enum):
    """Named capabilities that plugins must declare in their manifest before use."""

    VISION_LANDMARKS_READ = "vision.landmarks.read"
    CAMERA_FRAMES_READ = "camera.frames.read"
    AUDIO_MICROPHONE = "audio.microphone"
    MEDIA_PLAYBACK_CONTROL = "media.playback.control"
    MEDIA_VOLUME_CONTROL = "media.volume.control"
    INPUT_POINTER_CONTROL = "input.pointer.control"
    INPUT_KEYBOARD_CONTROL = "input.keyboard.control"
    FILESYSTEM_PICTURES_WRITE = "filesystem.pictures.write"
    BROWSER_TABS_CONTROL = "browser.tabs.control"
    NETWORK_ACCESS = "network.access"


CAPABILITY_DESCRIPTIONS: dict[Capability, str] = {
    Capability.VISION_LANDMARKS_READ: (
        "Read normalized hand landmarks, handedness, confidence, and pose hints "
        "from the shared vision pipeline."
    ),
    Capability.CAMERA_FRAMES_READ: (
        "Read raw webcam image frames from the shared vision pipeline."
    ),
    Capability.AUDIO_MICROPHONE: (
        "Access the system microphone for audio capture."
    ),
    Capability.MEDIA_PLAYBACK_CONTROL: (
        "Control media playback (play, pause, next, previous) via core media backends."
    ),
    Capability.MEDIA_VOLUME_CONTROL: (
        "Adjust media player or system audio volume via core media backends."
    ),
    Capability.INPUT_POINTER_CONTROL: (
        "Emit virtual mouse pointer movement, click, and scroll events."
    ),
    Capability.INPUT_KEYBOARD_CONTROL: (
        "Emit virtual keyboard input events."
    ),
    Capability.FILESYSTEM_PICTURES_WRITE: (
        "Write captured images into the user's Pictures directory."
    ),
    Capability.BROWSER_TABS_CONTROL: (
        "Open URLs and close app-tracked tabs through the localhost browser bridge."
    ),
    Capability.NETWORK_ACCESS: (
        "Perform outbound network requests (for example, media or web lookups)."
    ),
}


class CapabilityDeniedError(PermissionError):
    """Raised when a plugin attempts an operation without the required capability grant."""

    def __init__(self, plugin_id: str, capability: Capability, detail: str = "") -> None:
        self.plugin_id = plugin_id
        self.capability = capability
        msg = f"Plugin '{plugin_id}' lacks required capability '{capability.value}'"
        if detail:
            msg = f"{msg}: {detail}"
        super().__init__(msg)


def parse_capability(value: str | Capability) -> Capability:
    """Validate and convert a raw capability string into a ``Capability`` enum member."""
    if isinstance(value, Capability):
        return value
    cleaned = str(value).strip()
    try:
        return Capability(cleaned)
    except ValueError as exc:
        raise ValueError(f"Unknown capability: {value!r}") from exc
