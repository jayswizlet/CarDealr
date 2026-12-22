"""
Data check for the Auto.dev listings API: how many used listings exist for each
target car, and how complete are the fields a price model needs?

Usage:  python3 python/autodev_check.py [--pages 2] [--zip 94103] [--distance 100]

Reads AUTODEV_API_KEY from the environment or backend/.env. Costs at most
2 searches x (pages + 1) calls per car name (the free plan has 1,000 a month).
Listings are saved to python/data/, which is gitignored: Auto.dev's terms don't
allow passing the raw data on.
"""

import argparse
import json
import statistics
from collections import Counter

from autodev import DATA, ROOT, TARGETS, Client, api_key, collect

OUT = DATA / "autodev_sample.json"

FIELDS = [
    ("price", "retailListing", "price"),
    ("miles", "retailListing", "miles"),
    ("trim", "vehicle", "trim"),
    ("series", "vehicle", "series"),
    ("transmission", "vehicle", "transmission"),
    ("drivetrain", "vehicle", "drivetrain"),
    ("dealer link", "retailListing", "vdp"),
    ("accidents", "history", "accidents"),
    ("owner count", "history", "ownerCount"),
]

def value(listing, section, field):
    return (listing.get(section) or {}).get(field)


def report(listings):
    n = len(listings)
    if not n:
        return
    for label, section, field in FIELDS:
        have = sum(value(x, section, field) is not None for x in listings)
        print(f"    {label:<13}{have / n:>5.0%}")
    prices = sorted(p for x in listings if (p := value(x, "retailListing", "price")))
    miles = sorted(m for x in listings if (m := value(x, "retailListing", "miles")) is not None)
    if prices:
        print(f"    price  ${prices[0]:,.0f} / ${statistics.median(prices):,.0f} / ${prices[-1]:,.0f}  (low / median / high)")
    if miles:
        print(f"    miles  {miles[0]:,.0f} / {statistics.median(miles):,.0f} / {miles[-1]:,.0f}")
    print("    trims ", Counter(value(x, "vehicle", "trim") for x in listings).most_common(8))
    print("    trans ", Counter(value(x, "vehicle", "transmission") for x in listings).most_common(5))
    print("    years ", sorted(Counter(value(x, "vehicle", "year") for x in listings).items()))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pages", type=int, default=2, help="max pages per search")
    ap.add_argument("--zip", default="94103")
    ap.add_argument("--distance", type=int, default=100)
    args = ap.parse_args()
    client = Client(api_key())

    saved = {}
    for name, queries in TARGETS.items():
        total, sample = collect(client, queries, args.pages)
        near_total, near = collect(client, queries, args.pages, zip=args.zip, distance=args.distance)
        print(f"\n{name}: {total} used nationwide, {near_total} within {args.distance} of {args.zip}")
        print(f"  nationwide sample ({len(sample)} unique VINs)")
        report(sample)
        saved[name] = {"nationwide": sample, "local": near}

    DATA.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(saved, indent=1))
    print(f"\n{client.calls} API calls used. Saved to {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
