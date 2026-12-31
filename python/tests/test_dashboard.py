"""The dashboard's data functions, against a throwaway schema, and each page run without a browser."""

from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import pytest

pytest.importorskip("psycopg2")

import data
from price_model import is_test

DAY = date(2026, 12, 30)
APP = Path(__file__).resolve().parents[2] / "dashboard" / "app.py"


@pytest.fixture
def db(connect):
    """A plain connection, like the dashboard's own."""
    from psycopg2.extensions import cursor
    return connect(cursor)


def run(db, sql, params=None):
    with db, db.cursor() as cur:
        cur.execute(sql, params)


def add_car(db, n=0, price=30_000, seen=DAY, **over):
    row = {"vin": f"VIN{n:014d}", "car": "Toyota GR86", "year": 2023, "trim": "Premium", "transmission": "Manual", "miles": 10_000,
           "accidents": "no", "price": price, "dealer": "Dealer", "dealer_id": f"d{n}", "city": "San Jose", "state": "CA",
           "url": "https://example.com", "bay_area": True, "first_seen": seen, "last_seen": seen, "fair_price": 32_000,
           "verdict": "Typical", **over}
    run(db, f"INSERT INTO listings ({', '.join(row)}) VALUES ({', '.join(['%s'] * len(row))})", list(row.values()))
    return row["vin"]


def add_prices(db, vin, *prices):
    """One price per day, the last of them today."""
    for back, price in enumerate(reversed(prices)):
        if price:
            run(db, "INSERT INTO price_history VALUES (%s, %s, %s)", (vin, DAY - timedelta(days=back), price))


def add_run(db, scope="bay_area", day=DAY, status="ok", seconds=5, error=None):
    run(db, """INSERT INTO job_runs (scope, run_on, status, calls, cars, error, started_at, finished_at)
               VALUES (%s, %s, %s, 6, 90, %s, %s::date + time '20:00', %s::date + time '20:00' + %s * interval '1 second')""",
        (scope, day, status, error, day, day, seconds))


# --- Gap ---

def test_gap_is_negative_when_cheaper_than_fair(db):
    add_run(db)
    add_car(db, price=30_000, fair_price=32_000)
    car = data.listings(db).iloc[0]
    assert car.gap == -2_000 and car.gap_pct == pytest.approx(-6.25)


def test_unpriced_car_without_miles_is_kept_and_sorted_last(db):
    add_run(db)
    add_car(db, 1, miles=None, fair_price=None, verdict=None)
    add_car(db, 2, price=33_000)
    add_car(db, 3, price=29_000)
    out = data.deals(data.listings(db))
    assert [v[-1] for v in out.vin] == ["3", "2", "1"]
    assert pd.isna(out.gap.iloc[-1]) and pd.isna(out.miles.iloc[-1]) and out.group.iloc[-1] == "Not priced"


def test_every_verdict_the_job_writes_has_a_chart_group():
    from find_deals import verdict
    written = {verdict(g, -0.05, h, b) for g in (-0.2, -0.1, 0) for h in ("yes", "no", "unknown") for b in (True, False)}
    assert written == set(data.GROUPS)


def test_one_mistyped_price_does_not_stretch_the_chart():
    prices = pd.Series([30_000 + 100 * n for n in range(200)] + [445_000])
    assert prices.iloc[:-1].max() < data.chart_top(prices) < 100_000


def test_name_does_not_repeat_the_trim():
    assert data.name("Honda Civic Type R", "Type R") == "Honda Civic Type R"
    assert data.name("Toyota GR86", "Premium") == "Toyota GR86 Premium"


# --- Which cars count ---

def test_deals_are_local_cars_from_the_latest_good_pull(db):
    add_run(db, day=DAY)
    add_run(db, day=DAY + timedelta(days=1), status="failed", error="feed down")
    here = add_car(db, 1)
    add_car(db, 2, seen=DAY - timedelta(days=1))  # sold: today's pull didn't see it
    add_car(db, 3, bay_area=False)
    add_car(db, 4, seen=DAY - timedelta(days=15))  # too old to be part of the market
    everything = data.listings(db)
    assert len(everything) == 3 and list(data.deals(everything).vin) == [here]


def test_pick_combines_filters_and_ignores_empty_ones():
    df = pd.DataFrame({"car": ["A", "A", "B"], "year": [2022, 2023, 2023]})
    assert len(data.pick(df, car="A", year=[])) == 2
    assert len(data.pick(df, car="A", year=[2023])) == 1
    assert len(data.pick(df, car=None, year=[2022, 2023])) == 3


# --- Price drops ---

def test_price_drop_window(db):
    add_run(db)
    recent, old, edge = add_car(db, 1), add_car(db, 2), add_car(db, 3)
    add_prices(db, recent, 31_000, 30_000)
    add_prices(db, old, 31_000, *[30_000] * 8)   # dropped 7 days ago: just outside
    add_prices(db, edge, 32_000, *[30_000] * 7)  # dropped 6 days ago: just inside
    drops = data.price_drops(db, 7)
    assert list(zip(drops.vin, drops.dropped)) == [(edge, 2_000), (recent, 1_000)]


def test_single_price_and_price_rises_are_not_drops(db):
    add_run(db)
    one, up = add_car(db, 1), add_car(db, 2)
    add_prices(db, one, 30_000)
    add_prices(db, up, 29_000, 30_000)
    assert data.price_drops(db).empty
    assert list(data.price_history(db, one).price) == [30_000]


def test_drop_is_found_across_a_missed_day(db):
    add_run(db)
    add_prices(db, add_car(db), 31_000, None, 30_000)
    assert list(data.price_drops(db).dropped) == [1_000]


# --- Accuracy ---

def test_accuracy_never_uses_the_held_out_dealers(db):
    add_run(db)
    for n in range(40):
        add_car(db, n)
    add_car(db, 90, dealer="AutoSavvy Test")
    add_car(db, 91, fair_price=None)
    cars = data.listings(db)
    dev = data.development(cars)
    held = {k for k in cars.dealer_id if is_test(k)}
    assert held and not held & set(dev.dealer_id)
    assert set(dev.dealer_id) == {f"d{n}" for n in range(40)} - held


def test_accuracy_numbers():
    dev = pd.DataFrame({"vin": list("abcd"), "car": ["A", "A", "A", "B"], "trim": ["x", "x", "y", "z"], "price": [100.0] * 4,
                        "fair_price": [98.0, 104, 110, 120], "dealer": "D", "dealer_id": None})
    dev = dev[~dev.vin.map(is_test)]
    dev["error"] = (dev.fair_price - dev.price).abs()
    out = data.accuracy(dev)
    assert out["median error"] == pytest.approx(dev.error.median())
    assert out["within 5%"] == pytest.approx((dev.error <= 5).mean() * 100, abs=0.01)


def test_small_trims_are_left_out():
    dev = pd.DataFrame({"vin": range(12), "car": "A", "trim": ["x"] * 10 + ["y"] * 2, "error": [1.0] * 9 + [50] * 3})
    out = data.error_by_trim(dev)
    assert list(out.trim) == ["x"] and out.median_error.iloc[0] == 1


# --- Pipeline ---

def test_duration_is_empty_while_running(db):
    add_run(db, seconds=32)
    add_run(db, status="running", seconds=None)
    runs = data.job_runs(db)
    assert runs.seconds.iloc[0] == 32 and pd.isna(runs.seconds.iloc[1])


def test_budget(db):
    assert data.budget(db, DAY) == {"used": 0, "stop": 900, "limit": 1_000, "left": 900}
    run(db, "INSERT INTO api_usage VALUES ('2026-12-01', 340)")
    assert data.budget(db, DAY)["left"] == 560
    assert data.budget(db, date(2027, 1, 1))["used"] == 0
    assert data.budget_status(950)["left"] == 0


@pytest.mark.parametrize("message, secret", [
    ('connection to server at "ep-cool-1.us-west-2.aws.neon.tech" (10.1.2.3), port 5432 failed', "neon"),
    ('connection to server at "x" (10.1.2.3), port 5432 failed', "10.1.2.3"),
    ("could not use postgresql://me:hunter2@host/db", "hunter2"),
    ('password authentication failed for user "jason"', "jason"),
    ("GET https://api.auto.dev/listings?apikey=abc123", "abc123"),
])
def test_errors_hide_addresses_and_keys(message, secret):
    assert secret not in data.hide_secrets(message)


def test_ordinary_errors_are_untouched():
    message = "Only 30 cars, down from 94: not saving"
    assert data.hide_secrets(message) == message


# --- Empty database, and no writes ---

def test_empty_database(db):
    cars = data.listings(db)
    assert cars.empty and data.deals(cars).empty and data.development(cars).empty
    assert data.accuracy(data.development(cars)) == {}
    assert data.price_drops(db).empty and data.job_runs(db).empty


def test_connection_refuses_writes():
    import psycopg2
    from daily_job import LOCAL_DB
    try:
        conn = data.connect(LOCAL_DB)
    except psycopg2.OperationalError:
        pytest.skip("local database isn't running")
    with pytest.raises(psycopg2.errors.ReadOnlySqlTransaction):
        conn.cursor().execute("CREATE TABLE nope (id int)")
    conn.close()


# --- Pages ---

PAGES = ["market", "deals", "accuracy", "pipeline"]


@pytest.fixture
def page(db, monkeypatch):
    """Opens one page of the real app, reading from the throwaway schema."""
    testing = pytest.importorskip("streamlit.testing.v1")
    import ui
    ui._load.clear()
    monkeypatch.setattr(ui, "_load", lambda name, *args: getattr(data, name)(db, *args))

    def open_page(name):
        return testing.AppTest.from_file(str(APP), default_timeout=20).run().switch_page(f"views/{name}.py").run()
    return open_page


@pytest.mark.parametrize("name", PAGES)
def test_pages_with_no_data(page, name):
    at = page(name)
    assert not at.exception and len(at.title) == 1 and at.info


@pytest.mark.parametrize("name", PAGES)
def test_pages_with_data(page, db, name):
    add_run(db, day=DAY - timedelta(days=1), status="failed", error="feed down")
    add_run(db)
    for n in range(30):
        add_prices(db, add_car(db, n, price=29_000 + 100 * n), 31_900, 29_000 + 100 * n)
    add_car(db, 50, miles=None, fair_price=None, verdict=None)
    at = page(name)
    assert not at.exception and not at.info
