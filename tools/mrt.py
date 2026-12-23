"""MRT and LRT pages: the map, every station with its first and last trains, and the last train table."""
import collections
import datetime
import html
import json
import math
import pathlib
import re

from shell import SITE, STORE, breadcrumb, esc, find_box, foot, head, ld, top, write

LINE_OF = {"NS": "NSL", "EW": "EWL", "CG": "EWL", "NE": "NEL", "CC": "CCL", "CE": "CCL", "DT": "DTL", "TE": "TEL",
           "BP": "BPL", "SW": "SKL", "SE": "SKL", "STC": "SKL", "PW": "PGL", "PE": "PGL", "PTC": "PGL"}
DAYS = (("wd", "Mondays to Fridays", 20270104), ("sat", "Saturdays", 20270109), ("sun", "Sundays and public holidays", 20270110))
FROM = "26 December 2026"
LATE = {"until": 20270101, "text": "On New Year's Eve, 31 December 2026, trains run about two hours later than usual, except on the Changi Airport branch and the Bukit Panjang LRT."}


def metres(a, b):
    dx = math.radians(b[1] - a[1]) * math.cos(math.radians((a[0] + b[0]) / 2))
    return 6371000 * math.hypot(math.radians(b[0] - a[0]), dx)


def near(value):
    return f"{round(value / 10) * 10 or 10} m" if value < 995 else f"{value / 1000:.1f} km"


def clock(seconds):
    minutes = int(seconds // 60)
    h, m = minutes // 60 % 24, minutes % 60
    return f"{h % 12 or 12}:{m:02d}{'am' if h < 12 else 'pm'}"


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def decode(text):
    out, lat, lon, i = [], 0, 0, 0
    while i < len(text):
        for axis in (0, 1):
            shift = result = 0
            while True:
                b = ord(text[i]) - 63
                i += 1
                result |= (b & 31) << shift
                shift += 5
                if b < 32:
                    break
            delta = ~(result >> 1) if result & 1 else result >> 1
            if axis:
                lon += delta
            else:
                lat += delta
        out.append((lat / 1e5, lon / 1e5))
    return out


def load(path):
    data = json.loads(pathlib.Path(path).read_text())
    by_name, index = {}, []
    for s in data["stations"]:
        one = by_name.setdefault(s["name"], {"name": s["name"], "slug": slug(s["name"]), "codes": [], "exits": {}, "at": (s["lat"], s["lon"]),
                                             "times": collections.defaultdict(dict), "links": set()})
        one["codes"] += [c for c in s["codes"] if c not in one["codes"]]
        for e in s["exits"]:
            one["exits"].setdefault(e["code"], (e["lat"], e["lon"]))
        index.append(one)
    lines = {l["code"]: l for l in data["lines"]}
    for one in by_name.values():
        one["lines"] = list(dict.fromkeys(LINE_OF[letters(c)] for c in one["codes"]))
        one["kind"] = "MRT/LRT" if len({lines[l]["kind"] for l in one["lines"]}) > 1 else lines[one["lines"][0]]["kind"].upper()
    for day, _, date in DAYS:
        weekday = datetime.date(date // 10000, date // 100 % 100, date % 100).weekday()
        active = {i for i, c in enumerate(data["calendar"])
                  if date in c["on"] or (c["days"][weekday] == "1" and c["start"] <= date <= c["end"] and date not in c["off"])}
        for trip in data["trips"]:
            if trip["service"] not in active:
                continue
            p = data["patterns"][trip["pattern"]]
            starts, now = [], 0
            for d in trip["starts"]:
                now += d
                starts.append(now)
            sign = p["headsign"].replace("SengKang", "Sengkang")
            if sign in ("Clockwise", "Anticlockwise"):
                sign = f"{sign} loop"
            sign = sign.replace("Service A", "(Service A)").replace("Service B", "(Service B)")
            for stop, offset in list(zip(p["stops"], p["offsets"]))[:-1]:
                row = index[stop]["times"][(p["line"], p["dir"], sign)].setdefault(day, [1e9, 0, 0])
                row[0], row[1], row[2] = min(row[0], starts[0] + offset), max(row[1], starts[-1] + offset), row[2] + len(starts)
    legs = []
    for leg in data["legs"]:
        a, b = index[leg["a"]], index[leg["b"]]
        if a is not b:
            a["links"].add((leg["line"], b["name"]))
            b["links"].add((leg["line"], a["name"]))
        legs.append((leg["line"], decode(leg["path"])))
    return {"stations": by_name, "lines": lines, "legs": legs, "generated": data["generated"]}


PREFIXES = ("NS", "EW", "CG", "NE", "CC", "CE", "DT", "TE", "BP", "STC", "SE", "SW", "PTC", "PE", "PW")


def letters(code):
    return re.match(r"[A-Z]+", code)[0]


def number(code):
    digits = re.search(r"\d+", code)
    return (PREFIXES.index(letters(code)), int(digits[0]) if digits else 0)


def code_on(station, line):
    return min((c for c in station["codes"] if LINE_OF[letters(c)] == line), key=number)


def badges(world, station):
    return "".join(f'<span class="code" style="--line:#{world["lines"][LINE_OF[letters(c)]]["color"]}">{c}</span>' for c in station["codes"])


def main_signs(station, line):
    """For each direction, the headsign most trains carry here and its times."""
    best = {}
    for (l, d, sign), days in station["times"].items():
        if l == line and "wd" in days and days["wd"][2] > best.get(d, (0,))[0]:
            best[d] = (days["wd"][2], sign, days)
    return {d: v[1:] for d, v in sorted(best.items())}


def svg_map(world):
    S, L = world["stations"], world["lines"]
    lat0, lon0, lat1, lon1 = 1.2550, 103.6250, 1.4650, 104.0050
    width = 2400
    k = width / (lon1 - lon0)
    point = lambda at: ((at[1] - lon0) * k, (lat1 - at[0]) * k)
    height = round((lat1 - lat0) * k)
    tracks = []
    for line, path in world["legs"]:
        pts, last = [], None
        for at in path:
            q = tuple(round(v, 1) for v in point(at))
            if last is None or math.dist(q, last) > 3 or at is path[-1]:
                pts.append(q)
                last = q
        tracks.append(f'<path stroke="#{L[line]["color"]}" d="M' + "L".join(f"{x} {y}" for x, y in pts) + '"/>')
    order = sorted(S.values(), key=lambda s: (-len(s["lines"]), all(L[l]["kind"] == "lrt" for l in s["lines"]), len(s["links"]) != 1, s["name"]))

    def names(size, big_size, reach):
        marks = [(x - reach, y - reach, x + reach, y + reach) for x, y in (point(s["at"]) for s in order)]
        taken, out = [], []
        for s, mine in zip(order, marks):
            x, y = point(s["at"])
            big = len(s["lines"]) > 1
            fs = big_size if big else size
            w, h = len(s["name"]) * fs * .54, fs
            r = reach + fs * .3
            for ax, dx, dy in (("start", r, fs * .35), ("end", -r, fs * .35), ("middle", 0, -r), ("middle", 0, r + fs * .75), ("start", r * .7, -r * .7), ("end", -r * .7, -r * .7), ("start", r * .7, r + fs * .4), ("end", -r * .7, r + fs * .4)):
                left = x + dx - (0 if ax == "start" else w if ax == "end" else w / 2)
                box = (left, y + dy - h * .8, left + w, y + dy + h * .25)
                if box[0] < 0 or box[2] > width or any(box[0] < b[2] and b[0] < box[2] and box[1] < b[3] and b[1] < box[3] for b in (*taken, *(m for m in marks if m is not mine))):
                    continue
                taken.append(box)
                out.append(f'<text x="{x + dx:.0f}" y="{y + dy:.0f}" text-anchor="{ax}"{" class=b" if big else ""}>{esc(s["name"])}</text>')
                break
        return "".join(out)

    dots = []
    for s in order:
        x, y = point(s["at"])
        big = len(s["lines"]) > 1
        dots.append(f'<a href="/mrt/{s["slug"]}/"><title>{esc(s["name"])} ({" ".join(s["codes"])})</title><circle cx="{x:.0f}" cy="{y:.0f}" r="{9 if big else 6}" stroke="{"var(--ink)" if big else "#" + L[s["lines"][0]]["color"]}"/></a>')
    return (f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="Map of Singapore\'s MRT and LRT lines where they really run"><g class="tracks">{"".join(tracks)}</g>'
            f'<g class="far">{names(22, 26, 9)}</g><g class="near">{names(10.5, 12.5, 6)}</g><g class="dots">{"".join(dots)}</g></svg>')


def note():
    late = f"<p class=late>{esc(LATE['text'])}</p>" if int(datetime.date.today().strftime("%Y%m%d")) <= LATE["until"] else ""
    return (f'{late}<p class="fine">Planned times from the timetable published by the Land Transport Authority, for an ordinary week from {FROM}. '
            'Trains can run later on the eve of some public holidays. Check the platform screens for changes on the day.</p>')


def station_page(world, s, stops):
    L = world["lines"]
    tables, firsts, lasts = [], [], []
    for line in s["lines"]:
        rows = []
        for (l, d, sign), days in sorted(s["times"].items(), key=lambda kv: (kv[0][1], -kv[1].get("wd", [0, 0, 0])[2], kv[0][2])):
            if l != line or not days:
                continue
            most = max((v[2] for (l2, d2, _), dd in s["times"].items() if l2 == line and d2 == d for k, v in dd.items() if k == "wd"), default=0)
            few = days.get("wd", [0, 0, 0])[2] < max(8, most * .1)
            cells = "".join(f"<td>{clock(days[k][0])}</td><td>{clock(days[k][1])}</td>" if k in days and not few else
                            (f'<td class="skip-cell">–</td><td>{clock(days[k][1])}</td>' if k in days else "<td>–</td><td>–</td>") for k, _, _ in DAYS)
            if "wd" in days:
                if not few:
                    firsts.append((days["wd"][0], sign))
                lasts.append((days["wd"][1], sign))
            rows.append(f'<tr><th scope="row">{esc(sign)}{"<small>a few trains only</small>" if few else ""}</th>{cells}</tr>')
        color = L[line]["color"]
        tables.append(f'<h2><span class="dot" style="--line:#{color}"></span>{esc(L[line]["name"])}</h2><div class="scroll"><table><thead><tr><th rowspan="2">Towards</th>'
                      + "".join(f'<th colspan="2" scope="colgroup">{label}</th>' for _, label, _ in DAYS) + "</tr><tr>" + '<th scope="col">First</th><th scope="col">Last</th>' * 3
                      + f'</tr></thead><tbody>{"".join(rows)}</tbody></table></div>')
    kind = s["kind"]
    names = " and the ".join([", the ".join(L[l]["name"] for l in s["lines"][:-1]), L[s["lines"][-1]]["name"]] if len(s["lines"]) > 1 else [L[s["lines"][0]]["name"]])
    lead = f'{s["name"]} {kind} station ({", ".join(s["codes"])}) is on the {names}.'
    where = lambda sign: f"on the {sign}" if "oop" in sign or "Service" in sign else f"towards {sign}"
    if firsts:
        f, l = min(firsts), max(lasts)
        lead += f" On weekdays the first train leaves at {clock(f[0])} {where(f[1])}, and the last at {clock(l[0])} {where(l[1])}."
    around = []
    for stop in stops.values():
        points = s["exits"].items() or [("", s["at"])]
        code, gap = min(((c, metres(stop["at"], at)) for c, at in points), key=lambda v: v[1])
        if gap <= 350:
            around.append((gap, code, stop))
    around.sort(key=lambda v: v[0])
    rows = "".join(f'<tr><td><a href="/stop/{b["code"]}/"><b>{esc(b["name"])}</b></a><small>{b["code"]}</small></td><td>{f"Exit {c}, " if c else ""}{near(g)}</td>'
                   f'<td class="svc">{" ".join(f"<a href=/bus/{n}/>{n}</a>" for n in b["services"])}</td></tr>' for g, c, b in around[:14])
    buses = f'<h2>Bus stops near {esc(s["name"])}</h2><table class="plain"><thead><tr><th>Stop</th><th>Nearest exit</th><th>Buses</th></tr></thead><tbody>{rows}</tbody></table>' if rows else ""
    nexts = "".join(f'<li><a href="/mrt/{world["stations"][n]["slug"]}/"><span class="dot" style="--line:#{L[l]["color"]}"></span>{esc(n)}</a></li>' for l, n in sorted(s["links"]))
    place = ld({"@context": "https://schema.org", "@type": "TrainStation" if kind == "LRT" else "SubwayStation", "name": f'{s["name"]} {kind} station', "identifier": s["codes"],
                "url": f'{SITE}/mrt/{s["slug"]}/', "address": {"@type": "PostalAddress", "addressLocality": "Singapore", "addressCountry": "SG"},
                "geo": {"@type": "GeoCoordinates", "latitude": s["at"][0], "longitude": s["at"][1]}})
    title = f'{s["name"]} {kind} ({"/".join(s["codes"])}): first and last train, exits, buses'
    if len(title) > 60:
        title = f'{s["name"]} {kind}: first and last train, exits, buses'
    page = head(title, f'{lead} Exits, bus stops near each exit and the next stations.', f'/mrt/{s["slug"]}/',
                place + breadcrumb(("MRT map", "/mrt/"), (s["name"], f'/mrt/{s["slug"]}/')))
    page += top("mrt") + (f'<main id="main" class="shell dir"><nav class="crumbs" aria-label="Breadcrumb"><a href="/mrt/">MRT map</a></nav><h1>{esc(s["name"])} {kind} station</h1>'
                          f'<p class="codes">{badges(world, s)}</p><p class="lead">{esc(lead)}</p><a class="cta" href="{STORE}">Next trains here, in the app</a>'
                          f'{"".join(tables)}{note()}{buses}<h2>Next stations</h2><ul class="chips">{nexts}</ul></main>\n')
    write(f'/mrt/{s["slug"]}/', page + foot())


def build(world, stops):
    S, L = world["stations"], world["lines"]
    on = {l: sorted((s for s in S.values() if l in s["lines"]), key=lambda s: number(code_on(s, l))) for l in L}
    for s in S.values():
        station_page(world, s, stops)
    lists = "".join(f'<section><h2><span class="dot" style="--line:#{L[l]["color"]}"></span>{esc(L[l]["name"])}</h2><ol class="chips">'
                    + "".join(f'<li><a href="/mrt/{s["slug"]}/"><small>{code_on(s, l)}</small> {esc(s["name"])}</a></li>' for s in on[l]) + "</ol></section>" for l in L)
    page = head("Singapore MRT Map: Every Line and Station, First and Last Trains",
                f"Map of Singapore's MRT and LRT with all {len(S)} stations. Tap a station for its first and last trains, exits and the bus stops nearby.", "/mrt/",
                breadcrumb(("MRT map", "/mrt/")))
    page += top("mrt") + (f'<main id="main" class="shell dir wide"><h1>Singapore MRT map</h1><p class="lead">All {len(S)} MRT and LRT stations, drawn where the lines really run. '
                          'Tap a station for its first and last trains, its exits and the bus stops beside them.</p><p class="more"><a href="/mrt/last-train/">Last train times</a></p>'
                          f'{find_box()}<div class="map-box"><div class="mrt-map" tabindex="0" role="region" aria-label="MRT map">{svg_map(world)}</div><button type="button" class="zoom" data-in="Zoom in" data-out="Zoom out">Zoom in</button></div><p class="fine">Contains information from the URA rail line layer and LTA train data, made available under the Singapore Open Data Licence. For the official diagram, see the Land Transport Authority.</p>'
                          f'<div class="lines">{lists}</div></main>\n')
    write("/mrt/", page + foot())

    parts, jumps = [], []
    for l in L:
        heads = collections.Counter()
        for s in on[l]:
            for d, (sign, _) in main_signs(s, l).items():
                heads[(d, sign)] += 1
        main = {d: max((n, sign) for (d2, sign), n in heads.items() if d2 == d)[1] for d in sorted({d for d, _ in heads})}
        rows = []
        for s in on[l]:
            signs = main_signs(s, l)
            cells = ""
            for d in main:
                if d not in signs:
                    cells += "<td>–</td>" * 3
                    continue
                sign, days = signs[d]
                other = f"<small>to {esc(sign)}</small>" if sign != main[d] else ""
                cells += f'<td>{clock(days["wd"][0])}</td><td><b>{clock(days["wd"][1])}</b>{other}</td><td>{clock(days["sun"][1]) if "sun" in days else "–"}</td>'
            rows.append(f'<tr><th scope="row"><a href="/mrt/{s["slug"]}/">{esc(s["name"])}</a></th>{cells}</tr>')
        jumps.append(f'<li><a href="#{l.lower()}"><span class="dot" style="--line:#{L[l]["color"]}"></span>{esc(L[l]["name"])}</a></li>')
        parts.append(f'<section id="{l.lower()}"><h2><span class="dot" style="--line:#{L[l]["color"]}"></span>{esc(L[l]["name"])}</h2><div class="scroll"><table><thead><tr><th rowspan="2">Station</th>'
                     + "".join(f'<th colspan="3" scope="colgroup">{"" if "oop" in m or "Service" in m else "To "}{esc(m)}</th>' for m in main.values()) + "</tr><tr>"
                     + '<th scope="col">First</th><th scope="col">Last, Mon–Fri</th><th scope="col">Last, Sun</th>' * len(main) + f'</tr></thead><tbody>{"".join(rows)}</tbody></table></div></section>')
    city = S["City Hall"]
    example = ", ".join(f"{clock(days['wd'][1])} towards {sign}" for l in ("NSL", "EWL") for sign, days in main_signs(city, l).values())
    questions = [("When is the last MRT train in Singapore?", f"It depends on the station and the direction. From City Hall on weekdays, the last trains that go all the way leave at {example}."),
                 ("When is the first MRT train?", "On most lines the first trains leave the end stations between 5am and 6am on weekdays, and a little later on Sundays and public holidays. The table lists the first train at each station.")]
    faq = ld({"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in questions]})
    page = head("Last MRT Train Times: First and Last Train, Every Station", "First and last MRT and LRT trains at every Singapore station, line by line, for weekdays and Sundays.", "/mrt/last-train/",
                faq + breadcrumb(("MRT map", "/mrt/"), ("Last train", "/mrt/last-train/")))
    page += top("mrt") + (f'<main id="main" class="shell dir wide"><nav class="crumbs" aria-label="Breadcrumb"><a href="/mrt/">MRT map</a></nav><h1>First and last MRT trains</h1>'
                          + "".join(f'<h2 class="q">{esc(q)}</h2><p class="lead">{esc(a)}</p>' for q, a in questions)
                          + f'<p class="lead">In Next Stop, the trip planner warns you when the last bus or train home is close.</p><a class="cta" href="{STORE}">Get Next Stop free</a>{note()}'
                          f'<ul class="chips jump">{"".join(jumps)}</ul>{"".join(parts)}<p class="fine">The times are for the last train that runs all the way. A few later trains may end earlier: see the station\'s page.</p></main>\n')
    write("/mrt/last-train/", page + foot())
