"""Build the site data for every car in models.csv.

    python -m carcheck.build                 # all cars in models.csv
    python -m carcheck.build --only "2017,Honda,CR-V"
    python -m carcheck.build --skip-fuel     # don't try FuelEconomy.gov (keeps last good fuel data)

Each car gets site/data/cars/<slug>.json; the list page uses site/data/index.json.
If NHTSA fails for a car, its page is rebuilt from the last good copy in data/cars.db and
marked with the date of that data, so one bad night never removes cars from the site.
"""
import argparse
import csv
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta
from pathlib import Path

from . import db, fueleconomy, nhtsa
from .config import DB_PATH, FUEL_ZIP, MODELS_CSV, PAUSE_SECONDS, SITE_DATA_DIR

RECENT_DAYS = 120   # "recent recalls" panel: recalls NHTSA received in the last four months
SUMMARY_CHARS = 700


def slug(year, make, model):
    return re.sub(r"[^a-z0-9]+", "-", f"{year} {make} {model}".lower()).strip("-")


def read_models(path):
    with open(path, newline="", encoding="utf-8") as f:
        rows = [(int(r["year"]), r["make"].strip(), r["model"].strip()) for r in csv.DictReader(f)
                if (r.get("year") or "").strip().isdigit()]
    seen, out = set(), []
    for r in rows:  # drop accidental duplicate lines
        if slug(*r) not in seen:
            seen.add(slug(*r)); out.append(r)
    return out


def read_types(path):
    """The optional 'type' column of models.csv (car, suv, truck, van), for the site's filter."""
    with open(path, newline="", encoding="utf-8") as f:
        return {slug(r["year"], r["make"].strip(), r["model"].strip()): (r.get("type") or "").strip() or None
                for r in csv.DictReader(f) if (r.get("year") or "").strip().isdigit()}


def load_fuel(skip):
    if skip:
        return None, "skipped"
    try:
        return fueleconomy.read_bulk(fueleconomy.download_bulk(FUEL_ZIP)), None
    except RuntimeError as err:
        print(f"Fuel data unavailable this run, keeping last good copy: {err}")
        return None, str(err)[:200]


def make_report(year, make, model, recalls, complaints, ratings, fuel, names, built, today,
                stale_since=None, fuel_error=None, seen=None):
    seen = seen or {}
    for r in recalls:
        r["first_seen"] = seen.get(r["campaign"], today.isoformat())
    recent = sorted(complaints, key=lambda c: c["filed"], reverse=True)[:10]
    return {
        "slug": slug(year, make, model), "year": year, "make": make, "model": model,
        "nhtsa_names": names,
        "recalls": recalls,
        "complaints": nhtsa.summarize_complaints(complaints, model_year=year, today_year=today.year),
        "recent_complaints": [{**c, "summary": c["summary"][:SUMMARY_CHARS] + ("…" if len(c["summary"]) > SUMMARY_CHARS else "")}
                              for c in recent],
        "ratings": ratings,
        "fuel": fuel,
        "fuel_error": fuel_error,
        "built": built,
        "stale_since": stale_since,
    }


def build_car(year, make, model, skip_fuel=False, bulk=None):
    """One car, live, for the terminal report. Returns (report, complaints)."""
    recalls, complaints, ratings, names = nhtsa.fetch_all(year, make, model)
    if not recalls and not complaints:
        raise RuntimeError(f"NHTSA has no records for {year} {make} {model}; check the model name NHTSA uses")
    fuel_error = None
    if bulk is None and not skip_fuel:
        bulk, fuel_error = load_fuel(False)
    fuel = fueleconomy.vehicles_for(bulk, year, make, model) if bulk else []
    today = date.today()
    return make_report(year, make, model, recalls, complaints, ratings, fuel, names, today.isoformat(), today,
                       fuel_error=fuel_error), complaints


def index_row(r, vtype=None):
    cp = r["complaints"]
    mpg = [f["mpg_combined"] for f in r["fuel"] if f["mpg_combined"]]
    cost = [f["annual_fuel_cost"] for f in r["fuel"] if f["annual_fuel_cost"]]
    overall = [x["overall"] for x in r["ratings"] if x["overall"]]
    classes = [f["class"] for f in r["fuel"] if f.get("class")]
    return {
        "slug": r["slug"], "year": r["year"], "make": r["make"], "model": r["model"],
        "type": vtype,
        "class": max(set(classes), key=classes.count) if classes else None,
        "recalls": len(r["recalls"]),
        "park_it": sum(1 for x in r["recalls"] if x["park_it"] or x["park_outside"]),
        "complaints": cp["total"], "first_3_years": cp["first_3_years"],
        "crashes": cp["crashes"], "fires": cp["fires"], "injuries": cp["injuries"], "deaths": cp["deaths"],
        "top_problem": cp["top_components"][0][0] if cp["top_components"] else None,
        "best_overall_stars": max(overall) if overall else None,
        "best_mpg": max(mpg) if mpg else None, "worst_mpg": min(mpg) if mpg else None,
        "lowest_fuel_cost": min(cost) if cost else None,
        "electric": any(f.get("electric") for f in r["fuel"]),
        "stale_since": r["stale_since"],
    }


def recent_recalls(reports, today, prior_slugs):
    """Recalls NHTSA received recently, one entry per campaign with every car it covers.
    'new' means this build is the first to see it for a car that was already in last week's build."""
    cutoff = (today - timedelta(days=RECENT_DAYS)).isoformat()
    by = {}
    for r in reports:
        for x in r["recalls"]:
            fresh = x["first_seen"] == today.isoformat() and r["slug"] in prior_slugs
            if x["date"] >= cutoff or fresh:
                e = by.setdefault(x["campaign"], {k: x[k] for k in ("campaign", "date", "component", "summary", "park_it")}
                                  | {"cars": [], "new": False})
                e["cars"].append(r["slug"]); e["new"] = e["new"] or fresh
    out = sorted(by.values(), key=lambda e: e["date"], reverse=True)
    return sorted(out, key=lambda e: not e["new"])[:60]   # new first, then newest NHTSA date


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--models", type=Path, default=MODELS_CSV)
    p.add_argument("--only", help='one car as "YEAR,Make,Model"')
    p.add_argument("--skip-fuel", action="store_true")
    p.add_argument("--db", type=Path, default=DB_PATH)
    p.add_argument("--out", type=Path, default=SITE_DATA_DIR)
    p.add_argument("--from-db", action="store_true", help="rebuild the site files from the database only (no NHTSA calls)")
    p.add_argument("--workers", type=int, default=4, help="cars fetched at the same time (be polite: NHTSA is a free, shared API)")
    args = p.parse_args(argv)

    cars = [tuple(x.strip() for x in args.only.split(","))] if args.only else read_models(args.models)
    cars = [(int(y), m, md) for y, m, md in cars]
    today = date.today()
    conn = db.connect(args.db)
    prior = {row["slug"] for row in conn.execute("SELECT slug FROM cars")}
    bulk, fuel_error = load_fuel(args.skip_fuel)
    (args.out / "cars").mkdir(parents=True, exist_ok=True)
    reports, failures, stale = [], [], []

    def fetch(car):
        """Network step, run in a few threads at once. Returns (car, data or None, error text)."""
        if args.from_db:
            return car, None, None
        try:
            got = nhtsa.fetch_all(*car)
            if not got[0] and not got[1]:
                raise RuntimeError("NHTSA has no records under this name; check the model name NHTSA uses")
            return car, got, None
        except RuntimeError as err:
            return car, None, str(err)[:160]
        finally:
            time.sleep(PAUSE_SECONDS)

    done = 0
    with ThreadPoolExecutor(max_workers=1 if args.from_db else args.workers) as pool:
        futures = [pool.submit(fetch, c) for c in cars]
        for f in as_completed(futures):   # database writes stay on this one thread
            (year, make, model), fresh, err = f.result()
            done += 1
            s = slug(year, make, model)
            print(f"[{done}/{len(cars)}] {year} {make} {model}", flush=True)
            if err:
                print(f"    NHTSA failed: {err}")
            old = db.load_car(conn, s)
            if fresh:
                recalls, complaints, ratings, names = fresh
                built, stale_since = today.isoformat(), None
            elif old:
                recalls, complaints, ratings, names = old["recalls"], old["complaints"], old["ratings"], old["nhtsa_names"]
                built, stale_since = old["built"], (None if args.from_db else old["built"])
                if stale_since:
                    stale.append(s); print(f"    using last good data from {old['built']}")
            else:
                failures.append(f"{year} {make} {model}")
                continue
            if bulk is not None:
                fuel, ferr = fueleconomy.vehicles_for(bulk, year, make, model), None
            else:
                fuel, ferr = (old["fuel"] if old else []), (None if old and old["fuel"] else fuel_error)
            report = make_report(year, make, model, recalls, complaints, ratings, fuel, names, built, today,
                                 stale_since, ferr, db.first_seen(conn, s))
            if fresh or (bulk is not None and old):
                db.save_car(conn, report, complaints)
                seen = db.first_seen(conn, s)
                report["recalls"] = [dict(x, first_seen=seen.get(x["campaign"], x["first_seen"])) for x in report["recalls"]]
            (args.out / "cars" / f"{s}.json").write_text(
                json.dumps(report, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            report.pop("recent_complaints")  # keep memory low; the index and recent list don't need them
            reports.append(report)
            print(f"    {len(recalls)} recalls, {report['complaints']['total']} complaints, "
                  f"{len(ratings)} rated variants, {len(fuel)} EPA configs")

    if not reports:
        raise SystemExit("No cars built; not overwriting the site index.")
    types = read_types(args.models) if args.models.exists() else {}
    index = [index_row(r, types.get(r["slug"])) for r in reports]
    index_path = args.out / "index.json"
    if args.only and index_path.exists():  # one-car rebuild: merge into the existing index
        old_index = json.loads(index_path.read_text(encoding="utf-8"))["cars"]
        index += [c for c in old_index if c["slug"] not in {i["slug"] for i in index}]
    index.sort(key=lambda r: (r["make"], r["model"], r["year"]))
    if len(index) < 0.8 * len(cars) and not args.only:
        raise SystemExit(f"Only {len(index)} of {len(cars)} cars built; not publishing a site that lost cars.")
    index_path.write_text(json.dumps({
        "built": today.isoformat(), "cars": index, "failed": failures, "stale": stale,
        "fuel_ok": bulk is not None,
    }, separators=(",", ":")), encoding="utf-8")
    if not args.only:
        (args.out / "recent.json").write_text(json.dumps(
            {"built": today.isoformat(), "days": RECENT_DAYS, "recalls": recent_recalls(reports, today, set() if args.from_db else prior)},
            ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        write_csv(index, args.out / "cars.csv")
    if not args.only:
        conn.execute("VACUUM")  # rebuilt cars leave free pages behind; keeps the published copy small
    print(f"Done: {len(index)} cars, {len(stale)} from last good data, {len(failures)} failed")
    if failures:
        print("Failed:", "; ".join(failures))


def write_csv(index, path):
    cols = ["year", "make", "model", "type", "class", "recalls", "park_it", "complaints", "first_3_years", "crashes", "fires",
            "injuries", "deaths", "top_problem", "best_overall_stars", "best_mpg", "worst_mpg", "lowest_fuel_cost", "electric"]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader(); w.writerows(index)


if __name__ == "__main__":
    main()
