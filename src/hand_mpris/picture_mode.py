"""Backward-compatible shim for the bundled Picture Capture plugin.

The canonical implementation now lives in
``hand_mpris.plugins.bundled.picture_capture``.
"""

from __future__ import annotations

from hand_mpris.plugins.bundled.picture_capture.capture import (
    PictureCaptureController,
    PictureConfig,
    PictureSnapshot,
    build_picture_folder,
    build_picture_path,
    format_date_pattern,
    get_user_pictures_dir,
    save_picture,
)

__all__ = [
    "PictureCaptureController",
    "PictureConfig",
    "PictureSnapshot",
    "build_picture_folder",
    "build_picture_path",
    "format_date_pattern",
    "get_user_pictures_dir",
    "save_picture",
]
