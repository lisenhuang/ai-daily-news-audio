#!/usr/bin/env python3
"""Regenerate the waveform favicons and home-screen icons with Pillow."""
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent
BACKGROUND = "#0c0d12"
ORANGE = "#ff925b"
CENTRE = "#ffbc81"
TILE_RADIUS = 14
RESOLUTION = 2048


def bars(scale):
    """Convert the logo's round-capped strokes to rectangles on a 64-unit tile."""
    width = 3 * scale
    for i, length in enumerate((4, 14, 20, 10, 4)):
        x = 32 + (i - 2) * 5 * scale
        height = length * scale + width
        yield x - width / 2, 32 - height / 2, width, height, CENTRE if i == 2 else ORANGE


def favicon_svg():
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 64 64">',
        f'  <rect width="64" height="64" rx="{TILE_RADIUS}" fill="{BACKGROUND}"/>',
    ]
    for x, y, width, height, colour in bars(2.4):
        svg.append(f'  <rect x="{x:g}" y="{y:g}" width="{width:g}" height="{height:g}" '
                   f'rx="{width / 2:g}" fill="{colour}"/>')
    return "\n".join(svg) + "\n</svg>\n"


def render_tile(*, full_bleed=False):
    size = RESOLUTION
    unit = size / 64
    if full_bleed:
        tile = Image.new("RGB", (size, size), BACKGROUND)
    else:
        tile = Image.new("RGBA", (size, size))
    draw = ImageDraw.Draw(tile)
    if not full_bleed:
        draw.rounded_rectangle((0, 0, size - 1, size - 1), TILE_RADIUS * unit, BACKGROUND)

    # At scale 2 the logo fits inside a radius of 23 units, within the maskable safe circle.
    for x, y, width, height, colour in bars(2 if full_bleed else 2.4):
        # Pillow includes the last pixel of each bounding box.
        box = (round(x * unit), round(y * unit),
               round((x + width) * unit) - 1, round((y + height) * unit) - 1)
        draw.rounded_rectangle(box, round(width * unit / 2), colour)
    return tile


def main():
    (ROOT / "favicon.svg").write_text(favicon_svg(), encoding="utf-8")
    tile = render_tile()
    tile.save(ROOT / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)])
    for size in (16, 32, 192, 512):
        name = f"favicon-{size}x{size}.png" if size <= 32 else f"icon-{size}.png"
        tile.resize((size, size), Image.Resampling.LANCZOS).save(ROOT / name)

    full = render_tile(full_bleed=True)
    full.resize((180, 180), Image.Resampling.LANCZOS).save(ROOT / "apple-touch-icon.png")
    full.resize((512, 512), Image.Resampling.LANCZOS).save(ROOT / "icon-maskable-512.png")


if __name__ == "__main__":
    main()
