"""Generate Android launcher mipmaps and drawable logo from assets/icon_512.png."""

from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
SRC_ICON = ROOT / "assets" / "icon_512.png"
RES_DIR = Path(__file__).resolve().parent / "app" / "src" / "main" / "res"

MIPMAP_SIZES = {
    "mipmap-mdpi": 48,
    "mipmap-hdpi": 72,
    "mipmap-xhdpi": 96,
    "mipmap-xxhdpi": 144,
    "mipmap-xxxhdpi": 192,
}


def make_round_icon(img: Image.Image) -> Image.Image:
    size = img.size[0]
    mask = Image.new("L", (size, size), 0)
    draw = ImageDraw.Draw(mask)
    draw.ellipse([0, 0, size - 1, size - 1], fill=255)
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    out.paste(img, (0, 0), mask)
    return out


def main() -> None:
    base = Image.open(SRC_ICON).convert("RGBA")
    drawable_dir = RES_DIR / "drawable"
    drawable_dir.mkdir(parents=True, exist_ok=True)
    base.resize((256, 256), Image.Resampling.LANCZOS).save(drawable_dir / "ic_pulsedeck_logo.png")

    for folder, px in MIPMAP_SIZES.items():
        d = RES_DIR / folder
        d.mkdir(parents=True, exist_ok=True)
        resized = base.resize((px, px), Image.Resampling.LANCZOS)
        resized.save(d / "ic_launcher.png")
        make_round_icon(resized).save(d / "ic_launcher_round.png")


if __name__ == "__main__":
    main()
