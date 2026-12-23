"""Bus service and bus stop pages, and the lookup index the search box reads."""
import collections
import json
import pathlib
import re

from mrt import badges, metres, near, span_cell
from shell import ROOT, SITE, STORE, breadcrumb, esc, find_box, foot, head, ld, top, write

OPERATORS = {"SBST": "SBS Transit", "SMRT": "SMRT", "TTS": "Tower Transit", "GAS": "Go-Ahead"}
DAYS = (("WD", "Mon–Fri"), ("SAT", "Saturdays"), ("SUN", "Sundays, holidays"))


def clock(value):
    text = str(value or "").strip()
    if len(text) != 4 or not text.isdigit():
        return None
    hours = int(text[:2]) % 24
    return f"{hours % 12 or 12}:{text[2:]}{'am' if hours < 12 else 'pm'}"


def night(value):
    """Sorts a time within the operating day, so 0015 comes after 2359."""
    n = int(value)
    return n + 2400 if n < 400 else n


def valid(value):
    return bool(clock(value))


def order(no):
    digits = "".join(ch for ch in no if ch.isdigit())
    return (int(digits) if digits else 0, no)


def spoken(items):
    items = list(items)
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


FULL = {"Int": "Interchange", "Ter": "Terminal", "Stn": "Station", "Bt": "Bukit", "Opp": "Opposite", "Aft": "After", "Bef": "Before", "Blk": "Block", "Rd": "Road",
        "Ave": "Avenue", "Dr": "Drive", "Cres": "Crescent", "Cl": "Close", "Ctrl": "Central", "Nth": "North", "Sth": "South", "Upp": "Upper", "Lor": "Lorong", "Jln": "Jalan",
        "Pk": "Park", "Pl": "Place", "Sch": "School", "Ctr": "Centre", "Bldg": "Building", "Hse": "House", "Hosp": "Hospital", "Gdn": "Garden", "Gdns": "Gardens", "Ind": "Industrial",
        "Est": "Estate", "Twr": "Tower", "Cplx": "Complex", "Ch": "Church", "Sq": "Square", "Tg": "Tanjong", "Kg": "Kampong", "Pt": "Point", "Hts": "Heights", "Terr": "Terrace", "Blvd": "Boulevard", "Lk": "Link", "Wk": "Walk", "Sg": "Sungei", "Mt": "Mount", "Mkt": "Market"}


def full(name):
    """The words people type: Bt Merah Int becomes Bukit Merah Interchange. Only for running text, never for a stop's own name."""
    words = [FULL.get(w, w) for w in re.split(r"(\W)", name)]
    return re.sub(r"\bSt$", "Street", re.sub(r"\bSt (?=\d)", "Street ", "".join(words)))


def build(snapshot, world):
    load = lambda name: json.loads((pathlib.Path(snapshot) / name).read_text())
    raw = {s["BusStopCode"]: s for s in load("BusStops.json")}
    info = collections.defaultdict(dict)
    for s in load("BusServices.json"):
        info[s["ServiceNo"]][s["Direction"]] = s
    routes = collections.defaultdict(list)
    for r in load("BusRoutes.json"):
        routes[(r["ServiceNo"], r["Direction"])].append(r)
    for rows in routes.values():
        rows.sort(key=lambda r: (r["StopSequence"], r["Distance"] or 0))
    services = sorted({no for no, _ in routes}, key=order)
    here, ending = collections.defaultdict(dict), collections.defaultdict(set)
    for (no, d), rows in routes.items():
        for r in rows[:-1]:
            here[r["BusStopCode"]].setdefault((no, d), r)
    for (no, d), rows in routes.items():
        if (no, d) not in here[rows[-1]["BusStopCode"]]:
            ending[rows[-1]["BusStopCode"]].add(no)
    stops = {}
    for code, s in raw.items():
        numbers = sorted({no for no, _ in here[code]} | ending[code], key=order)
        if numbers:
            stops[code] = {"code": code, "name": s["Description"], "road": s["RoadName"], "at": (s["Latitude"], s["Longitude"]), "services": numbers}
    name = lambda code: raw.get(code, {}).get("Description") or code

    grid = collections.defaultdict(list)
    cell = lambda at: (int(at[0] / .005), int(at[1] / .005))
    for s in stops.values():
        grid[cell(s["at"])].append(s)
    stations = list(world["stations"].values())

    def around(s, limit=450, count=6):
        y, x = cell(s["at"])
        found = [(metres(s["at"], o["at"]), o) for dy in (-1, 0, 1) for dx in (-1, 0, 1) for o in grid[(y + dy, x + dx)] if o is not s]
        return sorted(((g, o) for g, o in found if g <= limit), key=lambda v: v[0])[:count]

    def trains(s, limit):
        found = []
        for t in stations:
            if abs(t["at"][0] - s["at"][0]) > .02 or abs(t["at"][1] - s["at"][1]) > .02:
                continue
            code, gap = min(((c, metres(s["at"], at)) for c, at in (t["exits"].items() or [("", t["at"])])), key=lambda v: v[1])
            if gap <= limit:
                found.append((gap, code, t))
        return sorted(found, key=lambda v: v[0])[:3]

    for s in stops.values():
        s["trains"] = trains(s, 800)

    def ends(no, d):
        rows = routes[(no, d)]
        a, b = rows[0]["BusStopCode"], rows[-1]["BusStopCode"]
        if a != b:
            return f"To {name(b)}", name(b)
        via = (info[no].get(d, {}).get("LoopDesc") or "").strip()
        return f"Loop from {name(a)}" + (f" via {via}" if via else ""), f"{name(a)} (loop)"

    sets = {no: {r["BusStopCode"] for (n, _), rows in routes.items() if n == no for r in rows} for no in services}
    labels = {}
    for no in services:
        directions = sorted(d for n, d in routes if n == no)
        sections, passed = [], {}
        for d in directions:
            rows = routes[(no, d)]
            title, _ = ends(no, d)
            meta = info[no].get(d, {})
            first = rows[0]
            span = lambda v: "–".join(dict.fromkeys(str(int(x)) for x in v.split("-") if x.strip().isdigit()))
            table = "".join(f'<tr><th scope="row">{label}</th><td>{clock(first[k + "_FirstBus"])} to {clock(first[k + "_LastBus"])}</td></tr>'
                            for k, label in DAYS if valid(first[k + "_FirstBus"]) and valid(first[k + "_LastBus"]))
            table += "".join(f'<tr><th scope="row">{label}</th><td>every {span(meta[f])} min</td></tr>' for label, f in
                             (("Morning peak", "AM_Peak_Freq"), ("Late morning and afternoon", "AM_Offpeak_Freq"), ("Evening peak", "PM_Peak_Freq"), ("Later evening", "PM_Offpeak_Freq"))
                             if (meta.get(f) or "-") not in ("-", "0", "00-00") and span(meta[f]))
            items = ""
            for r in rows:
                code = r["BusStopCode"]
                tag = ""
                for gap, _, t in stops.get(code, {}).get("trains", []):
                    if gap <= 150:
                        passed.setdefault(t["name"], t)
                        tag += f'<a class="tag" href="/mrt/{t["slug"]}/">{badges(world, t)}</a>'
                km = f' · {r["Distance"]:.1f} km' if r.get("Distance") else ""
                items += f'<li><a href="/stop/{code}/">{esc(name(code))}</a><small>{code}{km}</small>{tag}</li>'
            length = rows[-1].get("Distance")
            sections.append(f'<section><h2>Bus {no} {esc(title[0].lower() + full(title[1:]))}</h2><p class="meta">From {esc(name(first["BusStopCode"]))}. {len(rows)} stops{f", {length:.1f} km" if length else ""}.</p>'
                            f'{f"<table class=plain><caption>First and last bus, and how often it runs</caption>{table}</table>" if table else ""}<ol class="stoplist">{items}</ol></section>')
        operator = OPERATORS.get(routes[(no, directions[0])][0]["Operator"], routes[(no, directions[0])][0]["Operator"])
        terminals = list(dict.fromkeys(ends(no, d)[1] for d in directions))
        labels[no] = " ↔ ".join(terminals)
        rows = routes[(no, directions[0])]
        a, b = name(rows[0]["BusStopCode"]), ends(no, directions[0])[0]
        start, end = full(a), full(name(rows[-1]["BusStopCode"]))
        if b.startswith("Loop"):
            via = b.split(" via ")[1] if " via " in b else ""
            lead = f"Bus {no} runs in a loop from {start}" + (f" via {full(via)}" if via else "")
        else:
            lead = f"Bus {no} runs from {start} to {end}" + (" and back" if len(directions) > 1 else "")
        lead += f", with {len(rows)} stops."
        if valid(rows[0]["WD_FirstBus"]) and valid(rows[0]["WD_LastBus"]):
            lead += f" On weekdays the first bus leaves at {clock(rows[0]['WD_FirstBus'])} and the last bus at {clock(rows[0]['WD_LastBus'])}."
        if passed:
            shown = list(passed)[:8]
            lead += f" It stops near {spoken(shown)} station{'s' if len(shown) > 1 else ''}."
        lead += f" The operator is {operator}."
        shared = sorted(((len(sets[no] & sets[o]), o) for o in services if o != no), key=lambda v: (-v[0], order(v[1])))[:8]
        alike = "".join(f'<li><a href="/bus/{o}/">Bus {o}<small>{n} shared stops</small></a></li>' for n, o in shared if n >= 5)
        page = head(f"Bus {no} Route: Stops, First Bus, Last Bus, Frequency", lead, f"/bus/{no}/",
                    breadcrumb(("Bus services", "/bus/"), (f"Bus {no}", f"/bus/{no}/")))
        page += top() + (f'<main id="main" class="shell dir"><nav class="crumbs" aria-label="Breadcrumb"><a href="/bus/">Bus services</a></nav><h1>Bus {esc(no)} route, first and last bus</h1>'
                         f'<p class="lead">{esc(lead)}</p><a class="cta" href="{STORE}">Live arrival times for bus {esc(no)} in the app</a><div class="ways2">{"".join(sections)}</div>'
                         + (f'<h2>Bus routes with the same stops</h2><ul class="chips">{alike}</ul>' if alike else "") + "</main>\n")
        write(f"/bus/{no}/", page + foot())

    chips = "".join(f'<li><a href="/bus/{s}/" title="{esc(labels[s])}">{s}</a></li>' for s in services)
    page = head(f"Singapore Bus Routes: All {len(services)} Services", f"Every bus service in Singapore ({len(services)}): the route, each stop, first and last bus, and how often it runs.", "/bus/", breadcrumb(("Bus services", "/bus/")))
    page += top() + f'<main id="main" class="shell dir wide"><h1>Singapore bus routes</h1><p class="lead">Pick one of {len(services)} bus services to see its route, every stop, the first and last bus and how often it runs.</p>{find_box()}<ul class="chips">{chips}</ul></main>\n'
    write("/bus/", page + foot())

    for code, s in stops.items():
        rows, first, last = [], [], []
        for no, d in sorted(here[code], key=lambda k: (order(k[0]), k[1])):
            r = here[code][(no, d)]
            cells = "".join(span_cell(clock(r[k + "_FirstBus"]), clock(r[k + "_LastBus"]), day) if valid(r[k + "_FirstBus"]) and valid(r[k + "_LastBus"]) else span_cell(None, None, day)
                            for k, day in (("WD", "Mon–Fri"), ("SAT", "Sat"), ("SUN", "Sun")))
            if valid(r["WD_FirstBus"]) and valid(r["WD_LastBus"]):
                first.append((night(r["WD_FirstBus"]), no, r["WD_FirstBus"]))
                last.append((night(r["WD_LastBus"]), no, r["WD_LastBus"]))
            rows.append(f'<tr role="row"><th role="rowheader"><a href="/bus/{no}/">{no}</a> <span>{esc(ends(no, d)[1])}</span></th>{cells}</tr>')
        gone = ending[code] - {k[0] for k in here[code]}
        rows += [f'<tr role="row" class="end"><th role="rowheader"><a href="/bus/{no}/">{no}</a> <span>Ends here</span></th><td role="cell" colspan="3"></td></tr>' for no in sorted(gone, key=order)]
        n = len(s["services"])
        calls = f"buses {spoken(s['services'])}" if n > 1 else f"bus {s['services'][0]}"
        lead = f"Bus stop {code}, {s['name']} on {full(s['road'])}, is served by {calls}."
        if first:
            f, l = min(first), max(last)
            lead += f" On weekdays the first bus is {f[1]} at {clock(f[2])} and the last bus is {l[1]} at {clock(l[2])}."
        if s["trains"]:
            g, c, t = s["trains"][0]
            lead += f" The nearest station is {t['name']} {t['kind']}, {near(g)} away{f' at Exit {c}' if c else ''}."
        rail = "".join(f'<li><a href="/mrt/{t["slug"]}/">{badges(world, t)} {esc(t["name"])}<small>{f"Exit {c}, " if c else ""}{near(g)}</small></a></li>' for g, c, t in s["trains"])
        close = "".join(f'<li><a href="/stop/{o["code"]}/"><b>{esc(o["name"])}</b><small>{o["code"]} · {near(g)}</small><span>{", ".join(o["services"][:9])}{" …" if len(o["services"]) > 9 else ""}</span></a></li>' for g, o in around(s))
        title = f"Bus Stop {code}, {s['name']}: Buses, First and Last Bus"
        if len(title) > 60:
            title = f"Bus Stop {code}, {s['name']}: Bus Times"
        place = ld({"@context": "https://schema.org", "@type": "BusStop", "name": s["name"], "identifier": code, "url": f"{SITE}/stop/{code}/",
                    "address": {"@type": "PostalAddress", "streetAddress": full(s["road"]), "addressLocality": "Singapore", "addressCountry": "SG"},
                    "geo": {"@type": "GeoCoordinates", "latitude": round(s["at"][0], 6), "longitude": round(s["at"][1], 6)}})
        page = head(title, lead, f"/stop/{code}/", place + breadcrumb(("Bus stops", "/stop/"), (s["name"], f"/stop/{code}/")))
        page += top() + (f'<main id="main" class="shell dir"><nav class="crumbs" aria-label="Breadcrumb"><a href="/stop/">Bus stops</a></nav><h1>Bus stop {code}, {esc(s["name"])}</h1>'
                         f'<p class="lead">{esc(lead)}</p><a class="cta" href="{STORE}">Live arrival times at this stop in the app</a>'
                         f'<h2>Buses at this stop, first and last bus</h2><table class="days" role="table"><thead role="rowgroup"><tr role="row"><th role="columnheader">Bus</th>{"".join(f"<th role=columnheader>{label}</th>" for _, label in DAYS)}</tr></thead><tbody role="rowgroup">{"".join(rows)}</tbody></table>'
                         + (f'<h2>Nearest MRT and LRT stations</h2><ul class="nearby">{rail}</ul>' if rail else "") + (f'<h2>Bus stops nearby</h2><ul class="nearby">{close}</ul>' if close else "")
                         + '<p class="fine">Distances are in a straight line. Times are the planned first and last bus at this stop, from LTA DataMall.</p></main>\n')
        write(f"/stop/{code}/", page + foot())

    busiest = sorted(stops.values(), key=lambda s: (-len(s["services"]), s["code"]))[:60]
    chips = "".join(f'<li><a href="/stop/{s["code"]}/"><b>{esc(s["name"])}</b><small>{s["code"]} · {esc(s["road"])}</small><span>{len(s["services"])} services</span></a></li>' for s in busiest)
    page = head("Singapore Bus Stops: Find a Stop by Number or Road", f"Look up any of {len(stops):,} bus stops in Singapore by number, name or road: which buses stop there, first and last bus, nearest MRT.", "/stop/", breadcrumb(("Bus stops", "/stop/")))
    page += top() + f'<main id="main" class="shell dir wide"><h1>Singapore bus stops</h1><p class="lead">Find any of {len(stops):,} bus stops by its five-digit number, its name or its road, and see which buses stop there.</p>{find_box()}<h2>Bus stops with the most services</h2><ul class="nearby">{chips}</ul></main>\n'
    write("/stop/", page + foot())

    index = {"m": [[t["slug"], t["name"], " ".join(t["codes"])] for t in stations],
             "b": [[no, labels[no]] for no in services], "s": [[c, s["name"], s["road"]] for c, s in stops.items()]}
    (ROOT / "data/find.json").write_text(json.dumps(index, ensure_ascii=False, separators=(",", ":")))
    return stops
