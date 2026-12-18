"""Offline tests for name matching, the EPA bulk file, the database fallback and the
recent-recalls list. vehicles_sample.csv uses EPA's real column names with test values."""
import json
from datetime import date

from carcheck import build, db, fueleconomy, names, nhtsa
from conftest import FIXTURES, load


def test_exclusions_and_aliases():
    assert names.match_models("Corolla", ["COROLLA", "COROLLA HATCHBACK", "COROLLA CROSS"], "Toyota") == \
        ["COROLLA", "COROLLA HATCHBACK"]
    assert names.match_models("1500", ["1500", "1500 CLASSIC", "2500"], "Ram") == ["1500"]
    # The EPA alias applies to EPA names only; NHTSA's SILVERADO 2500 must not match.
    assert names.epa_match("Chevrolet", "Silverado 1500", ["Silverado C15 2WD", "Colorado 2WD"]) == ["Silverado C15 2WD"]
    assert names.match_models("Silverado 1500", ["SILVERADO 1500", "SILVERADO 2500"], "Chevrolet") == ["SILVERADO 1500"]
    assert names.epa_match("Mazda", "Mazda3", ["3 4-Door 2WD", "CX-3 2WD", "6"]) == ["3 4-Door 2WD"]


def test_bulk_file_matching():
    bulk = fueleconomy.read_bulk(FIXTURES / "vehicles_sample.csv")
    crv = fueleconomy.vehicles_for(bulk, 2017, "Honda", "CR-V")
    assert [v["epa_model"] for v in crv] == ["CR-V AWD", "CR-V FWD"]
    assert crv[1]["mpg_combined"] == 30.0 and crv[1]["annual_fuel_cost"] == 1500.0
    assert "1.5 L" in crv[0]["option"] and "All-Wheel Drive" in crv[0]["option"]
    assert fueleconomy.vehicles_for(bulk, 2017, "Chevrolet", "Silverado 1500")[0]["mpg_combined"] == 18.0
    tesla = fueleconomy.vehicles_for(bulk, 2018, "Tesla", "Model 3")[0]
    assert tesla["electric"] and tesla["mpg_combined"] == 126.0
    assert [v["epa_model"] for v in fueleconomy.vehicles_for(bulk, 2022, "Toyota", "Corolla")] == ["Corolla"]
    assert fueleconomy.vehicles_for(bulk, 2017, "Honda", "Pilot") == []


def test_zero_means_missing():
    assert fueleconomy.parse_vehicle({"comb08": "0", "fuelCost08": ""})["mpg_combined"] is None


def test_first_three_years_window():
    rows = [{"filed": d} for d in ("2016-05-01", "2018-12-31", "2019-01-02", "")]
    assert nhtsa.first_three_years(rows, 2016, 2026) == 2       # 2016 car: filed through 2018
    assert nhtsa.first_three_years(rows, 2024, 2026) is None    # window not over yet


def _car(tmp_path):
    recalls = nhtsa.parse_recalls(load("recalls_2017_crv.json"))
    complaints = nhtsa.parse_complaints(load("complaints_2017_crv.json"))
    ratings = [nhtsa.parse_rating(load("rating_11032.json")["Results"][0])]
    return recalls, complaints, ratings


def test_database_round_trip_and_first_seen(tmp_path):
    conn = db.connect(tmp_path / "cars.db")
    recalls, complaints, ratings = _car(tmp_path)
    bulk = fueleconomy.read_bulk(FIXTURES / "vehicles_sample.csv")
    fuel = fueleconomy.vehicles_for(bulk, 2017, "Honda", "CR-V")
    day1 = date(2026, 12, 7)
    r = build.make_report(2017, "Honda", "CR-V", recalls, complaints, ratings, fuel, ["CR-V"], day1.isoformat(), day1)
    db.save_car(conn, r, complaints)
    back = db.load_car(conn, "2017-honda-cr-v")
    assert len(back["recalls"]) == len(recalls) and len(back["complaints"]) == len(complaints)
    assert back["fuel"][0]["mpg_combined"] == fuel[0]["mpg_combined"]
    assert sorted(back["complaints"][0]["components"]) == sorted(
        next(c for c in complaints if c["odi"] == back["complaints"][0]["odi"])["components"])
    # A second build a week later keeps the first date each recall was seen.
    r2 = dict(r, built="2026-12-14")
    db.save_car(conn, r2, complaints)
    assert set(db.first_seen(conn, "2017-honda-cr-v").values()) == {"2026-12-07"}


def test_old_schema_is_upgraded(tmp_path):
    import sqlite3
    path = tmp_path / "old.db"
    c = sqlite3.connect(path)
    c.execute("CREATE TABLE cars (slug TEXT PRIMARY KEY, year INTEGER, make TEXT, model TEXT, built TEXT)")
    c.execute("PRAGMA user_version = 1"); c.commit(); c.close()
    conn = db.connect(path)
    cols = [r[1] for r in conn.execute("PRAGMA table_info(cars)")]
    assert "nhtsa_names" in cols


def test_build_falls_back_to_last_good_data(tmp_path, monkeypatch):
    """NHTSA down for a car that was built last week: the page comes from the database, marked stale."""
    recalls, complaints, ratings = _car(tmp_path)
    models = tmp_path / "models.csv"
    models.write_text("year,make,model\n2017,Honda,CR-V\n")
    out, dbp = tmp_path / "site", tmp_path / "cars.db"
    monkeypatch.setattr(build, "PAUSE_SECONDS", 0)
    monkeypatch.setattr(build, "load_fuel", lambda skip: (None, "down"))
    monkeypatch.setattr(nhtsa, "fetch_all", lambda y, m, md: (recalls, complaints, ratings, ["CR-V"]))
    build.main(["--models", str(models), "--out", str(out), "--db", str(dbp)])
    first = json.loads((out / "index.json").read_text())
    assert first["cars"][0]["recalls"] == len(recalls) and not first["stale"]

    def down(*a):
        raise RuntimeError("Failed to fetch after 3 tries")
    monkeypatch.setattr(nhtsa, "fetch_all", down)
    build.main(["--models", str(models), "--out", str(out), "--db", str(dbp)])
    second = json.loads((out / "index.json").read_text())
    assert second["stale"] == ["2017-honda-cr-v"]
    assert second["cars"][0]["complaints"] == len(complaints)
    car = json.loads((out / "cars" / "2017-honda-cr-v.json").read_text())
    assert car["stale_since"] is not None


def test_recent_recalls_groups_campaigns():
    today = date(2026, 12, 17)
    rec = {"campaign": "26V001000", "date": "2026-11-30", "component": "BRAKES", "summary": "x", "park_it": False,
           "first_seen": "2026-12-17"}
    old = dict(rec, campaign="18V000000", date="2018-01-01", first_seen="2026-12-01")
    reports = [{"slug": "a", "recalls": [rec, old]}, {"slug": "b", "recalls": [rec]}]
    out = build.recent_recalls(reports, today, prior_slugs={"a"})
    assert len(out) == 1 and out[0]["cars"] == ["a", "b"] and out[0]["new"] is True


def test_name_variants_use_filed_names(monkeypatch):
    monkeypatch.setattr(nhtsa, "rated_models", lambda y, m: ["1500", "1500 CLASSIC", "2500"])
    monkeypatch.setattr(nhtsa, "filed_models", lambda y, m, t: {
        "c": ["1500 CREW CAB", "1500 CLASSIC CREW CAB", "1500 QUAD CAB", "2500 CREW CAB"],
        "r": ["1500", "1500 CREW CAB"]}[t])
    names, rated = nhtsa.name_variants(2022, "Ram", "1500")
    assert names == ["1500", "1500 CREW CAB", "1500 QUAD CAB"]
    assert rated == ["1500"]


def test_more_lookalikes():
    f150 = ["F-150", "F-150 SUPER CREW", "F-150 (Super Crew) Lightning BEV", "F-150 LIGHTNING"]
    assert names.match_models("F-150", f150, "Ford") == ["F-150", "F-150 SUPER CREW"]
    assert names.match_models("CX-5", ["CX-5", "CX-50", "CX-5 AWD"], "Mazda") == ["CX-5", "CX-5 AWD"]
    assert names.match_models("Forte", ["FORTE", "FORTE5", "FORTE KOUP"], "Kia") == ["FORTE", "FORTE5", "FORTE KOUP"]
    assert names.match_models("Explorer", ["EXPLORER", "EXPLORER HEV", "EXPLORER POLICE INTERCEPT"], "Ford") == ["EXPLORER", "EXPLORER HEV"]
    assert names.match_models("Rogue", ["ROGUE", "ROGUE SPORT", "ROGUE SELECT"], "Nissan") == ["ROGUE", "ROGUE SELECT"]
    assert names.epa_match("Mazda", "Mazda3", ["3 4-Door 2WD", "30"]) == ["3 4-Door 2WD"]
