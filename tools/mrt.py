"""MRT and LRT pages: the map, every station with its first and last trains, and the last train table."""
import collections
import datetime
import html
import itertools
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


def leaves(data, pattern, kind):
    """Seconds from the start to the departure at every stop, from the exact ride and dwell of that train."""
    ride, dwell = (data[k][i] for k, i in zip(("rides", "dwells"), pattern["timings"][kind]))
    return [0, *itertools.accumulate(r + w for r, w in zip(ride, dwell))]


def signed(headsign):
    sign = headsign.replace("SengKang", "Sengkang").replace("Service A", "(Service A)").replace("Service B", "(Service B)")
    return f"{sign} loop" if sign in ("Clockwise", "Anticlockwise") else sign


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
    sides = {}
    for day, _, date in DAYS:
        weekday = datetime.date(date // 10000, date // 100 % 100, date % 100).weekday()
        active = {i for i, c in enumerate(data["calendar"])
                  if date in c["on"] or (c["days"][weekday] == "1" and c["start"] <= date <= c["end"] and date not in c["off"])}
        for trip in data["trips"]:
            if trip["service"] not in active:
                continue
            p = data["patterns"][trip["pattern"]]
            sign = signed(p["headsign"])
            side = sides.setdefault((p["line"], sign), p["dir"]) if lines[p["line"]]["kind"] == "lrt" else p["dir"]
            starts = list(itertools.accumulate(trip["starts"]))
            kinds = trip.get("timing") or [0] * len(starts)
            for kind in set(kinds):
                mine = [t for t, k in zip(starts, kinds) if k == kind]
                for stop, offset in zip(p["stops"][:-1], leaves(data, p, kind)):
                    row = index[stop]["times"][(p["line"], side, sign)].setdefault(day, [1e9, 0, 0])
                    row[0], row[1], row[2] = min(row[0], mine[0] + offset), max(row[1], mine[-1] + offset), row[2] + len(mine)
    runs = {}
    for p in data["patterns"]:
        sign = signed(p["headsign"])
        key = (p["line"], sides.get((p["line"], sign), p["dir"]), sign)
        names = [index[i]["name"] for i in p["stops"]]
        if len(names) > len(runs.get(key, ())):
            runs[key] = names
    legs = []
    for leg in data["legs"]:
        a, b = index[leg["a"]], index[leg["b"]]
        if a is not b:
            a["links"].add((leg["line"], b["name"]))
            b["links"].add((leg["line"], a["name"]))
        legs.append((leg["line"], decode(leg["path"])))
    return {"stations": by_name, "lines": lines, "legs": legs, "runs": runs, "generated": data["generated"]}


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


def span_cell(first, last, day):
    """One cell with the first and the last time, so a phone can stack them."""
    if not last:
        return f'<td role="cell" data-day="{day}">–</td>'
    return f'<td role="cell" data-day="{day}"><span>{first}</span> <b>{last}</b></td>'


def towards(sign, station=""):
    if station and sign.startswith(f"{station} (Service"):
        return f"on {sign[len(station) + 2:-1]}"
    if "oop" in sign:
        return f"on the {sign[0].lower() + sign[1:] if 'lockwise' in sign else sign}"
    return f"towards {sign}"


def spoken(items):
    items = list(items)
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def services(world, station, line):
    """What leaves a station on one line, per direction: the trains that go all the way, frequent ones that stop short, and the rest.

    A destination stops short when the main train of that direction passes through it. The main one carries the most
    trains on a weekday, the same rule as in the table of last trains."""
    rows, quiet = [], []
    for d, (main, days) in main_signs(station, line).items():
        route, count = world["runs"][(line, d, main)], days["wd"][2]
        rows.append({"sign": main, "days": days, "short": False, "key": (line, d, main)})
        for (l, d2, sign), other in station["times"].items():
            if l != line or d2 != d or sign == main:
                continue
            end = world["runs"][(line, d, sign)][-1]
            short = end in route and ("lockwise" in main or end != route[-1])
            row = {"sign": sign, "days": other, "short": short, "key": (line, d, sign)}
            if "wd" in other and other["wd"][2] >= count * .25:
                rows.append(row)
            elif "wd" in other:
                quiet.append((row, days))
    return rows, quiet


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
    late = f'<p class="late" data-until="2027-01-02">{esc(LATE["text"])}</p>' if int(datetime.date.today().strftime("%Y%m%d")) <= LATE["until"] else ""
    return (f'{late}<p class="fine">Planned times from the timetable published by the Land Transport Authority, for an ordinary week from {FROM}. '
            'Trains can run later on the eve of some public holidays. Check the platform screens for changes on the day.</p>')


def station_page(world, s, stops):
    L = world["lines"]
    tables, firsts, lasts = [], [], []
    for line in s["lines"]:
        rows, quiet = services(world, s, line)
        body = ""
        for r in rows:
            days = r["days"]
            firsts.append((days["wd"][0], r["sign"]))
            if not r["short"]:
                lasts.append((days["wd"][1], r["sign"], r))
            label = f'<small>ends at {esc(r["sign"])}</small>' if r["short"] else ""
            body += f'<tr role="row"><th role="rowheader">{esc(r["sign"])}{label}</th>' + "".join(
                span_cell(clock(days[k][0]), clock(days[k][1]), short) if k in days else span_cell(None, None, short) for k, short in zip(("wd", "sat", "sun"), ("Mon–Fri", "Sat", "Sun"))) + "</tr>"
        later = sorted((r["days"]["wd"][1], r["sign"]) for r, main in quiet if r["days"]["wd"][1] > main["wd"][1])
        early = sorted((r["days"]["wd"][0], r["sign"]) for r, main in quiet if r["days"]["wd"][0] < main["wd"][0])
        firsts += early
        more = ""
        if later:
            more += "Later weekday trains that stop short: " + ", ".join(f"{clock(t)} to {n}" for t, n in later) + ". "
        if early:
            more += "Earlier: " + ", ".join(f"{clock(t)}, ends at {n}" for t, n in early) + "."
        color = L[line]["color"]
        tables.append(f'<h2><span class="dot" style="--line:#{color}"></span>{esc(L[line]["name"])}, first and last train</h2><table class="days" role="table"><thead role="rowgroup"><tr role="row"><th role="columnheader">Towards</th>'
                      + "".join(f'<th role="columnheader">{label}</th>' for _, label, _ in DAYS) + f'</tr></thead><tbody role="rowgroup">{body}</tbody></table>' + (f'<p class="fine">{esc(more.strip())}</p>' if more else ""))
    kind = s["kind"]
    names = " and the ".join([", the ".join(L[l]["name"] for l in s["lines"][:-1]), L[s["lines"][-1]]["name"]] if len(s["lines"]) > 1 else [L[s["lines"][0]]["name"]])
    lasts.sort(key=lambda v: v[0])
    named = {r["key"] for _, _, r in lasts}
    for line in s["lines"]:
        for d, (main, days) in main_signs(s, line).items():
            if (line, d, main) not in named:
                raise SystemExit(f"{s['name']}: the last train to {main} is missing from the first sentence")
            route = world["runs"][(line, d, main)]
            for key in named:
                end = world["runs"][key][-1]
                if key[:2] == (line, d) and key[2] != main and end in route and end != route[-1]:
                    raise SystemExit(f"{s['name']}: the train to {key[2]} stops short and must not be named as a last train")
    light = [v for v in lasts if L[v[2]["key"][0]]["kind"] == "lrt"] if kind == "MRT/LRT" else []
    shown = [v for v in lasts if v not in light]
    codes = ", ".join(s["codes"])
    parts = [f"{clock(t)} {towards(n, s['name'])}" for t, n, _ in shown]
    lead = f'The last {"train leaves" if len(shown) == 1 else "trains leave"} {s["name"]} {"MRT" if light else kind} on weekdays at {spoken(parts)}. '
    if light:
        ends = list(dict.fromkeys(clock(t) for t, _, _ in light))
        lead += f'The last {L[light[0][2]["key"][0]]["name"]} trains leave ' + (f"between {ends[0]} and {ends[-1]}. " if len(ends) > 1 else f"at {ends[0]}. ")
    first = min(firsts)
    lead += f'The first train is at {clock(first[0])} {towards(first[1], s["name"])}. {s["name"]} ({codes}) is on the {names}.'
    around = []
    for stop in stops.values():
        points = s["exits"].items() or [("", s["at"])]
        code, gap = min(((c, metres(stop["at"], at)) for c, at in points), key=lambda v: v[1])
        if gap <= 350:
            around.append((gap, code, stop))
    around.sort(key=lambda v: v[0])
    rows = "".join(f'<tr><td><a href="/stop/{b["code"]}/"><b>{esc(b["name"])}</b></a><small>{b["code"]}</small></td><td>{f"Exit {c}, " if c else ""}{near(g)}</td>'
                   f'<td class="svc">{" ".join(f"<a href=/bus/{n}/>{n}</a>" for n in b["services"])}</td></tr>' for g, c, b in around[:14])
    buses = f'<h2>Bus stops near {esc(s["name"])} {kind}</h2><table class="plain"><thead><tr><th>Stop</th><th>Nearest exit</th><th>Buses</th></tr></thead><tbody>{rows}</tbody></table>' if rows else ""
    nexts = "".join(f'<li><a href="/mrt/{world["stations"][n]["slug"]}/"><span class="dot" style="--line:#{L[l]["color"]}"></span>{esc(n)}</a></li>' for l, n in sorted(s["links"]))
    place = ld({"@context": "https://schema.org", "@type": "TrainStation" if kind == "LRT" else "SubwayStation", "name": f'{s["name"]} {kind} station', "identifier": s["codes"],
                "url": f'{SITE}/mrt/{s["slug"]}/', "address": {"@type": "PostalAddress", "addressLocality": "Singapore", "addressCountry": "SG"},
                "geo": {"@type": "GeoCoordinates", "latitude": s["at"][0], "longitude": s["at"][1]}})
    title = f'{s["name"]} {kind} ({"/".join(s["codes"])}): First and Last Train, Exits'
    if len(title) > 60:
        title = f'{s["name"]} {kind}: First and Last Train, Exits'
    page = head(title, lead, f'/mrt/{s["slug"]}/',
                place + breadcrumb(("MRT map", "/mrt/"), (s["name"], f'/mrt/{s["slug"]}/')))
    page += top("mrt") + (f'<main id="main" class="shell dir"><nav class="crumbs" aria-label="Breadcrumb"><a href="/mrt/">MRT map</a></nav><h1>{esc(s["name"])} {kind} station, first and last train</h1>'
                          f'<p class="codes">{badges(world, s)}</p><p class="lead">{esc(lead)}</p><a class="cta" href="{STORE}">Next trains at {esc(s["name"])} in the app</a>'
                          f'{"".join(tables)}{note()}{buses}<h2>Next stations on the line</h2><ul class="chips">{nexts}</ul></main>\n')
    write(f'/mrt/{s["slug"]}/', page + foot())


def build(world, stops):
    S, L = world["stations"], world["lines"]
    on = {l: sorted((s for s in S.values() if l in s["lines"]), key=lambda s: number(code_on(s, l))) for l in L}
    for s in S.values():
        station_page(world, s, stops)
    lists = "".join(f'<section><h2><span class="dot" style="--line:#{L[l]["color"]}"></span>{esc(L[l]["name"])}</h2><ol class="chips">'
                    + "".join(f'<li><a href="/mrt/{s["slug"]}/"><small>{code_on(s, l)}</small> {esc(s["name"])}</a></li>' for s in on[l]) + "</ol></section>" for l in L)
    page = head("Singapore MRT Map with All Lines and Stations",
                f"Map of Singapore's MRT and LRT with all {len(S)} stations. Tap a station for its first and last trains, exits and the bus stops nearby.", "/mrt/",
                breadcrumb(("MRT map", "/mrt/")))
    page += top("mrt") + (f'<main id="main" class="shell dir wide"><h1>Singapore MRT map</h1><p class="lead">This map shows all {len(S)} MRT and LRT stations in Singapore. '
                          'Tap a station for its first and last trains, exits and bus stops.</p><p class="more"><a href="/mrt/last-train/">Last MRT train times</a></p>'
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
            for d, name in main.items():
                way = towards(name)
                if d not in signs:
                    cells += f'<td role="cell" class="none">–</td>' * 3
                    continue
                sign, days = signs[d]
                other = f"<small>to {esc(sign)}</small>" if sign != name else ""
                cells += (f'<td role="cell" data-day="{esc(way[0].upper() + way[1:])}">{clock(days["wd"][0])}</td><td role="cell" data-day="Last, Mon–Fri"><b>{clock(days["wd"][1])}</b>{other}</td>'
                          f'<td role="cell" data-day="Last, Sun">{clock(days["sun"][1]) if "sun" in days else "–"}</td>')
            rows.append(f'<tr role="row"><th role="rowheader"><a href="/mrt/{s["slug"]}/">{esc(s["name"])}</a></th>{cells}</tr>')
        jumps.append(f'<li><a href="#{l.lower()}"><span class="dot" style="--line:#{L[l]["color"]}"></span>{esc(L[l]["name"])}</a></li>')
        parts.append(f'<section id="{l.lower()}"><h2><span class="dot" style="--line:#{L[l]["color"]}"></span>{esc(L[l]["name"])}, first and last train</h2><table class="lasts" role="table"><thead role="rowgroup"><tr role="row"><th role="columnheader" rowspan="2">Station</th>'
                     + "".join(f'<th colspan="3" scope="colgroup">{"" if "oop" in m or "Service" in m else "To "}{esc(m)}</th>' for m in main.values()) + '</tr><tr role="row">'
                     + '<th role="columnheader">First</th><th role="columnheader">Last, Mon–Fri</th><th role="columnheader">Last, Sun</th>' * len(main) + f'</tr></thead><tbody role="rowgroup">{"".join(rows)}</tbody></table></section>')
    city = S["City Hall"]
    example = ", ".join(f"{clock(days['wd'][1])} towards {sign}" for l in ("NSL", "EWL") for sign, days in main_signs(city, l).values())
    last_line = f"From City Hall on weekdays, the last MRT trains leave at {example}. Every station and direction has its own time, listed below."
    first_line = "Most lines start between 5am and 6am from the end stations on weekdays, and a little later on Sundays and public holidays."
    page = head("Last MRT Train Times in Singapore, Every Station", f"{last_line} Also the first trains.", "/mrt/last-train/",
                breadcrumb(("MRT map", "/mrt/"), ("Last MRT train times", "/mrt/last-train/")))
    page += top("mrt") + (f'<main id="main" class="shell dir wide"><nav class="crumbs" aria-label="Breadcrumb"><a href="/mrt/">MRT map</a></nav><h1>Last MRT train times</h1><p class="lead">{esc(last_line)}</p>'
                          f'<h2 class="q">First MRT trains</h2><p class="lead">{esc(first_line)}</p><a class="cta" href="{STORE}">Get the trip planner with last train times</a>{note()}'
                          f'<ul class="chips jump">{"".join(jumps)}</ul>{"".join(parts)}<p class="fine">The times are for the last train that runs all the way. A few later trains may end earlier: see the station\'s page.</p></main>\n')
    write("/mrt/last-train/", page + foot())
