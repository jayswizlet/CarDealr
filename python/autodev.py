"""
Auto.dev listings client, and a full pull of used listings for the target cars.

Usage:  python3 python/autodev.py          (about 115 of the free plan's 1,000 monthly calls)

Reads AUTODEV_API_KEY from the environment or backend/.env. Each run saves a dated
snapshot to python/data/, which is gitignored: Auto.dev's terms don't allow passing
the raw data on, and require deleting it when the subscription ends.
"""

import json
import math
import os
import re
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "python" / "data"
URL = "https://api.auto.dev/listings"
PAGE_SIZE = 20  # free plan cap
MAX_CALLS = 200  # stop a runaway pull before it eats the monthly allowance

# The same car can be filed under more than one name (see Type R).
TARGETS = {
    "Toyota GR86": [
        {"vehicle.make": "Toyota", "vehicle.model": "GR86", "vehicle.year": "2022-2027"},
    ],
    "BMW M3": [
        {"vehicle.make": "BMW", "vehicle.model": "M3", "vehicle.year": "2021-2027"},
    ],
    "Honda Civic Type R": [
        {"vehicle.make": "Honda", "vehicle.model": "Civic Type R", "vehicle.year": "2023-2027"},
        {"vehicle.make": "Honda", "vehicle.model": "Civic", "vehicle.trim": "Type R", "vehicle.year": "2023-2027"},
    ],
}


def setting(name: str) -> str | None:
    """Read a setting from the environment, or from backend/.env."""
    env = ROOT / "backend" / ".env"
    if not os.getenv(name) and env.exists():
        m = re.search(rf"^{name}[ \t]*=[ \t]*[\"']?([^\"'\s]+)", env.read_text(), re.M)
        return m.group(1) if m else None
    return os.getenv(name)


def api_key() -> str:
    key = setting("AUTODEV_API_KEY")
    if not key:
        raise SystemExit("AUTODEV_API_KEY not found in the environment or backend/.env")
    return key


class Client:
    """Rate-limited and safe to share between threads."""

    def __init__(self, key: str, per_second: float = 4, max_calls: int = MAX_CALLS):
        # python.org builds on macOS ship without root certificates configured.
        system = "/etc/ssl/cert.pem"
        self.ctx = ssl.create_default_context(cafile=system if os.path.exists(system) else None)
        self.key, self.gap, self.max_calls = key, 1 / per_second, max_calls
        self.calls, self.next_slot, self.lock = 0, 0.0, threading.Lock()

    def _wait_turn(self):
        with self.lock:
            if self.calls >= self.max_calls:
                raise RuntimeError(f"Stopped at the {self.max_calls}-call safety limit")
            self.calls += 1
            now = time.monotonic()
            slot = max(now, self.next_slot)
            self.next_slot = slot + self.gap
        time.sleep(slot - now)

    def search(self, **params) -> dict:
        self._wait_turn()
        req = urllib.request.Request(
            f"{URL}?{urllib.parse.urlencode(params)}",
            headers={"Authorization": f"Bearer {self.key}", "User-Agent": "cardealr"},
        )
        try:
            with urllib.request.urlopen(req, context=self.ctx, timeout=40) as res:
                body = json.load(res)
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"Auto.dev returned HTTP {e.code} after {self.calls} calls") from None
        # The response also carries account details; keep only what we need.
        for item in body.get("data", []):
            (item.get("retailListing") or {}).pop("photoHashes", None)
        return {"total": body.get("total", 0), "data": body.get("data", [])}


def collect(client: Client, queries: list[dict], max_pages: int | None = None, **extra) -> tuple[int, list[dict]]:
    """Return (total the API reports, used listings deduplicated by VIN)."""
    # Oldest first, so listings added mid-pull land on the last page instead of shifting the rest.
    base = {"retailListing.used": "true", "limit": PAGE_SIZE, "includes": "total", "sort": "createdAt.asc", **extra}
    total, items = 0, []
    with ThreadPoolExecutor(8) as pool:
        for q in queries:
            first = client.search(**q, **base, page=1)
            total += first["total"]
            items += first["data"]
            pages = math.ceil(first["total"] / PAGE_SIZE)
            pages = min(pages, max_pages or pages)
            for res in pool.map(lambda p: client.search(**q, **base, page=p), range(2, pages + 1)):
                items += res["data"]
    return total, list({x["vin"]: x for x in items}.values())


def latest_snapshot() -> Path:
    files = sorted(DATA.glob("listings-*.json"))
    if not files:
        raise SystemExit("No listings yet: run python3 python/autodev.py first")
    return files[-1]


def main():
    client = Client(api_key())
    out = {}
    for name, queries in TARGETS.items():
        total, out[name] = collect(client, queries)
        print(f"{name}: {len(out[name])} unique VINs ({total} reported)")
    DATA.mkdir(exist_ok=True)
    path = DATA / f"listings-{date.today()}.json"
    path.write_text(json.dumps(out))
    print(f"{client.calls} API calls used. Saved to {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
