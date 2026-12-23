"""
Fair asking-price model for the target cars, with a backtest against comps medians.

Usage:  python3 python/price_model.py            compare models on the development set
        python3 python/price_model.py --final    score the locked test set (once, after choosing)

Prices are dealer asking prices, so "fair" means in line with comparable listings,
not what a car finally sells for.
"""

import os

# Must be set before numpy loads. On data this small, threads cost more than they save.
os.environ.setdefault("OMP_NUM_THREADS", "1")

import argparse
import hashlib
import json
import re
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import HuberRegressor
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from autodev import latest_snapshot

TEST_SHARE = 0.20
CATEGORICAL = ["year", "trim", "transmission", "accidents", "cpo", "fleet"]
NUMERIC = ["miles_10k", "sqrt_miles", "owners"]

# Dealers that specialise in salvage and rebuilt titles. The feed has no title field,
# and these cars sell for far less than clean ones, so they are never used as comps.
BRANDED_TITLE_DEALERS = re.compile(r"^autosavvy\b", re.I)


# --- Loading and cleaning ----------------------------------------------------

def clean_trim(car: str, trim: str | None, msrp: float | None, url: str | None = "") -> str:
    """
    The feed leaves base trims blank, and the far pricier M3 CS too. The 2024 CS shows
    up in list price; the 2027 manual CS has the base list price, so check the link.
    """
    if car == "BMW M3":
        if (msrp or 0) >= 110_000 or re.search(r"m3-cs(-|$)|handschalter", (url or "").lower()):
            return "CS"
        return "Competition" if "competition" in (trim or "").lower() else "Base"
    if car == "Toyota GR86":
        t = (trim or "").lower()
        if "premium" in t:
            return "Premium"
        return "Special Edition" if "edition" in t else "Base"
    return trim or "Base"


COLORS = {"black": "Black", "white": "White", "gray": "Gray", "grey": "Gray", "silver": "Silver", "blue": "Blue",
          "red": "Red", "green": "Green", "yellow": "Yellow", "orange": "Orange", "brown": "Brown", "purple": "Purple",
          # Paint names that don't say their color
          "halo": "White", "raven": "Black", "pavement": "Gray", "steel": "Silver", "track bred": "Red",
          "neptune": "Blue", "yuzu": "Yellow", "solar shift": "Orange"}
COLOR_NAMES = re.compile(r"\b(" + "|".join(COLORS) + r")\b", re.I)


def basic_color(name: str | None) -> str:
    """The first color a paint name mentions: 'Sonic Gray Pearl' is Gray."""
    found = COLOR_NAMES.search(name or "")
    return COLORS[found.group().lower()] if found else "Other"


def to_row(car: str, x: dict) -> dict:
    v, r, h = x["vehicle"], x["retailListing"], x.get("history") or {}
    miles, accidents, usage = r.get("miles"), h.get("accidents"), h.get("usageType")
    trim = clean_trim(car, v.get("trim"), v.get("baseMsrp"), r.get("vdp"))
    drive = "AWD" if car == "BMW M3" and "AWD" in f"{v.get('drivetrain')} {v.get('series')}" else ""
    return {
        "car": car,
        "vin": x["vin"],
        "year": v["year"],
        "trim": f"{trim} {drive}".strip(),
        "transmission": v.get("transmission") or "Unknown",
        "color": basic_color(v.get("exteriorColor")),
        "exterior_color": v.get("exteriorColor") or None,
        "interior_color": v.get("interiorColor") or None,
        "price": r.get("price"),
        "miles": miles,
        "msrp": v.get("baseMsrp"),
        # Missing history is its own category: unknown is not the same as clean.
        "accidents": {True: "yes", False: "no"}.get(accidents, "unknown"),
        "owners": h.get("ownerCount"),
        "cpo": bool(r.get("cpo")),
        "fleet": usage in ("Corporate Fleet", "Rental Use", "Commercial Use"),
        "dealer": r.get("dealer"),
        "dealer_id": r.get("dealerId"),
        "city": r.get("city"),
        "state": r.get("state"),
        "zip": r.get("zip"),
        "location": x.get("location"),
        "url": r.get("vdp"),
        "image_url": r.get("primaryImage"),
        "listed": x.get("createdAt"),
    }


def prepare(rows: list[dict]) -> pd.DataFrame:
    """Turn to_row() dicts, or the same columns from the database, into model input."""
    df = pd.DataFrame(rows)
    df["owners"] = pd.to_numeric(df.owners).fillna(1).clip(lower=1)
    df["miles"] = pd.to_numeric(df.miles)
    df["dealer_key"] = df.dealer_id.fillna(df.dealer).fillna(df.vin)
    df["branded_dealer"] = df.dealer.fillna("").map(lambda d: bool(BRANDED_TITLE_DEALERS.search(d)))
    df = df.dropna(subset=["price", "miles"])
    # Placeholder prices such as $225. Real cars this new don't lose 65% of list price.
    df = df[df.price >= 0.35 * df.msrp].copy()
    df["miles_10k"] = df.miles / 10_000
    df["sqrt_miles"] = np.sqrt(df.miles_10k)  # the first miles cost the most
    return df.reset_index(drop=True)


def load(path: Path) -> pd.DataFrame:
    raw = json.loads(path.read_text())
    return prepare([to_row(car, x) for car, items in raw.items() for x in items])


def is_test(dealer_key: str) -> bool:
    """Whole dealers go to the test set, and always the same ones on every run."""
    return int(hashlib.sha256(dealer_key.encode()).hexdigest(), 16) % 1000 < TEST_SHARE * 1000


# --- Models: each takes (train, rows to price) and returns predicted prices ---

def old_app_comps(train, rows):
    """What the old app does: same car, within 2 years and 30k miles."""
    return _comps(train, rows, [dict(years=2, miles=30_000, spec=False)])


def close_comps(train, rows):
    """A careful shopper's comps: same trim and transmission, widening until 5 match."""
    return _comps(train, rows, [
        dict(years=0, miles=10_000, spec=True),
        dict(years=1, miles=15_000, spec=True),
        dict(years=2, miles=30_000, spec=True),
        dict(years=2, miles=30_000, spec=False),
    ])


def _comps(train, rows, tiers, need=5):
    out = []
    for r in rows.itertuples():
        same = train[train.car == r.car]
        guess = same.price.median()
        for t in tiers:
            m = ((same.year - r.year).abs() <= t["years"]) & ((same.miles - r.miles).abs() <= t["miles"])
            if t["spec"]:
                m &= (same.trim == r.trim) & (same.transmission == r.transmission)
            if m.sum() >= need:
                guess = same.price[m].median()
                break
        out.append(guess)
    return np.array(out)


def linear(train, rows):
    """One robust regression per car on log price."""
    out = pd.Series(index=rows.index, dtype=float)
    for car, part in rows.groupby("car"):
        t = train[train.car == car]
        features = ColumnTransformer([
            ("cat", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL),
            ("num", StandardScaler(), NUMERIC),
        ], sparse_threshold=0)
        model = make_pipeline(features, HuberRegressor(alpha=0.01, max_iter=2000))
        out[part.index] = np.exp(model.fit(t, np.log(t.price)).predict(part))
    return out.to_numpy()


def boosted(train, rows):
    """Gradient-boosted trees over all cars, minimising absolute error."""
    cats = ["car", "trim", "transmission", "accidents"]
    nums = ["year", "miles", "owners", "cpo", "fleet", "msrp"]

    def matrix(df):
        enc = {c: pd.Categorical(df[c], categories=sorted(train[c].unique())).codes for c in cats}
        return pd.DataFrame(enc, index=df.index).join(df[nums].astype(float)).replace(-1, np.nan)

    model = HistGradientBoostingRegressor(
        loss="absolute_error", learning_rate=0.05, max_iter=300, max_leaf_nodes=15,
        min_samples_leaf=15, l2_regularization=1.0, categorical_features=cats, random_state=0)
    return np.exp(model.fit(matrix(train), np.log(train.price)).predict(matrix(rows)))


def blend(train, rows):
    return np.sqrt(linear(train, rows) * boosted(train, rows))


MODELS = {"Old app comps": old_app_comps, "Close comps": close_comps,
          "Linear": linear, "Boosted trees": boosted, "Blend": blend}


# --- Backtest ----------------------------------------------------------------

def out_of_fold(df, model, folds=5, seed=0):
    pred = np.empty(len(df))
    split = GroupKFold(folds, shuffle=True, random_state=seed)
    for tr, te in split.split(df, groups=df.dealer_key):
        pred[te] = model(df.iloc[tr], df.iloc[te])
    return pred


def pct_error(df, pred):
    return np.abs(pred - df.price.to_numpy()) / df.price.to_numpy()


def error_table(df, preds: dict) -> pd.DataFrame:
    rows = {}
    for name, pred in preds.items():
        err = pct_error(df, pred)
        rows[name] = {"median error": np.median(err), "mean error": err.mean(), "within 5%": (err <= 0.05).mean(),
                      **{car: np.median(err[(df.car == car).to_numpy()]) for car in df.car.unique()}}
    return (pd.DataFrame(rows).T * 100).round(2)


def compare_once(dev, seed) -> pd.DataFrame:
    return error_table(dev, {n: out_of_fold(dev, m, seed=seed) for n, m in MODELS.items()})


def price_ranges(df, pred, coverage=0.80) -> dict:
    """Per car, the (low, high) multipliers that hold `coverage` of asking prices."""
    ratio = df.price.to_numpy() / pred
    tail = (1 - coverage) / 2
    return {car: tuple(np.quantile(ratio[(df.car == car).to_numpy()], [tail, 1 - tail])) for car in df.car.unique()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--final", metavar="MODEL", nargs="?", const="Linear", choices=MODELS,
                    help="score the locked test set with this model (default: Linear, the simplest of the near-tied best)")
    args = ap.parse_args()
    path = latest_snapshot()
    df = load(path)
    print(f"Excluding {df.branded_dealer.sum()} listings from branded-title dealers")
    df = df[~df.branded_dealer].reset_index(drop=True)
    test = df.dealer_key.map(is_test)
    dev, held = df[~test].reset_index(drop=True), df[test].reset_index(drop=True)
    print(f"{path.name}: {len(df)} listings, {len(dev)} development / {len(held)} locked test")

    if not args.final:
        print("\nDevelopment set, 5-fold by dealer, averaged over 3 shuffles (% error):")
        with ProcessPoolExecutor(3) as pool:
            tables = list(pool.map(compare_once, [dev] * 3, range(3)))
        print((sum(tables) / 3).round(2).to_string())
        return

    names = ["Old app comps", "Close comps", args.final]
    preds = {n: MODELS[n](dev, held) for n in names}
    print("\nLocked test set (% error):")
    print(error_table(held, preds).to_string())

    rng = np.random.default_rng(0)
    base, ours = pct_error(held, preds["Close comps"]), pct_error(held, preds[args.final])
    dealers = [np.flatnonzero(held.dealer_key == k) for k in held.dealer_key.unique()]
    gains = []
    for _ in range(2000):
        i = np.concatenate([dealers[j] for j in rng.integers(len(dealers), size=len(dealers))])
        gains.append(np.median(base[i]) - np.median(ours[i]))
    lo, hi = np.quantile(gains, [0.025, 0.975]) * 100
    print(f"\nMedian error is lower than close comps by {lo:.2f} to {hi:.2f} points (95% interval)")

    ranges = price_ranges(dev, out_of_fold(dev, MODELS[args.final]))
    ratio = held.price / preds[args.final]
    inside = [ranges[c][0] <= r <= ranges[c][1] for c, r in zip(held.car, ratio)]
    print(f"80% price ranges held {np.mean(inside):.0%} of test listings")
    for car, (low, high) in ranges.items():
        print(f"  {car}: {low - 1:+.1%} to {high - 1:+.1%} around the fair price")


if __name__ == "__main__":
    main()
