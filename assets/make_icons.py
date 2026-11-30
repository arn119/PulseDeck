"""Generate crisp PulseDeck app and PWA icons in assets/."""

from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw

ASSETS_DIR = Path(__file__).resolve().parent


def generate_icons() -> None:
    """Create 192x192, 512x512 PNG icons and multi-size pulsedeck.ico."""
    size = 512
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Dark rounded card background
    draw.rounded_rectangle([16, 16, size - 16, size - 16], radius=110, fill=(15, 23, 42, 255), outline=(56, 189, 248, 255), width=14)

    # 2x2 glowing Stream-Deck style tiles + camera dot
    pad = 96
    gap = 28
    tile = (size - 2 * pad - gap) // 2
    colors = [
        (225, 29, 72, 255),   # Webcam rose
        (37, 99, 235, 255),   # Deck blue
        (16, 185, 129, 255),  # Media emerald
        (124, 58, 237, 255),  # Action violet
    ]
    coords = [
        (pad, pad),
        (pad + tile + gap, pad),
        (pad, pad + tile + gap),
        (pad + tile + gap, pad + tile + gap),
    ]
    for (x, y), col in zip(coords, colors):
        draw.rounded_rectangle([x, y, x + tile, y + tile], radius=34, fill=col)

    # Camera lens ring in top-left tile
    cx = pad + tile // 2
    cy = pad + tile // 2
    draw.ellipse([cx - 34, cy - 34, cx + 34, cy + 34], outline=(255, 255, 255, 240), width=10)
    draw.ellipse([cx - 12, cy - 12, cx + 12, cy + 12], fill=(255, 255, 255, 240))

    img.save(ASSETS_DIR / "icon_512.png")
    img.resize((192, 192), Image.Resampling.LANCZOS).save(ASSETS_DIR / "icon_192.png")
    img.save(ASSETS_DIR / "pulsedeck.ico", format="ICO", sizes=[(256, 256), (128, 128), (64, 64), (32, 32), (16, 16)])


if __name__ == "__main__":
    generate_icons()
