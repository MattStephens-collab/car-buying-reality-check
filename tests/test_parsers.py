"""Offline parser tests. NHTSA and vPIC fixtures are trimmed copies of real responses saved 2026-12-16.
FuelEconomy.gov was down for maintenance that night, so its payloads below follow the shape in
its documentation and use test values only."""
from carcheck import fueleconomy, names, nhtsa, vpic
from conftest import load


def test_recalls_parse_and_dates():
    rows = nhtsa.parse_recalls(load("recalls_2017_crv.json"))
    assert len(rows) == 3
    assert all(len(r["date"]) == 10 and r["date"][4] == "-" for r in rows)  # DD/MM/YYYY -> ISO
    assert rows == sorted(rows, key=lambda r: r["date"], reverse=True)
    assert "\r" not in rows[0]["summary"]


def test_complaints_parse_and_summary():
    rows = nhtsa.parse_complaints(load("complaints_2017_crv.json"))
    assert len(rows) == 5
    assert all(r["filed"][4] == "-" for r in rows)  # MM/DD/YYYY -> ISO
    s = nhtsa.summarize_complaints(rows)
    assert s["total"] == 5
    assert sum(n for _, n in s["top_components"]) >= 5  # one complaint can name several parts


def test_rating_parse():
    r = nhtsa.parse_rating(load("rating_11032.json")["Results"][0])
    assert r["overall"] == 5 and r["rollover"] == 4
    assert nhtsa.parse_rating({"OverallRating": "Not Rated"})["overall"] is None


def test_vin_parse():
    car = vpic.parse_vin(load("vin_decode.json"))
    assert car["year"] == 2017 and car["make"] == "Honda" and car["model"] == "CR-V"


def test_fuel_menu_single_item_and_list():
    assert fueleconomy.menu_items({"menuItem": {"text": "A", "value": "1"}}) == [("A", "1")]
    assert fueleconomy.menu_items({"menuItem": [{"text": "A", "value": 1}, {"text": "B", "value": 2}]}) == [("A", "1"), ("B", "2")]
    assert fueleconomy.menu_items(None) == []


def test_fuel_model_matching():
    epa = ["CR-V AWD", "CR-V FWD", "Civic 4Dr", "HR-V AWD", "F150 Pickup 4WD"]
    assert names.match_models("CR-V", epa) == ["CR-V AWD", "CR-V FWD"]
    assert names.match_models("F-150", epa) == ["F150 Pickup 4WD"]
    assert names.match_models("Civic", epa) == ["Civic 4Dr"]


def test_fuel_vehicle_parse():
    v = fueleconomy.parse_vehicle({"id": 1, "city08": "28", "highway08": "34", "comb08": "30",
                                   "fuelCost08": "1500", "fuelType": "Regular"}, "CR-V AWD", "Auto (AV), 4 cyl")
    assert v["mpg_combined"] == 30.0 and v["annual_fuel_cost"] == 1500.0
    assert fueleconomy.parse_vehicle({"comb08": None})["mpg_combined"] is None


def test_crash_test_names_split_by_body():
    rated = ["F-150 REGULAR CAB", "F-150 SUPER CREW", "F-250 CREW CAB", "ESCAPE"]
    assert names.match_models("F-150", rated) == ["F-150 REGULAR CAB", "F-150 SUPER CREW"]


def test_nhtsa_400_with_zero_results_is_empty(monkeypatch):
    from carcheck import http

    def fake(url, params=None, headers=None):
        raise http.ClientError("400", '{"Count":0,"Message":"Results returned successfully","results":[]}')
    monkeypatch.setattr(nhtsa, "get_json", fake)
    assert nhtsa.fetch_recalls(2017, "Chevrolet", "Equinox") == []


def test_nhtsa_other_400_still_raises(monkeypatch):
    import pytest
    from carcheck import http

    def fake(url, params=None, headers=None):
        raise http.ClientError("400", "<html>Bad Request</html>")
    monkeypatch.setattr(nhtsa, "get_json", fake)
    with pytest.raises(http.ClientError):
        nhtsa.fetch_recalls(2017, "Chevrolet", "Equinox")
