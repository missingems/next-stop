#!/usr/bin/env python3
"""Turn a folder of new app captures into every picture file the site uses.

    python3 tools/drop_pictures.py <folder> <iphone bezel png>      then: python3 tools/build_site.py

Name the captures <name>-light.png and <name>-dark.png; the names are the keys of PHONES, SHEETS, STYLES and the
others below. Missing names are skipped and listed, so the folder may arrive in parts. Full screens are cut here;
pictures that are already cut (last-train, sheet-*) are taken as they are. The Lock Screen cards la-<state>-lock-dark
go through build_live.py. After the scenes, check CUTS: the bus nearest to the stop belongs into the upright crop.
"""
import json
import pathlib
import subprocess
import sys
import tempfile

from PIL import Image, ImageDraw

ROOT = pathlib.Path(__file__).resolve().parent.parent
ART, MANUAL, BLOG = ROOT / "images/v340", ROOT / "images/manual", ROOT / "blog/images"
SCREEN = (75, 66, 1320, 2868)
THEMES = ("light", "dark")

# capture: (home picture or None, manual pictures, blog pictures from the light one)
PHONES = {
    "phone-plan": ("phone-plan", ["31-plan"], []), "phone-walk": ("phone-walk", ["32-walk"], []), "phone-ride": ("phone-ride", ["33-ride", "17-ride"], []),
    "phone-station": ("phone-station", ["11-train-station"], ["train-station"]), "phone-trains": ("phone-trains", ["10-train"], ["train-lines", "train-map"]),
    "01-home": (None, ["01-home"], ["stop-list"]), "02-next-stop": (None, ["02-next-stop"], []), "03-route": (None, ["03-route"], []),
    "04-bus-menu": (None, ["04-bus-menu"], []), "05-alert-menu": (None, ["05-alert-menu"], []), "06-stops-before": (None, ["06-stops-before"], []),
    "09-follow": (None, ["09-follow"], ["follow", "route-3d"]), "07-search": (None, ["07-search"], []), "08-place": (None, ["08-place"], []),
    "30-search": (None, ["30-search"], []), "34-steps": (None, ["34-steps"], []), "16-walk": (None, ["16-walk"], []), "19-card": (None, ["19-card"], []),
    "19-card-history": (None, ["19-card-history"], []), "12-favourites": (None, ["12-favourites"], ["favourites"]), "36-map-style": (None, ["36-map-style"], ["map-style"]),
    "35-style-classic": (None, ["35-style-classic"], []), "35-style-watercolour": (None, ["35-style-watercolour"], []), "35-style-dreamland": (None, ["35-style-dreamland"], []),
    "35-style-monochrome": (None, ["35-style-monochrome"], []), "35-style-dithered": (None, ["35-style-dithered"], []), "35-style-muffin": (None, ["35-style-muffin"], []),
    "notifications": (None, [], ["notifications"]),
}
# left, top, right, bottom as parts of the full screen
CUTS = {
    "scene": (0, .235, 1, .7037), "scene-phone": (.44, .245, 1, .755), "style": (.27, .115, .73, .605),
    "sheet-saved": (.02, .484, .98, .9), "sheet-offline": (.0215, .545, .9785, .865), "ipad-ride": (0, 0, 1, 1),
}
STYLES = ("classic", "watercolour", "dreamland", "monochrome", "dithered", "muffin")
# where the detail for the small picture in the list of guides sits, as a height in the framed phone
THUMBS = {"stops-near-you": .28, "bus-arrival": .62, "track-your-bus": .3, "plan-a-trip": .55, "bus-alerts": .5, "alight-alert": .55, "mrt": .3, "favourites": .6,
          "search": .22, "card-balance": .4, "map-styles": .3}


def save(im, path, widths, quality=58):
    for w in widths:
        w = min(w, im.width)
        out = im if w == im.width else im.resize((w, round(im.height * w / im.width)), Image.LANCZOS)
        out.save(f"{path}-{w}.webp", quality=80, method=6)
        with tempfile.NamedTemporaryFile(suffix=".png") as t:
            out.save(t.name)
            subprocess.run(["avifenc", "-q", str(quality), "-s", "4", "-j", "all", t.name, f"{path}-{w}.avif"], check=True, stdout=subprocess.DEVNULL)


def part(im, name):
    if name != "style" and name.startswith(("sheet", "last")) and im.height < im.width * 1.9:
        return im
    a, b, c, d = CUTS[name]
    return im.crop((round(a * im.width), round(b * im.height), round(c * im.width), round(d * im.height)))


def framed(im, bezel):
    x, y, w, h = SCREEN
    mask = Image.new("L", (w * 2, h * 2), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w * 2 - 1, h * 2 - 1), 360, fill=255)
    out = Image.new("RGBA", bezel.size, (0, 0, 0, 0))
    out.paste(im.resize((w, h), Image.LANCZOS), (x, y), mask.resize((w, h), Image.LANCZOS))
    out.alpha_composite(bezel)
    return out


def thumbs():
    """Small square details for the list of guides, cut from the manual pictures."""
    sys.path.insert(0, str(ROOT / "tools"))
    from chapters import CHAPTERS
    (MANUAL / "thumb").mkdir(exist_ok=True)
    for c in CHAPTERS:
        name = (c.get("gallery") or c["steps"])[-1][0]
        for theme in THEMES:
            if c.get("watch"):
                im = Image.open(ROOT / f"images/screens/watch/{name}-400.webp").convert("RGBA")
                back = Image.new("RGBA", (im.width, im.width), (0, 0, 0, 0))
                back.alpha_composite(im.crop((0, (im.height - im.width) // 2, im.width, (im.height + im.width) // 2)))
                im = back
            else:
                im = Image.open(MANUAL / theme / f"{name}-480.webp").convert("RGBA")
                side, top = round(im.width * .86), round(im.height * THUMBS[c["slug"]] - im.width * .43)
                im = im.crop((round(im.width * .07), max(top, 20), round(im.width * .07) + side, max(top, 20) + side))
            save(im, MANUAL / "thumb" / f"{c['slug']}-{theme}", (88, 132), 50)


def main(folder, bezel_path):
    folder = pathlib.Path(folder)
    bezel = Image.open(bezel_path).convert("RGBA").resize((1470, 3000), Image.LANCZOS)
    dropped, missing = [], []

    def find(name, theme):
        for e in ("png", "jpg"):
            p = folder / f"{name}-{theme}.{e}"
            if p.exists():
                return Image.open(p).convert("RGB")
        missing.append(f"{name}-{theme}")

    for theme in THEMES:
        for name, (home, manual, blog) in PHONES.items():
            im = find(name, theme)
            if not im:
                continue
            dropped.append(name)
            phone = framed(im, bezel)
            if home:
                for old in ART.glob(f"{home}-[0-9]*"):
                    old.unlink()
                save(phone, ART / f"{home}-{theme}", (360, 720))
            for m in manual:
                for w in (240, 480):
                    phone.resize((w, round(phone.height * w / phone.width)), Image.LANCZOS).save(MANUAL / theme / f"{m}-{w}.webp", quality=80, method=6)
            for b in blog if theme == "light" else []:
                im.resize((800, round(im.height * 800 / im.width)), Image.LANCZOS).save(BLOG / f"{b}.webp", quality=80, method=6)
        im = find("scene", theme)
        if im:
            dropped.append("scene")
            for cut, widths in (("scene", (1440, 2064)), ("scene-phone", (780, 1156))):
                for old in ART.glob(f"{cut}-{theme}-*"):
                    old.unlink()
                save(part(im, cut), ART / f"{cut}-{theme}", widths, 60 if theme == "light" else 46)
        for s in STYLES:
            im = find(f"style-{s}", theme)
            if im:
                dropped.append(f"style-{s}")
                for old in ART.glob(f"style-{s}-{theme}-*"):
                    old.unlink()
                save(part(im, "style"), ART / f"style-{s}-{theme}", (304, 608))
        for name, widths in (("sheet-saved", (330, 660)), ("sheet-offline", (330, 660)), ("last-train", (480, 960)), ("ipad-ride", (740, 1480))):
            im = find(name, theme)
            if im:
                dropped.append(name)
                for old in ART.glob(f"{name}-[0-9]*"):
                    old.unlink()
                save(part(im, name) if name in CUTS else im, ART / f"{name}-{theme}", widths, 60)
    for name in ("watercolour-quay", "dreamland-bay"):
        im = find(name, "light")
        if im:
            save(im, ART / name, (560, 1120), 50)
    if list(folder.glob("la-*-lock-dark.*")):
        subprocess.run([sys.executable, str(ROOT / "tools/build_live.py"), str(folder)], check=True)
        dropped.append("live")
    if "phone-ride" in dropped:
        small = Image.open(ART / "phone-ride-light-720.webp").crop((0, 0, 720, 900)).resize((224, 280), Image.LANCZOS)
        small.save(ART / "app-small.webp", quality=62, method=6)
        with tempfile.NamedTemporaryFile(suffix=".png") as t:
            small.save(t.name)
            subprocess.run(["avifenc", "-q", "46", "-s", "2", t.name, str(ART / "app-small.avif")], check=True, stdout=subprocess.DEVNULL)
    thumbs()
    known = ROOT / "tools/pictures.json"
    before = json.loads(known.read_text()) if known.exists() else []
    known.write_text(json.dumps(sorted({*before, *dropped}), indent=1))
    print("dropped:", ", ".join(sorted(set(dropped))) or "nothing")
    print("still missing:", ", ".join(sorted(set(missing))))


if __name__ == "__main__":
    if sys.argv[1:] == ["thumbs"]:
        thumbs()
    else:
        main(*sys.argv[1:3])
