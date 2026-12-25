#!/usr/bin/env python3
"""The four faces of one trip on the home page: the app, the Live Activity, the opened alert and the Watch.

    python3 tools/build_live.py <folder>

<folder> holds, all from the real app and for the same trip (bus 106, alight at CSC Dempsey Clubhse):
next-light.png and next-dark.png (iPhone 17 Pro Max screens), live.png (the Lock Screen card at 3x with clear corners),
alert.png (the opened alert, cut at its edges), watch.png (the Watch's card at 3x with clear corners), and phone-frame.png.
Needs avifenc on the PATH.
"""
import pathlib
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from drop_pictures import framed  # noqa: E402

OUT = ROOT / "images/v340"
SRC = pathlib.Path(sys.argv[1])


def save(im, name, widths, quality=62):
    for old in OUT.glob(f"{name}-[0-9]*"):
        old.unlink()
    for w in widths:
        out = im if w == im.width else im.resize((w, round(im.height * w / im.width)), Image.LANCZOS)
        out.save(OUT / f"{name}-{w}.webp", quality=84, method=6)
        with tempfile.NamedTemporaryFile(suffix=".png") as t:
            out.save(t.name)
            subprocess.run(["avifenc", "-q", str(quality), "-s", "4", t.name, str(OUT / f"{name}-{w}.avif")], check=True, stdout=subprocess.DEVNULL)


def watch(card):
    """The card where watchOS shows it, inside the same Watch as the other pictures of the page."""
    case = Image.open(ROOT / "images/screens/watch/02-bus-400.webp").convert("RGBA")
    case = case.resize((case.width * 2, case.height * 2), Image.LANCZOS)
    ImageDraw.Draw(case).rectangle((104, 316, 692, 760), fill=(0, 0, 0, 255))
    card = card.resize((612, round(card.height * 612 / card.width)), Image.LANCZOS)
    case.alpha_composite(card, (94, 622 - card.height // 2))
    return case


def rounded(im, radius):
    """Clear corners, drawn four times as large so the edge is smooth."""
    im = im.convert("RGBA")
    mask = Image.new("L", (im.width * 4, im.height * 4), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, im.width * 4 - 1, im.height * 4 - 1), radius * 4, fill=255)
    im.putalpha(mask.resize(im.size, Image.LANCZOS))
    return im


bezel = Image.open(SRC / "phone-frame.png").convert("RGBA")
rim = bezel.resize((675, 1380), Image.LANCZOS)
rim.save(OUT / "phone-rim.webp", quality=84, method=6)
big = bezel.resize((1470, 3000), Image.LANCZOS)
for theme in ("light", "dark"):
    if (SRC / f"next-{theme}.png").exists():
        save(framed(Image.open(SRC / f"next-{theme}.png").convert("RGB"), big), f"phone-next-{theme}", (360, 720), 58)
        print("phone-next", theme)
for name, make, widths in (("live-next", lambda: Image.open(SRC / "live.png").convert("RGBA"), (360, 720)),
                           ("alert-map", lambda: rounded(Image.open(SRC / "alert.png"), 106), (360, 720)),
                           ("watch-next", lambda: watch(Image.open(SRC / "watch.png").convert("RGBA")), (220, 440))):
    if (SRC / {"live-next": "live.png", "alert-map": "alert.png", "watch-next": "watch.png"}[name]).exists():
        save(make(), name, widths)
        print(name)
