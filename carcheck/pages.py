"""Static pages for search engines and sharing: one page per car (/cars/<slug>/), one per
model with every year side by side (/models/<make-model>/), a models index, the About page,
sitemap.xml and robots.txt.

Car pages reuse site/index.html, so they look and work exactly like the main page: app.js sees
the cbrc-slug tag and opens that car. A plain-text summary is written into the page too, so
the numbers are there before any JavaScript runs (search engines, link previews, slow phones).

    python -m carcheck.pages          # after carcheck.build
"""
import html
import json
import re
from pathlib import Path

from . import guides
from .config import DB_PATH, ROOT, SITE_URL
from .guides import model_slug

SITE = ROOT / "site"
esc = html.escape


def fmt(x):
    return "–" if x is None else f"{x:,.0f}" if isinstance(x, (int, float)) else esc(str(x))


def car_summary(c):
    """One paragraph of plain facts for the car page and its meta description."""
    parts = [f"{c['recalls']} recall{'s' if c['recalls'] != 1 else ''}"]
    if c["park_it"]:
        parts[-1] += f" ({c['park_it']} telling owners to park the car until it's fixed)"
    parts.append(f"{c['complaints']:,} owner complaints to NHTSA")
    if c.get("top_problem"):
        parts[-1] += f", most often about the {c['top_problem'].lower()}"
    if c.get("best_overall_stars"):
        parts.append(f"a best overall crash rating of {c['best_overall_stars']} of 5 stars")
    if c.get("best_mpg"):
        unit = "MPGe" if c.get("electric") else "mpg"
        rng = f"{c['worst_mpg']:.0f} to {c['best_mpg']:.0f}" if c.get("worst_mpg") and c["worst_mpg"] != c["best_mpg"] else f"{c['best_mpg']:.0f}"
        parts.append(f"EPA combined fuel economy of {rng} {unit}")
    return f"The {c['year']} {c['make']} {c['model']} has " + ", ".join(parts[:-1]) + (", and " if len(parts) > 1 else "") + parts[-1] + "."


def page_from_template(template, depth, title, description, canonical, slug="", top_html="", body_class=""):
    up = "../" * depth
    t = template
    t = re.sub(r"<title>.*?</title>", f"<title>{esc(title)}</title>", t, flags=re.S)
    t = re.sub(r'<meta name="description" content="[^"]*">', f'<meta name="description" content="{esc(description)}">', t)
    t = t.replace('<meta name="cbrc-base" content="./">',
                  f'<meta name="cbrc-base" content="{up}">' + (f'\n  <meta name="cbrc-slug" content="{slug}">' if slug else "")
                  + f'\n  <link rel="canonical" href="{canonical}">'
                  + f'\n  <meta property="og:title" content="{esc(title)}">\n  <meta property="og:description" content="{esc(description)}">')
    for ref in ("styles.css", "app.js", "analytics.js", "about/", "models/", "compare/", "rankings/", "data/cars.csv"):
        t = t.replace(f'"{ref}"', f'"{up}{ref}"')
    t = t.replace('href="./"', f'href="{up}"')
    for anchor in ("#all", "#recent"):
        t = t.replace(f'href="{anchor}"', f'href="{up}{anchor}"')
    if top_html:
        t = t.replace('<article id="car" aria-live="polite"></article>', f'<article id="car" aria-live="polite">{top_html}</article>')
    if body_class:
        t = t.replace("<body>", f'<body class="{body_class}">')
    return t


def shell(title, description, body, depth, canonical, crumbs=None):
    """Simple static page in the site's style (About, model pages)."""
    up = "../" * depth
    ld = ""
    if crumbs:
        items = [{"@type": "ListItem", "position": 1, "name": "Car-Buying Reality Check", "item": f"{SITE_URL}/"}]
        items += [{"@type": "ListItem", "position": i, "name": name, "item": url} for i, (name, url) in enumerate(crumbs, 2)]
        ld = ('\n  <script type="application/ld+json">'
              + json.dumps({"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": items}).replace("</", "<\\/")
              + "</script>")
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
  <title>{esc(title)}</title>
  <meta name="description" content="{esc(description)}">
  <link rel="canonical" href="{canonical}">
  <meta property="og:title" content="{esc(title)}">
  <meta property="og:description" content="{esc(description)}">{ld}
  <meta name="theme-color" content="#16181a">
  <meta name="cbrc-analytics" content="">
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Archivo:wdth,wght@62..125,400..800&family=JetBrains+Mono:wght@400;600&display=swap" rel="stylesheet">
  <link rel="stylesheet" href="{up}styles.css">
  <script src="{up}analytics.js" defer></script>
</head>
<body>
  <header class="mast">
    <a class="brand" href="{up}">Car-Buying <span>Reality Check</span></a>
    <span class="mast-meta"></span>
    <nav><a href="{up}#all">All cars</a><a href="{up}models/">Models</a><a href="{up}compare/">Compare</a><a href="{up}rankings/">Rankings</a><a href="{up}about/">About</a></nav>
  </header>
  <main class="page">
{body}
  </main>
  <footer class="foot"><p>Data: NHTSA recalls, complaints and 5-Star Safety Ratings; EPA FuelEconomy.gov. Complaints are unverified owner reports.
    Always check a specific car's VIN at <a href="https://www.nhtsa.gov/recalls">nhtsa.gov/recalls</a>. Not affiliated with NHTSA, the EPA or any automaker.</p></footer>
</body>
</html>
"""


def model_page(make, model, cars, built, extras=""):
    cars = sorted(cars, key=lambda c: c["year"])
    rows = "".join(
        f'<tr><td><a href="../../cars/{c["slug"]}/">{c["year"]}</a></td><td class="n">{c["recalls"]}</td>'
        f'<td class="n">{c["park_it"] or ""}</td><td class="n">{fmt(c["complaints"])}</td><td class="n">{fmt(c["first_3_years"])}</td>'
        f'<td class="n">{fmt(c["crashes"])}</td><td class="n">{fmt(c["fires"])}</td>'
        f'<td class="n">{str(c["best_overall_stars"]) + "★" if c["best_overall_stars"] else "–"}</td>'
        f'<td class="n">{fmt(c["best_mpg"])}</td></tr>' for c in cars)
    counted = [c for c in cars if c["first_3_years"] is not None]
    facts = ""
    if len(counted) >= 2:
        lo = min(counted, key=lambda c: c["first_3_years"]); hi = max(counted, key=lambda c: c["first_3_years"])
        facts = (f"<p>Counting only complaints filed in each model year's first three years, so every year gets the same time, "
                 f"the {lo['year']} has the fewest ({lo['first_3_years']:,}) and the {hi['year']} the most ({hi['first_3_years']:,}) "
                 f"of the years listed here. These are raw counts, not adjusted for how many of each year were sold.</p>")
    years = f"{cars[0]['year']} to {cars[-1]['year']}"
    title = f"{make} {model} by model year: recalls, complaints, crash tests ({years})"
    desc = f"Every {make} {model} model year from {years} side by side: NHTSA recalls, owner complaints, crash-test stars and EPA mpg."
    body = f"""    <p class="crumbs"><a href="../">All models</a></p>
    <h1>{esc(make)} {esc(model)}, {years}</h1>
    <p class="lede">Every model year in this build side by side, from NHTSA and EPA records pulled {esc(built)}. Pick a year for its full record.</p>
    {facts}
    <div class="scroll"><table class="grid"><thead><tr><th>Year</th><th class="n">Recalls</th><th class="n">Park it</th><th class="n">Complaints</th>
      <th class="n">First 3 yrs</th><th class="n">Crash</th><th class="n">Fire</th><th class="n">Crash test</th><th class="n">Best mpg</th></tr></thead>
      <tbody>{rows}</tbody></table></div>
    <p class="note">"First 3 yrs" counts complaints filed by the end of the second year after the model year. Blank means that window hasn't ended yet.
      "Park it" counts recalls where NHTSA tells owners not to drive (or to park outside) until the fix is done.</p>
{extras}"""
    return shell(title, desc, body, 2, f"{SITE_URL}/models/{model_slug(make, model)}/",
                 crumbs=[("Models", f"{SITE_URL}/models/"), (f"{make} {model}", f"{SITE_URL}/models/{model_slug(make, model)}/")])


def models_index(groups, built):
    by_make = {}
    for (make, model), cars in sorted(groups.items()):
        by_make.setdefault(make, []).append((model, cars))
    body = '    <h1>Every model in this build</h1>\n    <p class="lede">Pick a model to see all its years side by side.</p>\n'
    for make, models in by_make.items():
        links = " · ".join(f'<a href="{model_slug(make, m)}/">{esc(m)}</a> <span class="quiet">({min(c["year"] for c in cs)}–{max(c["year"] for c in cs)})</span>'
                           for m, cs in models)
        body += f"    <h2>{esc(make)}</h2>\n    <p>{links}</p>\n"
    return shell("All models: recalls, complaints and crash tests by year", "Popular used cars from 2015 to 2023, each model's years side by side.",
                 body, 1, f"{SITE_URL}/models/", crumbs=[("Models", f"{SITE_URL}/models/")])


def build_pages(site=SITE, db_path=DB_PATH):
    data = json.loads((site / "data" / "index.json").read_text(encoding="utf-8"))
    cars, built = data["cars"], data["built"]
    template = (site / "index.html").read_text(encoding="utf-8")
    groups = {}
    for c in cars:
        groups.setdefault((c["make"], c["model"]), []).append(c)

    for c in cars:
        name = f"{c['year']} {c['make']} {c['model']}"
        summary = car_summary(c)
        top = (f'<div class="seo"><p class="crumbs"><a href="../../models/{model_slug(c["make"], c["model"])}/">All {esc(c["make"])} {esc(c["model"])} years</a></p>'
               f'<h2>{esc(name)}</h2><p>{esc(summary)}</p><p class="note">Source: NHTSA and EPA records pulled {esc(built)}. Loading the full record…</p></div>')
        out = site / "cars" / c["slug"]
        out.mkdir(parents=True, exist_ok=True)
        (out / "index.html").write_text(page_from_template(
            template, 2, f"{name}: recalls, complaints, crash tests and mpg",
            summary[:300], f"{SITE_URL}/cars/{c['slug']}/", c["slug"], top, "carpage"), encoding="utf-8")

    types = {(c["make"], c["model"]): c.get("type") or "car" for c in cars}
    guide_urls, areas = guides.build_guides(site, cars, groups, types, built, shell, db_path)

    for (make, model), cs in groups.items():
        out = site / "models" / model_slug(make, model)
        out.mkdir(parents=True, exist_ok=True)
        extras = guides.model_extras((make, model), groups, types, areas)
        (out / "index.html").write_text(model_page(make, model, cs, built, extras), encoding="utf-8")
    (site / "models" / "index.html").write_text(models_index(groups, built), encoding="utf-8")

    about = (ROOT / "docs" / "about.html").read_text(encoding="utf-8")
    (site / "about").mkdir(exist_ok=True)
    (site / "about" / "index.html").write_text(shell("About the data · Car-Buying Reality Check",
        "Where the numbers come from, how car names are matched across agencies, and what the numbers don't tell you.",
        about, 1, f"{SITE_URL}/about/"), encoding="utf-8")

    urls = ["", "about/", "models/"] + [f"models/{model_slug(*k)}/" for k in sorted(groups)] + [f"cars/{c['slug']}/" for c in cars] + guide_urls
    (site / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "".join(f"  <url><loc>{SITE_URL}/{u}</loc><lastmod>{built}</lastmod></url>\n" for u in urls) + "</urlset>\n", encoding="utf-8")
    (site / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {SITE_URL}/sitemap.xml\n", encoding="utf-8")
    print(f"Pages: {len(cars)} cars, {len(groups)} models, {len(guide_urls)} compare/ranking/problem pages, sitemap with {len(urls)} URLs")


if __name__ == "__main__":
    import sys
    build_pages(Path(sys.argv[1]) if len(sys.argv) > 1 else SITE)
