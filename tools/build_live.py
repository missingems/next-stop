#!/usr/bin/env python3
"""The three Live Activity displays on the home page. Run again whenever the app's own pictures change.

    python3 tools/build_live.py <folder with la-<state>-lock-dark.jpg or .png>

Cuts each display out of its plain background and writes images/v340/live-<name>-<width>.avif and .webp.
"""
import pathlib
import subprocess
import sys
import tempfile

from PIL import Image, ImageChops

OUT = pathlib.Path(__file__).resolve().parent.parent / "images/v340"
STATES = {"far": "on-bus", "near": "bus-alert", "here": "bus-here"}


def cut(im):
    plain = Image.new("RGB", im.size, im.getpixel((1, 1)))
    box = ImageChops.difference(im, plain).convert("L").point(lambda v: 255 if v > 40 else 0).getbbox()
    return im.crop((box[0] + 2, box[1] + 2, box[2] - 2, box[3] - 2))


for name, state in STATES.items():
    source = next(p for p in (pathlib.Path(sys.argv[1]) / f"la-{state}-lock-dark.{e}" for e in ("png", "jpg")) if p.exists())
    card = cut(Image.open(source).convert("RGB"))
    for width in (360, 720):
        out = card.resize((width, round(card.height * width / card.width)), Image.LANCZOS)
        out.save(OUT / f"live-{name}-{width}.webp", quality=86, method=6)
        with tempfile.NamedTemporaryFile(suffix=".png") as t:
            out.save(t.name)
            subprocess.run(["avifenc", "-q", "64", "-s", "4", t.name, str(OUT / f"live-{name}-{width}.avif")], check=True, stdout=subprocess.DEVNULL)
    print(name, card.size)
