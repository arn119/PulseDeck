"""Image adjustments and transforms for PulseDeck webcam frames."""

from __future__ import annotations

import io
from typing import Any

from PIL import Image, ImageEnhance


def process_webcam_frame(jpeg_bytes: bytes, settings: dict[str, Any]) -> bytes:
    """Apply mirror, flip, rotation, digital zoom, and color adjustments to a JPEG frame."""
    needs_transform = any(
        [
            bool(settings.get("mirror", False)),
            bool(settings.get("flip", False)),
            int(settings.get("rotate", 0)) % 360 != 0,
            float(settings.get("zoom", 1.0)) > 1.01,
            abs(float(settings.get("brightness", 1.0)) - 1.0) > 0.02,
            abs(float(settings.get("contrast", 1.0)) - 1.0) > 0.02,
            abs(float(settings.get("saturation", 1.0)) - 1.0) > 0.02,
        ]
    )
    if not needs_transform:
        return jpeg_bytes

    img = Image.open(io.BytesIO(jpeg_bytes)).convert("RGB")

    if settings.get("mirror"):
        img = img.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    if settings.get("flip"):
        img = img.transpose(Image.Transpose.FLIP_TOP_BOTTOM)

    rot = int(settings.get("rotate", 0)) % 360
    if rot in (90, 180, 270):
        # PIL rotate counter-clockwise, so negate for clockwise UX
        img = img.rotate(-rot, expand=True)

    zoom = max(1.0, min(4.0, float(settings.get("zoom", 1.0))))
    if zoom > 1.01:
        w, h = img.size
        crop_w = max(16, int(w / zoom))
        crop_h = max(16, int(h / zoom))
        left = (w - crop_w) // 2
        top = (h - crop_h) // 2
        img = img.crop((left, top, left + crop_w, top + crop_h)).resize((w, h), Image.Resampling.BILINEAR)

    brightness = max(0.3, min(2.0, float(settings.get("brightness", 1.0))))
    if abs(brightness - 1.0) > 0.02:
        img = ImageEnhance.Brightness(img).enhance(brightness)

    contrast = max(0.3, min(2.0, float(settings.get("contrast", 1.0))))
    if abs(contrast - 1.0) > 0.02:
        img = ImageEnhance.Contrast(img).enhance(contrast)

    saturation = max(0.0, min(2.5, float(settings.get("saturation", 1.0))))
    if abs(saturation - 1.0) > 0.02:
        img = ImageEnhance.Color(img).enhance(saturation)

    out = io.BytesIO()
    img.save(out, format="JPEG", quality=85)
    return out.getvalue()
