"""Tell Bing (and other IndexNow search engines) which pages exist, right after a deploy.

IndexNow is a free protocol: the site publishes a key file (site/<key>.txt) and we POST
our URLs with that key, so Bing crawls new and changed pages sooner. Google doesn't use
IndexNow; it reads sitemap.xml through Search Console.

Run after the site is built:  python tools/indexnow.py
"""
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from carcheck.config import SITE_URL  # noqa: E402

SITE = ROOT / "site"


def find_key():
    for f in SITE.glob("*.txt"):
        if re.fullmatch(r"[0-9a-f]{32}", f.stem) and f.read_text().strip() == f.stem:
            return f.stem
    raise SystemExit("No IndexNow key file (site/<32 hex chars>.txt) found.")


def main():
    key = find_key()
    sitemap = SITE / "sitemap.xml"
    if not sitemap.exists():
        print("IndexNow: no sitemap.xml yet (run the pipeline first); skipping")
        return 0
    urls = re.findall(r"<loc>([^<]+)</loc>", sitemap.read_text())
    body = json.dumps({"host": urlparse(SITE_URL).netloc, "key": key,
                       "keyLocation": f"{SITE_URL}/{key}.txt", "urlList": urls[:10000]}).encode()
    req = urllib.request.Request("https://api.indexnow.org/indexnow", data=body,
                                 headers={"Content-Type": "application/json; charset=utf-8"})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            print(f"IndexNow: submitted {len(urls)} URLs, HTTP {resp.status}")
    except urllib.error.HTTPError as err:
        print(f"IndexNow: HTTP {err.code} {err.reason}")  # never fail the deploy over this
    return 0


if __name__ == "__main__":
    sys.exit(main())
