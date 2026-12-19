"""Answer pages for the questions people actually search: "CR-V vs RAV4", "which used SUVs
have the most recalls", "which cars have transmission problems".

Three families, all built from the same data as the rest of the site, and each sorted by one
published number at a time (never a blend of numbers):

  /compare/<model-a>-vs-<model-b>/   every pair of models of the same type, year by year
  /rankings/<list>/                  one count or rating per list, split by vehicle type
  /problems/<area>/                  owner complaints in one NHTSA complaint area

Called from carcheck.pages. Complaint areas come from the database (data/cars.db) when it's
there, which is how the weekly job runs; without it, each car's top areas from its JSON file.
"""
import html
import json
import re
import sqlite3
from collections import Counter, defaultdict
from itertools import combinations

from .config import SITE_URL

esc = html.escape

TYPE_NAMES = {"suv": "SUVs and crossovers", "car": "Cars", "truck": "Pickup trucks", "van": "Minivans"}
TYPE_ORDER = ["suv", "car", "truck", "van"]

# NHTSA's complaint areas ("components"), in plain words. Some complaints list several areas.
# FUEL/PROPULSION SYSTEM also covers hybrid and electric drive systems.
PROBLEM_AREAS = [
    ("engine", "Engine", ["ENGINE", "ENGINE AND ENGINE COOLING"]),
    ("transmission", "Transmission and drivetrain", ["POWER TRAIN"]),
    ("electrical", "Electrical system", ["ELECTRICAL SYSTEM"]),
    ("brakes", "Brakes", ["SERVICE BRAKES", "PARKING BRAKE"]),
    ("steering", "Steering", ["STEERING"]),
    ("emergency-braking", "Automatic emergency braking", ["FORWARD COLLISION AVOIDANCE"]),
    ("fuel-and-propulsion", "Fuel and propulsion (gas, hybrid, electric)", ["FUEL/PROPULSION SYSTEM", "FUEL SYSTEM"]),
    ("speed-control", "Speed control and cruise control", ["VEHICLE SPEED CONTROL"]),
    ("body-structure", "Body and structure", ["STRUCTURE"]),
    ("air-bags", "Air bags", ["AIR BAGS"]),
    ("visibility", "Windshield, wipers and visibility", ["VISIBILITY/WIPER", "VISIBILITY"]),
    ("suspension", "Suspension", ["SUSPENSION"]),
    ("lights", "Exterior lights", ["EXTERIOR LIGHTING"]),
    ("lane-assist", "Lane departure and lane keeping", ["LANE DEPARTURE"]),
    ("backup-camera", "Backup camera and rear sensors", ["BACK OVER PREVENTION"]),
    ("seat-belts", "Seat belts", ["SEAT BELTS"]),
    ("wheels-and-tires", "Wheels and tires", ["WHEELS", "TIRES"]),
]
AREA_OF = {c: slug for slug, _, comps in PROBLEM_AREAS for c in comps}
AREA_NAME = {slug: name for slug, name, _ in PROBLEM_AREAS}

RAW_NOTE = ("These are raw counts. They aren't adjusted for how many of each car were sold, so best-sellers "
            "tend to collect more complaints simply because more people drive them. Compare a model with itself "
            "across years, or with close rivals, rather than reading this as a quality ranking.")


def model_slug(make, model):
    return re.sub(r"[^a-z0-9]+", "-", f"{make} {model}".lower()).strip("-")


def n(x):
    return "–" if x is None else f"{x:,}"


def stars(x):
    return f"{x}★" if x else "–"


# ---------------------------------------------------------------- complaint areas

def area_counts(site, db_path, cars):
    """{slug: Counter(area_slug -> complaints)}; a complaint listing two components in one
    area counts once for that area."""
    out = {c["slug"]: Counter() for c in cars}
    if db_path and db_path.exists():
        con = sqlite3.connect(db_path)
        seen = set()
        for slug, odi, comp in con.execute("SELECT slug, odi, component FROM complaint_components"):
            area = AREA_OF.get(comp)
            if area and slug in out and (slug, odi, area) not in seen:
                seen.add((slug, odi, area))
                out[slug][area] += 1
        con.close()
        return out, True
    for c in cars:
        f = site / "data" / "cars" / f"{c['slug']}.json"
        if not f.exists():
            continue
        top = json.loads(f.read_text(encoding="utf-8")).get("complaints", {}).get("top_components", [])
        for comp, k in top:
            area = AREA_OF.get(comp)
            if area:
                out[c["slug"]][area] = max(out[c["slug"]][area], k)
    return out, False


# ---------------------------------------------------------------- compare pages

def compare_slug(a, b):
    sa, sb = sorted([model_slug(*a), model_slug(*b)])
    return f"{sa}-vs-{sb}"


def rivals(groups, types):
    """{(make, model): [(make, model), ...]} same-type models, by name."""
    by_type = defaultdict(list)
    for key in groups:
        by_type[types[key]].append(key)
    return {key: sorted(k for k in by_type[types[key]] if k != key) for key in groups}


def total(cars, field):
    vals = [c[field] for c in cars if c.get(field) is not None]
    return sum(vals) if vals else None


def compare_page(a, b, groups, areas, built, shell):
    (ma, oa), (mb, ob) = a, b
    na, nb = f"{ma} {oa}", f"{mb} {ob}"
    ya = {c["year"]: c for c in groups[a]}
    yb = {c["year"]: c for c in groups[b]}
    years = sorted(set(ya) | set(yb))
    both = sorted(set(ya) & set(yb))

    def cell(c, field, fmt=n, rust=False):
        if c is None:
            return '<td class="n quiet">not in build</td>'
        v = c.get(field)
        cls = ' rust' if rust and v else ''
        return f'<td class="n{cls}">{fmt(v)}</td>'

    rows = ""
    for y in years:
        ca, cb = ya.get(y), yb.get(y)
        link = lambda c, label: f'<a href="../../cars/{c["slug"]}/">{label}</a>' if c else label
        rows += (f'<tr><th scope="row">{y}</th>'
                 f'{cell(ca, "recalls")}{cell(cb, "recalls")}'
                 f'{cell(ca, "park_it", rust=True)}{cell(cb, "park_it", rust=True)}'
                 f'{cell(ca, "first_3_years")}{cell(cb, "first_3_years")}'
                 f'{cell(ca, "best_overall_stars", stars)}{cell(cb, "best_overall_stars", stars)}'
                 f'<td class="links">{link(ca, oa)} · {link(cb, ob)}</td></tr>')

    facts = []
    if both:
        sa = [ya[y] for y in both]; sb = [yb[y] for y in both]
        span = f"{both[0]}–{both[-1]}" if len(both) > 1 else str(both[0])
        ra, rb = total(sa, "recalls"), total(sb, "recalls")
        facts.append(f"Across the {len(both)} model year{'s' if len(both) > 1 else ''} both are in this build ({span}), "
                     f"NHTSA lists {ra} recall{'s' if ra != 1 else ''} for the {esc(na)} and {rb} for the {esc(nb)}.")
        pa, pb = total(sa, "park_it"), total(sb, "park_it")
        if pa or pb:
            facts.append(f"Recalls that told owners to park the car or park it outside until fixed: {pa or 0} for the {esc(oa)}, {pb or 0} for the {esc(ob)}.")
        counted = [y for y in both if ya[y]["first_3_years"] is not None and yb[y]["first_3_years"] is not None]
        if counted:
            fa = sum(ya[y]["first_3_years"] for y in counted); fb = sum(yb[y]["first_3_years"] for y in counted)
            facts.append(f"Owner complaints filed in each model year's first three years ({counted[0]}–{counted[-1]}): "
                         f"{fa:,} for the {esc(oa)} and {fb:,} for the {esc(ob)}.")
        fives = lambda ys, d: sum(1 for y in ys if d[y]["best_overall_stars"] == 5)
        facts.append(f"Years with a 5-star overall NHTSA crash rating: {fives(both, ya)} of {len(both)} for the {esc(oa)}, "
                     f"{fives(both, yb)} of {len(both)} for the {esc(ob)}.")

    def top_areas(key):
        cnt = Counter()
        for c in groups[key]:
            cnt.update(areas.get(c["slug"], {}))
        items = cnt.most_common(3)
        return ", ".join(f'<a href="../../problems/{s}/">{esc(AREA_NAME[s].lower())}</a> ({k:,})' for s, k in items) or "none recorded"

    span_all = f"{years[0]}–{years[-1]}"
    title = f"{na} vs {nb}: recalls, complaints and crash tests by year ({span_all})"
    desc = (f"{na} or {nb}? Year-by-year NHTSA recalls, owner complaints in the first three years and crash-test stars, "
            f"{span_all}, side by side. Plain counts, no scores.")
    body = f"""    <p class="crumbs"><a href="../../">Home</a> / <a href="../">Compare</a></p>
    <h1>{esc(na)} vs {esc(nb)}</h1>
    <p class="lede">The federal record for both, one model year per row. Pulled from NHTSA {esc(built)}.</p>
    {"".join(f"<p>{f}</p>" for f in facts)}
    <div class="scroll"><table class="grid vs"><thead>
      <tr class="h"><th></th><th colspan="2" class="n">Recalls</th><th colspan="2" class="n">Park it</th><th colspan="2" class="n">Complaints, first 3 yrs</th><th colspan="2" class="n">Crash test</th><th></th></tr>
      <tr><th>Year</th><th class="n">{esc(oa)}</th><th class="n">{esc(ob)}</th><th class="n">{esc(oa)}</th><th class="n">{esc(ob)}</th>
        <th class="n">{esc(oa)}</th><th class="n">{esc(ob)}</th><th class="n">{esc(oa)}</th><th class="n">{esc(ob)}</th><th>Full record</th></tr></thead>
      <tbody>{rows}</tbody></table></div>
    <h2>Where owners report problems</h2>
    <p><b>{esc(na)}</b>, all years: {top_areas(a)}.<br><b>{esc(nb)}</b>, all years: {top_areas(b)}.</p>
    <p class="note">"Complaints, first 3 yrs" counts complaints filed by the end of the second year after the model year, so every year gets the same
      amount of time. A dash means that window hasn't ended. {RAW_NOTE}</p>
    <p><a href="../../models/{model_slug(ma, oa)}/">Every {esc(na)} year</a> · <a href="../../models/{model_slug(mb, ob)}/">Every {esc(nb)} year</a></p>"""
    return shell(title, desc, body, 2, f"{SITE_URL}/compare/{compare_slug(a, b)}/",
                 crumbs=[("Compare", f"{SITE_URL}/compare/"), (f"{na} vs {nb}", f"{SITE_URL}/compare/{compare_slug(a, b)}/")])


def compare_index(groups, types, shell):
    body = ('    <h1>Compare two models</h1>\n    <p class="lede">Every pair of models of the same type, year by year: '
            'recalls, owner complaints in the first three years, and crash-test stars.</p>\n')
    riv = rivals(groups, types)
    for t in TYPE_ORDER:
        keys = sorted(k for k in groups if types[k] == t)
        if len(keys) < 2:
            continue
        body += f"    <h2>{TYPE_NAMES[t]}</h2>\n"
        for k in keys:
            links = " · ".join(f'<a href="{compare_slug(k, r)}/">{esc(r[1])}</a>' for r in riv[k])
            body += f'    <p><b>{esc(k[0])} {esc(k[1])}</b> vs {links}</p>\n'
    return shell("Compare used cars: recalls, complaints and crash tests side by side",
                 "Side-by-side federal records for popular used cars of the same type, 2015 to 2023.", body, 1, f"{SITE_URL}/compare/",
                 crumbs=[("Compare", f"{SITE_URL}/compare/")])


# ---------------------------------------------------------------- rankings

def _car_link(c, up="../../"):
    return f'<a href="{up}cars/{c["slug"]}/">{c["year"]} {esc(c["make"])} {esc(c["model"])}</a>'


def ranked_table(cars, field, label, fmt=n, limit=15):
    rows = "".join(f'<tr><td class="n">{i}</td><td>{_car_link(c)}</td><td class="n">{fmt(c[field])}</td></tr>'
                   for i, c in enumerate(cars[:limit], 1))
    return (f'<div class="scroll"><table class="grid rank"><thead><tr><th class="n">#</th><th>Model year</th>'
            f'<th class="n">{esc(label)}</th></tr></thead><tbody>{rows}</tbody></table></div>')


def by_type(cars, types_of):
    out = defaultdict(list)
    for c in cars:
        out[types_of(c)].append(c)
    return out


RANKINGS = [
    # slug, title, field, column label, highest first?, filter, intro
    ("most-recalls", "Used cars with the most recalls", "recalls", "Recalls", True, lambda c: True,
     "Model years ranked by how many safety recalls NHTSA lists for them. A recall is free to fix at a dealer, "
     "so the question for a used car is whether each one was done: check the VIN."),
    ("park-it-recalls", "Used cars with \"park it\" recalls", "park_it", "Park-it recalls", True, lambda c: c["park_it"],
     "Model years with at least one recall where NHTSA told owners not to drive the car, or to park it outside away from "
     "buildings, until it's repaired. Usually a fire or loss-of-control risk."),
    ("most-complaints-first-3-years", "Most owner complaints in the first three years", "first_3_years",
     "Complaints, first 3 yrs", True, lambda c: c["first_3_years"] is not None,
     "Owner complaints filed with NHTSA by the end of the second year after the model year, so every model year gets the "
     "same amount of time. " + RAW_NOTE),
    ("fewest-complaints-first-3-years", "Fewest owner complaints in the first three years", "first_3_years",
     "Complaints, first 3 yrs", False, lambda c: c["first_3_years"] is not None,
     "The same count as the list above, lowest first. " + RAW_NOTE),
    ("fire-complaints", "Most owner complaints that mention a fire", "fires", "Fire complaints", True, lambda c: c["fires"],
     "Complaints where the owner reported a fire, counted over all years. NHTSA doesn't verify complaints, "
     "but fire reports are what most often lead to an investigation."),
    ("crash-complaints", "Most complaints that report a crash", "crashes", "Crash complaints", True, lambda c: c["crashes"],
     "Complaints where the owner said the problem was involved in a crash, over all years. " + RAW_NOTE),
]


def ranking_page(spec, cars, types_of, built, shell):
    slug, title, field, label, desc_order, keep, intro = spec
    pool = [c for c in cars if keep(c)]
    pool.sort(key=lambda c: (-(c[field] or 0) if desc_order else (c[field] or 0), c["make"], c["model"], c["year"]))
    groups = by_type(pool, types_of)
    years = f"{min(c['year'] for c in cars)}–{max(c['year'] for c in cars)}"
    body = (f'    <p class="crumbs"><a href="../../">Home</a> / <a href="../">Rankings</a></p>\n'
            f'    <h1>{esc(title)}, {years}</h1>\n    <p class="lede">{esc(intro)}</p>\n'
            f'    <p>Out of {len(cars)} model years in this build, from NHTSA records pulled {esc(built)}. '
            f'Each list is sorted by this one number only.</p>\n')
    limit = 50 if slug == "park-it-recalls" else 15
    for t in TYPE_ORDER:
        if groups.get(t):
            body += f"    <h2>{TYPE_NAMES[t]}</h2>\n    {ranked_table(groups[t], field, label, limit=limit)}\n"
    others = " · ".join(f'<a href="../{s}/">{esc(tt)}</a>' for s, tt, *_ in RANKINGS if s != slug)
    body += f'    <p class="note">More lists: {others} · <a href="../crash-test-5-stars/">5-star crash ratings</a></p>'
    return shell(f"{title} ({years}) · NHTSA data", f"{title}, {years}, by vehicle type, from NHTSA records. Plain counts, no scores.",
                 body, 2, f"{SITE_URL}/rankings/{slug}/",
                 crumbs=[("Rankings", f"{SITE_URL}/rankings/"), (title, f"{SITE_URL}/rankings/{slug}/")])


def five_star_page(cars, types_of, built, shell):
    pool = sorted((c for c in cars if c.get("best_overall_stars") == 5), key=lambda c: (c["make"], c["model"], c["year"]))
    rated = sum(1 for c in cars if c.get("best_overall_stars"))
    groups = by_type(pool, types_of)
    body = (f'    <p class="crumbs"><a href="../../">Home</a> / <a href="../">Rankings</a></p>\n'
            f'    <h1>Used cars with a 5-star NHTSA crash rating</h1>\n'
            f'    <p class="lede">Model years where at least one tested version earned 5 of 5 stars overall in NHTSA\'s New Car Assessment Program. '
            f'{len(pool)} of the {rated} rated model years in this build. Other versions of the same car (a different drive or body) can rate lower; '
            f'each car\'s page lists every tested version.</p>\n')
    for t in TYPE_ORDER:
        if groups.get(t):
            per_model = defaultdict(list)
            for c in groups[t]:
                per_model[(c["make"], c["model"])].append(c)
            items = "".join(f'<li><b>{esc(mk)} {esc(md)}</b>: ' + ", ".join(f'<a href="../../cars/{c["slug"]}/">{c["year"]}</a>' for c in cs) + "</li>"
                            for (mk, md), cs in sorted(per_model.items()))
            body += f"    <h2>{TYPE_NAMES[t]}</h2>\n    <ul>{items}</ul>\n"
    body += f'    <p class="note">Ratings pulled from NHTSA {esc(built)}. Ratings from 2011 onward use the current, tougher test, so they compare across these years.</p>'
    return shell("Used cars with a 5-star NHTSA crash rating, by model year", "Which 2015-2023 used cars earned 5 of 5 stars overall in NHTSA crash tests, by type and year.",
                 body, 2, f"{SITE_URL}/rankings/crash-test-5-stars/",
                 crumbs=[("Rankings", f"{SITE_URL}/rankings/"), ("5-star crash ratings", f"{SITE_URL}/rankings/crash-test-5-stars/")])


def rankings_index(shell):
    items = "".join(f'<li><a href="{s}/">{esc(t)}</a></li>' for s, t, *_ in RANKINGS)
    items += '<li><a href="crash-test-5-stars/">Used cars with a 5-star NHTSA crash rating</a></li>'
    probs = " · ".join(f'<a href="../problems/{s}/">{esc(nm)}</a>' for s, nm, _ in PROBLEM_AREAS)
    body = (f'    <h1>Rankings</h1>\n    <p class="lede">Each list sorts model years by one number NHTSA publishes. '
            f'No list blends numbers into a score.</p>\n    <ul>{items}</ul>\n'
            f'    <h2>Owner complaints by problem area</h2>\n    <p>{probs}</p>\n')
    return shell("Used car rankings: recalls, complaints, crash ratings", "Used cars from 2015 to 2023 ranked by one NHTSA number at a time: recalls, complaints, fires, crash ratings.",
                 body, 1, f"{SITE_URL}/rankings/", crumbs=[("Rankings", f"{SITE_URL}/rankings/")])


# ---------------------------------------------------------------- problem areas

def problem_page(area, cars, areas, groups, built, shell, exact):
    slug, name, comps = area
    scored = [(c, areas[c["slug"]][slug]) for c in cars if areas.get(c["slug"], {}).get(slug)]
    scored.sort(key=lambda x: (-x[1], x[0]["make"], x[0]["model"], x[0]["year"]))
    per_model = Counter()
    for c, k in scored:
        per_model[(c["make"], c["model"])] += k
    total_k = sum(k for _, k in scored)
    year_rows = "".join(
        f'<tr><td class="n">{i}</td><td>{_car_link(c)}</td><td class="n">{k:,}</td>'
        f'<td class="n">{(100 * k / c["complaints"]):.0f}%</td></tr>'
        for i, (c, k) in enumerate(scored[:30], 1) if c["complaints"])
    model_rows = "".join(
        f'<tr><td class="n">{i}</td><td><a href="../../models/{model_slug(*m)}/">{esc(m[0])} {esc(m[1])}</a></td>'
        f'<td class="n">{len(groups[m])}</td><td class="n">{k:,}</td></tr>'
        for i, (m, k) in enumerate(per_model.most_common(20), 1))
    comp_names = ", ".join(f'"{c}"' for c in comps)
    others = " · ".join(f'<a href="../{s}/">{esc(nm)}</a>' for s, nm, _ in PROBLEM_AREAS if s != slug)
    approx = "" if exact else " (counts here come from each car's top problem areas only)"
    body = f"""    <p class="crumbs"><a href="../../">Home</a> / <a href="../../rankings/">Rankings</a></p>
    <h1>{esc(name)} complaints: which used cars get the most</h1>
    <p class="lede">Owner complaints to NHTSA that list {esc(name.lower())} as a problem area (NHTSA's {esc(comp_names)}), for {len(cars)} popular 2015–2023
      model years. {total_k:,} complaint{'s' if total_k != 1 else ''} in all{approx}. Pulled {esc(built)}.</p>
    <h2>Model years with the most</h2>
    <div class="scroll"><table class="grid rank"><thead><tr><th class="n">#</th><th>Model year</th><th class="n">Complaints</th>
      <th class="n">Share of its complaints</th></tr></thead><tbody>{year_rows}</tbody></table></div>
    <h2>Models, all years added up</h2>
    <div class="scroll"><table class="grid rank"><thead><tr><th class="n">#</th><th>Model</th><th class="n">Years</th>
      <th class="n">Complaints</th></tr></thead><tbody>{model_rows}</tbody></table></div>
    <p class="note">One complaint can list several problem areas, so it can count on more than one of these pages. "Share of its complaints" is this area's
      complaints divided by all of that model year's complaints. {RAW_NOTE}</p>
    <p class="note">Other problem areas: {others}</p>"""
    return shell(f"{name} problems in used cars: complaints to NHTSA by model year",
                 f"Which 2015-2023 used cars have the most owner complaints about {name.lower()}, by model year and model, from NHTSA records.",
                 body, 2, f"{SITE_URL}/problems/{slug}/",
                 crumbs=[("Rankings", f"{SITE_URL}/rankings/"), (f"{name} complaints", f"{SITE_URL}/problems/{slug}/")])


# ---------------------------------------------------------------- model page extras

def model_extras(key, groups, types, areas):
    """HTML for a model page: its most common problem areas and links to rival comparisons."""
    cnt = Counter()
    for c in groups[key]:
        cnt.update(areas.get(c["slug"], {}))
    out = ""
    if cnt:
        items = " · ".join(f'<a href="../../problems/{s}/">{esc(AREA_NAME[s])}</a> {k:,}' for s, k in cnt.most_common(5))
        out += f"    <h2>Most reported problem areas</h2>\n    <p>All years added up: {items}.</p>\n"
    riv = rivals(groups, types)[key]
    if riv:
        links = " · ".join(f'<a href="../../compare/{compare_slug(key, r)}/">{esc(r[1])}</a>' for r in riv)
        out += f"    <h2>Compare with</h2>\n    <p>{links}</p>\n"
    return out


def build_guides(site, cars, groups, types, built, shell, db_path):
    """Write every compare, ranking and problem page. Returns the relative URLs for the sitemap."""
    areas, exact = area_counts(site, db_path, cars)
    types_of = lambda c: types[(c["make"], c["model"])]
    urls = []

    def write(rel, text):
        out = site / rel
        out.mkdir(parents=True, exist_ok=True)
        (out / "index.html").write_text(text, encoding="utf-8")
        urls.append(rel + "/")

    for t in TYPE_ORDER:
        for a, b in combinations(sorted(k for k in groups if types[k] == t), 2):
            write(f"compare/{compare_slug(a, b)}", compare_page(a, b, groups, areas, built, shell))
    write("compare", compare_index(groups, types, shell))
    for spec in RANKINGS:
        write(f"rankings/{spec[0]}", ranking_page(spec, cars, types_of, built, shell))
    write("rankings/crash-test-5-stars", five_star_page(cars, types_of, built, shell))
    write("rankings", rankings_index(shell))
    for area in PROBLEM_AREAS:
        write(f"problems/{area[0]}", problem_page(area, cars, areas, groups, built, shell, exact))
    return urls, areas
