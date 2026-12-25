#!/usr/bin/env python3
"""The New Year show on the home page, filmed in the app on an upright iPad.

    python3 tools/build_show.py <folder with finale.mp4 and first.mp4>

The gold shells open the clip, then the first shells, then the way back to the gold, so it runs in a circle. Phones get a
square crop, which has room for the countdown on the water. Needs ffmpeg and avifenc on the PATH.
"""
import pathlib
import subprocess
import sys
import tempfile

from PIL import Image

OUT = pathlib.Path(__file__).resolve().parent.parent / "images/v340"


def save(im, name, widths):
    for w in widths:
        out = im.convert("RGB").resize((w, round(im.height * w / im.width)), Image.LANCZOS)
        out.save(OUT / f"{name}-{w}.webp", quality=80, method=6)
        with tempfile.NamedTemporaryFile(suffix=".png") as t:
            out.save(t.name)
            subprocess.run(["avifenc", "-q", "52", "-s", "4", t.name, str(OUT / f"{name}-{w}.avif")], check=True, stdout=subprocess.DEVNULL)


src = pathlib.Path(sys.argv[1])
still = "crop=2064:1376:0:592"
cuts = {"fireworks": ((1280, 854), 30, still, "3.9:7.3", "crop=2064:1376:0:24"),
        "fireworks-small": ((800, 800), 31, "crop=2064:2064:0:330", "0:7.3", "crop=2064:2064:0:'275-255*(3-2*clip((t-2.6)/1.6,0,1))*pow(clip((t-2.6)/1.6,0,1),2)'")}
for name, ((w, h), crf, late, part, early) in cuts.items():
    graph = (f"[0:v]fps=30,split[a][b];[a]trim=5.3:9.6,setpts=PTS-STARTPTS,{late}[x];[b]trim=0:5.3,setpts=PTS-STARTPTS,{late}[z];"
             f"[1:v]fps=30,{early},trim={part},setpts=PTS-STARTPTS[y];[x][y][z]concat=n=3,scale={w}:{h}:flags=lanczos[v]")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src / "finale.mp4"), "-i", str(src / "first.mp4"), "-an", "-filter_complex", graph, "-map", "[v]", "-c:v", "libx264",
                    "-preset", "slower", "-crf", str(crf), "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(OUT / f"{name}.mp4")], check=True)
    with tempfile.TemporaryDirectory() as d:
        frame = pathlib.Path(d) / "s.png"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "6.35", "-i", str(src / "finale.mp4"), "-frames:v", "1", "-vf", late, str(frame)], check=True)
        save(Image.open(frame), name, (720, 1280) if name == "fireworks" else (400, 800))
