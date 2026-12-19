#!/usr/bin/env python3
"""Build the site's pages: home, the manual (/how/), and the bus and stop directory.

    python3 -I tools/build_site.py                     home and manual only
    python3 -I tools/build_site.py --lta <snapshot>    also /bus/ and /stop/ pages

<snapshot> is a folder with LTA DataMall's BusStops.json, BusServices.json and BusRoutes.json
(SGBusTime's Tools/TransitData/snapshot). Nothing is fetched.
"""
import html
import json
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = "https://nextstopsg.app"
STORE = "https://apps.apple.com/sg/app/id1487419506"
BADGE = "https://developer.apple.com/assets/elements/badges/download-on-the-app-store.svg"
X_ICON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M18.9 2H22l-6.8 7.8L23 22h-6.2l-4.8-6.3L6.4 22H3.3l7.3-8.3L1 2h6.3l4.4 5.8L18.9 2Zm-1.1 18h1.7L6.3 3.9H4.5L17.8 20Z"/></svg>'
OPERATORS = {"SBST": "SBS Transit", "SMRT": "SMRT", "TTS": "Tower Transit", "GAS": "Go-Ahead"}
LANGUAGES = "English, Simplified Chinese, Traditional Chinese, Malay, Tamil, Japanese, Korean, French, Spanish, Italian and Dutch"

esc = html.escape


def shot(name, alt, theme_pair=True, width=240):
    light = f"/images/manual/light/{name}-{width}.webp"
    light2 = f"/images/manual/light/{name}-{width * 2}.webp"
    dark = f"/images/manual/dark/{name}-{width}.webp"
    dark2 = f"/images/manual/dark/{name}-{width * 2}.webp"
    source = f'<source srcset="{dark} 1x, {dark2} 2x" media="(prefers-color-scheme: dark)">' if theme_pair else ""
    return (f'<picture>{source}<img src="{light}" srcset="{light} 1x, {light2} 2x" '
            f'width="{width}" height="{round(width * 3000 / 1470)}" alt="{esc(alt)}" loading="lazy" decoding="async"></picture>')


def watch_shot(name, alt):
    return (f'<picture><img src="/images/screens/watch/{name}-200.webp" srcset="/images/screens/watch/{name}-200.webp 1x, '
            f'/images/screens/watch/{name}-400.webp 2x" width="200" height="314" alt="{esc(alt)}" loading="lazy" decoding="async"></picture>')


def thumb(c):
    name = c["steps"][-1][0]
    if c.get("watch"):
        return f'<img src="/images/screens/watch/{name}-200.webp" alt="" width="44" height="69" loading="lazy">'
    return (f'<picture><source srcset="/images/manual/dark/{name}-240.webp" media="(prefers-color-scheme: dark)">'
            f'<img src="/images/manual/light/{name}-240.webp" alt="" width="44" height="90" loading="lazy"></picture>')


# Chapters of the manual. Each step is (image, caption). Images are names in images/manual/<theme>/.
CHAPTERS = [
    {"slug": "stops-near-you", "icon": "📍", "title": "Find stops near you",
     "seo": "Find the bus stops near you in Singapore",
     "steps": [("01-home", "Open Next Stop. Stops near you are on the map."),
               ("02-next-stop", "Swipe the cards to switch stops.")]},
    {"slug": "bus-arrival", "icon": "🕑", "title": "See when your bus comes",
     "seo": "Check Singapore bus arrival times",
     "steps": [("01-home", "Minutes to the next three buses."),
               ("03-route", "Tap a bus for times, seats and bus type.")]},
    {"slug": "track-your-bus", "icon": "🚌", "title": "Watch your bus on the map",
     "seo": "Track your bus live on the map",
     "steps": [("03-route", "Tap a bus."),
               ("09-follow", "Follow it along its route.")]},
    {"slug": "bus-alerts", "icon": "🔔", "title": "Get an alert before your bus comes", "pro": True,
     "seo": "Get a notification before your bus arrives",
     "steps": [("03-route", "Tap a bus."),
               ("04-bus-menu", "Tap ⋯ beside your stop."),
               ("05-alert-menu", "Tap the bell."),
               ("06-stops-before", "Pick stops or minutes before.")]},
    {"slug": "alight-alert", "icon": "🏁", "title": "Get an alert before your stop", "pro": True,
     "seo": "Get an alert before your bus stop",
     "steps": [("03-route", "Open your bus. Tap GO on your stop."),
               ("16-walk", "Walk to the stop."),
               ("17-ride", "Ride. The stops count down.")]},
    {"slug": "mrt", "icon": "🚇", "title": "MRT and LRT times",
     "seo": "MRT and LRT train timings in Singapore",
     "steps": [("10-train", "Tap Train."),
               ("11-train-station", "Tap a station for the next trains.")]},
    {"slug": "favourites", "icon": "♥", "title": "Save stops and buses",
     "seo": "Save your favourite bus stops",
     "steps": [("04-bus-menu", "Tap ⋯ › Add to Favorites."),
               ("12-favourites", "Tap Favourites.")]},
    {"slug": "search", "icon": "🔍", "title": "Search stops, places and buses",
     "seo": "Search Singapore bus stops and places",
     "steps": [("07-search", "Type a place, stop or bus."),
               ("08-place", "Tap a result.")]},
    {"slug": "card-balance", "icon": "💳", "title": "Check your card balance",
     "seo": "Check your EZ-Link or NETS FlashPay balance on iPhone",
     "steps": [("19-card", "Settings › Card. Hold your card near the top of your iPhone."),
               ("19-card-history", "See your balance and recent trips.")]},
    {"slug": "map-styles", "icon": "🎨", "title": "Change the map style", "pro": True,
     "seo": "Map styles in Next Stop",
     "steps": [("20-map-monochrome", "Monochrome."),
               ("21-map-dithered", "Dithered."),
               ("22-map-muffin", "Muffin.")]},
    {"slug": "apple-watch", "icon": "⌚", "title": "Apple Watch", "watch": True,
     "seo": "Singapore bus times on Apple Watch",
     "steps": [("01-nearby", "Open Next Stop. Stops near you."),
               ("02-bus", "Tap a stop for its buses."),
               ("04-train", "Trains too.")]},
]

FAQ = [
    ("Is Next Stop free?",
     "Yes. Bus arrivals, MRT and LRT times, the map, search, favourites, widgets, card balance and the Apple Watch app are free. "
     "Aura (S$9.98, one time) adds map styles, app icons, themes and live weather. Pro (S$2.98 a month or S$29.98 a year) adds all of that "
     "plus alerts before your bus and your stop, Live Activities, train service alerts and Siri shortcuts. New Pro subscribers get the first month free."),
    ("Where do the bus arrival times come from?",
     "From LTA DataMall, the Land Transport Authority's open data. They are the same live estimates used across Singapore."),
    ("How do I get an alert before my bus comes?",
     "Tap your bus, tap ⋯ beside your stop, then the bell. Pick a few stops or a few minutes before."),
    ("Does Next Stop show MRT and LRT times?",
     "Yes. Every MRT and LRT line is on the map. Tap a station for the next trains each way."),
    ("Can I check my EZ-Link or NETS FlashPay balance?",
     "Yes. Hold the card near the top of your iPhone. Next Stop reads stored-value EZ-Link and NETS FlashPay cards."),
    ("Does it work on Apple Watch, iPad and iPhone Duo?",
     "Yes. Next Stop runs on iPhone, iPad, iPhone Duo and Apple Watch. Android is coming."),
    ("Which languages does Next Stop support?",
     f"{LANGUAGES}. The app follows your iPhone's language."),
]


def clip(text, limit):
    if len(text) <= limit:
        return text
    cut = text[:limit - 1].rsplit(" ", 1)[0].rstrip(",;:·–- ")
    return cut + "…"


def head(title, description, path, extra=""):
    description = clip(description, 158)
    return f"""<!doctype html>
<html lang="en-SG">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
<link rel="canonical" href="{SITE}{path}">
<meta name="apple-itunes-app" content="app-id=1487419506">
<meta name="theme-color" content="#ffffff" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#000000" media="(prefers-color-scheme: dark)">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Next Stop">
<meta property="og:locale" content="en_SG">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(description)}">
<meta property="og:url" content="{SITE}{path}">
<meta property="og:image" content="{SITE}/images/site/share.jpg">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:site" content="@nsjunxiu">
<link rel="icon" href="/icon.png">
<link rel="icon" href="/icon-dark.png" media="(prefers-color-scheme: dark)">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="stylesheet" href="/site.css">
<script src="/site.js" defer></script>
{extra}</head>
<body>
<a class="skip" href="#main">Skip to content</a>
"""


def top(current="", devices=False):
    def link(href, label, key, cls=""):
        cur = ' aria-current="page"' if key == current else ""
        return f'<a class="{cls}" href="{href}"{cur}>{label}</a>'
    middle = '<span></span>'
    return (f'<header class="top"><a class="brand" href="/"><picture><source srcset="/icon-dark.png" media="(prefers-color-scheme: dark)">'
            f'<img src="/icon.png" alt="" width="30" height="30"></picture><span class="name">Next Stop</span></a>{middle}'
            f'<nav class="links" aria-label="Site">{how_menu(current)}{link("/plans/", "Plans", "plans")}'
            f'{link("/support/", "Support", "support")}<a class="x" href="https://x.com/nsjunxiu" aria-label="Next Stop on X">{X_ICON}</a><a class="dl" href="{STORE}">Download</a></nav></header>\n')


def how_menu(current):
    cur = ' aria-current="page"' if current == "how" else ""
    items = "".join(f'<li><a href="/how/{c["slug"]}/">{esc(c["title"])}</a></li>' for c in CHAPTERS)
    return (f'<details class="menu"><summary{cur}>How it works</summary>'
            f'<ul><li><a href="/how/"><b>All guides</b></a></li>{items}</ul></details>')


def badge(lazy=True):
    loading = ' loading="lazy"' if lazy else ""
    return f'<a class="badge" href="{STORE}"><img src="{BADGE}" alt="Download on the App Store" width="162" height="54"{loading}></a>'


def foot(services):
    chapters = "".join(f'<a href="/how/{c["slug"]}/">{esc(c["title"])}</a>' for c in CHAPTERS)
    chips = ""
    if services:
        chips = f'<h3>Bus routes</h3><nav><a href="/bus/">All {len(services)} bus services</a></nav>'
    year = __import__("datetime").date.today().year
    return f"""<footer class="foot"><div class="shell">
<div class="foot-brand"><a class="foot-logo" href="/"><picture><source srcset="/icon-dark.png" media="(prefers-color-scheme: dark)"><img src="/icon.png" alt="" width="52" height="52" loading="lazy"></picture><span><b>Next Stop</b>Singapore bus and MRT arrival time</span></a><small class="foot-soon">Android coming soon</small></div>
<h3>How it works</h3><nav>{chapters}</nav>
{chips}
<h3>Next Stop</h3><nav><a href="{STORE}">App Store</a><a href="/plans/">Plans</a><a href="/support/">Support</a><a href="/blog/">Guides</a><a href="/privacy.html">Privacy</a><a href="https://x.com/nsjunxiu">X</a><a href="/zh/" lang="zh-Hans">中文</a><a href="/ms/" lang="ms">Melayu</a><a href="/ta/" lang="ta">தமிழ்</a></nav>
<p class="credit">© {year} Next Stop. Bus data from LTA DataMall, Land Transport Authority. Next Stop is not affiliated with LTA.</p>
</div></footer>
"""


def write(path, text):
    target = ROOT / path.lstrip("/")
    if path.endswith("/"):
        target = target / "index.html"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text)


HIGHLIGHTS = [
    ("got-direct-bus-anot", "Got direct bus anot?", "Your saved places show up along every route, so you can see at a glance which bus takes you straight home."),
    ("turn-by-turn-to-your-stop", "Turn-by-turn to your stop.", "Next Stop guides you to your stop, rides along, and alerts you before you get there."),
    ("a-whole-new-search", "A whole new Search.", "Landmarks, addresses, stops, buses and trains, all in one place."),
    ("a-clearer-map", "A clearer map.", "Stops, stations and your buses stand out, while the rest of the city stays calm."),
    ("track-your-stop-not-just-your-bus", "Track your stop, not just your bus.", "See every bus coming to a stop, right on your Lock Screen."),
    ("see-the-whole-ride", "See the whole ride.", "When your bus reaches every stop, and which other buses you can catch along the way."),
    ("your-card-balance-in-a-tap", "Your card balance in a tap.", "Hold your transport card to your iPhone to see its balance and recent trips."),
    ("favourites-everywhere", "Favourites everywhere.", "Favourites, folders and saved places stay in sync on your iPhone and iPad."),
]

STORIES = [
    ("direct", "Saved places", "Got direct bus anot?",
     "Save Home, Work and the places you go. Every route and every bus shows when it passes near them, so the one that takes you straight there stands out.",
     "/how/search/", "How to save a place", False),
    ("alerts", "Alerts", "Every bus to your stop, on your Lock Screen.",
     "Track a whole stop, or one bus. Get a notification a few stops or a few minutes before it arrives. Set up to three, or change them for a single ride.",
     "/how/bus-alerts/", "How alerts work", True),
    ("ride", "En route", "From the bus stop to your stop.",
     "Tap Alight Here and Next Stop takes it from there: your bus pulling in, the stops counting down, and an alert before you get off.",
     "/how/alight-alert/", "How the ride works", True),
]

DEVICES = [
    ("iphone", "iPhone", "Arrivals, the map and alerts, one tap from anywhere.",
     [("manual", "01-home", 240, "Bus stops near you on iPhone"), ("manual", "17-ride", 240, "Riding along to your stop on iPhone"), ("manual", "10-train", 240, "MRT times on iPhone")]),
    ("ipad", "iPad", "The map gets the whole screen, with arrivals beside it.",
     [("ipad", "01-stops", 340, "Bus stops near you on iPad"), ("ipad", "02-route", 340, "A bus route on iPad")]),
    ("duo", "iPhone Duo", "Open it up for the map and your stop side by side.",
     [("duo-inner", "01-stops", 480, "Bus stops near you on the open iPhone Duo"), ("duo-inner", "02-route", 480, "A bus route on the open iPhone Duo")]),
    ("watch", "Apple Watch", "Bus and MRT times on your wrist.",
     [("watch", "01-nearby", 200, "Nearby stops on Apple Watch"), ("watch", "02-bus", 200, "Bus arrivals on Apple Watch"), ("watch", "04-train", 200, "MRT times on Apple Watch")]),
]

CARDS = [
    ("mrt", "MRT and LRT times", "Every line, every station, with service status.", "manual", "10-train"),
    ("bus-arrival", "Stops away", "How many stops away each bus is, at a glance.", "manual", "02-next-stop"),
    ("card-balance", "Card balance", "EZ-Link and NETS FlashPay, with recent trips.", "manual", "19-card"),
    ("map-styles", "Map styles", "Monochrome, Dithered or Muffin.", "manual", "22-map-muffin"),
    ("favourites", "Favourites", "Folders for stops and buses, synced everywhere.", "manual", "12-favourites"),
    ("apple-watch", "Apple Watch", "Nearby stops and arrivals on your wrist.", "watch", "02-bus"),
]


def picture(name, alt, widths, lazy=True, sizes="100vw", dark=True):
    small, big = widths
    loading = ' loading="lazy"' if lazy else ' fetchpriority="high"'
    src = f"/images/home/{name}-light" if dark else f"/images/home/{name}"
    dark_source = (f'<source media="(prefers-color-scheme: dark)" srcset="/images/home/{name}-dark-{small}.webp {small}w, /images/home/{name}-dark-{big}.webp {big}w" sizes="{sizes}">'
                   if dark else "")
    return (f'<picture>{dark_source}<img src="{src}-{small}.webp" srcset="{src}-{small}.webp {small}w, {src}-{big}.webp {big}w" '
            f'sizes="{sizes}" alt="{esc(alt)}"{loading} decoding="async"></picture>')


def screen(folder, name, width, alt):
    from PIL import Image
    if folder == "manual":
        w, h = Image.open(ROOT / f"images/manual/light/{name}-{width * 2}.webp").size
        base = f"/images/manual/{{}}/{name}"
        return (f'<picture><source media="(prefers-color-scheme: dark)" srcset="{base.format("dark")}-{width}.webp 1x, {base.format("dark")}-{width * 2}.webp 2x">'
                f'<img src="{base.format("light")}-{width}.webp" srcset="{base.format("light")}-{width}.webp 1x, {base.format("light")}-{width * 2}.webp 2x" '
                f'width="{w // 2}" height="{h // 2}" alt="{esc(alt)}" loading="lazy" decoding="async"></picture>')
    w, h = Image.open(ROOT / f"images/screens/{folder}/{name}-{width * 2}.webp").size
    return (f'<img src="/images/screens/{folder}/{name}-{width}.webp" srcset="/images/screens/{folder}/{name}-{width}.webp 1x, '
            f'/images/screens/{folder}/{name}-{width * 2}.webp 2x" width="{w // 2}" height="{h // 2}" alt="{esc(alt)}" loading="lazy" decoding="async">')


def home(services):
    faq = "".join(f"<details><summary>{esc(q)}</summary><p>{esc(a)}</p></details>" for q, a in FAQ)
    faq_ld = json.dumps({"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in FAQ]}, ensure_ascii=False)
    app_ld = json.dumps({
        "@context": "https://schema.org", "@type": "SoftwareApplication", "@id": f"{SITE}/#app",
        "name": "Next Stop", "alternateName": "Next Stop: SG Bus & MRT Timing",
        "description": "Singapore bus arrival times, MRT and LRT timings, and your bus live on the map. For iPhone, iPad, iPhone Duo and Apple Watch.",
        "url": f"{SITE}/", "image": f"{SITE}/images/site/share.jpg", "installUrl": STORE, "downloadUrl": STORE,
        "applicationCategory": "TravelApplication", "operatingSystem": "iOS, iPadOS, watchOS",
        "publisher": {"@type": "Organization", "name": "Next Stop", "url": f"{SITE}/", "sameAs": ["https://x.com/nsjunxiu"]},
        "areaServed": {"@type": "Country", "name": "Singapore"},
        "offers": {"@type": "Offer", "price": "0", "priceCurrency": "SGD"}}, ensure_ascii=False)
    hreflang = "".join(f'<link rel="alternate" hreflang="{h}" href="{SITE}{p}">\n' for h, p in
                       (("en", "/"), ("zh-Hans", "/zh/"), ("ms", "/ms/"), ("ta", "/ta/"), ("x-default", "/")))
    extra = ('<script>if (/[?&](stop|area|style)=/.test(location.search)) location.replace("demo.html" + location.search + location.hash);</script>\n'
             f"{hreflang}"
             f'<script type="application/ld+json">{app_ld}</script>\n<script type="application/ld+json">{faq_ld}</script>\n')
    page = head("Next Stop: Singapore Bus and MRT Arrival Time",
                "Singapore bus arrival times, MRT and LRT timings and your bus live on the map. Alerts before your bus and your stop. Free on iPhone, iPad and Apple Watch.",
                "/", extra)
    page = page.replace('<link rel="canonical"', '<link rel="preconnect" href="https://developer.apple.com">\n<link rel="preload" as="image" href="/images/home/hero-1300.webp" imagesrcset="/images/home/hero-1300.webp 1300w, /images/home/hero-2600.webp 2600w" imagesizes="(max-width: 1300px) 100vw, 1300px">\n<link rel="canonical"')
    page += top()
    highlights = "".join(
        f'<li class="hl">{picture("hl-" + key, title, (480, 960), sizes="(max-width: 700px) 78vw, 360px", lazy=i > 2)}'
        f'<p><b>{esc(title)}</b> {esc(text)}</p></li>' for i, (key, title, text) in enumerate(HIGHLIGHTS))
    stories = "".join(
        f'<section class="story" id="{key}"><div class="shell"><p class="eyebrow">{esc(eyebrow)}</p><h2>{esc(title)}</h2>'
        f'<p class="lede">{esc(text)}</p><p class="more"><a href="{href}">{esc(link)} ›</a>'
        + ('<a href="/plans/">Try Pro free for a month ›</a>' if pro else "") + '</p></div>'
        f'<div class="story-art">{picture("story-" + key, title, (1100, 2200), sizes="(max-width: 1200px) 100vw, 1100px")}</div></section>'
        for key, eyebrow, title, text, href, link, pro in STORIES)
    tabs = "".join(f'<button type="button" role="tab" id="tab-{k}" aria-controls="panel-{k}" aria-selected="{str(i == 0).lower()}">{esc(n)}</button>'
                   for i, (k, n, _, _) in enumerate(DEVICES))
    tabs += '<button type="button" role="tab" id="tab-android" aria-controls="panel-android" aria-selected="false">Android</button>'
    panels = "".join(
        f'<div class="panel" role="tabpanel" id="panel-{k}" aria-labelledby="tab-{k}"{"" if i == 0 else " hidden"}>'
        f'<div class="shots">{"".join(screen(f, n, w, alt) for f, n, w, alt in shots)}</div><p>{esc(line)}</p></div>'
        for i, (k, _, line, shots) in enumerate(DEVICES))
    panels += ('<div class="panel" role="tabpanel" id="panel-android" aria-labelledby="tab-android" hidden><p class="soon-big">Android is on the way.</p>'
               '<p>Next Stop for Android is in testing. Follow <a href="https://x.com/nsjunxiu">@nsjunxiu</a> to hear when it opens.</p></div>')
    cards = "".join(
        f'<li><a class="card" href="/how/{slug}/"><b>{esc(t)}</b><span>{esc(d)}</span>'
        f'<span class="peek{" watch" if f == "watch" else ""}">{screen(f, n, 200 if f == "watch" else 240, t)}</span></a></li>'
        for slug, t, d, f, n in CARDS)
    tiles = "".join(
        f'<li><b>{esc(p["name"])}</b><span class="price">{esc(p["price"])}{esc(p.get("per", ""))}</span><span>{esc(p["note"])}</span></li>'
        for p in PLANS)
    page += f"""<main id="main" class="product">
<section class="intro"><div class="shell"><p class="eyebrow">Next Stop</p><h1>Singapore bus and MRT arrival time</h1>
<p class="lede">Live arrivals, your bus on the map, and an alert before your stop.</p>
<div class="get">{badge(False)}<span>Free on iPhone, iPad and Apple Watch · Android coming soon</span></div></div>
<div class="hero-art">{picture("hero", "Next Stop on iPhone Duo and iPhone", (1300, 2600), lazy=False, sizes="(max-width: 1300px) 100vw, 1300px", dark=False)}</div></section>
<section class="highlights alt" aria-labelledby="hl-title"><div class="shell"><h2 id="hl-title">New in 3.3.5</h2></div>
<div class="gallery"><ul class="track" tabindex="0" aria-label="Highlights">{highlights}</ul>
<div class="paddles"><button type="button" class="prev" aria-label="Previous">‹</button><button type="button" class="next" aria-label="Next">›</button></div></div></section>
{stories}
<section class="devices alt" aria-labelledby="dev-title"><div class="shell"><h2 id="dev-title">On every screen you carry.</h2>
<div class="tabs" role="tablist" aria-label="Device">{tabs}</div>{panels}</div></section>
<section class="cards-section" aria-labelledby="cards-title"><div class="shell"><h2 id="cards-title">Everything else for the ride.</h2><p class="more"><a href="/how/">See every guide ›</a></p></div>
<ul class="cards">{cards}</ul></section>
<section class="plans-strip alt" aria-labelledby="plans-title"><div class="shell"><h2 id="plans-title">Free to use. Extras when you want them.</h2>
<ul>{tiles}</ul><p class="more"><a href="/plans/">Compare plans ›</a></p></div></section>
<section id="faq" class="faq"><div class="shell"><h2>Questions</h2>{faq}</div></section>
</main>
"""
    page += foot(services) + "</body>\n</html>\n"
    write("/", page)


def manual_pages():
    def toc(current):
        items = []
        for c in CHAPTERS:
            mark = ' aria-current="page"' if c["slug"] == current else ""
            items.append(f'<li><a href="/how/{c["slug"]}/"{mark}>{esc(c["title"])}</a></li>')
        return '<nav class="toc" aria-label="Chapters"><ol>' + "".join(items) + "</ol></nav>"
    index_items = "".join(
        f'<li><a href="/how/{c["slug"]}/">{thumb(c)}{esc(c["title"])}</a></li>'
        for c in CHAPTERS)
    page = head("How to use Next Stop – Singapore bus and MRT app manual",
                "Step by step: find stops near you, check bus arrival times, track your bus, get alerts, MRT times and more.", "/how/")
    page += top("how") + f'<main id="main" class="shell manual">{toc("")}<div class="chapter"><h1>How it works</h1><ul class="flows" style="margin-top:24px">{index_items}</ul></div></main>\n'
    page += foot([]) + "</body>\n</html>\n"
    write("/how/", page)
    for i, c in enumerate(CHAPTERS):
        if c.get("watch"):
            steps = "".join(f"<li>{watch_shot(n, t)}<p>{esc(t)}</p></li>" for n, t in c["steps"])
        else:
            steps = "".join(f"<li>{shot(n, t)}<p>{esc(t)}</p></li>" for n, t in c["steps"])
        prev = CHAPTERS[i - 1] if i > 0 else None
        nxt = CHAPTERS[i + 1] if i + 1 < len(CHAPTERS) else None
        nav = '<nav class="nextprev">' + (
            f'<a href="/how/{prev["slug"]}/">Previous<b>{esc(prev["title"])}</b></a>' if prev else "<span></span>") + (
            f'<a href="/how/{nxt["slug"]}/" style="text-align:right">Next<b>{esc(nxt["title"])}</b></a>' if nxt else "<span></span>") + "</nav>"
        howto = json.dumps({"@context": "https://schema.org", "@type": "HowTo", "name": c["seo"],
                            "step": [{"@type": "HowToStep", "position": k + 1, "text": t} for k, (_, t) in enumerate(c["steps"])]},
                           ensure_ascii=False)
        pro = '<a class="pro" href="/plans/">Try it free for a month</a>' if c.get("pro") else ""
        page = head(f"{c['seo']} – Next Stop", f"{c['title']}: " + " ".join(t for _, t in c["steps"]),
                    f"/how/{c['slug']}/", f'<script type="application/ld+json">{howto}</script>\n')
        current = "how"
        page += top(current) + f'<main id="main" class="shell manual">{toc(c["slug"])}<article class="chapter"><h1>{esc(c["title"])}</h1>{pro}<ol class="steps">{steps}</ol>{nav}</article></main>\n'
        page += foot([]) + "</body>\n</html>\n"
        write(f"/how/{c['slug']}/", page)


PLANS = [
    {"name": "Free", "price": "S$0", "note": "Always free", "items": [
        "Live bus arrival times, seats and bus type", "Your bus live on the map", "MRT and LRT train times",
        "Search places, stops and buses", "Favourites and folders", "EZ-Link and NETS FlashPay balance",
        "Widgets", "Apple Watch app"]},
    {"name": "Aura", "price": "S$9.98", "note": "One-time purchase", "lead": "Make it yours", "items": [
        "Map styles: Monochrome, Dithered and Muffin", "App icons", "App themes", "Live weather on the map",
        "Seasonal map decorations"]},
    {"name": "Pro", "price": "S$2.98", "per": "/month", "note": "or S$29.98 a year · first month free for new subscribers",
     "lead": "Everything in Aura, plus", "featured": True, "items": [
        "Turn-by-turn to your stop, with an alert before you arrive", "Arrival alerts, a few stops or minutes before your bus",
        "Track a whole stop on your Lock Screen", "Live Activity on the Lock Screen and in the Dynamic Island",
        "Train service alerts", "Siri shortcuts"]},
]


def plans_page():
    cards = []
    for plan in PLANS:
        lead = f'<p class="lead">{esc(plan["lead"])}</p>' if plan.get("lead") else ""
        per = f'<span>{esc(plan["per"])}</span>' if plan.get("per") else ""
        items = "".join(f"<li>{esc(i)}</li>" for i in plan["items"])
        cta = "Try Pro free" if plan.get("featured") else ("Get Aura" if plan["name"] == "Aura" else "Download free")
        cls = "plan featured" if plan.get("featured") else "plan"
        cards.append(f'<article class="{cls}"><h2>{esc(plan["name"])}</h2><p class="price">{esc(plan["price"])}{per}</p>'
                     f'<p class="note">{esc(plan["note"])}</p><a class="cta" href="{STORE}">{cta}</a>{lead}<ul>{items}</ul></article>')
    offers = json.dumps({"@context": "https://schema.org", "@type": "SoftwareApplication", "name": "Next Stop",
                         "applicationCategory": "TravelApplication", "operatingSystem": "iOS, iPadOS, watchOS",
                         "offers": [{"@type": "Offer", "name": "Free", "price": "0", "priceCurrency": "SGD"},
                                    {"@type": "Offer", "name": "Aura", "price": "9.98", "priceCurrency": "SGD"},
                                    {"@type": "Offer", "name": "Pro monthly", "price": "2.98", "priceCurrency": "SGD"},
                                    {"@type": "Offer", "name": "Pro yearly", "price": "29.98", "priceCurrency": "SGD"}]})
    page = head("Plans and pricing – Next Stop", "Next Stop is free. Aura is S$9.98 once for map styles, icons and weather. "
                "Pro is S$2.98 a month or S$29.98 a year for alerts, Live Activities and more, first month free.", "/plans/",
                f'<script type="application/ld+json">{offers}</script>\n')
    page += top("plans") + (f'<main id="main" class="shell plans-page"><h1>Plans</h1>'
                            f'<p class="intro">Next Stop is free. Add the extras you want.</p>'
                            f'<div class="plans">{"".join(cards)}</div>'
                            f'<p class="fine">Prices are for the Singapore App Store and may differ in other countries. '
                            f'Buy and manage plans in the app under Settings. Pro renews automatically; cancel anytime in your Apple Account settings.</p></main>\n')
    page += foot([]) + "</body>\n</html>\n"
    write("/plans/", page)


def clock(value):
    text = str(value or "").strip()
    if len(text) != 4 or not text.isdigit():
        return None
    hours, mins = int(text[:2]) % 24, int(text[2:])
    suffix = "am" if hours < 12 else "pm"
    return f"{(hours % 12) or 12}:{mins:02d}{suffix}"


def directory(snapshot):
    load = lambda name: json.loads((pathlib.Path(snapshot) / name).read_text())
    stops = {s["BusStopCode"]: s for s in load("BusStops.json")}
    services = load("BusServices.json")
    routes = load("BusRoutes.json")
    by_service = {}
    for r in routes:
        by_service.setdefault(r["ServiceNo"], {}).setdefault(r["Direction"], []).append(r)
    info = {}
    for s in services:
        info.setdefault(s["ServiceNo"], {})[s["Direction"]] = s
    ordered = {(no, d): sorted(rows, key=lambda r: (r["StopSequence"], r["Distance"] or 0))
               for no, dirs in by_service.items() for d, rows in dirs.items()}
    at_stop = {}
    for (no, d), seq in ordered.items():
        for r in seq[:-1]:
            at_stop.setdefault(r["BusStopCode"], {}).setdefault((no, d), r)
    ends_here = {}
    for (no, d), seq in ordered.items():
        code = seq[-1]["BusStopCode"]
        if (no, d) not in at_stop.get(code, {}):
            ends_here.setdefault(code, set()).add(no)

    def key(no):
        digits = "".join(ch for ch in no if ch.isdigit())
        return (int(digits) if digits else 0, no)

    names = sorted(by_service, key=key)
    name = lambda code: stops.get(code, {}).get("Description") or code

    def heading(no, d):
        seq = ordered[(no, d)]
        origin, dest = seq[0]["BusStopCode"], seq[-1]["BusStopCode"]
        if origin != dest:
            return f"To {name(dest)}", name(dest)
        loop = (info.get(no, {}).get(d, {}).get("LoopDesc") or "").strip()
        return f"Loop from {name(origin)}" + (f" via {loop}" if loop else ""), f"{name(origin)} (loop)"

    for no in names:
        dirs = by_service[no]
        sections = []
        first_dir = None
        for direction in sorted(dirs):
            seq = ordered[(no, direction)]
            if not seq:
                continue
            first_dir = first_dir or seq
            origin = name(seq[0]["BusStopCode"])
            title_text, dest = heading(no, direction)
            meta = info.get(no, {}).get(direction, {})
            freq = [(label, meta.get(field)) for label, field in (("Morning peak", "AM_Peak_Freq"), ("Morning off-peak", "AM_Offpeak_Freq"),
                                                                    ("Evening peak", "PM_Peak_Freq"), ("Evening off-peak", "PM_Offpeak_Freq"))]
            freq = [(label, value) for label, value in freq if value and value not in ("-", "0", "00-00")]
            first = seq[0]
            hours = [(label, clock(first.get(a)), clock(first.get(b))) for label, a, b in
                     (("Weekdays", "WD_FirstBus", "WD_LastBus"), ("Saturdays", "SAT_FirstBus", "SAT_LastBus"), ("Sundays & public holidays", "SUN_FirstBus", "SUN_LastBus"))]
            hours = [h for h in hours if h[1] and h[2]]
            rows = "".join(f"<tr><th>{label}</th><td>{a} – {b}</td></tr>" for label, a, b in hours)
            def span(v):
                parts = [str(int(x)) for x in v.split("-") if x.strip().isdigit()]
                return "–".join(dict.fromkeys(parts))
            freq_rows = "".join(f"<tr><th>{label}</th><td>every {span(v)} min</td></tr>" for label, v in freq if span(v))
            items = "".join(
                f'<li><a href="/stop/{r["BusStopCode"]}/">{esc(name(r["BusStopCode"]))}</a><small>{r["BusStopCode"]}'
                f'{" · " + format(r["Distance"], ".1f") + " km" if r.get("Distance") else ""}</small></li>' for r in seq)
            sections.append(f'<h2>{esc(title_text)}</h2><p class="meta">From {esc(origin)} · {len(seq)} stops</p>'
                            + (f"<table>{rows}{freq_rows}</table>" if rows or freq_rows else "") +
                            f'<h2 class="sr">Stops, {esc(title_text.lower())}</h2><ol class="stoplist" style="margin-top:18px">{items}</ol>')
        if not first_dir:
            continue
        operator = OPERATORS.get(first_dir[0]["Operator"], first_dir[0]["Operator"])
        ends = " ↔ ".join(dict.fromkeys(heading(no, d)[1] for d in sorted(dirs) if ordered[(no, d)]))
        title = f"Bus {no} route, stops and arrival times – Singapore"
        desc = f"Bus {no} ({operator}) to {ends}: every stop, first and last bus, how often it runs. Live arrivals in Next Stop."
        crumb = json.dumps({"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Bus services", "item": f"{SITE}/bus/"},
            {"@type": "ListItem", "position": 2, "name": f"Bus {no}", "item": f"{SITE}/bus/{no}/"}]})
        page = head(title, desc, f"/bus/{no}/", f'<script type="application/ld+json">{crumb}</script>\n')
        page += top() + (f'<main id="main" class="shell dir"><p class="meta" style="margin-top:18px"><a href="/bus/">Bus services</a></p>'
                         f'<h1>Bus {esc(no)}</h1><p class="meta">{esc(operator)} · to {esc(ends)}</p>'
                         f'<a class="cta" href="{STORE}">Live arrivals for bus {esc(no)} in Next Stop</a>{"".join(sections)}</main>\n')
        page += foot([]) + "</body>\n</html>\n"
        write(f"/bus/{no}/", page)

    chips = "".join(f'<li><a href="/bus/{esc(s)}/">{esc(s)}</a></li>' for s in names)
    page = head("All Singapore bus services – routes and stops", f"Every bus service in Singapore ({len(names)}): routes, stops, first and last bus.", "/bus/")
    page += top() + f'<main id="main" class="shell dir"><h1>Bus services</h1><p class="meta">{len(names)} services</p><ul class="chips">{chips}</ul></main>\n'
    page += foot([]) + "</body>\n</html>\n"
    write("/bus/", page)

    served = []
    for code, stop in stops.items():
        here = at_stop.get(code, {})
        ending = ends_here.get(code, set())
        if not here and not ending:
            continue
        served.append(code)
        rows = []
        for no, d in sorted(here, key=lambda k: (key(k[0]), k[1])):
            r = here[(no, d)]
            dest = heading(no, d)[1]
            wd = (clock(r.get("WD_FirstBus")), clock(r.get("WD_LastBus")))
            rows.append(f'<tr><td><a href="/bus/{esc(no)}/"><b>{esc(no)}</b></a></td><td>{esc(dest)}</td>'
                        f'<td>{wd[0] + " – " + wd[1] if wd[0] and wd[1] else ""}</td></tr>')
        for no in sorted(ending - {k[0] for k in here}, key=key):
            rows.append(f'<tr><td><a href="/bus/{esc(no)}/"><b>{esc(no)}</b></a></td><td>Ends here</td><td></td></tr>')
        numbers = list(dict.fromkeys([k[0] for k in sorted(here, key=lambda k: (key(k[0]), k[1]))] + sorted(ending, key=key)))
        title = f"{stop['Description']} ({code}) bus stop – bus arrival times"
        if len(title) > 65:
            title = f"{stop['Description']} ({code}) – bus arrival times"
        desc = f"Bus stop {code}, {stop['Description']} on {stop['RoadName']}: buses {', '.join(numbers)}. First and last bus. Live arrivals in Next Stop."
        place = json.dumps({"@context": "https://schema.org", "@type": "BusStop", "name": stop["Description"], "identifier": code,
                            "address": {"@type": "PostalAddress", "streetAddress": stop["RoadName"], "addressCountry": "SG"},
                            "geo": {"@type": "GeoCoordinates", "latitude": round(stop["Latitude"], 6), "longitude": round(stop["Longitude"], 6)}})
        page = head(title, desc, f"/stop/{code}/", f'<script type="application/ld+json">{place}</script>\n')
        page += top() + (f'<main id="main" class="shell dir"><h1>{esc(stop["Description"])}</h1>'
                         f'<p class="meta">Bus stop {code} · {esc(stop["RoadName"])}</p>'
                         f'<a class="cta" href="{STORE}">Live arrivals at this stop in Next Stop</a>'
                         f'<h2>Buses</h2><table><tr><th>Bus</th><th>To</th><th>Weekdays here</th></tr>{"".join(rows)}</table></main>\n')
        page += foot([]) + "</body>\n</html>\n"
        write(f"/stop/{code}/", page)
    return names, served


def sitemap(services, stop_codes):
    keep = []
    path = ROOT / "sitemap.xml"
    if path.exists():
        import re
        keep = [u for u in re.findall(r"<loc>([^<]+)</loc>", path.read_text())
                if "/how/" not in u and "/bus/" not in u and "/stop/" not in u and "/plans/" not in u]
    urls = keep or [f"{SITE}/"]
    urls += [f"{SITE}/plans/", f"{SITE}/how/"] + [f"{SITE}/how/{c['slug']}/" for c in CHAPTERS]
    if services:
        urls += [f"{SITE}/bus/"] + [f"{SITE}/bus/{s}/" for s in services] + [f"{SITE}/stop/{c}/" for c in stop_codes]
    body = "".join(f"<url><loc>{esc(u)}</loc></url>\n" for u in dict.fromkeys(urls))
    path.write_text(f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{body}</urlset>\n')


def main(argv):
    services, stop_codes = [], []
    if "--lta" in argv:
        services, stop_codes = directory(argv[argv.index("--lta") + 1])
    elif (ROOT / "bus/index.html").exists():
        import re
        services = re.findall(r'<a href="/bus/([^/"]+)/">', (ROOT / "bus/index.html").read_text())
        stop_codes = sorted(p.name for p in (ROOT / "stop").iterdir() if p.is_dir())
    home(services)
    manual_pages()
    plans_page()
    sitemap(services, stop_codes)
    print("pages", 2 + len(CHAPTERS), "services", len(services), "stops", len(stop_codes))


if __name__ == "__main__":
    main(sys.argv[1:])
