"""SQLite storage, for analysis in DB Browser, SQL or Power BI, and as the fallback when a
source is down: if NHTSA fails for one car, the build rebuilds that car's page from here.

The database is not kept in git. Each GitHub Actions run downloads the copy the live site
published last week, so recall_seen (when each recall first showed up) keeps its history.
"""
import json
import sqlite3

SCHEMA_VERSION = 2

SCHEMA = """
CREATE TABLE IF NOT EXISTS cars (
    slug TEXT PRIMARY KEY, year INTEGER, make TEXT, model TEXT, built TEXT,
    nhtsa_names TEXT, fuel_error TEXT
);
CREATE TABLE IF NOT EXISTS recalls (
    slug TEXT, campaign TEXT, date TEXT, component TEXT, summary TEXT,
    consequence TEXT, remedy TEXT, park_it INTEGER, park_outside INTEGER,
    PRIMARY KEY (slug, campaign)
);
-- Never cleared on rebuild: the first build that saw each recall for each car.
CREATE TABLE IF NOT EXISTS recall_seen (
    slug TEXT, campaign TEXT, first_seen TEXT, PRIMARY KEY (slug, campaign)
);
CREATE TABLE IF NOT EXISTS complaints (
    slug TEXT, odi INTEGER, filed TEXT, crash INTEGER, fire INTEGER,
    injuries INTEGER, deaths INTEGER, summary TEXT,
    PRIMARY KEY (slug, odi)
);
-- One row per complaint per component, because one complaint can name several.
CREATE TABLE IF NOT EXISTS complaint_components (
    slug TEXT, odi INTEGER, component TEXT
);
CREATE TABLE IF NOT EXISTS ratings (
    slug TEXT, vehicle_id INTEGER, variant TEXT, overall INTEGER, front INTEGER,
    side INTEGER, rollover INTEGER, rollover_risk REAL,
    PRIMARY KEY (slug, vehicle_id)
);
CREATE TABLE IF NOT EXISTS fuel (
    slug TEXT, epa_id INTEGER, epa_model TEXT, option TEXT, mpg_city REAL,
    mpg_highway REAL, mpg_combined REAL, annual_fuel_cost REAL, fuel_type TEXT,
    electric INTEGER, class TEXT,
    PRIMARY KEY (slug, epa_id)
);
CREATE INDEX IF NOT EXISTS ix_cc ON complaint_components (slug, component);
"""


def connect(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    if version and version < SCHEMA_VERSION:
        # An older layout (the starter's). Keep the recall history, rebuild everything else.
        seen = []
        if conn.execute("SELECT 1 FROM sqlite_master WHERE name='recall_seen'").fetchone():
            seen = conn.execute("SELECT * FROM recall_seen").fetchall()
        for (t,) in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
            conn.execute(f"DROP TABLE {t}")
        conn.executescript(SCHEMA)
        conn.executemany("INSERT INTO recall_seen VALUES (?,?,?)", [tuple(r) for r in seen])
    else:
        conn.executescript(SCHEMA)
    conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
    conn.commit()
    return conn


def save_car(conn, r, complaints):
    s = r["slug"]
    for table in ("recalls", "complaints", "complaint_components", "ratings", "fuel"):
        conn.execute(f"DELETE FROM {table} WHERE slug = ?", (s,))  # rebuild this car cleanly
    conn.execute("INSERT OR REPLACE INTO cars VALUES (?,?,?,?,?,?,?)",
                 (s, r["year"], r["make"], r["model"], r["built"], json.dumps(r["nhtsa_names"]), r.get("fuel_error")))
    conn.executemany("INSERT OR REPLACE INTO recalls VALUES (?,?,?,?,?,?,?,?,?)", [
        (s, x["campaign"], x["date"], x["component"], x["summary"], x["consequence"], x["remedy"],
         x["park_it"], x["park_outside"]) for x in r["recalls"]])
    conn.executemany("INSERT OR IGNORE INTO recall_seen VALUES (?,?,?)", [
        (s, x["campaign"], r["built"]) for x in r["recalls"]])
    conn.executemany("INSERT OR REPLACE INTO complaints VALUES (?,?,?,?,?,?,?,?)", [
        (s, c["odi"], c["filed"], c["crash"], c["fire"], c["injuries"], c["deaths"], c["summary"]) for c in complaints])
    conn.executemany("INSERT INTO complaint_components VALUES (?,?,?)", [
        (s, c["odi"], comp) for c in complaints for comp in c["components"]])
    conn.executemany("INSERT OR REPLACE INTO ratings VALUES (?,?,?,?,?,?,?,?)", [
        (s, x["vehicle_id"], x["variant"], x["overall"], x["front"], x["side"], x["rollover"], x["rollover_risk"])
        for x in r["ratings"]])
    conn.executemany("INSERT OR REPLACE INTO fuel VALUES (?,?,?,?,?,?,?,?,?,?,?)", [
        (s, f["epa_id"], f["epa_model"], f["option"], f["mpg_city"], f["mpg_highway"], f["mpg_combined"],
         f["annual_fuel_cost"], f["fuel_type"], int(bool(f.get("electric"))), f.get("class", "")) for f in r["fuel"]])
    conn.commit()


def first_seen(conn, slug):
    return {row["campaign"]: row["first_seen"] for row in
            conn.execute("SELECT campaign, first_seen FROM recall_seen WHERE slug = ?", (slug,))}


def load_car(conn, slug):
    """The last good data for one car, in the same shape the NHTSA/EPA steps return.
    Returns None if this car was never built."""
    car = conn.execute("SELECT * FROM cars WHERE slug = ?", (slug,)).fetchone()
    if not car:
        return None
    q = lambda sql: [dict(r) for r in conn.execute(sql, (slug,))]
    recalls = q("SELECT campaign, date, component, summary, consequence, remedy, park_it, park_outside "
                "FROM recalls WHERE slug = ? ORDER BY date DESC")
    for r in recalls:
        r["park_it"], r["park_outside"] = bool(r["park_it"]), bool(r["park_outside"])
    comps = {}
    for row in conn.execute("SELECT odi, component FROM complaint_components WHERE slug = ?", (slug,)):
        comps.setdefault(row["odi"], []).append(row["component"])
    complaints = q("SELECT odi, filed, crash, fire, injuries, deaths, summary FROM complaints WHERE slug = ?")
    for c in complaints:
        c["crash"], c["fire"] = bool(c["crash"]), bool(c["fire"])
        c["components"] = comps.get(c["odi"], [])
    ratings = q("SELECT variant, vehicle_id, overall, front, side, rollover, rollover_risk FROM ratings WHERE slug = ? ORDER BY rowid")
    fuel = q("SELECT epa_id, epa_model, option, mpg_city, mpg_highway, mpg_combined, annual_fuel_cost, fuel_type, "
             "electric, class FROM fuel WHERE slug = ? ORDER BY rowid")
    for f in fuel:
        f["electric"] = bool(f["electric"])
    return {"built": car["built"], "nhtsa_names": json.loads(car["nhtsa_names"] or "[]"),
            "recalls": recalls, "complaints": complaints, "ratings": ratings, "fuel": fuel}
