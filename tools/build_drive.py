#!/usr/bin/env python3
"""The street behind the first section: a loop of buses driving up Orchard Road, and its first picture as the still.

    python3 tools/build_drive.py <light.mov> <start> <end> <dark.mov> <start> <end> [stills]

The recordings show the real app with sample buses, upright on a 13-inch iPad simulator. <start> and <end> are two moments
about 64 s apart at which two buses stand in nearly the same places. How to film them is in the private film notes.
Nothing is retouched: a crop, web colours, and one and a half times the speed. Needs ffmpeg and avifenc on the PATH.
"""
import pathlib
import subprocess
import sys
import tempfile

from PIL import Image

OUT = pathlib.Path(__file__).resolve().parent.parent / "images/v340"
MEET, FAST = .6, 1.5
# The simulator records Display P3; the web wants sRGB, for the video and the still alike.
WEB = "colorspace=ispace=bt709:iprimaries=smpte432:itrc=iec61966-2-1:irange=tv:space=bt709:primaries=bt709:trc=iec61966-2-1:range=tv:format=yuv420p10"
CUTS = {"": (f"crop=2064:1290:0:605,{WEB}", (1440, 2064)), "-phone": (f"crop=972:1930:908:700,{WEB}", (780, 972))}


def video(mov, start, end, theme, shape, quality):
    """The last moment runs into the moment before the start, so the end meets the first picture."""
    chain = (f"[0:v]fps=60,{CUTS[shape][0]},split[p][q];[p]trim={start}:{end},setpts=PTS-STARTPTS[m];[q]trim={start - MEET}:{start},setpts=PTS-STARTPTS[h];"
             f"[m][h]xfade=transition=fade:duration={MEET}:offset={end - start - MEET},setpts=PTS/{FAST},fps=30,format=yuv420p[v]")
    return subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-i", mov, "-filter_complex", chain, "-map", "[v]", "-an", "-c:v", "libx264", "-threads", "4", "-preset", "slow",
                             "-crf", str(quality), "-g", "900", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "iec61966-2-1", "-movflags", "+faststart",
                             str(OUT / f"drive{shape}-{theme}.mp4")])


def still(mov, start, theme, shape, quality):
    crop, widths = CUTS[shape]
    with tempfile.TemporaryDirectory() as d:
        png = f"{d}/s.png"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(start), "-i", mov, "-frames:v", "1", "-vf", f"{crop},scale=in_color_matrix=bt709:in_range=tv:out_range=pc:flags=accurate_rnd+full_chroma_int,format=rgb24", png], check=True)
        full = Image.open(png).convert("RGB")
        for w in widths:
            im = full.resize((w, round(full.height * w / full.width)), Image.LANCZOS) if w < full.width else full
            im.save(OUT / f"scene{shape}-{theme}-{w}.webp", quality=80, method=6)
            im.save(png)
            subprocess.run(["avifenc", "-q", str(quality), "-s", "4", "-j", "4", png, str(OUT / f"scene{shape}-{theme}-{w}.avif")], check=True, stdout=subprocess.DEVNULL)


takes = (("light", *sys.argv[1:4], 27, 60), ("dark", *sys.argv[4:7], 29, 48))
for theme, mov, start, end, crf, quality in takes:
    jobs = [] if sys.argv[7:] == ["stills"] else [video(mov, float(start), float(end), theme, shape, crf) for shape in CUTS]
    for shape in CUTS:
        still(mov, float(start), theme, shape, quality)
    if any(job.wait() for job in jobs):
        sys.exit(f"ffmpeg failed: {theme}")
    print(theme)
