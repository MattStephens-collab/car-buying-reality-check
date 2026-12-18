"""A small wrapper around requests with retries, used by every source."""
import time

import requests

from .config import TIMEOUT, USER_AGENT


class ClientError(RuntimeError):
    """A 4xx answer (bad name, bad key). Retrying will not fix it."""

    def __init__(self, message, body=""):
        super().__init__(message)
        self.body = body


def get_json(url, params=None, headers=None, retries=3, backoff=5):
    """GET a URL and return parsed JSON.
    Retries network errors, 429/5xx and non-JSON answers (such as a maintenance page)."""
    all_headers = {"User-Agent": USER_AGENT}
    all_headers.update(headers or {})
    last_error = None
    for attempt in range(1, retries + 1):
        try:
            resp = requests.get(url, params=params, headers=all_headers, timeout=TIMEOUT)
            if resp.status_code != 429 and 400 <= resp.status_code < 500:
                raise ClientError(f"{resp.status_code} from {resp.url}", resp.text)
            resp.raise_for_status()
            return resp.json()
        except ClientError:
            raise
        except (requests.RequestException, ValueError) as err:
            last_error = err
            if attempt < retries:
                time.sleep(backoff * attempt)
    raise RuntimeError(f"Failed to fetch {url} after {retries} tries: {last_error}")
