from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
DB_PATH = DATA_DIR / "cars.db"
SITE_DATA_DIR = ROOT / "site" / "data"
MODELS_CSV = ROOT / "models.csv"

NHTSA = "https://api.nhtsa.gov"
VPIC = "https://vpic.nhtsa.dot.gov/api/vehicles"
FUEL = "https://www.fueleconomy.gov/ws/rest"
FUEL_BULK = "https://www.fueleconomy.gov/feg/epadata/vehicles.csv.zip"
FUEL_ZIP = DATA_DIR / "vehicles.csv.zip"

USER_AGENT = "car-buying-reality-check/0.2 (portfolio project; github.com/MattStephens-collab/car-buying-reality-check)"
TIMEOUT = 90          # complaint lists for popular cars can be a few MB
PAUSE_SECONDS = 0.5   # be polite between calls; these APIs are free and shared

import os
# Where the site is published. The workflow sets it from GitHub Pages; change it here for a custom domain.
SITE_URL = os.environ.get("SITE_URL", "https://mattstephens-collab.github.io/car-buying-reality-check").rstrip("/")
