"""MRT and LRT pages: the map, every station with its first and last trains, and the last train table."""
import collections
import datetime
import html
import itertools
import json
import math
import pathlib
import re

from shell import ROOT, SITE, STORE, app_card, breadcrumb, esc, pair, find_box, foot, head, ld, shorter, top, write

LINE_OF = {"NS": "NSL", "EW": "EWL", "CG": "EWL", "NE": "NEL", "CC": "CCL", "CE": "CCL", "DT": "DTL", "TE": "TEL",
           "BP": "BPL", "SW": "SKL", "SE": "SKL", "STC": "SKL", "PW": "PGL", "PE": "PGL", "PTC": "PGL"}
DAYS = (("wd", "Mondays to Fridays", 20270104), ("sat", "Saturdays", 20270109), ("sun", "Sundays and public holidays", 20270110))
FROM = "26 December 2026"
EVE = ("eve", 20261231)
ROUND = "Loop by Petir and Senja"
NOTICES = (("SMRT", "https://www.smrt.com.sg/news-publications/newsroom/service-announcements/last-bus-train-timings-extension-for-christmas-eve-and-new-year%E2%80%99s-eve-2026/"),
           ("SBS Transit", "https://www.sbstransit.com.sg/news/changes-in-operational-hours-for-train-and-selected-bus-services-on-christmas-eve-and-new-years-eve-1"))
NAMES = {"NSL": "North-South Line", "EWL": "East-West Line", "TEL": "Thomson-East Coast Line"}
# Darker than the line itself, so the white code on it can be read.
PLATE = {"EWL": "12843C", "BPL": "5F7261", "SKL": "5F7261", "PGL": "5F7261"}
WORDS = ("no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine")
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


def bukit_panjang(names):
    """The Bukit Panjang LRT runs from Choa Chu Kang to Bukit Panjang, round a loop and back, and its last trains end at Bukit Panjang.

    For someone on a platform there are two ways, whatever the service is called: out to Bukit Panjang, or home to Choa Chu Kang.
    Gives, for each departure of one train, the ways it counts for as (side, name)."""
    at = [i for i, n in enumerate(names) if n == "Bukit Panjang"]
    # A train that starts in the middle passes Bukit Panjang once, on its way home.
    out, back = at if len(at) == 2 else (-1, at[0]) if names[-1] == "Choa Chu Kang" else (at[0], len(names))
    home = names[-1] == "Choa Chu Kang"
    ways = []
    for i in range(len(names) - 1):
        if i == out:
            ways.append([(0, ROUND)])
        elif i < out:
            ways.append([(0, "Bukit Panjang")])
        elif i < back:
            ways.append([(0, "Bukit Panjang")] + [(1, "Choa Chu Kang")] * home)
        else:
            ways.append([(1, "Choa Chu Kang")])
    return ways


def signed(headsign):
    sign = headsign.replace("SengKang", "Sengkang")
    return f"{sign} loop" if sign in ("Clockwise", "Anticlockwise") else sign


def load(path):
    data = json.loads(pathlib.Path(path).read_text())
    notices = json.loads((pathlib.Path(path).resolve().parents[2] / "Tools/Trains/service_notices.json").read_text())
    by_name, index = {}, []
    for s in data["stations"]:
        one = by_name.setdefault(s["name"], {"name": s["name"], "slug": slug(s["name"]), "codes": [], "exits": {}, "at": (s["lat"], s["lon"]),
                                             "times": collections.defaultdict(dict), "links": set()})
        one["codes"] += [c for c in s["codes"] if c not in one["codes"]]
        one.setdefault("zh", s.get("zh") or s["name"])
        one.setdefault("ta", s.get("ta") or s["name"])
        for e in s["exits"]:
            one["exits"].setdefault(e["code"], (e["lat"], e["lon"]))
        index.append(one)
    lines = {l["code"]: {**l, "name": NAMES.get(l["code"], l["name"]), "plate": PLATE.get(l["code"], l["color"])} for l in data["lines"]}
    for one in by_name.values():
        one["lines"] = list(dict.fromkeys(LINE_OF[letters(c)] for c in one["codes"]))
        one["kind"] = "MRT/LRT" if len({lines[l]["kind"] for l in one["lines"]}) > 1 else lines[one["lines"][0]]["kind"].upper()
    sides = {}
    for day, date in (*((d, n) for d, _, n in DAYS), EVE):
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
                ways = bukit_panjang([index[i]["name"] for i in p["stops"]]) if p["line"] == "BPL" else [[(side, sign)]] * (len(p["stops"]) - 1)
                for stop, offset, heads in zip(p["stops"][:-1], leaves(data, p, kind), ways):
                    for way in heads:
                        row = index[stop]["times"][(p["line"], *way)].setdefault(day, [1e9, 0, 0])
                        row[0], row[1], row[2] = min(row[0], mine[0] + offset), max(row[1], mine[-1] + offset), row[2] + len(mine)
    runs = {}
    for p in data["patterns"]:
        sign = signed(p["headsign"])
        key = (p["line"], sides.get((p["line"], sign), p["dir"]), sign)
        names = [index[i]["name"] for i in p["stops"]]
        if p["line"] == "BPL":
            runs.update({("BPL", 0, "Bukit Panjang"): names[:names.index("Bukit Panjang") + 1], ("BPL", 0, ROUND): [ROUND], ("BPL", 1, "Choa Chu Kang"): [ROUND, "Choa Chu Kang"]})
        elif len(names) > len(runs.get(key, ())):
            runs[key] = names
    legs = []
    for leg in data["legs"]:
        a, b = index[leg["a"]], index[leg["b"]]
        if a is not b:
            a["links"].add((leg["line"], b["name"]))
            b["links"].add((leg["line"], a["name"]))
        legs.append((leg["line"], decode(leg["path"])))
    return {"stations": by_name, "lines": lines, "legs": legs, "runs": runs, "notices": notices, "generated": data["generated"]}


PREFIXES = ("NS", "EW", "CG", "NE", "CC", "CE", "DT", "TE", "BP", "STC", "SE", "SW", "PTC", "PE", "PW")


def letters(code):
    return re.match(r"[A-Z]+", code)[0]


def number(code):
    digits = re.search(r"\d+", code)
    return (PREFIXES.index(letters(code)), int(digits[0]) if digits else 0)


def code_on(station, line):
    return min((c for c in station["codes"] if LINE_OF[letters(c)] == line), key=number)


def badges(world, station):
    return "".join(f'<span class="code" style="--line:#{world["lines"][LINE_OF[letters(c)]]["plate"]}">{c}</span>' for c in station["codes"])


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
    if sign == ROUND:
        return "round the loop by Petir and Senja"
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
        dots.append(f'<a href="/mrt/{s["slug"]}/" tabindex="-1"><title>{esc(s["name"])} ({" ".join(s["codes"])})</title><circle cx="{x:.0f}" cy="{y:.0f}" r="{9 if big else 6}" stroke="{"var(--ink)" if big else "#" + L[s["lines"][0]]["color"]}"/></a>')
    return (f'<svg viewBox="0 0 {width} {height}" aria-hidden="true"><g class="tracks">{"".join(tracks)}</g>'
            f'<g class="far">{names(22, 26, 9)}</g><g class="near">{names(10.5, 12.5, 6)}</g><g class="dots">{"".join(dots)}</g></svg>')


def plates(world, services):
    return " ".join(f'<a class="plate {world["operators"][n]}" href="/bus/{n}/">{n}</a>' for n in services)


def closing(world, chinese=False):
    """The daily closing time of the Bukit Panjang LRT, from the app's service notices."""
    h, m = map(int, next(c for c in world["notices"]["closings"] if c["line"] == "BPL")["last"][0][1].split(":"))
    if chinese:
        return f"武吉班让轻轨每天 {h}:{m:02d} 收车：末班车 {h}:{m:02d} 从蔡厝港开出，终点为武吉班让。"
    return f"The Bukit Panjang LRT closes at {clock(h * 3600 + m * 60)} every day. The last train leaves Choa Chu Kang at that time and ends at Bukit Panjang."


def renewal(world, lines):
    return f'<p class="fine">{closing(world)}</p>' if "BPL" in lines else ""


def opening(world, station, kind):
    """A new station says when it opens until the day after."""
    for o in world["notices"]["openings"]:
        day = datetime.date(o["date"] // 10000, o["date"] // 100 % 100, o["date"] % 100)
        after = day + datetime.timedelta(days=1)
        if station["name"] in o["stations"] and datetime.date.today() < after:
            time = "12 noon" if o["from"] == "12:00" else o["from"]
            return f'<p class="lead" data-until="{after.isoformat()}"><b>{esc(station["name"])} {kind} opens on {day.day} {day:%B %Y} at {time}.</b> The first trains stop there after that. From the next day the times below apply.</p>'
    return ""


def note():
    late = f'<p class="late" data-until="2027-01-02">{esc(LATE["text"])} <a href="/mrt/last-train/new-years-eve/">Last trains on New Year\'s Eve</a></p>' if int(datetime.date.today().strftime("%Y%m%d")) <= LATE["until"] else ""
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
                      + "".join(f'<th role="columnheader">{label}</th>' for _, label, _ in DAYS) + f'</tr></thead><tbody role="rowgroup">{body}</tbody></table>' + (f'<p class="fine">{esc(more.strip())}</p>' if more else "") + renewal(world, [line]))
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
    both = bool(light)
    if light:
        ends = list(dict.fromkeys(clock(t) for t, _, _ in light))
        if light[0][2]["key"][0] == "BPL":
            say = spoken(f"{clock(t)} {towards(n)}" for t, n, _ in light)
            lead += f'The last Bukit Panjang LRT {"trains leave" if len(light) > 1 else "train leaves"} at {say}. '
            light = []
        lead += "" if not light else f'The last {L[light[0][2]["key"][0]]["name"]} trains leave ' + (f"between {ends[0]} and {ends[-1]}. " if len(ends) > 1 else f"at {ends[0]}. ")
    first = min(firsts)
    lead += f'The first train is at {clock(first[0])} {towards(first[1], s["name"])}. {s["name"]} ({codes}) is on the {names}.'
    around = []
    for stop in stops.values():
        points = s["exits"].items() or [("", s["at"])]
        code, gap = min(((c, metres(stop["at"], at)) for c, at in points), key=lambda v: v[1])
        if gap <= 350:
            around.append((gap, code, stop))
    around.sort(key=lambda v: v[0])
    rows = "".join(f'<tr role="row"><td role="cell"><a href="/stop/{b["code"]}/"><b>{esc(b["name"])}</b></a><small>{b["code"]}</small></td><td role="cell">{f"Exit {c}, " if c else ""}{near(g)}</td>'
                   f'<td role="cell"><div class="svc">{plates(world, b["services"])}</div></td></tr>' for g, c, b in around[:14])
    buses = f'<h2>Bus stops near {esc(s["name"])} {kind}</h2><table class="plain near" role="table"><thead role="rowgroup"><tr role="row"><th role="columnheader">Stop</th><th role="columnheader">Nearest exit</th><th role="columnheader">Buses</th></tr></thead><tbody role="rowgroup">{rows}</tbody></table>' if rows else ""
    nexts = "".join(f'<li><a href="/mrt/{world["stations"][n]["slug"]}/"><span class="dot" style="--line:#{L[l]["color"]}"></span>{esc(n)}</a></li>' for l, n in sorted(s["links"]))
    place = ld({"@context": "https://schema.org", "@type": "TrainStation" if kind == "LRT" else "SubwayStation", "name": f'{s["name"]} {kind} station', "identifier": s["codes"],
                "url": f'{SITE}/mrt/{s["slug"]}/', "address": {"@type": "PostalAddress", "addressLocality": "Singapore", "addressCountry": "SG"},
                "geo": {"@type": "GeoCoordinates", "latitude": s["at"][0], "longitude": s["at"][1]}})
    title = f'{s["name"]} {kind} ({"/".join(s["codes"])}): First and Last Train, Exits'
    if len(title) > 60:
        title = f'{s["name"]} {kind}: First and Last Train, Exits'
    tell = lambda way, most=9: f'Last {"trains" if len(shown) > 1 else "train"} from {s["name"]} {"MRT" if both else kind}{way}: ' + ", ".join(f"{n} {clock(t)}" for t, n, _ in shown[:most])
    about = shorter(f"{tell(', Mon–Fri')}. First train {clock(first[0])}. Exits and bus stops nearby.", f"{tell(', Mon–Fri')}. First train {clock(first[0])}.", f"{tell(', Mon–Fri')}.", f"{tell('')}.", f"{tell('', 4)} and {len(shown) - 4} more.")
    page = head(title, about, f'/mrt/{s["slug"]}/',
                place + breadcrumb(("MRT map", "/mrt/"), (s["name"], f'/mrt/{s["slug"]}/')), app=f"train?station={s['codes'][0]}")
    page += top("mrt") + (f'<main id="main" class="shell dir">{find_box(quick=False)}<nav class="crumbs" aria-label="Breadcrumb"><a href="/mrt/">MRT map</a></nav><h1>{esc(s["name"])} {kind} station, first and last train</h1>'
                          f'<p class="codes">{badges(world, s)}</p>{opening(world, s, kind)}<p class="lead">{esc(lead)}</p><a class="cta" href="{STORE}">Next trains at {esc(s["name"])} in the app</a>'
                          f'{"".join(tables)}{note()}{buses}<h2>Next stations on the line</h2><ul class="chips">{nexts}</ul>{app_card()}</main>\n')
    write(f'/mrt/{s["slug"]}/', page + foot())


def build(world, stops):
    S, L = world["stations"], world["lines"]
    on = {l: sorted((s for s in S.values() if l in s["lines"]), key=lambda s: number(code_on(s, l))) for l in L}
    for s in S.values():
        station_page(world, s, stops)
    lists = "".join(f'<section><h2><span class="dot" style="--line:#{L[l]["color"]}"></span>{esc(L[l]["name"])} stations</h2><ol class="chips">'
                    + "".join(f'<li><a href="/mrt/{s["slug"]}/"><small>{code_on(s, l)}</small> {esc(s["name"])}</a></li>' for s in on[l]) + "</ol></section>" for l in L)
    heavy = [l for l in L if L[l]["kind"] == "mrt"]
    light = [l for l in L if L[l]["kind"] == "lrt"]
    in_mrt = {s["name"] for l in heavy for s in on[l]}
    in_lrt = {s["name"] for l in light for s in on[l]}
    month = datetime.date.today().strftime("%B %Y")
    facts = (f"Singapore has {len(S)} MRT and LRT stations: {len(in_mrt)} on the MRT and {len(in_lrt)} on the LRT, {len(in_mrt & in_lrt)} of them on both. "
             f"There are {WORDS[len(heavy)]} MRT lines and {WORDS[len(light)]} LRT systems, as of {month}.")
    rows = ""
    for l in L:
        ends = [on[l][0], next(s for s in reversed(on[l]) if number(code_on(s, l))[0] == number(code_on(on[l][0], l))[0])] if l in heavy else [on[l][0]]
        cells = []
        for s in ends:
            signs = main_signs(s, l)
            days = [d["wd"] for _, d in signs.values()]
            cells.append((s, clock(min(d[0] for d in days)), clock(max(d[1] for d in days))))
        while len(cells) < 2:
            cells.append(None)
        rows += (f'<tr role="row"><th role="rowheader"><span class="dot" style="--line:#{L[l]["color"]}"></span> {esc(L[l]["name"])}<span>{len(on[l])} stations</span></th>'
                 + "".join(f'<td role="cell" data-day="From {esc(c[0]["name"])}"><small class="wide-only">From <a href="/mrt/{c[0]["slug"]}/">{esc(c[0]["name"])}</a></small><span>{c[1]}</span> <b>{c[2]}</b></td>' if c else '<td role="cell" class="none"></td>' for c in cells) + "</tr>")
    change = sorted((s for s in S.values() if len(s["lines"]) > 1), key=lambda s: s["name"])
    changes = "".join(f'<li><a href="/mrt/{s["slug"]}/">{badges(world, s)} {esc(s["name"])}</a></li>' for s in change)
    drawing = svg_map(world)
    (ROOT / "tools/mrt-map.svg").write_text(drawing)
    page = head("Singapore MRT Map with All Lines and Stations", shorter(f"{facts} Tap a station for first and last trains.", f"Singapore MRT and LRT map with all {len(S)} stations. Tap a station for its first and last trains, exits and bus stops."), "/mrt/",
                breadcrumb(("MRT map", "/mrt/")))
    page += top("mrt") + (f'<main id="main" class="shell dir wide"><h1>Singapore MRT map</h1><p class="lead">{facts} Tap a station for its first and last trains, exits and bus stops.</p><p class="more"><a href="/mrt/last-train/">Last MRT train times</a></p>'
                          f'<div class="map-box"><button type="button" class="zoom" data-in="Zoom in" data-out="Zoom out">Zoom in</button><div class="mrt-map" tabindex="0" role="region" aria-label="MRT map. All stations are listed below.">{drawing}</div></div>'
                          '<p class="fine">Contains information from the URA rail line layer and LTA train data, made available under the Singapore Open Data Licence. For the official diagram, see the Land Transport Authority.</p>'
                          f'{find_box(quick=False)}<h2>MRT and LRT lines, first and last train on weekdays</h2><table class="days ends" role="table"><tbody role="rowgroup">{rows}</tbody></table>{renewal(world, L)}'
                          f'<h2>Stations where you can change lines</h2><ul class="chips">{changes}</ul>'
                          f'<h2>Save the MRT map</h2><figure class="save"><a href="/images/site/singapore-mrt-map.png"><img src="/images/site/singapore-mrt-map-700.webp" width="700" height="386" alt="Map of the Singapore MRT and LRT with all {len(S)} stations" loading="lazy" decoding="async"></a><figcaption><a href="/images/site/singapore-mrt-map.png" download>Save the MRT map (PNG)</a></figcaption></figure>'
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
                other = f"<small>{esc(towards(sign))}</small>" if sign != name else ""
                cells += (f'<td role="cell" data-day="{esc(way[0].upper() + way[1:])}">{clock(days["wd"][0])}</td><td role="cell" data-day="Last, Mon–Fri"><b>{clock(days["wd"][1])}</b>{other}</td>'
                          f'<td role="cell" data-day="Last, Sun">{clock(days["sun"][1]) if "sun" in days else "–"}</td>')
            rows.append(f'<tr role="row"><th role="rowheader"><a href="/mrt/{s["slug"]}/">{esc(s["name"])}</a></th>{cells}</tr>')
        jumps.append(f'<li><a href="#{l.lower()}"><span class="dot" style="--line:#{L[l]["color"]}"></span>{esc(L[l]["name"])}</a></li>')
        parts.append(f'<section id="{l.lower()}"><h2><span class="dot" style="--line:#{L[l]["color"]}"></span>{esc(L[l]["name"])}, first and last train</h2><table class="lasts" role="table"><thead role="rowgroup"><tr role="row"><th role="columnheader" rowspan="2">Station</th>'
                     + "".join(f'<th colspan="3" scope="colgroup">{"" if "oop" in m or "Service" in m else "To "}{esc(m)}</th>' for m in main.values()) + '</tr><tr role="row">'
                     + '<th role="columnheader">First</th><th role="columnheader">Last, Mon–Fri</th><th role="columnheader">Last, Sun</th>' * len(main) + f'</tr></thead><tbody role="rowgroup">{"".join(rows)}</tbody></table>{renewal(world, [l])}</section>')
    city = S["City Hall"]
    found = sorted((days["wd"][1], sign) for l in ("NSL", "EWL") for sign, days in main_signs(city, l).values())
    groups = {}
    for t, sign in found:
        groups.setdefault(clock(t), []).append(sign)
    facts = {"city": [[int(t), [S[n]["name"] for n in names], [S[n]["zh"] for n in names], [S[n]["ta"] for n in names]] for t, names in ((t, [x for u, x in found if clock(u) == clock(t)]) for t in {clock(t): t for t, _ in found}.values())]}
    (ROOT / "tools/facts.json").write_text(json.dumps(facts, ensure_ascii=False, indent=1))
    last_line = (f"On weekdays the last trains to the end of the line leave City Hall between {clock(found[0][0])} and {clock(found[-1][0])}: "
                 + ", ".join(f"{t} to {spoken(names)}" for t, names in groups.items()) + ". Every other station is in the table.")
    first_line = "Most lines start between 5am and 6am from the end stations on weekdays, and a little later on Sundays and public holidays."
    page = head("Last MRT Train Times in Singapore, Every Station", shorter(f"{last_line} First trains too.", last_line, "Last MRT and LRT trains at every Singapore station on weekdays and Sundays, line by line, with the first trains."), "/mrt/last-train/",
                pair("/mrt/last-train/") + breadcrumb(("MRT map", "/mrt/"), ("Last MRT train times", "/mrt/last-train/")))
    page += top("mrt") + (f'<main id="main" class="shell dir wide"><nav class="crumbs" aria-label="Breadcrumb"><a href="/mrt/">MRT map</a></nav><h1>Last MRT train times</h1><p class="lead">{esc(last_line)} Saturday times are on each station\'s page.</p>'
                          f'<h2 class="q">First MRT trains</h2><p class="lead">{esc(first_line)}</p><a class="cta" href="{STORE}">Get the trip planner with last train times</a>{note()}'
                          f'<ul class="chips jump">{"".join(jumps)}</ul>{"".join(parts)}<p class="fine">The times are for the last train that runs all the way. A few later trains may end earlier: see the station\'s page.</p></main>\n')
    write("/mrt/last-train/", page + foot())

    eve_page(world, on)
    chinese_last_trains(world, on)


def eve_page(world, on):
    """New Year's Eve: per direction the latest train of a destination that runs at least ten times that day."""
    S, L = world["stations"], world["lines"]

    def night(s, line):
        best = {}
        for (l, d, sign), days in s["times"].items():
            if l == line and "eve" in days and days["eve"][2] >= 10 and days["eve"][1] > best.get(d, (0, ""))[0]:
                best[d] = (days["eve"][1], sign)
        for (l, d, sign), days in s["times"].items():
            # A single extra train counts when it goes further than the usual one.
            if l == line and "eve" in days and d in best and days["eve"][1] > best[d][0] and world["runs"][(l, d, best[d][1])][-1] in world["runs"][(l, d, sign)][:-1] and "lockwise" not in best[d][1]:
                best[d] = (days["eve"][1], sign)
        return best

    parts, jumps = [], []
    for l in L:
        rows, ways = [], sorted({d for s in on[l] for d in night(s, l)})
        for s in on[l]:
            best, usual, cells = night(s, l), main_signs(s, l), ""
            for d in ways:
                if d not in best:
                    cells += '<td role="cell" class="none">–</td>' * 2
                    continue
                t, sign = best[d]
                way = towards(sign, s["name"])
                normal = (f"{clock(usual[d][1]['wd'][1])}" + ("" if usual[d][0] == sign else f"<small>{esc(towards(usual[d][0], s['name']))}</small>")) if d in usual else "–"
                cells += f'<td role="cell" data-day="{esc(way[0].upper() + way[1:])}"><b>{clock(t)}</b><small class="wide-only">{esc(way)}</small></td><td role="cell" data-day="Ordinary weekday">{normal}</td>'
            rows.append(f'<tr role="row"><th role="rowheader"><a href="/mrt/{s["slug"]}/">{esc(s["name"])}</a></th>{cells}</tr>')
        jumps.append(f'<li><a href="#{l.lower()}"><span class="dot" style="--line:#{L[l]["color"]}"></span>{esc(L[l]["name"])}</a></li>')
        no = '<p class="fine">Not extended on New Year\'s Eve. ' + closing(world) + "</p>" if l == "BPL" else '<p class="fine">Trains to and from Changi Airport are not extended.</p>' if l == "EWL" else ""
        parts.append(f'<section id="{l.lower()}"><h2><span class="dot" style="--line:#{L[l]["color"]}"></span>{esc(L[l]["name"])}, 31 December 2026</h2>{no}<table class="lasts eve" role="table"><thead role="rowgroup"><tr role="row"><th role="columnheader">Station</th>'
                     + '<th role="columnheader">New Year\'s Eve</th><th role="columnheader">Ordinary weekday</th>' * len(ways) + f'</tr></thead><tbody role="rowgroup">{"".join(rows)}</tbody></table></section>')
    city = sorted((t, sign) for l in ("NSL", "EWL") for t, sign in night(S["City Hall"], l).values())
    groups = {}
    for t, sign in city:
        groups.setdefault(clock(t), []).append(sign)
    lead = "On 31 December 2026 the last trains leave City Hall at " + spoken(f"{t} to {spoken(names)}" for t, names in groups.items()) + ". Most lines run about two hours later than usual."
    page = head("Last MRT Trains on New Year's Eve 2026, Every Station", shorter(lead, "Last MRT and LRT trains on 31 December 2026 at every station, beside the ordinary weekday times."), "/mrt/last-train/new-years-eve/",
                breadcrumb(("MRT map", "/mrt/"), ("Last MRT train times", "/mrt/last-train/"), ("New Year's Eve 2026", "/mrt/last-train/new-years-eve/")))
    notices = " and ".join(f'<a href="{u}">{n}</a>' for n, u in NOTICES)
    page += top("mrt") + (f'<main id="main" class="shell dir wide"><nav class="crumbs" aria-label="Breadcrumb"><a href="/mrt/last-train/">Last MRT train times</a></nav><h1>Last MRT and LRT trains on New Year\'s Eve 2026</h1>'
                          f'<p class="lead">{esc(lead)}</p><p class="lead">The Changi Airport branch and the Bukit Panjang LRT are not extended.</p><a class="cta" href="{STORE}">See the last train for your trip in the app</a>'
                          f'<p class="fine">Planned times from LTA\'s train timetable, compared on 24 December 2026 with the notices of {notices}. Check the platform screens on the night.</p>'
                          f'<p class="fine" data-until="2027-01-02">The app counts down on 31 December from 11:59pm and shows New Year fireworks over Marina Bay on the map at midnight.</p><ul class="chips jump">{"".join(jumps)}</ul>{"".join(parts)}</main>\n')
    write("/mrt/last-train/new-years-eve/", page + foot())


LINES_ZH = {"NSL": "南北线", "EWL": "东西线", "NEL": "东北线", "CCL": "环线", "DTL": "滨海市区线", "TEL": "汤申-东海岸线", "BPL": "武吉班让轻轨", "SKL": "盛港轻轨", "PGL": "榜鹅轻轨"}


def chinese_last_trains(world, on):
    """The last train page in Chinese. Station names come from LTA's own list; the station pages behind the links are in English."""
    S, L = world["stations"], world["lines"]

    def say(t):
        return f"{int(t) // 3600 % 24:02d}:{int(t) // 60 % 60:02d}"

    def way(sign):
        for en, zh in (("Clockwise loop", "顺时针环行"), ("Anticlockwise loop", "逆时针环行"), (ROUND, f"环行，经{S['Petir']['zh']}和{S['Senja']['zh']}")):
            if sign == en:
                return zh
        name = re.sub(r" (East|West) Loop \((Inner|Outer)\)", "", sign)
        tail = sign[len(name):]
        for en, zh in ((" East Loop (Inner)", "东环（内圈）"), (" East Loop (Outer)", "东环（外圈）"), (" West Loop (Inner)", "西环（内圈）"), (" West Loop (Outer)", "西环（外圈）")):
            tail = tail.replace(en, zh)
        return ("" if "环" in tail else "往") + S[name]["zh"] + tail

    city = S["City Hall"]
    found = sorted((days["wd"][1], sign) for l in ("NSL", "EWL") for sign, days in main_signs(city, l).values())
    groups = {}
    for t, sign in found:
        groups.setdefault(say(t), []).append(S[sign]["zh"])
    lead = f"平日，从政府大厦开往终点站的末班车在 {say(found[0][0])} 到 {say(found[-1][0])} 之间：" + "，".join(f"{t} 往{'和'.join(n)}" for t, n in groups.items()) + "。其他车站见下表。"
    parts, jumps = [], []
    for l in L:
        heads = collections.Counter((d, sign) for s in on[l] for d, (sign, _) in main_signs(s, l).items())
        main = {d: max((n, sign) for (d2, sign), n in heads.items() if d2 == d)[1] for d in sorted({d for d, _ in heads})}
        rows = []
        for s in on[l]:
            signs, cells = main_signs(s, l), ""
            for d, name in main.items():
                if d not in signs:
                    cells += '<td role="cell" class="none">–</td>' * 3
                    continue
                sign, days = signs[d]
                other = f"<small>{esc(way(sign))}</small>" if sign != name else ""
                cells += (f'<td role="cell" data-day="{esc(way(name))}">{say(days["wd"][0])}</td><td role="cell" data-day="末班车，平日"><b>{say(days["wd"][1])}</b>{other}</td>'
                          f'<td role="cell" data-day="末班车，周日">{say(days["sun"][1]) if "sun" in days else "–"}</td>')
            rows.append(f'<tr role="row"><th role="rowheader"><a href="/mrt/{s["slug"]}/" hreflang="en">{esc(s["zh"])}</a> <small lang="en">{esc(s["name"])}</small></th>{cells}</tr>')
        jumps.append(f'<li><a href="#{l.lower()}"><span class="dot" style="--line:#{L[l]["color"]}"></span>{LINES_ZH[l]}</a></li>')
        note_zh = f'<p class="fine">{closing(world, True)}</p>' if l == "BPL" else ""
        parts.append(f'<section id="{l.lower()}"><h2><span class="dot" style="--line:#{L[l]["color"]}"></span>{LINES_ZH[l]}首班车和末班车</h2><table class="lasts" role="table"><thead role="rowgroup"><tr role="row"><th role="columnheader" rowspan="2">车站</th>'
                     + "".join(f'<th role="columnheader" colspan="3">{esc(way(m))}</th>' for m in main.values()) + '</tr><tr role="row">'
                     + '<th role="columnheader">首班车</th><th role="columnheader">末班车，周一至周五</th><th role="columnheader">末班车，周日</th>' * len(main) + f'</tr></thead><tbody role="rowgroup">{"".join(rows)}</tbody></table>{note_zh}</section>')
    page = head("新加坡地铁末班车时间：每个车站的首班车和末班车 – Next Stop", lead, "/zh/mrt/last-train/", pair("/mrt/last-train/") + ld({"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": "Next Stop", "item": SITE + "/zh/"}, {"@type": "ListItem", "position": 2, "name": "新加坡地铁末班车时间", "item": SITE + "/zh/mrt/last-train/"}]}), lang="zh")
    page += top("mrt", "zh") + (f'<main id="main" class="shell dir wide"><h1>新加坡地铁末班车时间</h1><p class="lead">{esc(lead)}</p><p class="lead">车站链接打开英文页面。</p><a class="cta" href="{STORE}">在应用里查看你这趟行程的末班车</a>'
                          f'<p class="late" data-until="2027-01-02">2026 年 12 月 31 日跨年夜，除樟宜机场支线和武吉班让轻轨外，列车比平时晚约两小时收车。<a href="/mrt/last-train/new-years-eve/" hreflang="en">跨年夜末班车（英文）</a></p>'
                          f'<p class="fine">计划时间来自陆路交通管理局公布的时刻表，适用于 2026 年 12 月 26 日起的普通一周。部分公共假期前夕列车会延长服务，请以车站屏幕为准。</p>'
                          f'<ul class="chips jump">{"".join(jumps)}</ul>{"".join(parts)}<p class="fine">表中是开往终点站的末班车，之后可能还有只开到中途的列车。</p></main>\n')
    write("/zh/mrt/last-train/", page + foot("zh"))
