"""
Rank local listings by how far they sit below their predicted fair price.

Usage:  python3 python/find_deals.py [--miles 100] [--top 15]

Each car is priced by a model that never saw it or anything else from its dealer.
"""

import argparse
import math

import numpy as np
import pandas as pd

from autodev import latest_snapshot
from price_model import linear, load, out_of_fold, price_ranges

HOME = (-122.4194, 37.7749)  # San Francisco (longitude, latitude)
SUSPICIOUS = -0.15  # this far under fair price, assume there is a reason


def distance(a, b) -> float:
    """Miles between two (longitude, latitude) points."""
    lon1, lat1, lon2, lat2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 3958.8 * 2 * math.asin(math.sqrt(h))


def fill_locations(df: pd.DataFrame) -> pd.Series:
    """Some listings are at (0, 0). Use the middle of others sharing the first 3 ZIP digits."""
    known = df.location.map(lambda p: bool(p) and len(p) == 2 and any(p))
    area = df.zip.astype(str).str[:3]
    centers = {a: tuple(np.median(np.array(list(g)), axis=0)) for a, g in df.location[known].groupby(area[known])}
    return pd.Series([tuple(p) if k else centers.get(a) for p, k, a in zip(df.location, known, area)], index=df.index)


def verdict(gap: float, low: float, history: str, branded: bool) -> str:
    if branded:
        return "Branded title dealer"
    if gap <= SUSPICIOUS:
        return "Check title first"
    if gap < low:
        return "Good price" if history == "no" else f"Good price, {'accident' if history == 'yes' else 'no history'}"
    return "Typical"


def rank(df: pd.DataFrame) -> pd.DataFrame:
    clean = df[~df.branded_dealer].reset_index(drop=True)
    branded = df[df.branded_dealer].reset_index(drop=True)
    clean["fair"] = out_of_fold(clean, linear)
    ranges = price_ranges(clean, clean.fair.to_numpy())
    if len(branded):
        branded["fair"] = linear(clean, branded)
    out = pd.concat([clean, branded], ignore_index=True)
    out["gap"] = out.price / out.fair - 1
    out["verdict"] = [verdict(g, ranges[c][0] - 1, h, b)
                      for g, c, h, b in zip(out.gap, out.car, out.accidents, out.branded_dealer)]
    return out.sort_values("gap")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--miles", type=int, default=100)
    ap.add_argument("--top", type=int, default=15)
    args = ap.parse_args()
    df = rank(load(latest_snapshot()))
    spots = fill_locations(df)
    df["away"] = [distance(HOME, p) if p else math.nan for p in spots]
    near = df[df.away <= args.miles]
    print(f"{len(near)} listings within {args.miles} miles; verdicts: {near.verdict.value_counts().to_dict()}\n")
    for r in near.head(args.top).itertuples():
        print(f"{r.gap:+6.1%}  ${r.price:>7,.0f} vs ${r.fair:>7,.0f}  {r.year} {r.car} {r.trim}, {r.transmission}, "
              f"{r.miles:,.0f} mi | {r.dealer}, {r.city} ({r.away:.0f} mi) | {r.verdict}")


if __name__ == "__main__":
    main()
