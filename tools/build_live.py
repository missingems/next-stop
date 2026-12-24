#!/usr/bin/env python3
"""The three Live Activity displays on the home page. Run again whenever the app's own pictures change.

    python3 Tools/LiveActivity/render.py <empty folder> <out> card       in the app's repository: draws every display at 3x
    python3 tools/build_live.py <out>                                    here

Takes card-ride.png, card-soon-stops.png and card-here.png, which have clear corners, and writes
images/v340/live-<name>-<width>.avif and .webp.
"""
import pathlib
import subprocess
import sys
import tempfile

from PIL import Image

OUT = pathlib.Path(__file__).resolve().parent.parent / "images/v340"
STATES = {"far": "ride", "near": "soon-stops", "here": "here"}

for name, state in STATES.items():
    card = Image.open(pathlib.Path(sys.argv[1]) / f"card-{state}.png").convert("RGBA")
    for old in OUT.glob(f"live-{name}-*"):
        old.unlink()
    for width in (360, 720, 1113):
        out = card if width == card.width else card.resize((width, round(card.height * width / card.width)), Image.LANCZOS)
        out.save(OUT / f"live-{name}-{width}.webp", quality=86, method=6)
        with tempfile.NamedTemporaryFile(suffix=".png") as t:
            out.save(t.name)
            subprocess.run(["avifenc", "-q", "64", "-s", "4", t.name, str(OUT / f"live-{name}-{width}.avif")], check=True, stdout=subprocess.DEVNULL)
    print(name, card.size)
