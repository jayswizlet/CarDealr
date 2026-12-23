"""Runs against a throwaway schema in the local Docker database; skipped if it isn't running."""

import os
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

import pytest

psycopg2 = pytest.importorskip("psycopg2")

import daily_job as job
from budget import reserve_calls
from test_pricing import listing

DAY = date(2026, 12, 21)
SCHEMA = Path(__file__).resolve().parents[2] / "db" / "schema.sql"


@pytest.fixture
def connect():
    url, name, conns = os.getenv("TEST_DATABASE_URL", job.LOCAL_DB), f"test_{uuid.uuid4().hex}", []

    def new():
        c = psycopg2.connect(url, cursor_factory=job.RealDictCursor, connect_timeout=3,
                             options=f"-c search_path={name}")
        conns.append(c)
        return c
    try:
        c = new()
    except psycopg2.OperationalError:
        pytest.skip("local database isn't running")
    with c, c.cursor() as cur:
        cur.execute(f"CREATE SCHEMA {name}")
        cur.execute(SCHEMA.read_text())
    yield new
    for x in conns[1:]:
        x.close()
    c.rollback()
    with c, c.cursor() as cur:
        cur.execute(f"DROP SCHEMA {name} CASCADE")
    c.close()


@pytest.fixture
def conn(connect):
    return connect()


def one(conn, sql):
    with conn, conn.cursor() as cur:
        cur.execute(sql)
        return list(cur.fetchone().values())[0]


def cars(n=60, price=30_000):
    return {"Toyota GR86": [listing(i, price=price + 100 * (i % 7), miles=5_000 + 500 * i, accidents=False)
                            for i in range(n)]}


def go(conn, found, day=DAY, scope="nationwide"):
    return job.run(conn, scope, day, lambda: (found, 0))


@pytest.mark.parametrize("used, allowed, after", [(850, False, 850), (786, True, 900), (900, False, 900)])
def test_reserve_is_all_or_nothing(conn, used, allowed, after):
    assert reserve_calls(conn, used, DAY)
    assert reserve_calls(conn, 114, DAY) is allowed
    assert one(conn, "SELECT calls FROM api_usage") == after


def test_new_month_starts_fresh(conn):
    assert reserve_calls(conn, 900, DAY)
    assert reserve_calls(conn, 114, date(2027, 1, 1))


def test_simultaneous_jobs_cannot_overspend(connect):
    conns = [connect() for _ in range(12)]
    with ThreadPoolExecutor(12) as pool:
        results = list(pool.map(lambda c: reserve_calls(c, 100, DAY), conns))
    assert sum(results) == 9
    assert one(conns[0], "SELECT calls FROM api_usage") == 900


def test_rerun_same_day_updates_instead_of_duplicating(conn):
    assert go(conn, cars()) and go(conn, cars(price=29_000))
    assert one(conn, "SELECT count(*) FROM listings") == 60
    assert one(conn, "SELECT count(*) FROM price_history") == 60
    assert one(conn, "SELECT min(price) FROM price_history") == 29_000


def test_next_day_adds_history_and_moves_last_seen(conn):
    assert go(conn, cars()) and go(conn, cars(n=50), DAY + timedelta(days=1))
    assert one(conn, "SELECT count(*) FROM price_history") == 110
    assert one(conn, "SELECT count(*) FROM listings WHERE last_seen > first_seen") == 50


def test_loading_an_older_file_keeps_newer_prices(conn):
    assert go(conn, cars(price=29_000), DAY + timedelta(days=1)) and go(conn, cars(price=35_000))
    assert one(conn, "SELECT max(price) FROM listings") < 30_000
    assert one(conn, "SELECT count(*) FROM price_history") == 120


def test_nationwide_pull_keeps_bay_area_flag(conn):
    assert go(conn, cars(), scope="bay_area") and go(conn, cars())
    assert one(conn, "SELECT count(*) FROM listings WHERE bay_area") == 60


def test_cars_are_scored_and_unpriceable_ones_left_empty(conn):
    found = cars()
    found["Toyota GR86"] += [listing(900, price=225), listing(901, miles=None)]
    assert go(conn, found)
    assert one(conn, "SELECT count(*) FROM listings WHERE fair_price IS NOT NULL") == 60
    assert one(conn, "SELECT count(*) FROM listings WHERE verdict IS NULL") == 2


def test_bad_listings_are_skipped_not_fatal(conn):
    found = cars()
    no_city, short_vin = listing(900), listing(901)
    no_city["retailListing"]["city"] = None
    short_vin["vin"] = "SHORT"
    found["Toyota GR86"] += [no_city, short_vin]
    assert go(conn, found)
    assert one(conn, "SELECT count(*) FROM listings") == 60


def test_failure_saves_nothing_and_is_recorded(conn, monkeypatch):
    def boom(*_):
        raise RuntimeError("scoring broke")
    monkeypatch.setattr(job, "score", boom)
    assert not go(conn, cars())
    assert one(conn, "SELECT count(*) FROM listings") == 0
    assert one(conn, "SELECT status || ': ' || error FROM job_runs") == "failed: scoring broke"


def test_sudden_drop_is_not_saved(conn):
    assert go(conn, cars())
    assert not go(conn, cars(n=20), DAY + timedelta(days=1))
    assert one(conn, "SELECT max(last_seen) FROM listings") == DAY


class FakeClient:
    def __init__(self, fail_after=99):
        self.calls, self.fail_after = 0, fail_after

    def search(self, **_):
        self.calls += 1
        if self.calls > self.fail_after:
            raise RuntimeError("Auto.dev returned HTTP 500")
        return {"total": 1, "data": [listing(self.calls)]}


def test_unused_calls_are_returned_even_on_error(conn):
    assert job.pull(conn, "bay_area", DAY, FakeClient())[1] == 4
    assert one(conn, "SELECT calls FROM api_usage") == 4
    with pytest.raises(RuntimeError):
        job.pull(conn, "bay_area", DAY, FakeClient(fail_after=1))
    assert one(conn, "SELECT calls FROM api_usage") == 6


def test_no_budget_means_no_calls(conn):
    reserve_calls(conn, 890, DAY)
    client = FakeClient()
    assert job.pull(conn, "bay_area", DAY, client) is None
    assert client.calls == 0


def test_nationwide_runs_weekly(conn):
    assert job.nationwide_due(conn, DAY)
    assert go(conn, cars())
    assert not job.nationwide_due(conn, DAY + timedelta(days=6))
    assert job.nationwide_due(conn, DAY + timedelta(days=7))


@pytest.mark.parametrize("url", ["", "postgresql://u:p@ep-x-pooler.us-west-2.aws.neon.tech/db"])
def test_hosted_job_refuses_a_missing_or_pooled_database(monkeypatch, url):
    monkeypatch.setenv("REQUIRE_JOB_DATABASE_URL", "1")
    monkeypatch.setattr(job, "setting", lambda name: url)
    with pytest.raises(SystemExit):
        job.connect()
