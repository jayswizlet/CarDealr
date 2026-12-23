"""Tests use made-up listings, so they need no API key and no downloaded data."""

import json

import numpy as np
import pytest

import autodev
import find_deals
import price_model as pm


def listing(i=0, price=30_000, miles=10_000, year=2023, trim="Premium", msrp=32_000, dealer=None, **history):
    return {
        "vin": f"VIN{i:014d}", "createdAt": "2026-12-01", "location": [-122.4, 37.8],
        "vehicle": {"year": year, "trim": trim, "transmission": "Manual", "baseMsrp": msrp, "drivetrain": "RWD"},
        "retailListing": {"price": price, "miles": miles, "dealer": dealer or f"Dealer {i % 40}",
                          "dealerId": dealer or f"d{i % 40}", "zip": "94103", "city": "San Francisco", "state": "CA", "vdp": "https://example.com/car"},
        "history": history or None,
    }


@pytest.fixture
def market(tmp_path):
    """200 cars that lose $1,500 per 10k miles and $2,000 per year, plus noise."""
    rng = np.random.default_rng(1)
    cars = []
    for i in range(200):
        year, miles = int(rng.integers(2022, 2026)), int(rng.integers(1_000, 60_000))
        price = 36_000 - 2_000 * (2025 - year) - 0.15 * miles + rng.normal(0, 300)
        cars.append(listing(i, price=price, miles=miles, year=year, accidents=False, ownerCount=1))
    path = tmp_path / "listings.json"
    path.write_text(json.dumps({"Toyota GR86": cars}))
    return pm.load(path)


@pytest.mark.parametrize("car, trim, msrp, url, expected", [
    ("BMW M3", None, 76_000, "", "Base"),
    ("BMW M3", None, 118_700, "", "CS"),
    ("BMW M3", None, 79_300, "https://x.com/used-2027-bmw-m3-cs-handschalter-rwd", "CS"),
    ("BMW M3", None, 79_300, "https://x.com/used-2027-bmw-m3-cseries", "Base"),
    ("BMW M3", "Competition xDrive", 84_300, "", "Competition"),
    ("Toyota GR86", None, 28_400, "", "Base"),
    ("Toyota GR86", "Yuzu Edition", 36_000, "", "Special Edition"),
    ("Honda Civic Type R", "Type R", 45_000, None, "Type R"),
])
def test_clean_trim(car, trim, msrp, url, expected):
    assert pm.clean_trim(car, trim, msrp, url) == expected


@pytest.mark.parametrize("name, expected", [
    ("Boost Blue Pearl", "Blue"), ("Brands Hatch Grey", "Gray"), ("Black/Red", "Black"), ("Track bRED", "Red"),
    ("Halo [extra_cost_color]", "White"), ("2025 Toyota Gr86 Premium", "Other"), ("Special Order Color", "Other"),
    ("Colored", "Other"), ("", "Other"), (None, "Other"),
])
def test_basic_color(name, expected):
    assert pm.basic_color(name) == expected


def test_missing_history_is_unknown_not_clean():
    assert pm.to_row("Toyota GR86", listing())["accidents"] == "unknown"
    assert pm.to_row("Toyota GR86", listing(accidents=False))["accidents"] == "no"
    assert pm.to_row("Toyota GR86", listing(accidents=True))["accidents"] == "yes"


def test_branded_title_dealers_are_flagged():
    rows = [pm.to_row("Toyota GR86", listing(i, dealer=d))
            for i, d in enumerate(["AutoSavvy Las Vegas", "Savvy Auto Sales of Columbus"])]
    assert pm.prepare(rows).branded_dealer.tolist() == [True, False]


def test_load_drops_placeholder_prices_and_missing_miles(tmp_path):
    path = tmp_path / "x.json"
    path.write_text(json.dumps({"Toyota GR86": [listing(1), listing(2, price=225), listing(3, miles=None)]}))
    assert pm.load(path).vin.tolist() == ["VIN00000000000001"]


def test_folds_never_split_a_dealer(market):
    def check(train, rows):
        assert not set(train.dealer_key) & set(rows.dealer_key)
        return np.ones(len(rows))
    pm.out_of_fold(market, check)


@pytest.mark.parametrize("name", pm.MODELS)
def test_models_recover_known_prices(market, name):
    err = np.median(pm.pct_error(market, pm.out_of_fold(market, pm.MODELS[name])))
    assert err < (0.10 if "comps" in name.lower() else 0.03)


def test_linear_prices_fall_with_mileage(market):
    rows = market.head(1).loc[[0, 0]].reset_index(drop=True)
    rows["miles"] = [5_000, 55_000]
    rows["miles_10k"] = rows.miles / 10_000
    rows["sqrt_miles"] = np.sqrt(rows.miles_10k)
    low_miles, high_miles = pm.linear(market, rows)
    assert low_miles > high_miles


def test_verdicts():
    assert find_deals.verdict(-0.30, -0.08, "no", True) == "Branded title dealer"
    assert find_deals.verdict(-0.30, -0.08, "no", False) == "Check title first"
    assert find_deals.verdict(-0.10, -0.08, "no", False) == "Good price"
    assert find_deals.verdict(-0.10, -0.08, "unknown", False) == "Good price, no history"
    assert find_deals.verdict(-0.05, -0.08, "no", False) == "Typical"


def test_missing_locations_use_nearby_zips(market):
    market.at[0, "location"] = [0, 0]
    assert find_deals.fill_locations(market)[0] == pytest.approx((-122.4, 37.8))


def test_distance():
    assert find_deals.distance((-122.4194, 37.7749), (-118.2437, 34.0522)) == pytest.approx(347, abs=3)


def test_collect_pages_dedupes_and_limits():
    class Fake:
        def search(self, **p):
            start = (p["page"] - 1) * autodev.PAGE_SIZE
            return {"total": 45, "data": [listing(i) for i in range(start, min(start + autodev.PAGE_SIZE, 45))]}
    assert len(autodev.collect(Fake(), [{}])[1]) == 45
    assert len(autodev.collect(Fake(), [{}, {}])[1]) == 45
    assert len(autodev.collect(Fake(), [{}], max_pages=1)[1]) == 20
