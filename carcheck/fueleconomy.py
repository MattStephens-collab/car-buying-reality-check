"""EPA fuel economy from FuelEconomy.gov.

Main source: the bulk file https://www.fueleconomy.gov/feg/epadata/vehicles.csv.zip, one
download (about 2 MB) with every car EPA has tested since 1984. That's one request per build
instead of hundreds of small web-service calls, so a maintenance window can only fail one step.
The column names (city08, comb08, fuelCost08, ...) are documented at
https://www.fueleconomy.gov/feg/ws/index.shtml#vehicle and are the same in the web service.

EPA names models differently from NHTSA ("CR-V AWD", "Silverado C15 2WD"), so models are
matched with the rules in names.py.
"""
import csv
import io
import time
import zipfile
from pathlib import Path

import requests

from .config import FUEL_BULK, FUEL, TIMEOUT, USER_AGENT
from .http import get_json
from .names import epa_match

JSON = {"Accept": "application/json"}


def download_bulk(dest: Path, max_age_days=6, retries=3):
    """Download vehicles.csv.zip unless a recent copy is already on disk. Returns the path,
    or raises RuntimeError (the site is down for maintenance fairly often at night)."""
    if dest.exists() and time.time() - dest.stat().st_mtime < max_age_days * 86400:
        return dest
    last = None
    for attempt in range(1, retries + 1):
        try:
            r = requests.get(FUEL_BULK, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT)
            r.raise_for_status()
            if not r.content.startswith(b"PK"):
                raise ValueError("not a zip file (maintenance page?)")
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(r.content)
            return dest
        except (requests.RequestException, ValueError) as err:
            last = err
            if attempt < retries:
                time.sleep(10 * attempt)
    if dest.exists():  # stale beats nothing: EPA figures for old model years rarely change
        return dest
    raise RuntimeError(f"FuelEconomy.gov bulk file unavailable: {last}")


def read_bulk(source):
    """Rows from vehicles.csv (inside the zip, or a plain .csv for tests), grouped by (year, make)."""
    source = Path(source)
    if source.suffix == ".zip":
        with zipfile.ZipFile(source) as z:
            name = next(n for n in z.namelist() if n.endswith(".csv"))
            text = z.read(name).decode("utf-8-sig", errors="replace")
    else:
        text = source.read_text(encoding="utf-8-sig")
    by = {}
    for row in csv.DictReader(io.StringIO(text)):
        try:
            key = (int(row["year"]), row["make"].strip().lower())
        except (KeyError, ValueError):
            continue
        by.setdefault(key, []).append(row)
    return by


def vehicles_for(bulk, year, make, model):
    """Every EPA configuration that matches one car, best (exact name) first."""
    rows = bulk.get((int(year), make.lower()), [])
    names = epa_match(make, model, sorted({r["model"] for r in rows}))
    out = []
    for name in names:
        for r in rows:
            if r["model"] == name:
                out.append(parse_vehicle(r, name, option_text(r)))
    return out


def option_text(r):
    """'Automatic (AV-S7), 4 cyl, 1.5 L, AWD' from the bulk columns."""
    parts = [r.get("trany", "")]
    if r.get("cylinders"):
        parts.append(f"{r['cylinders']} cyl")
    if r.get("displ"):
        parts.append(f"{r['displ']} L")
    parts.append(r.get("drive", ""))
    if r.get("atvType"):
        parts.append(r["atvType"])
    return ", ".join(p for p in parts if p)


def parse_vehicle(v, epa_model="", option=""):
    def num(k):
        try:
            x = float(v.get(k))
            return x if x > 0 else None
        except (TypeError, ValueError):
            return None
    atv = (v.get("atvType") or "").strip()
    return {
        "epa_id": int(v["id"]) if str(v.get("id", "")).isdigit() else v.get("id"),
        "epa_model": epa_model or v.get("model", ""),
        "option": option,
        "mpg_city": num("city08"),
        "mpg_highway": num("highway08"),
        "mpg_combined": num("comb08"),          # for electric cars EPA reports MPGe here
        "annual_fuel_cost": num("fuelCost08"),  # EPA's estimate at its stated fuel price and 15,000 miles
        "fuel_type": v.get("fuelType", "") or v.get("fuelType1", ""),
        "electric": atv == "EV",
        "class": v.get("VClass", ""),
    }


# --- Web service (kept for one-off lookups; the build uses the bulk file) ---------------------

def menu_items(payload):
    """The web service returns a list for several items but a bare object for exactly one."""
    items = (payload or {}).get("menuItem") or []
    if isinstance(items, dict):
        items = [items]
    return [(i.get("text", ""), str(i.get("value", ""))) for i in items]


def fetch_vehicles(year, make, model):
    epa_models = [t for t, _ in menu_items(get_json(f"{FUEL}/vehicle/menu/model",
                                                    params={"year": year, "make": make}, headers=JSON))]
    out = []
    for epa_model in epa_match(make, model, epa_models):
        opts = menu_items(get_json(f"{FUEL}/vehicle/menu/options",
                                   params={"year": year, "make": make, "model": epa_model}, headers=JSON))
        for text, vid in opts:
            out.append(parse_vehicle(get_json(f"{FUEL}/vehicle/{vid}", headers=JSON), epa_model, text))
    return out
