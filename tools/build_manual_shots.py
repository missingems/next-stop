#!/usr/bin/env python3
"""Frame the manual's simulator screenshots in an iPhone bezel and write web sizes.

    python3 -I tools/build_manual_shots.py <raw dir with light/ and dark/> <iphone bezel png>

Writes images/manual/<light|dark>/<name>-<width>.webp for every <name>.png in the raw folders.
The bezel png has a 1320x2868 screen opening at (75, 66) with 180 px corners.
"""
import glob
import os
import sys

from PIL import Image, ImageDraw

SCREEN = (75, 66, 1320, 2868)
RADIUS = 180
WIDTHS = (240, 480)
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "images", "manual")


def corner_mask(w, h, r, scale=3):
    mask = Image.new("L", (w * scale, h * scale), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w * scale - 1, h * scale - 1), r * scale, fill=255)
    return mask.resize((w, h), Image.LANCZOS)


def main(raw, bezel_path):
    bezel = Image.open(bezel_path).convert("RGBA")
    x, y, w, h = SCREEN
    mask = corner_mask(w, h, RADIUS)
    count = 0
    for theme in ("light", "dark"):
        os.makedirs(os.path.join(OUT, theme), exist_ok=True)
        for path in sorted(glob.glob(os.path.join(raw, theme, "*.png"))):
            name = os.path.splitext(os.path.basename(path))[0]
            shot = Image.open(path).convert("RGB")
            if shot.size != (w, h):
                shot = shot.resize((w, h), Image.LANCZOS)
            framed = Image.new("RGBA", bezel.size, (0, 0, 0, 0))
            framed.paste(shot, (x, y), mask)
            framed.alpha_composite(bezel)
            for width in WIDTHS:
                height = round(framed.height * width / framed.width)
                framed.resize((width, height), Image.LANCZOS).save(
                    os.path.join(OUT, theme, f"{name}-{width}.webp"), "WEBP", quality=80, method=6)
            count += 1
    print("framed", count)


if __name__ == "__main__":
    main(*sys.argv[1:3])
