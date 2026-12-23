#!/usr/bin/env python3
"""Look over the built site before it goes online: links, titles, descriptions, structured data, old addresses, words.

    python3 tools/check_site.py [git ref of the site that is online, default origin/main]
"""
import collections
import html
import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
ref = sys.argv[1] if len(sys.argv) > 1 else "origin/main"
pages = [p for p in ROOT.rglob("*.html") if ".git" not in p.parts and "tools" not in p.parts and p.name not in ("demo.html", "interpolation.html")]
broken, titles, texts = collections.Counter(), collections.Counter(), collections.Counter()
long, cut, heads, bare, words = [], [], [], [], collections.Counter()
exists = {}


def there(path):
    if path not in exists:
        p = ROOT / path.lstrip("/")
        exists[path] = (p / "index.html" if path.endswith("/") or not path.strip("/") else p).exists()
    return exists[path]


for p in pages:
    t = p.read_text()
    title, about = (html.unescape(re.search(r, t)[1]) for r in (r"<title>(.*?)</title>", r'name="description" content="([^"]*)"'))
    titles[title] += 1
    texts[about] += 1
    if len(title) > 60:
        long.append(title)
    if about.endswith("…"):
        cut.append(str(p))
    if len(re.findall("<h1", t)) != 1:
        heads.append(str(p))
    bare += [str(p) for i in re.findall(r"<img [^>]*>", t) if "alt=" not in i][:1]
    for block in re.findall(r'ld\+json">(.*?)</script>', t, re.S):
        json.loads(block)
    found = {m for m in re.findall(r'(?:href|src|data-src|data-small|poster)="?(/[^"#? >]*)', t)}
    found |= {x.split()[0] for s in re.findall(r'srcset="([^"]+)"', t) for x in s.split(", ") if x.startswith("/")}
    for h in found:
        if not there(h):
            broken[h] += 1
    seen = html.unescape(re.sub(r"<(script|style).*?</\1>|<[^>]+>", " ", t, flags=re.S))
    for w in ("yellow", "GO", "whole way", "get off", "Get off", "Needs Pro", "towards Expo", "Time to Leave"):
        if re.search(rf"\b{w}\b", seen):
            words[w] += 1
online = subprocess.run(["git", "-C", str(ROOT), "show", f"{ref}:sitemap.xml"], capture_output=True, text=True).stdout
old = [u.replace("https://nextstopsg.app", "") for u in re.findall(r"<loc>([^<]+)</loc>", online)]
new = {u.replace("https://nextstopsg.app", "") for f in ROOT.glob("sitemap-*.xml") for u in re.findall(r"<loc>([^<]+)</loc>", f.read_text())}
print("pages", len(pages), "| in the sitemaps", len(new), "| old addresses", len(old), "gone:", [u for u in old if not there(u)][:5])
print("broken links", list(broken.items())[:5], "| pages without one h1", heads[:3], "| pictures without alt", bare[:3])
print("titles over 60:", len(long), long[:4], "| same title", [k for k, v in titles.items() if v > 1][:3], "| same description", [k for k, v in texts.items() if v > 1][:3], "| cut descriptions", len(cut))
print("words to look at:", dict(words))
print("not in a sitemap:", [str(p.relative_to(ROOT)) for p in pages if "/" + str(p.relative_to(ROOT)).replace("index.html", "") not in new][:5])
