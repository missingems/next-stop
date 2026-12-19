import colorsys
import json
import pathlib
import sys

from PIL import Image, ImageDraw, ImageFilter

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "images/home"
HUES = [0.07, 0.58, 0.36, 0.78, 0.0, 0.5, 0.9, 0.65]
HIGHLIGHTS = ["got-direct-bus-anot", "turn-by-turn-to-your-stop", "a-whole-new-search", "a-clearer-map",
              "track-your-stop-not-just-your-bus", "see-the-whole-ride", "your-card-balance-in-a-tap", "favourites-everywhere"]
STORIES = {"direct": ("got-direct-bus-anot", 0), "alerts": ("track-your-stop-not-just-your-bus", 4), "ride": ("turn-by-turn-to-your-stop", 1)}


def rgb(h, s, b):
    return tuple(round(c * 255) for c in colorsys.hsv_to_rgb(h, s, b))


def gradient(size, hue, dark):
    top = rgb(hue, .6, .42) if dark else rgb(hue, .2, 1)
    bottom = rgb(hue, .65, .26) if dark else rgb(hue, .36, .93)
    w, h = size
    strip = Image.new("RGB", (1, h))
    for y in range(h):
        t = y / (h - 1)
        strip.putpixel((0, y), tuple(round(top[k] + (bottom[k] - top[k]) * t) for k in range(3)))
    return strip.resize(size).convert("RGBA")


def device(base, frames, kind, picture):
    spec = frames[kind]
    frame = Image.open(base / spec["path"]).convert("RGBA")
    sc = spec["screen"]
    radius = max(spec["radii"])
    corners = tuple(r > 0 for r in spec["radii"])
    shot = Image.open(base / picture).convert("RGB").resize((sc["width"], sc["height"]), Image.LANCZOS)
    mask = Image.new("L", (sc["width"] * 2, sc["height"] * 2), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, sc["width"] * 2 - 1, sc["height"] * 2 - 1), radius * 2, fill=255, corners=corners)
    mask = mask.resize((sc["width"], sc["height"]), Image.LANCZOS)
    out = Image.new("RGBA", frame.size, (0, 0, 0, 0))
    out.paste(shot, (sc["x"], sc["y"]), mask)
    out.alpha_composite(frame)
    return out


def place(canvas, item, height, x, y, shadow=60):
    item = item.resize((round(item.width * height / item.height), height), Image.LANCZOS)
    blur = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    blur.paste(Image.new("RGBA", item.size, (0, 0, 0, shadow)), (x, y + height // 40), item.split()[3])
    canvas.alpha_composite(blur.filter(ImageFilter.GaussianBlur(height // 40)))
    canvas.alpha_composite(item, (x, y))
    return item.width


def save(image, name, widths, alpha=False):
    OUT.mkdir(parents=True, exist_ok=True)
    for w in widths:
        im = image.resize((w, round(image.height * w / image.width)), Image.LANCZOS)
        if not alpha:
            im = im.convert("RGB")
        im.save(OUT / f"{name}-{w}.webp", quality=82, method=6)


def main(base):
    base = pathlib.Path(base)
    frames = json.loads((base / "index.json").read_text())["frames"]
    latest = sorted((base / "c").glob("3.3.5-*.json"))[-1]
    items = {i["id"]: (n, i) for n, i in enumerate(json.loads(latest.read_text())["items"])}
    for key in HIGHLIGHTS:
        n, item = items[key]
        phone = device(base, frames, "phone", item["picture"]["phone"]["path"])
        for dark in (False, True):
            card = gradient((1200, 1500), HUES[n % len(HUES)], dark)
            h = 1290
            w = round(phone.width * h / phone.height)
            place(card, phone, h, (1200 - w) // 2, 140, 70 if not dark else 120)
            save(card, f"hl-{key}-{'dark' if dark else 'light'}", (480, 960))
    for name, (key, hue_index) in STORIES.items():
        n, item = items[key]
        phone = device(base, frames, "phone", item["picture"]["phone"]["path"])
        duo = device(base, frames, "duo", item["picture"]["duo"]["path"])
        for dark in (False, True):
            art = gradient((2400, 1500), HUES[n % len(HUES)], dark)
            dh = 1300
            dw = round(duo.width * dh / duo.height)
            ph = 1180
            pw = round(phone.width * ph / phone.height)
            gap = 120
            x0 = (2400 - dw - gap - pw) // 2
            place(art, duo, dh, x0, 100, 90 if not dark else 140)
            place(art, phone, ph, x0 + dw + gap, 220, 90 if not dark else 140)
            save(art, f"story-{name}-{'dark' if dark else 'light'}", (1100, 2200))
    hero = Image.new("RGBA", (2600, 1560), (0, 0, 0, 0))
    duo = device(base, frames, "duo", items["a-clearer-map"][1]["picture"]["duo"]["path"])
    phone = device(base, frames, "phone", items["turn-by-turn-to-your-stop"][1]["picture"]["phone"]["path"])
    dw = round(duo.width * 1480 / duo.height)
    pw = round(phone.width * 1300 / phone.height)
    x0 = (2600 - dw - pw + 260) // 2
    place(hero, duo, 1480, x0, 20, 70)
    place(hero, phone, 1300, x0 + dw - 260, 240, 90)
    save(hero, "hero", (1300, 2600), alpha=True)


if __name__ == "__main__":
    main(sys.argv[1])
