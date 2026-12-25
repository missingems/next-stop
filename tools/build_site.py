#!/usr/bin/env python3
"""Build the site: home and plans in four languages, the manual, the bus stop, bus service and MRT pages.

    python3 tools/build_site.py                                        everything but the lookup pages
    python3 tools/build_site.py --lta <snapshot> --trains <trains.json>  everything
    python3 tools/build_site.py --first route                          home with the other first section

<snapshot> is a folder with LTA DataMall's BusStops.json, BusServices.json and BusRoutes.json (SGBusTime's
Tools/TransitData/snapshot), <trains.json> is SGBusTime's SGBusTime/Train/trains.json. Nothing is fetched.
Texts for the translated pages are in i18n/site.json.
"""
import datetime
import hashlib
import json
import re
import sys

import directory
import mrt
from chapters import CHAPTERS
from shell import ART, CUT,  LANGS, ROOT, SITE, STORE, T, badge, breadcrumb, esc, find_box, foot, fresh, have, head, pair, ld, pic, play_soon, prefix, shorter, top, write

DEVICE_NOTE = "iOS, iPadOS, watchOS"
# The App Store event page of the New Year fireworks. Empty: no link. Shown from the event's publish day to 1 January.
EVENT_LINK = "https://apps.apple.com/sg/app/id1487419506?eventid=6844622050"
EVENT_DAYS = ("2026-12-27", "2027-01-02")
FIREWORKS = ("New Year fireworks", "跨年烟花", "Bunga api Tahun Baharu", "புத்தாண்டு வாணவேடிக்கை")
PRICES = [("Free", "0"), ("Aura", "9.98"), ("Pro monthly", "2.98"), ("Pro yearly", "29.98")]


def app_ld():
    return ld({
        "@context": "https://schema.org", "@type": "SoftwareApplication", "@id": f"{SITE}/#app",
        "name": "Next Stop", "alternateName": "Next Stop: SG Bus & MRT Timing",
        "description": T("description", "en"), "url": f"{SITE}/", "image": f"{SITE}/images/site/share.jpg",
        "installUrl": STORE, "downloadUrl": STORE, "applicationCategory": "TravelApplication", "operatingSystem": DEVICE_NOTE,
        "publisher": {"@type": "Organization", "name": "Next Stop", "url": f"{SITE}/", "logo": f"{SITE}/icon.png", "sameAs": ["https://x.com/nsjunxiu"]},
        "areaServed": {"@type": "Country", "name": "Singapore"},
        "offers": [{"@type": "Offer", "name": n, "price": p, "priceCurrency": "SGD"} for n, p in PRICES]})


def alternates(path):
    pairs = [("en", ""), ("zh-Hans", "/zh"), ("ms", "/ms"), ("ta", "/ta"), ("x-default", "")]
    return "".join(f'<link rel="alternate" hreflang="{h}" href="{SITE}{p}{path}">\n' for h, p in pairs)


def words(lang):
    t = lambda key: esc(T(key, lang))
    return (f'<h1>{t("h1")}</h1><p class="lede">{t("lede")}</p>{find_box(lang, quick=False)}'
            f'<div class="get">{badge(lang)}{play_soon(lang)}<span class="on">{t("free_on")}</span></div>')


def first_app(lang):
    """The page opens like the app: the street edge to edge, the words and the stop search in the tray."""
    sets = lambda name, theme, ext: ", ".join(f"{ART}/{name}-{theme}-{w}.{ext} {w}w" for w in have(f"{name}-{theme}", (780, 972, 1440, 2064)))
    dark, upright = "(prefers-color-scheme: dark)", "(max-width: 860px)"
    sources = "".join(f'<source type="image/avif" media="{m}" srcset="{sets(name, theme, "avif")}" sizes="100vw">' for m, name, theme in (
        (f"{upright} and {dark}", "scene-phone", "dark"), (upright, "scene-phone", "light"), (dark, "scene", "dark"), ("all", "scene", "light")))
    scene = (f'<picture class="scene">{sources}<img src="{ART}/scene-light-1440.webp" width="1440" height="900" alt="{esc(T("alt_scene", lang))}" fetchpriority="high" decoding="async"></picture>')
    drives = "".join(f' data-{shape}-{theme}="{ART}/{name}-{theme}.mp4"' for shape, name in (("wide", "drive"), ("phone", "drive-phone")) for theme in ("light", "dark"))
    drive = (f'<video muted loop playsinline preload="none" aria-hidden="true" tabindex="-1"{drives} hidden></video>'
             f'<button type="button" class="still" data-play="{esc(T("fire_play", lang))}" data-pause="{esc(T("fire_pause", lang))}" hidden></button>')
    return f'<section class="hero app"><div class="street">{scene}{drive}</div><div class="tray">{words(lang)}</div></section>'


def first_route(lang):
    """Second choice: one very large phone, and its route runs on across the page."""
    phone = pic("phone-ride", T("alt_ride", lang), (360, 720), "(max-width: 860px) 84vw, 560px", theme=True, eager=True)
    ribbon = ('<svg class="ribbon" viewBox="0 0 1440 260" preserveAspectRatio="xMaxYMid slice" fill="none" aria-hidden="true"><path id="way" d="M1500 150C1240 60 1010 40 760 90S260 250-60 120"/>'
              '<use href="#way" class="edge"/><use href="#way" class="road"/><use href="#way" class="marks"/></svg>')
    return f'<section class="hero route">{ribbon}<div class="shell"><div>{words(lang)}</div>{phone}</div></section>'


FIRST = {"app": first_app, "route": first_route}


# A short way from the home page to the lookup pages: trunk services, interchange stations, stops with many services.
LOOK_BUS = ("2", "7", "10", "14", "36", "51", "65", "67", "75", "80", "143", "154", "167", "170", "190", "196", "197", "858", "961", "972")
LOOK_MRT = ("Orchard", "Bugis", "City Hall", "Dhoby Ghaut", "Raffles Place", "Marina Bay", "HarbourFront", "Jurong East", "Woodlands", "Serangoon", "Paya Lebar", "Tampines", "Changi Airport", "Outram Park")
LOOK_STOPS = ("09023", "09047", "08057", "03111", "04121", "02049", "46009", "59009", "75009", "84009", "22009", "95129")


def look_up(lang):
    t = lambda key: esc(T(key, lang))
    index = json.loads((ROOT / "data/find.json").read_text())
    stops = {code: name for code, name, _ in index["s"]}
    slugs = {name: slug for slug, name, _ in index["m"]}
    buses = {row[0] for row in index["b"]}
    column = lambda title, items, more: f'<div><h3>{title}</h3><ul class="chips">{items}</ul><p class="more">{more}</p></div>'
    bus = "".join(f'<li><a href="/bus/{n}/">{t("find_bus")} {n}</a></li>' for n in LOOK_BUS if n in buses)
    rail = "".join(f'<li><a href="/mrt/{slugs[n]}/">{esc(n)}{" MRT" if lang == "en" else ""}</a></li>' for n in LOOK_MRT)
    stop = "".join(f'<li><a href="/stop/{c}/"><small>{c}</small>{esc(stops[c])}</a></li>' for c in LOOK_STOPS if c in stops)
    return (f'<section class="look" id="look-up"><div class="shell"><h2>{t("look_h")}</h2><div class="look-cols">'
            + column(t("look_bus"), bus, f'<a href="/bus/">{t("find_all")}</a>')
            + column(t("look_mrt"), rail, f'<a href="/mrt/">{t("find_map")}</a><a href="{"/zh" if lang == "zh" else ""}/mrt/last-train/">{t("find_last")}</a>')
            + column(t("foot_stops"), stop, f'<a href="/stop/">{t("look_stops")}</a>') + "</div></div></section>")


def answers(lang):
    """The home questions, with the last trains from City Hall filled in from the timetable."""
    city = json.loads((ROOT / "tools/facts.json").read_text())["city"]

    def say(seconds):
        h, m = int(seconds) // 3600 % 24, int(seconds) // 60 % 60
        return {"en": f"{h % 12 or 12}:{m:02d}{'am' if h < 12 else 'pm'}", "zh": f"{h:02d}:{m:02d}", "ms": f"{h:02d}:{m:02d}", "ta": f"இரவு {h % 12 or 12}:{m:02d}"}[lang]

    names = {"en": 1, "ms": 1, "zh": 2, "ta": 3}[lang]
    join = {"en": " and ", "ms": " dan ", "zh": "和", "ta": ", "}[lang]
    way = {"en": "{t} to {n}", "ms": "{t} ke {n}", "zh": "{t} 往{n}", "ta": "{n} {t}"}[lang]
    trains = {"zh": "，"}.get(lang, ", ").join(way.format(t=say(row[0]), n=join.join(row[names])) for row in city)
    return [(q, a.replace("{from}", say(city[0][0])).replace("{until}", say(city[-1][0])).replace("{trains}", trains)) for q, a in T("faq", lang)]


def home(lang, first="app"):
    t = lambda key: esc(T(key, lang))
    base = prefix(lang)

    def phone(key, alt="", lazy=True, sizes="(max-width: 700px) 62vw, 320px", cls="", eager=False):
        return pic(f"phone-{key}", alt, (360, 720), sizes, lazy=lazy, theme=True, cls=cls, eager=eager)

    alt = lambda key: T(f"alt_{key}{'_new' if fresh(f'phone-{key}') else ''}", lang)
    ways = "".join(
        f'<li><div class="crop">{(pic("phone-plan", alt("plan"), (360, 720), "(max-width: 700px) 80vw, 330px") if key == "plan" else phone(key, alt(key), sizes="(max-width: 700px) 80vw, 330px"))}</div><h3>{t(f"plan_{n}h")}</h3><p>{t(f"plan_{n}p")}</p></li>'
        for n, key in ((1, "plan"), (2, "walk"), (3, "ride")))
    # One moment of one trip, four times: in the app, on the Lock Screen, as the opened alert and on the Watch.
    device = lambda inside: f'<div class="device">{inside}<img class="rim" src="{ART}/phone-rim.webp" width="675" height="1380" alt="" loading="lazy" decoding="async"></div>'
    locked = lambda name, key: device(f'<div class="wall"><span class="time" aria-hidden="true">10:11</span>{pic(name, T(key, lang), (360, 720), "(max-width: 860px) 62vw, 270px")}</div>')
    faces = "".join(f'<li><div class="face">{shown}</div><h3>{t(f"way_{n}h")}</h3><p>{t(f"way_{n}p")}</p></li>' for n, shown in (
        (1, pic("phone-next" if have("phone-next-dark") else "phone-next-light", T("alt_way_1", lang), (360, 720), "(max-width: 860px) 70vw, 300px")), (2, locked("live-next", "alt_way_2")),
        (3, locked("alert-map", "alt_way_3")), (4, pic("watch-next", T("alt_way_4", lang), (220, 440), "(max-width: 860px) 52vw, 220px"))))
    slices = "".join(
        f'<li>{pic("style-" + s, T("style_alt", lang).replace("{style}", T("s_" + s, lang)), (304, 303, 206, 205, 200, 608), "(max-width: 700px) 33vw, 190px", theme=True)}<b>{t("s_" + s)}</b></li>'
        for s in ("classic", "watercolour", "dreamland", "monochrome", "dithered", "muffin"))
    faq = "".join(f"<details><summary>{esc(q)}</summary><p>{esc(a)}</p></details>" for q, a in answers(lang))
    faq_ld = ld({"@context": "https://schema.org", "@type": "FAQPage", "inLanguage": T("lang", lang), "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in answers(lang)]})
    site_ld = ld({"@context": "https://schema.org", "@type": "WebSite", "name": "Next Stop", "alternateName": ["Next Stop SG", "nextstopsg"], "url": f"{SITE}/"})
    old = ('<script>if (/[?&](stop|area|style)=/.test(location.search)) location.replace("/demo.html" + location.search + location.hash);</script>\n'
           if lang == "en" else "")
    page = head(T("title", lang), T("description", lang), f"{base}/",
                old + alternates("/") + app_ld() + faq_ld + (site_ld if lang == "en" else ""), lang=lang)
    page += top(lang=lang)
    last = pic("last-train", T("last_alt", lang), (480, 718, 960), "(max-width: 700px) 92vw, 480px") if fresh("last-train") else ""
    # Until the show the fireworks come right after the first section, afterwards further down.
    # From 2 January there is nothing left to watch, so the section goes.
    today = datetime.date.today()
    soon, over = today < datetime.date(2027, 1, 1), today >= datetime.date(2027, 1, 2)
    event = f'<a href="{esc(EVENT_LINK)}" data-from="{EVENT_DAYS[0]}" data-until="{EVENT_DAYS[1]}" hidden>{t("fire_event")}</a>' if EVENT_LINK else ""
    square = "".join(f'<source type="image/{e}" media="(max-width: 700px)" srcset="{ART}/fireworks-small-400.{e} 400w, {ART}/fireworks-small-800.{e} 800w" sizes="100vw" width="800" height="800">' for e in ("avif", "webp"))
    fire_still = pic("fireworks", T("fire_alt", lang), (720, 1280), "(max-width: 1400px) 100vw, 1290px").replace("<picture>", "<picture>" + square, 1)
    fire = f"""<section class="fire night" id="fireworks" data-until="2027-01-02"><div class="shell"><h2>{t("fire_h")}</h2><p class="lede" data-until="2027-01-01">{t("fire_p")}</p><p class="lede" data-from="2027-01-01" hidden>{t("fire_after")}</p><p class="more">{event}<a href="/mrt/last-train/new-years-eve/">{t("fire_last")}</a></p></div>
<div class="show">{fire_still}<video muted loop playsinline preload="none" width="1280" height="854" aria-hidden="true" tabindex="-1" data-src="/images/v340/fireworks.mp4" data-small="/images/v340/fireworks-small.mp4"></video>
<button type="button" class="play" data-play="{t("fire_play")}" data-pause="{t("fire_pause")}">{t("fire_play")}</button></div></section>""" if not over else ""
    page += f"""<main id="main" class="home">
{FIRST[first](lang)}
{fire if soon else ""}

<section class="ways" id="planner"><div class="shell"><h2>{t("plan_h")}</h2><p class="lede">{t("plan_p")}</p>
<ul>{ways}</ul></div></section>

<section class="last{'' if last else ' plain-last'}"><div class="shell"><div><h2>{t("last_h")}</h2><p class="lede">{t("last_p")}</p><p class="more"><a href="{"/zh" if lang == "zh" else ""}/mrt/last-train/">{t("last_a")}</a></p></div>
{last}</div></section>

<section class="live night" id="live"><div class="shell"><h2>{t("live_h")}</h2><p class="lede">{t("live_p")}</p></div>
<ul class="faces">{faces}</ul>
<div class="shell"><p class="more"><a href="/how/alight-alert/">{t("live_a")}</a><a href="{base}/plans/">{t("try_pro")}</a></p></div></section>

<section class="styles" id="styles"><div class="shell"><h2>{t("style_h")}</h2><p class="lede">{t("style_p")}</p>
<ul class="slices">{slices}</ul>
<ul class="pair"><li>{pic("watercolour-quay", T("new_w", lang), (560, 1118, 1120), "(max-width: 700px) 92vw, 550px", theme=False)}<p>{t("new_w")}</p></li>
<li>{pic("dreamland-bay", T("new_d", lang), (560, 1135, 1120), "(max-width: 700px) 92vw, 550px", theme=False)}<p>{t("new_d")}</p></li></ul></div></section>

{"" if soon else fire}

<section class="trains" id="trains"><div class="shell"><div><h2>{t("train_h")}</h2><p class="lede">{t("train_p")}</p>
<p class="more"><a href="/mrt/">{t("find_map")}</a><a href="/mrt/last-train/">{t("find_last")}</a></p></div>
<div class="two">{phone("trains", T("alt_trains", lang), sizes="(max-width: 700px) 44vw, 290px")}{phone("station", "", sizes="(max-width: 700px) 44vw, 290px")}</div></div></section>

{look_up(lang)}

<section class="more-section"><div class="shell"><h2>{t("more_h")}</h2>
<ul class="bento">
<li class="tall"><h3>{t("off_h")}</h3><p>{t("off_p")}</p><div class="sheet">{pic("sheet-offline", "", (330, 660), "330px")}</div></li>
<li class="tall"><h3>{t("fav_h")}</h3><p>{t("fav_p")}</p><div class="sheet">{pic("sheet-saved", "", (330, 634, 660), "330px")}</div></li>
<li class="tall"><h3>{t("watch_h")}</h3><p>{t("watch_p")}</p><div class="peek watch"><img src="/images/screens/watch/02-bus-200.webp" srcset="/images/screens/watch/02-bus-200.webp 1x, /images/screens/watch/02-bus-400.webp 2x" width="200" height="314" alt="" loading="lazy" decoding="async"></div></li>
</ul>
<ul class="also"><li><h3>{t("direct_h")}</h3><p>{t("direct_p")}</p></li><li><h3>{t("card_h")}</h3><p>{t("card_p")}</p></li></ul><p class="more"><a href="/how/">{t("guides")}</a></p></div></section>

<section class="plans-strip"><div class="shell"><h2>{t("plans_h")}</h2>
<ul><li><b>{t("p_free")}</b><span class="price">S$0</span><span>{t("p_free_n")}</span></li>
<li><b>Aura</b><span class="price">S$9.98</span><span>{t("p_aura_n")}</span></li>
<li><b>Pro</b><span class="price">S$2.98<small>{t("p_month")}</small></span><span>{t("p_pro_n")}</span></li></ul>
<p class="more"><a href="{base}/plans/">{t("plans_a")}</a></p></div></section>

<section class="faq" id="faq"><div class="shell"><h2>{t("faq_h")}</h2><div>{faq}</div></div></section>
</main>
"""
    write(f"{base}/", page + foot(lang))


def plans_page(lang):
    t = lambda key: esc(T(key, lang))
    base = prefix(lang)
    rows = [("free", t("p_free"), "S$0", "", t("p_free_n"), "", t("p_free_c")),
            ("aura", "Aura", "S$9.98", "", t("p_aura_n"), t("p_aura_lead"), t("p_aura_c")),
            ("pro", "Pro", "S$2.98", t("p_month"), t("p_pro_n"), t("p_pro_lead"), t("p_pro_c"))]
    cards = []
    for key, name, price, per, note, lead, cta in rows:
        items = "".join(f'<li data-until="2027-01-02">{esc(i)}</li>' if i in FIREWORKS else f"<li>{esc(i)}</li>" for i in T(f"p_{key}_i", lang))
        cards.append(f'<article class="plan {key}"><h2>{name}</h2><p class="price">{price}{f"<span>{per}</span>" if per else ""}</p>'
                     f'<p class="note">{note}</p><a class="cta" href="{STORE}">{cta}</a>{f"<p class=lead>{lead}</p>" if lead else ""}<ul>{items}</ul></article>')
    page = head(T("plans_title", lang), T("plans_desc", lang), f"{base}/plans/", alternates("/plans/") + app_ld(), lang=lang)
    page += top("plans", lang) + (f'<main id="main" class="shell plans-page"><h1>{t("plans_h1")}</h1><p class="intro">{t("plans_intro")}</p>'
                                  f'<div class="plans">{"".join(cards)}</div><p class="fine">{t("plans_fine")}</p></main>\n')
    write(f"{base}/plans/", page + foot(lang))


def manual_picture(name, alt, watch, width):
    if watch:
        return (f'<picture><img src="/images/screens/watch/{name}-200.webp" srcset="/images/screens/watch/{name}-200.webp 1x, /images/screens/watch/{name}-400.webp 2x" '
                f'width="200" height="314" alt="{esc(alt)}" loading="lazy" decoding="async"></picture>')
    a = lambda theme: f"/images/manual/{theme}/{name}-240.webp 1x, /images/manual/{theme}/{name}-480.webp 2x"
    return (f'<picture><source srcset="{a("dark")}" media="(prefers-color-scheme: dark)"><img src="/images/manual/light/{name}-240.webp" srcset="{a("light")}" '
            f'width="{width}" height="{round(width * 3000 / 1470)}" alt="{esc(alt)}" loading="lazy" decoding="async"></picture>')


def manual_pages():
    def toc(current):
        items = "".join(f'<li><a href="/how/{c["slug"]}/"{" aria-current=page" if c["slug"] == current else ""}>{esc(c["title"])}</a></li>' for c in CHAPTERS)
        return f'<nav class="toc" aria-label="Chapters"><ol>{items}</ol></nav>'

    def thumb(slug):
        a = lambda theme: f"/images/manual/thumb/{slug}-{theme}-88.avif 88w, /images/manual/thumb/{slug}-{theme}-132.avif 132w"
        return (f'<picture><source type="image/avif" media="(prefers-color-scheme: dark)" srcset="{a("dark")}" sizes="56px"><source type="image/avif" srcset="{a("light")}" sizes="56px">'
                f'<img src="/images/manual/thumb/{slug}-light-88.webp" width="56" height="56" alt="" loading="lazy" decoding="async"></picture>')

    index = "".join(f'<li><a href="/how/{c["slug"]}/">{thumb(c["slug"])}{esc(c["title"])}</a></li>' for c in CHAPTERS)
    page = head("How to Use Next Stop, the Singapore Bus and MRT App",
                "Short guides with pictures: check bus arrival times, plan a trip by bus and MRT, set an alight alert, see MRT times and check your card balance.", "/how/")
    page += top("how") + f'<main id="main" class="shell manual">{toc("")}<div class="chapter"><h1>How to use Next Stop</h1><p class="intro">Short guides for bus times, trips, alerts, MRT times and the map, with a picture for every step.</p><ul class="flows">{index}</ul></div></main>\n'
    write("/how/", page + foot())
    for i, c in enumerate(CHAPTERS):
        steps = "".join(f"<li>{manual_picture(n, text, c.get('watch'), 240)}<p>{esc(text)}</p></li>" for n, text in c["steps"])
        there = [(n, text) for n, text in c.get("gallery", []) if (ROOT / f"images/manual/light/{n}-240.webp").exists()]
        gallery = ('<ul class="steps gallery">' + "".join(f"<li>{manual_picture(n, f'The map in {text}', False, 240)}<p>{esc(text)}</p></li>" for n, text in there) + "</ul>") if there else ""
        prev = CHAPTERS[i - 1] if i else None
        nxt = CHAPTERS[i + 1] if i + 1 < len(CHAPTERS) else None
        nav = '<nav class="nextprev" aria-label="Chapter">' + (
            f'<a href="/how/{prev["slug"]}/">Previous<b>{esc(prev["title"])}</b></a>' if prev else "<span></span>") + (
            f'<a class="end" href="/how/{nxt["slug"]}/">Next<b>{esc(nxt["title"])}</b></a>' if nxt else "<span></span>") + "</nav>"
        pro = '<a class="pro" href="/plans/">Try it free for a month</a>' if c.get("pro") else ""
        page = head(f"{c['seo']} – Next Stop", shorter(c["intro"] + " " + " ".join(text for _, text in c["steps"]), c["intro"] + " A short guide with a picture for every step."), f"/how/{c['slug']}/",
                    breadcrumb(("Guides", "/how/"), (c["title"], f"/how/{c['slug']}/")))
        page += top("how") + f'<main id="main" class="shell manual">{toc(c["slug"])}<article class="chapter"><h1>{esc(c["title"])}</h1><p class="intro">{esc(c["intro"])}</p>{pro}<ol class="steps">{steps}</ol>{gallery}{nav}</article></main>\n'
        write(f"/how/{c['slug']}/", page + foot())


PLANNER_FAQ = [
    ("How do I get from one place to another by bus and MRT?",
     "In Next Stop, tap Plan a trip and type the place, address, stop or station. Each way is listed from door to door: the walk to the stop or station, the bus or train to take, where to change, where to alight, the fare and the arrival time."),
    ("Can I choose fewer changes or less walking?",
     "Yes. Sort by Fastest, Fewest Changes, Least Walking or Direct. Leave now, leave at a set time or arrive by a set time. You can also add stops along the way."),
    ("Does it tell me which MRT entrance and exit to use?",
     "Yes. Each train leg names the entrance to walk to and the exit to leave by, with the direction of the train and how often it runs."),
    ("What happens if I miss the bus or go the wrong way?",
     "Next Stop notices, finds a new way from where you are and carries on. It does this again whenever you need it, until you arrive. Free for everyone."),
    ("Does it know about the last bus and the last train?",
     "Yes. Late at night the trip card shows when the last bus or train leaves. First and last trains for every station are also on this site."),
    ("Is the trip planner free?",
     "Yes, for everyone and with no limit, including the step-by-step guidance. Pro adds alight alerts and your trip on the Lock Screen."),
]


def planner_page():
    faq = "".join(f"<details open><summary>{esc(q)}</summary><p>{esc(a)}</p></details>" for q, a in PLANNER_FAQ)
    faq_ld = ld({"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in PLANNER_FAQ]})
    steps = "".join(f"<li>{manual_picture(n, text, False, 240)}<p>{esc(text)}</p></li>"
                    for n, text in next(c for c in CHAPTERS if c["slug"] == "plan-a-trip")["steps"])
    pad = ('<h2>Trip planner on iPad</h2><p class="intro">On iPad, the card stands beside the map.</p>' + pic("ipad-ride", "On bus 7 to Bugis on iPad, with the card beside the map", (740, 1480), "(max-width: 1160px) 92vw, 1120px", cls="pad")) if fresh("ipad-ride") else ""
    page = head("Singapore Trip Planner by Bus, MRT and LRT – Next Stop",
                "Plan a trip in Singapore by bus, MRT and LRT from door to door, with the walk, the MRT entrance, the fare, the arrival time and the last train. Free.",
                "/trip-planner/", pair("/trip-planner/") + faq_ld + breadcrumb(("Trip planner", "/trip-planner/")))
    page += top() + f"""<main id="main" class="shell planner-page"><h1>Singapore trip planner for bus and MRT</h1>
<p class="intro">Next Stop plans a trip in Singapore by bus, MRT and LRT from door to door. It shows the walk, the fare and the arrival time, then guides you step by step. It is free.</p>
<a class="cta" href="{STORE}">Get Next Stop free</a>
<h2>How to plan a trip</h2><ol class="steps">{steps}</ol>{pad}
<section class="faq"><h2>Common questions</h2><div>{faq}</div></section>
<h2>Bus routes, stops and MRT stations</h2><p class="intro">See all <a href="/bus/">Singapore bus routes</a>, find a <a href="/stop/">bus stop</a>, open the <a href="/mrt/">Singapore MRT map</a> or check the <a href="/mrt/last-train/">last MRT train times</a>.</p></main>
"""
    write("/trip-planner/", page + foot())


PLANNER_ZH = [
    ("怎么搭巴士和地铁去一个地方？", "在 Next Stop 里轻点“规划行程”，输入地点、地址、车站或地铁站。每种走法都从门口列到目的地：步行、搭哪辆巴士或列车、在哪里换乘和下车、车资和到达时间。"),
    ("可以选择少换乘或少步行吗？", "可以。按最快、少换乘、少步行或直达排列。可以现在出发、指定出发时间或指定到达时间，也可以在途中加站点。"),
    ("会告诉我走哪个地铁出入口吗？", "会。每一段地铁都写明从哪个出入口进站、从哪个出口出站、列车方向和班次间隔。"),
    ("错过巴士或走错方向怎么办？", "Next Stop 会发现，并从你所在的位置找出新的走法继续带你走，需要几次就找几次，直到你到达。人人免费。"),
    ("会提醒末班巴士和末班车吗？", "会。夜深时，行程卡片会显示末班巴士或列车几点开出。"),
    ("行程规划免费吗？", "免费，人人可用，不限次数，包括逐步指引。Pro 另加下车提醒和锁定屏幕上的行程。"),
]
STEPS_ZH = {"30-search": "轻点“规划行程”，输入目的地。", "31-plan": "比较各种走法，点“出发”。", "32-walk": "步行到卡片上的出入口。", "33-ride": "乘车，倒数还剩几站。", "34-steps": "向上滑，查看每一步。"}


def planner_page_zh():
    faq = "".join(f"<details open><summary>{esc(q)}</summary><p>{esc(a)}</p></details>" for q, a in PLANNER_ZH)
    faq_ld = ld({"@context": "https://schema.org", "@type": "FAQPage", "inLanguage": "zh-Hans", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in PLANNER_ZH]})
    steps = "".join(f"<li>{manual_picture(n, text, False, 240)}<p>{esc(text)}</p></li>" for n, text in STEPS_ZH.items())
    page = head("新加坡行程规划：巴士、地铁和轻轨 – Next Stop", "免费规划新加坡巴士、地铁和轻轨行程，从门口到目的地：步行、出入口、车资、到达时间和末班车，并一步一步带你走。", "/zh/trip-planner/", pair("/trip-planner/") + faq_ld, lang="zh")
    page += top(lang="zh") + f"""<main id="main" class="shell planner-page"><h1>新加坡巴士和地铁行程规划</h1>
<p class="intro">Next Stop 规划从门口到目的地的巴士、地铁和轻轨行程，显示步行、车资和到达时间，再一步一步带你走。免费使用。</p>
<a class="cta" href="{STORE}">免费下载 Next Stop</a>
<h2>怎么规划行程</h2><ol class="steps">{steps}</ol>
<section class="faq"><h2>常见问题</h2><div>{faq}</div></section>
<h2>巴士路线、车站和地铁</h2><p class="intro">查看<a href="/zh/mrt/last-train/">地铁末班车时间</a>、<a href="/bus/" hreflang="en">所有巴士路线（英文）</a>、<a href="/stop/" hreflang="en">巴士站（英文）</a>和<a href="/mrt/" hreflang="en">新加坡地铁图（英文）</a>。</p></main>
"""
    write("/zh/trip-planner/", page + foot("zh"))


SUPPORT = [
    ("Why are no buses showing?", "Next Stop uses live data from the Land Transport Authority. Arrival times disappear when a service has ended for the day, and few buses run late at night. Without a connection, each service shows how often it runs instead. Outside Singapore, move the map to Singapore to see stops."),
    ("Why did my bus time jump?", "Arrival times are estimates that LTA updates as the bus moves. Traffic, a long stop or a bus joining the route can change them."),
    ("What do Aura and Pro add?", "Aura is a one-time purchase for map styles, live weather, the festive theme and app icons. Pro is a subscription with everything in Aura plus alight alerts, arrival alerts, Live Activities, train service alerts and Siri Shortcuts. Planning a trip and being guided along it are free."),
    ("How do I cancel or restore?", "Manage or cancel Pro in Settings › Apple Account › Subscriptions. To restore on a new device, open Settings in Next Stop, open the Pro page and tap Restore Purchases."),
    ("Why do I get no alerts?", "Check that notifications are on for Next Stop in the iPhone's Settings, and that a Focus or silent mode is not holding them back. Alight alerts also need location access while you ride."),
]


def support_page():
    rows = "".join(f"<details><summary>{esc(q)}</summary><p>{esc(a)}</p></details>" for q, a in SUPPORT)
    page = head("Next Stop Support: Missing Buses, Alerts, Aura and Pro", "Help with Next Stop, the Singapore bus and MRT app: missing buses, alerts, Aura and Pro, restoring a purchase, and how to report a problem.", "/support/")
    page += top("support") + f"""<main id="main" class="shell planner-page"><h1>Next Stop support</h1>
<p class="intro">Answers to common questions are below. To report a problem, <a href="https://github.com/missingems/next-stop/issues/new">open an issue</a> with the bus stop number and the bus.</p>
<section class="faq"><h2>Common questions</h2><div>{rows}</div></section>
<p class="intro"><a href="/how/">How to use Next Stop</a> · <a href="/privacy.html">Privacy policy</a> · <a href="https://www.apple.com/legal/internet-services/itunes/dev/stdeula/">Terms of use</a></p></main>
"""
    write("/support/", page + foot())


def blog_pages():
    posts = json.loads((ROOT / "tools/text/blog.json").read_text())
    day = lambda d: datetime.date.fromisoformat(d).strftime("%-d %B %Y")
    for post in posts:
        path = f"/blog/{post['slug']}/"
        article = ld({"@context": "https://schema.org", "@type": "Article", "headline": post["h1"], "description": post["description"], "datePublished": post["date"],
                      "dateModified": post.get("updated", post["date"]), "mainEntityOfPage": SITE + path, "image": f"{SITE}/images/site/share.jpg",
                      "author": {"@type": "Organization", "name": "Next Stop", "url": f"{SITE}/"}, "publisher": {"@type": "Organization", "name": "Next Stop", "url": f"{SITE}/"}})
        more = "".join(f'<li><a href="/blog/{o["slug"]}/">{esc(o["h1"])}</a></li>' for o in posts if o is not post)
        page = head(post["title"], post["description"], path, article + breadcrumb(("Guides", "/blog/"), (post["h1"], path)))
        page += top() + (f'<main id="main" class="shell post"><nav class="crumbs" aria-label="Breadcrumb"><a href="/blog/">Guides</a></nav><h1>{esc(post["h1"])}</h1>'
                         f'<p class="fine"><time datetime="{post.get("updated", post["date"])}">Updated {day(post.get("updated", post["date"]))}</time></p>'
                         f'{(ROOT / "tools/text" / (post["slug"] + ".txt")).read_text()}<h2>More guides</h2><ul>{more}</ul></main>\n')
        write(path, page + foot())
    items = "".join(f'<li><a href="/blog/{p["slug"]}/"><b>{esc(p["h1"])}</b><span>{esc(p["description"])}</span></a></li>' for p in posts)
    page = head("Guides to Singapore Bus and MRT Times – Next Stop", "How Singapore bus arrival times work, MRT and LRT times, bus alerts, Siri, widgets and Apple Watch.", "/blog/", breadcrumb(("Guides", "/blog/")))
    page += top() + f'<main id="main" class="shell post"><h1>Guides to Singapore bus and MRT times</h1><ul class="nearby posts">{items}</ul></main>\n'
    write("/blog/", page + foot())


def privacy_page():
    page = head("Privacy Policy – Next Stop", "How Next Stop handles your location, search, alerts, crash reports and purchases. No ads.", "/privacy.html")
    page += top() + f'<main id="main" class="shell post"><h1>Privacy policy</h1><p class="fine">Updated 25 December 2026</p>{(ROOT / "tools/text/privacy.txt").read_text()}</main>\n'
    write("/privacy.html", page + foot())


def missing_page():
    page = head("Page not found – Next Stop", "This page does not exist. Look up a bus stop, a bus service or an MRT station instead.", "/404.html",
                '<meta name="robots" content="noindex">\n')
    page += top() + f'<main id="main" class="shell planner-page missing"><h1>Page not found</h1><p class="intro">Search for a bus stop, a bus or an MRT station instead.</p>{find_box("en")}</main>\n'
    write("/404.html", page + foot())


def sitemaps(groups):
    """lastmod is the day the text of a page changed, kept in tools/pages.json, not the day of the build."""
    kept = ROOT / "tools/pages.json"
    seen, today, now = json.loads(kept.read_text()) if kept.exists() else {}, datetime.date.today().isoformat(), {}
    for urls in groups.values():
        for u in urls:
            file = ROOT / u.lstrip("/") / "index.html" if u.endswith("/") else ROOT / u.lstrip("/")
            text = re.search(r"<main.*?</main>", file.read_text(), re.S)[0]
            mark = hashlib.sha1(re.sub(r"<[^>]+>", " ", text).encode()).hexdigest()[:10]
            now[u] = seen[u] if u in seen and seen[u][0] == mark else [mark, today]
    kept.write_text("{\n" + ",\n".join(f"{json.dumps(u)}:{json.dumps(v)}" for u, v in sorted(now.items())) + "\n}\n")
    for name, urls in groups.items():
        body = "".join(f"<url><loc>{esc(SITE + u)}</loc><lastmod>{now[u][1]}</lastmod></url>\n" for u in urls)
        (ROOT / f"sitemap-{name}.xml").write_text(f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{body}</urlset>\n')
    body = "".join(f"<sitemap><loc>{SITE}/sitemap-{n}.xml</loc></sitemap>\n" for n in groups)
    (ROOT / "sitemap.xml").write_text(f'<?xml version="1.0" encoding="UTF-8"?>\n<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{body}</sitemapindex>\n')


def main(argv):
    option = lambda name: argv[argv.index(name) + 1] if name in argv else None
    if option("--lta"):
        stations = mrt.load(option("--trains"))
        stops = directory.build(option("--lta"), stations)
        mrt.build(stations, stops)
    for lang in LANGS:
        home(lang, option("--first") or "app")
        plans_page(lang)
    manual_pages()
    planner_page()
    planner_page_zh()
    support_page()
    blog_pages()
    privacy_page()
    missing_page()
    inside = lambda folder: sorted(f"/{folder}/{p.parent.name}/" for p in (ROOT / folder).glob("*/index.html"))
    blog = ["/blog/"] + inside("blog")
    pages = [f"{prefix(lang)}{path}" for path in ("/", "/plans/") for lang in LANGS]
    pages += ["/trip-planner/", "/zh/trip-planner/", "/how/"] + [f"/how/{c['slug']}/" for c in CHAPTERS] + blog + ["/support/", "/privacy.html"]
    sitemaps({"pages": pages, "mrt": ["/mrt/"] + inside("mrt") + ["/mrt/last-train/new-years-eve/", "/zh/mrt/last-train/"], "bus": ["/bus/"] + inside("bus"), "stops": ["/stop/"] + inside("stop")})
    print("descriptions cut:", len(CUT), CUT[:5])
    print({"pages": len(pages), "bus": len(inside("bus")), "stops": len(inside("stop")), "mrt": len(inside("mrt"))})


if __name__ == "__main__":
    main(sys.argv[1:])
