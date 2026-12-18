# Car-Buying Reality Check

**What does the government already know about the used car you're about to buy?**
Pick a year, make and model (or paste a VIN) and see its recalls, what owners complain about and how often,
NHTSA crash-test stars and EPA fuel economy on one page. Compare up to three cars, and see every model year
of a model side by side.

**Live site:** https://mattstephens-collab.github.io/car-buying-reality-check/

> v0.2: 428 popular used cars (49 models, 2015–2023), rebuilt every Monday by GitHub Actions.

## Project charter

| | |
|---|---|
| **Problem** | Recall, complaint, crash-test and fuel data are public but spread across separate government sites that name cars differently. Most buyers never look. |
| **Users** | People shopping for a used car; small used-car lots checking their stock. |
| **Goal** | One fast, free page per car, built only from official data. No invented "reliability score": every number is a count or a rating an agency published. |
| **Out of scope (v1)** | Prices, listings, accident history, user accounts. |
| **Success measures** | Weekly rebuild runs unattended; a failed source never removes cars from the site; car pages load in under 2 seconds on a phone; name matching documented and tested. |

## How it works

```
NHTSA recalls / complaints / ratings ─┐                                   ┌─> JSON per car ─> static site (GitHub Pages)
NHTSA product names (name variants) ──┼─> Python build (weekly, Actions) ─┼─> per-car and per-model pages, sitemap
EPA vehicles.csv (FuelEconomy.gov) ───┘          ▲                        └─> SQLite (cars.db) ─> SQL / Power BI
                                                 └── last week's cars.db, downloaded from the live site
NHTSA vPIC ──> VIN decoding, in the visitor's browser
```

| Source | What it adds |
|---|---|
| [NHTSA Datasets and APIs](https://www.nhtsa.gov/nhtsa-datasets-and-apis) | Recalls, owner complaints, 5-Star Safety Ratings, and the list of model names NHTSA files records under |
| [NHTSA vPIC](https://vpic.nhtsa.dot.gov/api/) | VIN decoding (on the site and in `carcheck.report --vin`) |
| [EPA FuelEconomy.gov](https://www.fueleconomy.gov/feg/download.shtml) | City, highway and combined mpg (MPGe for electric cars) and EPA's yearly fuel-cost estimate, from the complete `vehicles.csv` file |

No API keys are needed.

## Decisions worth explaining

- **Name matching is the real problem.** NHTSA files the same truck under "1500", "1500 CREW CAB" and "1500 QUAD CAB"; the EPA calls a Silverado
  "Silverado C15 2WD". The build asks NHTSA which names have complaints or recalls for that make and year, keeps the ones that start with the model
  name, and removes known look-alikes (Corolla Cross, F-150 Lightning, Mustang Mach-E, Ram 1500 Classic). The rules live in `carcheck/names.py`
  with a test for each.
- **"First 3 years" instead of a score.** Raw complaint totals favor newer cars (less time on the road). Counting complaints filed by the end of the
  second year after the model year gives every year the same window, using only real counts.
- **No sales adjustment.** There's no free federal source for sales by model year, so the site says complaint counts aren't adjusted instead of
  guessing.
- **One bulk file for fuel data.** FuelEconomy.gov has frequent maintenance windows. One `vehicles.csv.zip` download per run (cached, with the last
  copy kept as a fallback) replaces hundreds of web-service calls.
- **Failures don't remove cars.** If NHTSA fails for a car, its page is rebuilt from last week's database and marked with the date of that data.
  The build also refuses to publish if fewer than 80% of cars built.
- **Database carried between runs, not stored in git.** Each run downloads the previous `cars.db.gz` from the live site, which keeps the
  "first seen" date of every recall (for the "new this week" list) without weekly binary commits.

## Run it

Step-by-step setup for a fresh computer: **[SETUP.md](SETUP.md)**. Short version:

```bash
python -m venv .venv
.venv\Scripts\activate              # Mac: source .venv/bin/activate
pip install -r requirements.txt
python -m pytest -q                 # 21 offline tests
python -m carcheck.report 2017 Honda CR-V        # one car in the terminal
python -m carcheck.report --vin <17-character VIN>
python -m carcheck.build            # every car in models.csv, about 30 minutes
python -m carcheck.pages            # car pages, model pages, sitemap
python -m http.server 8000 -d site  # open http://localhost:8000
```

Add cars by adding lines to `models.csv` (`year,make,model,type`). Use NHTSA's model name, for example `Silverado 1500`, not `Silverado`.

## Layout

| Path | What it is |
|---|---|
| `carcheck/nhtsa.py` | Recalls, complaints, ratings and name variants: download, parse, summarize |
| `carcheck/names.py` | Name-matching rules shared by NHTSA and EPA steps |
| `carcheck/fueleconomy.py` | EPA bulk file: download, read, match |
| `carcheck/db.py` | SQLite schema, saving, and loading a car's last good data |
| `carcheck/build.py` | Builds every car into `site/data/` and `data/cars.db` |
| `carcheck/pages.py` | Per-car and per-model pages, About page, sitemap, robots.txt |
| `carcheck/report.py` | One-car terminal report, by name or VIN |
| `site/` | Plain HTML/CSS/JS front end |
| `sql/analysis.sql` | Nine analysis queries |
| `.github/workflows/` | Weekly refresh + deploy, and tests on every pull request |

## Roadmap

- [x] v0.1 Build, database, site with compare, tests, weekly workflow
- [x] v0.2 428 cars, NHTSA name variants, EPA bulk file, fallback to last good data, VIN lookup, model-year strip, per-car and per-model pages, recent recalls
- [ ] v0.3 Power BI report on `cars.db`: complaints by years since model year, by make
- [ ] v0.4 Live lookup for cars not in the build (vPIC + NHTSA in the browser)
- [ ] v0.5 Custom domain, Search Console, analytics

## Lessons learned

- "Silverado" returns an error from the recalls API while "Silverado 1500" works, so `models.csv` must use NHTSA's exact name.
- NHTSA splits trucks by cab, and complaints are filed under those names. The 2018 F-150 showed 124 complaints until all its names were collected (1,958 after).
  Using crash-test names to find the variants still missed some: the 2022 Ram 1500 showed **0** complaints, because they're all filed under
  "1500 CREW CAB" and "1500 QUAD CAB". Asking NHTSA's products endpoint which names have complaints found 661.
- That products endpoint quietly returns only about 15 names unless you ask for more (`max=1000`), so "Toyota 2023" seemed to have no RAV4.
- NHTSA answers "no results" with HTTP 400 and a normal JSON body (`"Count": 0`). The code treats that as an empty list, but a car with no
  recalls *and* no complaints fails loudly, because that almost always means a wrong model name.
- NHTSA writes recall dates as day/month/year and complaint dates as month/day/year in the same API family. Both are converted to ISO dates.
- FuelEconomy.gov was down for maintenance two nights in a row during development, which is why the build uses the bulk file and keeps the last good copy.
