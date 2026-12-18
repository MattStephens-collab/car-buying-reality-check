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
    pages.build_pages(site)
    html = (site / "cars" / "2017-honda-cr-v" / "index.html").read_text()
    assert '<meta name="cbrc-slug" content="2017-honda-cr-v">' in html
    assert '<meta name="cbrc-base" content="../../">' in html
    assert 'href="../../styles.css"' in html and 'src="../../app.js"' in html
    assert "1,234 owner complaints" in html and "29 to 30 mpg" in html
    assert "<title>2017 Honda CR-V: recalls" in html
    model = (site / "models" / "honda-cr-v" / "index.html").read_text()
    assert "the 2017 has the fewest" in model or "the 2018 has the fewest" in model
    sitemap = (site / "sitemap.xml").read_text()
    assert sitemap.count("<url>") == 2 + 3 + 1   # 2 cars, home/about/models, 1 model page
    assert (site / "about" / "index.html").exists()


def test_summary_wording():
    c = {"year": 2020, "make": "Tesla", "model": "Model 3", "recalls": 1, "park_it": 1, "complaints": 5,
         "top_problem": None, "best_overall_stars": None, "best_mpg": 141.0, "worst_mpg": 141.0, "electric": True}
    s = pages.car_summary(c)
    assert s.startswith("The 2020 Tesla Model 3 has 1 recall (1 telling owners")
    assert s.endswith("141 MPGe.")
