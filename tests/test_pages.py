"""The static pages: built from a tiny site folder, then checked for the things search engines
and the app rely on."""
import json
import shutil
from pathlib import Path

from carcheck import pages

ROOT = Path(__file__).resolve().parent.parent


def test_pages_build(tmp_path, monkeypatch):
    site = tmp_path / "site"
    (site / "data").mkdir(parents=True)
    shutil.copy(ROOT / "site" / "index.html", site / "index.html")
    car = {"slug": "2017-honda-cr-v", "year": 2017, "make": "Honda", "model": "CR-V", "recalls": 2, "park_it": 0,
           "complaints": 1234, "first_3_years": 900, "crashes": 10, "fires": 1, "top_problem": "ENGINE",
           "best_overall_stars": 5, "best_mpg": 30.0, "worst_mpg": 29.0, "electric": False}
    (site / "data" / "index.json").write_text(json.dumps({"built": "2026-12-17", "cars": [car, dict(car, slug="2018-honda-cr-v", year=2018)]}))
    pages.build_pages(site, tmp_path / "no.db")
    html = (site / "cars" / "2017-honda-cr-v" / "index.html").read_text()
    assert '<meta name="cbrc-slug" content="2017-honda-cr-v">' in html
    assert '<meta name="cbrc-base" content="../../">' in html
    assert 'href="../../styles.css"' in html and 'src="../../app.js"' in html
    assert "1,234 owner complaints" in html and "29 to 30 mpg" in html
    assert "<title>2017 Honda CR-V: recalls" in html
    model = (site / "models" / "honda-cr-v" / "index.html").read_text()
    assert "the 2017 has the fewest" in model or "the 2018 has the fewest" in model
    sitemap = (site / "sitemap.xml").read_text()
    # 2 cars, home/about/models, 1 model page, compare index, 7 rankings + index, one page per problem area
    assert sitemap.count("<url>") == 2 + 3 + 1 + 1 + 8 + len(pages.guides.PROBLEM_AREAS)
    assert (site / "about" / "index.html").exists()


def test_summary_wording():
    c = {"year": 2020, "make": "Tesla", "model": "Model 3", "recalls": 1, "park_it": 1, "complaints": 5,
         "top_problem": None, "best_overall_stars": None, "best_mpg": 141.0, "worst_mpg": 141.0, "electric": True}
    s = pages.car_summary(c)
    assert s.startswith("The 2020 Tesla Model 3 has 1 recall (1 telling owners")
    assert s.endswith("141 MPGe.")


def test_compare_rankings_problems(tmp_path):
    """Two SUVs and a car: one compare page (same type only), ranking lists split by type, and
    problem-area pages counted from the database, one count per complaint per area."""
    import sqlite3
    site = tmp_path / "site"
    (site / "data").mkdir(parents=True)
    shutil.copy(ROOT / "site" / "index.html", site / "index.html")
    base = {"park_it": 0, "complaints": 100, "first_3_years": 50, "crashes": 1, "fires": 0, "top_problem": "ENGINE",
            "best_overall_stars": 5, "best_mpg": None, "worst_mpg": None, "electric": False}
    cars = [dict(base, slug="2018-honda-cr-v", year=2018, make="Honda", model="CR-V", type="suv", recalls=5, park_it=1),
            dict(base, slug="2018-toyota-rav4", year=2018, make="Toyota", model="RAV4", type="suv", recalls=3, fires=4),
            dict(base, slug="2019-toyota-rav4", year=2019, make="Toyota", model="RAV4", type="suv", recalls=2, best_overall_stars=4),
            dict(base, slug="2018-toyota-camry", year=2018, make="Toyota", model="Camry", type="car", recalls=1)]
    (site / "data" / "index.json").write_text(json.dumps({"built": "2026-12-19", "cars": cars}))
    db = tmp_path / "cars.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE complaint_components (slug TEXT, odi INTEGER, component TEXT)")
    con.executemany("INSERT INTO complaint_components VALUES (?,?,?)", [
        ("2018-honda-cr-v", 1, "ENGINE"), ("2018-honda-cr-v", 1, "ENGINE AND ENGINE COOLING"),  # same complaint, same area: 1
        ("2018-honda-cr-v", 2, "ENGINE"), ("2018-toyota-rav4", 3, "POWER TRAIN"), ("2018-toyota-rav4", 4, "UNKNOWN OR OTHER")])
    con.commit(); con.close()
    pages.build_pages(site, db)

    assert sorted(p.name for p in (site / "compare").iterdir() if p.is_dir()) == ["honda-cr-v-vs-toyota-rav4"]
    vs = (site / "compare" / "honda-cr-v-vs-toyota-rav4" / "index.html").read_text()
    assert "NHTSA lists 5 recalls for the Honda CR-V and 3 for the Toyota RAV4" in vs   # only the shared year, 2018
    assert "not in build" in vs and '"@type": "BreadcrumbList"' in vs
    engine = (site / "problems" / "engine" / "index.html").read_text()
    assert "2 complaints in all" in engine
    assert "1 complaint in all" in (site / "problems" / "transmission" / "index.html").read_text()
    recalls = (site / "rankings" / "most-recalls" / "index.html").read_text()
    assert recalls.index("2018 Honda CR-V") < recalls.index("2018 Toyota RAV4")
    assert "<h2>Cars</h2>" in recalls and "<h2>SUVs and crossovers</h2>" in recalls
    five = (site / "rankings" / "crash-test-5-stars" / "index.html").read_text()
    assert "3 of the 4 rated model years" in five and ">2019<" not in five
    model = (site / "models" / "toyota-rav4" / "index.html").read_text()
    assert "../../compare/honda-cr-v-vs-toyota-rav4/" in model and "Camry" not in model.split("Compare with")[1]
