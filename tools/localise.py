#!/usr/bin/env python3
"""Builds the translated home pages (/zh/, /ms/, /ta/, /ja/, /ko/) from index.html.

  python3 tools/localise.py --extract   writes i18n/en.json, the list of strings to translate
  python3 tools/localise.py             writes <lang>/index.html for every i18n/<lang>.json

Each i18n/<lang>.json maps an English string to its translation. A missing string stops the build.
Text is matched as the whole text between two tags, or a whole attribute value.
"""
import json, pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
LANGS = {"zh": "zh-Hans", "ms": "ms", "ta": "ta", "ja": "ja", "ko": "ko"}
ATTRS = ("alt", "aria-label", "placeholder", "data-showing")
META = ("description", "og:title", "og:description", "og:image:alt", "twitter:title", "twitter:description")
KEEP = {"Next Stop", "Pro", "English", "中文", "Bahasa Melayu", "தமிழ்", "日本語", "한국어", "@nsjunxiu", "App Store", "↓", "›", "·"}

BLOCK = re.compile(r"(<script\b.*?</script>|<style\b.*?</style>|<!--.*?-->)", re.S)
TEXT = re.compile(r">([^<>]+)<")
ATTR = re.compile(r'\b(%s)="([^"]+)"' % "|".join(ATTRS))
METATAG = re.compile(r'(<meta (?:name|property)="(%s)" content=")([^"]+)(")' % "|".join(re.escape(m) for m in META))
JSONLD = re.compile(r'(<script type="application/ld\+json">)(.*?)(</script>)', re.S)
JSON_KEYS = ("name", "description", "text")


def wanted(text):
    core = text.strip()
    return bool(core) and core not in KEEP and re.search(r"[A-Za-z]", core) and not core.startswith("&")


def walk(html, handle):
    """Calls handle(string) for every translatable string and returns the rebuilt page."""
    def text(match):
        raw = match.group(1)
        if not wanted(raw):
            return match.group(0)
        lead, core, tail = re.match(r"(\s*)(.*?)(\s*)$", raw, re.S).groups()
        return ">" + lead + handle(core) + tail + "<"

    def ldjson(match):
        data = json.loads(match.group(2))
        def visit(node):
            if isinstance(node, dict):
                for key, value in node.items():
                    if key in JSON_KEYS and isinstance(value, str) and wanted(value) and not (key == "name" and node.get("@type") in ("SoftwareApplication", "Organization")):
                        node[key] = handle(value)
                    else:
                        visit(value)
            elif isinstance(node, list):
                for item in node:
                    visit(item)
        visit(data)
        return match.group(1) + "\n" + json.dumps(data, ensure_ascii=False, indent=2) + "\n" + match.group(3)

    parts = BLOCK.split(html)
    for i, part in enumerate(parts):
        if i % 2:
            parts[i] = JSONLD.sub(ldjson, part)
            continue
        part = METATAG.sub(lambda m: m.group(1) + handle(m.group(3)) + m.group(4), part)
        part = ATTR.sub(lambda m: '%s="%s"' % (m.group(1), handle(m.group(2))) if wanted(m.group(2)) else m.group(0), part)
        parts[i] = TEXT.sub(text, part)
    return "".join(parts)


def main():
    source = (ROOT / "index.html").read_text()
    if "--extract" in sys.argv:
        strings = []
        walk(source, lambda s: (strings.append(s) if s not in strings else None, s)[1])
        (ROOT / "i18n").mkdir(exist_ok=True)
        (ROOT / "i18n" / "en.json").write_text(json.dumps({s: s for s in strings}, ensure_ascii=False, indent=2) + "\n")
        print(len(strings), "strings")
        return
    for path, lang in LANGS.items():
        table = json.loads((ROOT / "i18n" / f"{path}.json").read_text())
        missing = []
        def translate(s):
            if s not in table:
                missing.append(s)
                return s
            return table[s].replace('"', "&quot;") if '"' in table[s] and "&quot;" not in table[s] else table[s]
        page = walk(source, translate)
        if missing:
            sys.exit(f"{path}: missing {len(missing)} strings, first: {missing[0]!r}")
        page = page.replace('<html lang="en-SG">', f'<html lang="{lang}">')
        page = page.replace('<link rel="canonical" href="https://nextstopsg.app/">', f'<link rel="canonical" href="https://nextstopsg.app/{path}/">')
        page = page.replace('<meta property="og:url" content="https://nextstopsg.app/">', f'<meta property="og:url" content="https://nextstopsg.app/{path}/">')
        page = page.replace('<a class="brand" href="/" aria-current="page">', f'<a class="brand" href="/{path}/" aria-current="page">')
        page = page.replace('<a href="/" lang="en" hreflang="en" aria-current="true">', '<a href="/" lang="en" hreflang="en">')
        page = page.replace(f'<a href="/{path}/" lang="{lang}" hreflang="{lang}">', f'<a href="/{path}/" lang="{lang}" hreflang="{lang}" aria-current="true">')
        page = page.replace('<nav aria-label="Footer">\n      <a href="/">', f'<nav aria-label="Footer">\n      <a href="/{path}/">')
        (ROOT / path).mkdir(exist_ok=True)
        (ROOT / path / "index.html").write_text(page)
        print(path, "written")


if __name__ == "__main__":
    main()
