#!/usr/bin/env python3
"""Pictures for the 3.4.0 pages, cut from real app captures. Nothing is retouched: crops and sizes only.

    python3 tools/build_art_340.py <folder with the release captures> <iphone bezel png> <iPad day capture of a street>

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
DAY = pathlib.Path(sys.argv[3])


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
        for key, name in (("ride", "04-bus-close-up"), ("walk", "06-en-route"), ("trains", "08-train-diagram"), ("station", "09-station")):
            save(framed(shot(f"gallery/classic-{theme}-{name}.png")), f"phone-{key}-{theme}", (360, 720))
    save(framed(shot("gallery/final/planner-08-train-then-bus.png")), "phone-plan", (360, 720))


def scene():
    """The street behind the first section. Day and night are cut to the same shape, 1.6 to 1 and upright for phones."""
    day = Image.open(DAY).convert("RGB")
    night = shot("shopping-streets/morning-23-dec/classic-orchard.png")
    save(part(day, (0, .235, 1, .7037)), "scene-light", (1440, 2064), 60)
    save(part(day, (.44, .245, 1, .755)), "scene-phone-light", (780, 1156), 62)
    save(part(night, (0, .376, 1, .8447)), "scene-dark", (1440, 2064), 46)
    save(part(night, (.45, .34, .99, .832)), "scene-phone-dark", (780, 1114), 48)


def styles():
    box = (0.27, 0.115, 0.73, 0.605)
    for theme in ("light", "dark"):
        for style in ("classic", "watercolour", "monochrome", "dithered", "muffin"):
            save(part(shot(f"gallery/{style}-{theme}-04-bus-close-up.png"), box), f"style-{style}-{theme}", (304,))
        sheet = shot(f"princess/27-iphone-{theme}.jpg")
        cell = sheet.crop((round(sheet.width * 4 / 6), 0, round(sheet.width * 5 / 6), sheet.height // 2))
        save(part(cell, box), f"style-dreamland-{theme}", (304,))


def wide():
    save(part(shot("princess/22-bay-by-day.jpg"), (.45, .02, 1, .5)), "dreamland-bay", (560, 1135), 50)
    save(part(shot("popup-book/stop2-final/day-quay.png"), (0, 0, .8, .52)), "watercolour-quay", (560, 1118), 50)
    save(part(shot("offline/stop.png"), (.0215, .545, .9785, .865)), "sheet-offline", (330, 660), 60)
    for theme in ("light", "dark"):
        save(part(shot(f"gallery/classic-{theme}-11-favourites.png"), (.02, .484, .98, .9)), f"sheet-saved-{theme}", (330, 660), 60)
    sheet = shot("trip-flow/4-last-train.png")
    save(sheet.crop((42, 838, 760, 1336)), "last-train", (718,), 60)


def show():
    """The gold bursts first, then the rest, so the clip opens with its best moment. A small file for phones."""
    clip = SRC / "map-fireworks/fireworks-midnight-last-90s-v3.mp4"
    order = "[0:v]split[a][b];[a]trim=81.5:87,setpts=PTS-STARTPTS[x];[b]trim=74:81.5,setpts=PTS-STARTPTS[y];[x][y]concat=n=2,crop=1280:720:0:110,fps=30"
    for name, size, crf in (("fireworks", 1280, 29), ("fireworks-small", 640, 30)):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(clip), "-an", "-filter_complex", f"{order},scale={size}:-2[v]", "-map", "[v]", "-c:v", "libx264", "-preset", "veryslow",
                        "-crf", str(crf), "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(OUT / f"{name}.mp4")], check=True)
    with tempfile.TemporaryDirectory() as d:
        still = pathlib.Path(d) / "s.png"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "83", "-i", str(clip), "-frames:v", "1", "-vf", "crop=1280:720:0:110", str(still)], check=True)
        save(Image.open(still), "fireworks", (720, 1280), 52)


OUT.mkdir(parents=True, exist_ok=True)
for step in (phones, scene, styles, wide, show):
    step()
    print(step.__name__)
