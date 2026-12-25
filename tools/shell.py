"""What every page shares: head, top bar, footer, pictures, texts."""
import datetime
import functools
import html
import json
import pathlib
import re

from PIL import Image

from chapters import CHAPTERS

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = "https://nextstopsg.app"
STORE = "https://apps.apple.com/sg/app/id1487419506"
BADGE = "/images/app-store-badge.svg"
ART = "/images/v340"
X_ICON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M18.9 2H22l-6.8 7.8L23 22h-6.2l-4.8-6.3L6.4 22H3.3l7.3-8.3L1 2h6.3l4.4 5.8L18.9 2Zm-1.1 18h1.7L6.3 3.9H4.5L17.8 20Z"/></svg>'
LANGS = ("en", "zh", "ms", "ta")
TEXT = json.loads((ROOT / "i18n/site.json").read_text())
esc = html.escape


def T(key, lang="en"):
    return TEXT[key][lang]


def prefix(lang):
    return "" if lang == "en" else f"/{lang}"


def ld(data):
    return f'<script type="application/ld+json">{json.dumps(data, ensure_ascii=False, separators=(",", ":"))}</script>\n'


def breadcrumb(*steps):
    return ld({"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i, "name": n, "item": SITE + p} for i, (n, p) in enumerate((("Next Stop", "/"), *steps), 1)]})


@functools.lru_cache(None)
def dims(path):
    return Image.open(ROOT / path.lstrip("/")).size


@functools.lru_cache(None)
def have(name, widths=None):
    """The widths that exist as files, whatever size the capture had."""
    sizes = (re.fullmatch(re.escape(name) + r"-(\d+)", p.stem) for p in (ROOT / ART.lstrip("/")).glob(f"{name}-*.webp"))
    return tuple(sorted(int(m[1]) for m in sizes if m))


def fresh(name):
    """True once this picture came through drop_pictures.py from the final app."""
    known = ROOT / "tools/pictures.json"
    return known.exists() and name in json.loads(known.read_text())


def paired(name, widths):
    return bool(have(f"{name}-dark", widths))


def pic(name, alt, widths, sizes, lazy=True, theme=None, cls="", eager=False):
    """AVIF for both themes with a WebP fallback, and the real size so nothing shifts. Without a dark file one picture serves both."""
    theme = paired(name, widths) if theme is None else theme
    light = f"{name}-light" if theme else name
    sets = lambda n, ext: ", ".join(f"{ART}/{n}-{w}.{ext} {w}w" for w in have(n, widths))
    sources = f'<source type="image/avif" media="(prefers-color-scheme: dark)" srcset="{sets(name + "-dark", "avif")}" sizes="{sizes}">' if theme else ""
    sources += f'<source type="image/avif" srcset="{sets(light, "avif")}" sizes="{sizes}">'
    small, big = have(light, widths)[0], have(light, widths)[-1]
    w, h = dims(f"{ART}/{light}-{big}.webp")
    load = ' fetchpriority="high"' if eager else (' loading="lazy"' if lazy else "")
    return (f'<picture{f" class={cls}" if cls else ""}>{sources}<img src="{ART}/{light}-{small}.webp" srcset="{sets(light, "webp")}" sizes="{sizes}" '
            f'width="{w}" height="{h}" alt="{esc(alt)}"{load} decoding="async"></picture>')


def shorter(*versions, limit=155):
    """The first version that fits, so a description loses its least useful part instead of its end."""
    return next((v for v in versions if len(v) <= limit), versions[-1])


def clip(text, limit):
    if len(text) <= limit:
        return text
    return text[:limit - 1].rsplit(" ", 1)[0].rstrip(",;:·–- ") + "…"


CUT = []


def head(title, description, path, extra="", lang="en", app=""):
    if len(description) > 158:
        CUT.append(path)
    description = clip(description, 158)
    opens = f", app-argument=sg.com.missingems.SGBusTime://{app}" if app else ""
    locale = {"en": "en_SG", "zh": "zh_SG", "ms": "ms_SG", "ta": "ta_SG"}[lang]
    return f"""<!doctype html>
<html lang="{T("lang", lang)}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
<link rel="canonical" href="{SITE}{path}">
<meta name="apple-itunes-app" content="app-id=1487419506{opens}">
<meta name="theme-color" content="#ffffff" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#000000" media="(prefers-color-scheme: dark)">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Next Stop">
<meta property="og:locale" content="{locale}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(description)}">
<meta property="og:url" content="{SITE}{path}">
<meta property="og:image" content="{SITE}/images/site/share.jpg">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:site" content="@nsjunxiu">
<link rel="icon" href="{ART}/icon-96.png" type="image/png" sizes="96x96">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="stylesheet" href="/site.css">
<script src="/site.js" defer></script>
{extra}</head>
<body>
<a class="skip" href="#main">{esc(T("skip", lang))}</a>
"""


def icon(size, lazy=False):
    file = 60 if size <= 30 else 104
    return (f'<picture><source srcset="{ART}/icon-dark-{file}.webp" media="(prefers-color-scheme: dark)">'
            f'<img src="{ART}/icon-{file}.webp" alt="" width="{size}" height="{size}"{" loading=lazy" if lazy else ""}></picture>')


def guide_title(chapter, lang):
    return chapter["title"] if lang == "en" else chapter[f"title_{lang}"]


def guide_links(lang, tag="{}"):
    """The guides are in English, so a link from another language says so to browsers and screen readers."""
    english = "" if lang == "en" else ' lang="en" hreflang="en"'
    return "".join(tag.format(f'<a href="/how/{c["slug"]}/"{english.replace(" lang=" + chr(34) + "en" + chr(34), "")}>{esc(guide_title(c, lang))}</a>') for c in CHAPTERS)


def top(current="", lang="en"):
    base = prefix(lang)
    t = lambda key: esc(T(key, lang))
    link = lambda href, label, key, cls="": f'<a href="{href}"{" class=" + cls if cls else ""}{" aria-current=page" if key == current else ""}>{label}</a>'
    small = "".join(f"<li class=small>{link(href, label, key)}</li>" for href, label, key in (
        ("/mrt/", t("find_map"), "mrt"), (f"{base}/plans/", t("plans"), "plans"), ("/support/", t("support"), "support")))
    menu = (f'<details class="menu"><summary{" aria-current=page" if current == "how" else ""}><span class="wide">{t("how")}</span><span class="small">{t("menu")}</span></summary>'
            f'<ul>{small}<li><a href="/how/"><b>{t("all_guides")}{t("in_english")}</b></a></li>{guide_links(lang, "<li>{}</li>")}</ul></details>')
    return (f'<header class="top"><a class="brand" href="{base}/" aria-label="Next Stop">{icon(30)}<span class="name">Next Stop</span></a>'
            f'<nav class="links" aria-label="Next Stop">{menu}{link("/mrt/", "MRT", "mrt", "wide")}{link(f"{base}/plans/", t("plans"), "plans", "wide")}'
            f'{link("/support/", t("support"), "support", "wide")}<a class="dl" href="{STORE}">{t("download")}</a></nav></header>\n')


def badge(lang="en"):
    return f'<a class="badge" href="{STORE}"><img src="{BADGE}" alt="{esc(T("badge", lang))}" width="162" height="54"></a>'


def play_soon(lang="en"):
    """Holds the place of Google's own badge until Next Stop is on Google Play. Not a link."""
    return (f'<p class="soon"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 4.6v14.8L19 12Z"/></svg>'
            f'<span><small>{esc(T("play_soon", lang))}</small> <b>Google Play</b></span></p>')


def find_box(lang="en", quick=True):
    t = lambda key: esc(T(key, lang))
    links = (f'<a href="/stop/09023/">{t("find_stop")} 09023</a><a href="/bus/167/">{t("find_bus")} 167</a><a href="/bus/">{t("find_all")}</a>'
             f'<a href="/mrt/">{t("find_map")}</a><a href="/mrt/last-train/">{t("find_last")}</a>')
    return (f'<search class="finder"><form action="/stop/" role="search"><label class="sr" for="find">{t("find_label")}</label>'
            f'<input id="find" name="q" type="search" placeholder="{t("find_ph")}" autocomplete="off" autocapitalize="off" spellcheck="false" enterkeyhint="search" aria-controls="found" data-none="{t("find_none")}" data-fail="{t("find_fail")}" data-bus="{t("find_bus")}"></form><noscript><p class="fine">{t("find_noscript")}</p></noscript>'
            f'<ul id="found" aria-live="polite" hidden></ul>' + (f'<p class="quick">{links}</p>' if quick else "") + "</search>")


def pair(path):
    """Two versions of one page, English and Chinese."""
    return "".join(f'<link rel="alternate" hreflang="{h}" href="{SITE}{p}{path}">\n' for h, p in (("en", ""), ("zh-Hans", "/zh"), ("x-default", "")))


def app_card():
    """The same small card at the end of every lookup page."""
    return (f'<aside class="app-card"><div><p class="h">Live times, seats and your bus on the map. Free.</p><a class="cta" href="{STORE}">Get Next Stop</a></div>'
            f'<picture><source type="image/avif" srcset="{ART}/app-small.avif"><img src="{ART}/app-small.webp" width="224" height="280" alt="" loading="lazy" decoding="async"></picture></aside>')


def foot(lang="en"):
    t = lambda key: esc(T(key, lang))
    base = prefix(lang)
    own = "/zh" if lang == "zh" else ""
    return f"""<footer class="foot"><div class="shell">
<a class="foot-logo" href="{base}/">{icon(52, True)}<span><b>Next Stop</b>{t("h1")}</span></a>
<div class="foot-cols"><div><p class="h">{t("foot_look")}</p><nav aria-label="{t("foot_look")}"><a href="/stop/">{t("foot_stops")}</a><a href="/bus/">{t("find_all")}</a><a href="/mrt/">{t("find_map")}</a><a href="{own}/mrt/last-train/">{t("find_last")}</a><a href="{own}/trip-planner/">{t("foot_planner")}</a></nav></div>
<div class="wide"><p class="h">{t("how")}{t("in_english")}</p><nav aria-label="{t("how")}">{guide_links(lang)}</nav></div>
<div><p class="h">Next Stop</p><nav aria-label="Next Stop"><a href="{STORE}">App Store</a><a href="{base}/plans/">{t("plans")}</a><a href="/support/">{t("support")}</a><a href="/blog/">{t("foot_guides")}</a><a href="/privacy.html">{t("foot_privacy")}</a><a href="https://x.com/nsjunxiu">X</a></nav></div></div>
<p class="langs"><a href="/" lang="en" hreflang="en">English</a><a href="/zh/" lang="zh-Hans" hreflang="zh-Hans">中文</a><a href="/ms/" lang="ms" hreflang="ms">Melayu</a><a href="/ta/" lang="ta" hreflang="ta">தமிழ்</a></p>
<p class="credit">© {datetime.date.today().year} Next Stop. {t("credit")}</p>
</div></footer>
</body>
</html>
"""


def write(path, text):
    target = ROOT / path.lstrip("/")
    if path.endswith("/"):
        target = target / "index.html"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text)
