#!/usr/bin/env python3
"""Pictures for the 3.4.0 pages, cut from real app captures. Nothing is retouched: crops and sizes only.

    python3 tools/build_art_340.py <folder with the release captures> <iphone bezel png>

Needs avifenc and ffmpeg on the PATH. Every picture is written as AVIF with a WebP fallback.
"""
import pathlib
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "images/v340"
SRC = pathlib.Path(sys.argv[1])
BEZEL = Image.open(sys.argv[2]).convert("RGBA").resize((1470, 3000), Image.LANCZOS)
SCREEN = (75, 66, 1320, 2868)


def save(im, name, widths, quality=56):
    im = im if im.mode == "RGBA" else im.convert("RGB")
    for w in widths:
        w = min(w, im.width)
        out = im if w == im.width else im.resize((w, round(im.height * w / im.width)), Image.LANCZOS)
        out.save(OUT / f"{name}-{w}.webp", quality=80, method=6)
        with tempfile.NamedTemporaryFile(suffix=".png") as t:
            out.save(t.name)
            subprocess.run(["avifenc", "-q", str(quality), "-s", "4", "-j", "all", t.name, str(OUT / f"{name}-{w}.avif")],
                           check=True, stdout=subprocess.DEVNULL)


def part(im, box):
    w, h = im.size
    return im.crop((round(box[0] * w), round(box[1] * h), round(box[2] * w), round(box[3] * h)))


def shot(name):
    return Image.open(SRC / name).convert("RGB")


def framed(im):
    x, y, w, h = SCREEN
    mask = Image.new("L", (w * 2, h * 2), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w * 2 - 1, h * 2 - 1), 360, fill=255)
    out = Image.new("RGBA", BEZEL.size, (0, 0, 0, 0))
    out.paste(im.resize((w, h), Image.LANCZOS), (x, y), mask.resize((w, h), Image.LANCZOS))
    out.alpha_composite(BEZEL)
    return out


def phones():
    for theme in ("light", "dark"):
        for key, name in (("nearby", "01-nearby"), ("ride", "04-bus-close-up"), ("plan", "05-plan-a-trip"), ("walk", "06-en-route"),
                          ("steps", "07-en-route-all"), ("trains", "08-train-diagram"), ("station", "09-station")):
            save(framed(shot(f"gallery/classic-{theme}-{name}.png")), f"phone-{key}-{theme}", (360, 720))


def styles():
    box = (0.27, 0.115, 0.73, 0.605)
    for theme in ("light", "dark"):
        for style in ("classic", "watercolour", "monochrome", "dithered", "muffin"):
            save(part(shot(f"gallery/{style}-{theme}-04-bus-close-up.png"), box), f"style-{style}-{theme}", (304,))
        sheet = shot(f"princess/27-iphone-{theme}.jpg")
        cell = sheet.crop((round(sheet.width * 4 / 6), 0, round(sheet.width * 5 / 6), sheet.height // 2))
        save(part(cell, box), f"style-dreamland-{theme}", (304,))


def cards():
    sheet = shot("activity/1-trip-lock-english-dark.jpg")
    for key, col, row in (("walk", 0, 0), ("wait", 2, 0), ("ride", 0, 1), ("soon", 1, 1), ("change", 2, 4)):
        x = (28, 579, 1129)[col]
        y = (62, 329, 596, 863, 1133)[row]
        save(sheet.crop((x, y, x + 519, y + 208)), f"card-{key}", (518,), 60)


def wide():
    save(part(shot("shopping-streets/morning-23-dec/classic-orchard.png"), (0, .2, 1, .8)), "night-orchard", (740, 1480), 50)
    save(part(shot("princess/22-bay-by-day.jpg"), (.45, .02, 1, .5)), "dreamland-bay", (560, 1135), 50)
    save(part(shot("popup-book/stop2-final/day-quay.png"), (0, 0, .8, .52)), "watercolour-quay", (560, 1118), 50)
    save(part(shot("offline/stop.png"), (0, .545, 1, .865)), "sheet-offline", (330, 660), 60)
    for theme in ("light", "dark"):
        save(part(shot(f"gallery/classic-{theme}-11-favourites.png"), (0, .553, 1, .9)), f"sheet-saved-{theme}", (330, 660), 60)
    sheet = shot("trip-flow/4-last-train.png")
    save(sheet.crop((42, 838, 760, 1336)), "last-train", (718,), 60)


def show():
    clip = SRC / "map-fireworks/fireworks-midnight-last-90s-v3.mp4"
    args = ["ffmpeg", "-v", "error", "-y", "-ss", "74", "-t", "13", "-i", str(clip), "-an", "-vf", "crop=1280:720:0:110,fps=30"]
    subprocess.run([*args, "-c:v", "libx264", "-preset", "veryslow", "-crf", "28", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(OUT / "fireworks.mp4")], check=True)
    with tempfile.TemporaryDirectory() as d:
        still = pathlib.Path(d) / "s.png"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "82.5", "-i", str(clip), "-frames:v", "1", "-vf", "crop=1280:720:0:110", str(still)], check=True)
        save(Image.open(still), "fireworks", (720, 1280), 52)


OUT.mkdir(parents=True, exist_ok=True)
for step in (phones, styles, cards, wide, show):
    step()
    print(step.__name__)
