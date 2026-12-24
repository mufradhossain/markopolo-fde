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


def read_attachment(kind: str, encoded: str) -> Attachment:
    try:
        data = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError):
        raise BadAttachment("data must be base64") from None
    if not data or len(data) > MAX_BYTES:
        raise BadAttachment("the file must be between 1 byte and 5 MB")
    mime = image_type(data) if kind == "image" else ""
    if not mime:
        raise BadAttachment("a photo must be a JPEG, PNG or WebP file")
    return Attachment(kind, mime, data)
