#!/usr/bin/env python3
"""The MRT map as a picture people can save. Run after build_site.py when the stations change.

    python3 tools/build_map_picture.py

Draws tools/mrt-map.svg with headless Chrome and writes images/site/singapore-mrt-map.png (2400 px wide) and a small WebP.
"""
import pathlib
import re
import subprocess
import tempfile

from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
STYLE = """:root{color-scheme:light;--alt:#fff;--ink:#131316;--bg:#fff}body{margin:0;width:2400px;background:#fff;position:relative;font-family:system-ui;color:#131316}
p{position:absolute;margin:0;left:70px;top:56px;font-weight:700;font-size:58px;letter-spacing:-.03em}small{display:block;margin-top:10px;font-weight:500;font-size:26px;letter-spacing:0;color:#63636b}
svg{display:block;width:2400px}path{fill:none;stroke-width:4.5;stroke-linecap:round;stroke-linejoin:round}circle{fill:#fff;r:5px;stroke-width:2.6}.far{display:none}
text{font-size:11.5px;font-weight:500;paint-order:stroke;stroke:#fff;stroke-width:3;stroke-linejoin:round}.b{font-size:13.5px;font-weight:700}"""

svg = (ROOT / "tools/mrt-map.svg").read_text()
height = int(re.search(r'viewBox="0 0 2400 (\d+)"', svg)[1])
page = (f"<!doctype html><meta charset=utf-8><style>{STYLE}</style><p>Singapore MRT and LRT map"
        f"<small>nextstopsg.app/mrt &nbsp;·&nbsp; URA and LTA data, Singapore Open Data Licence</small></p>{svg}")
with tempfile.TemporaryDirectory() as d:
    source, shot = pathlib.Path(d) / "map.html", pathlib.Path(d) / "map.png"
    source.write_text(page)
    subprocess.run([CHROME, "--headless=new", "--hide-scrollbars", f"--user-data-dir={d}/profile", f"--window-size=2400,{height}", f"--screenshot={shot}", source.as_uri()], stderr=subprocess.DEVNULL)  # Chrome may end with an error after the picture is written
    im = Image.open(shot).convert("RGB")
im.quantize(96, dither=Image.Dither.NONE if hasattr(Image, "Dither") else 0).save(ROOT / "images/site/singapore-mrt-map.png", optimize=True)
im.resize((1400, round(im.height * 1400 / im.width)), Image.LANCZOS).save(ROOT / "images/site/singapore-mrt-map-700.webp", quality=80, method=6)
print(im.size, (ROOT / "images/site/singapore-mrt-map.png").stat().st_size // 1024, "KB")
