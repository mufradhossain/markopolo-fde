"""What a customer may attach. The bytes decide what a file is, not its label."""

from __future__ import annotations

import base64
import binascii
import hashlib
from dataclasses import dataclass

MAX_BYTES = 5 * 1024 * 1024
MAX_BASE64_CHARS = MAX_BYTES * 4 // 3 + 4


class BadAttachment(ValueError):
    pass


@dataclass(frozen=True)
class Attachment:
    kind: str
    mime: str
    data: bytes

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.data).hexdigest()


def image_type(data: bytes) -> str:
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return ""


def audio_type(data: bytes) -> str:
    if data.startswith(b"OggS"):
        return "audio/ogg"
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return "audio/wav"
    if data.startswith(b"ID3") or (len(data) > 1 and data[0] == 0xFF and data[1] & 0xE6 == 0xE2):
        return "audio/mpeg"
    if data[4:8] == b"ftyp":
        return "audio/mp4"
    if data.startswith(b"\x1a\x45\xdf\xa3"):
        return "audio/webm"
    return ""


def audio_seconds(data: bytes, mime: str) -> float | None:
    """How long a recording is, or None when that takes a decoder to know."""
    if mime == "audio/ogg":
        # The last page carries the position of the last sample. Opus always counts at 48 kHz.
        last = data.rfind(b"OggS")
        if b"OpusHead" in data[:200] and len(data) >= last + 14:
            return int.from_bytes(data[last + 6 : last + 14], "little", signed=True) / 48_000
    if mime == "audio/wav" and len(data) >= 44:
        per_second = int.from_bytes(data[28:32], "little")
        return (len(data) - 44) / per_second if per_second else None
    return None


def read_attachment(kind: str, encoded: str) -> Attachment:
    try:
        data = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError):
        raise BadAttachment("data must be base64") from None
    if not data or len(data) > MAX_BYTES:
        raise BadAttachment("the file must be between 1 byte and 5 MB")
    mime = image_type(data) if kind == "image" else audio_type(data)
    if not mime:
        raise BadAttachment(
            "a photo must be a JPEG, PNG or WebP file"
            if kind == "image"
            else "a voice note must be an OGG, MP3, WAV, M4A or WebM file"
        )
    return Attachment(kind, mime, data)
