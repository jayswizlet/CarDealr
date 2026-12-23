"""
Daily job: pull listings, save them with today's prices, and score every car.

Usage:  python/.venv/bin/python python/daily_job.py                 Bay Area, plus nationwide once a week
        python/.venv/bin/python python/daily_job.py --local-only    Bay Area only
        python/.venv/bin/python python/daily_job.py --from-file F   load a saved nationwide pull (no API calls)

Writes to JOB_DATABASE_URL (environment or backend/.env), or the local Docker database if
that isn't set. Safe to rerun: a second run on the same day updates rows, never duplicates them.
"""

import argparse
import json
import os
import re
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import psycopg2
from psycopg2.extras import RealDictCursor, execute_values

from autodev import TARGETS, Client, api_key, collect, setting
from budget import release_calls, reserve_calls
from find_deals import rank
from price_model import prepare, to_row

LOCAL_DB = "postgresql://postgres:postgres@localhost:5432/cardealr"  # docker-compose.yml
LOCK_ID = 860_321  # any fixed number; identifies this job to Postgres

# Calls to reserve up front. The unused part is given back after the pull.
RESERVE = {"bay_area": 20, "nationwide": 150}
SEARCH_AREA = {"bay_area": {"zip": "94103", "distance": 100}, "nationwide": {}}
NATIONWIDE_EVERY = timedelta(days=7)
PRICING_WINDOW = timedelta(days=14)  # cars seen this recently count as the current market

COLUMNS = ["vin", "car", "year", "trim", "transmission", "color", "exterior_color", "interior_color", "msrp", "miles", "accidents", "owners", "cpo", "fleet",
           "price", "dealer", "dealer_id", "city", "state", "zip", "latitude", "longitude", "url", "image_url", "listed_on",
           "bay_area", "first_seen", "last_seen"]
REQUIRED = ["car", "year", "trim", "transmission", "dealer", "city", "state", "url"]


def to_record(car: str, listing: dict, scope: str, today: date) -> dict | None:
    """A database row, or None if the listing breaks a schema rule. One bad listing shouldn't sink the rest."""
    row = to_row(car, listing)
    if len(row["vin"]) != 17 or (row["price"] or 0) <= 0 or (row["miles"] or 0) < 0:
        return None
    if any(not row[c] for c in REQUIRED):
        return None
    lon, lat = row["location"] if row["location"] and any(row["location"]) else (None, None)
    return {**row, "latitude": lat, "longitude": lon, "bay_area": scope == "bay_area",
            "listed_on": (row["listed"] or "")[:10] or None, "first_seen": today, "last_seen": today}


def save(cur, records: list[dict]) -> None:
    """Upsert the cars, then today's price for each."""
    # Only the Bay Area pull knows which cars are local, so nationwide can't clear the flag.
    keep = {"first_seen": "listings.first_seen", "bay_area": "listings.bay_area OR EXCLUDED.bay_area"}
    updates = ", ".join(f"{c} = {keep.get(c, f'EXCLUDED.{c}')}" for c in COLUMNS if c != "vin")
    execute_values(
        cur,
        f"INSERT INTO listings ({', '.join(COLUMNS)}) VALUES %s ON CONFLICT (vin) DO UPDATE SET {updates}"
        " WHERE EXCLUDED.last_seen >= listings.last_seen",  # loading an old file can't undo newer prices
        records, template="(" + ", ".join(f"%({c})s" for c in COLUMNS) + ")", page_size=500)
    execute_values(
        cur,
        """INSERT INTO price_history (vin, seen_on, price) VALUES %s
           ON CONFLICT (vin, seen_on) DO UPDATE SET price = EXCLUDED.price""",
        records, template="(%(vin)s, %(last_seen)s, %(price)s)", page_size=500)


def score(cur, today: date) -> int:
    """Price every current car. Cars we can't price (no mileage, say) are left empty."""
    since = today - PRICING_WINDOW
    cur.execute("SELECT *, NULL AS location FROM listings WHERE last_seen >= %s", (since,))
    ranked = rank(prepare(cur.fetchall()))
    cur.execute("UPDATE listings SET fair_price = NULL, verdict = NULL WHERE last_seen >= %s", (since,))
    execute_values(
        cur,
        """UPDATE listings l SET fair_price = s.fair, verdict = s.verdict
           FROM (VALUES %s) AS s (vin, fair, verdict) WHERE l.vin = s.vin""",
        [(r.vin, round(r.fair), r.verdict) for r in ranked.itertuples()], page_size=500)
    return len(ranked)


def check_size(cur, scope: str, count: int) -> None:
    """A sudden drop means the feed or a filter broke, not that half the cars sold overnight."""
    cur.execute("SELECT cars FROM job_runs WHERE scope = %s AND status = 'ok' ORDER BY id DESC LIMIT 1", (scope,))
    last = cur.fetchone()
    if count == 0 or (last and count < last["cars"] / 2):
        raise RuntimeError(f"Only {count} cars, down from {last['cars'] if last else 'unknown'}: not saving")


def pull(conn, scope: str, today: date, client: Client | None = None) -> tuple[dict, int] | None:
    """Fetch listings within the call budget. Returns (listings by car, calls), or None if it doesn't fit."""
    reserved = RESERVE[scope]
    if not reserve_calls(conn, reserved, today):
        return None
    client = client or Client(api_key(), max_calls=reserved)
    try:
        found = {car: collect(client, queries, **SEARCH_AREA[scope])[1] for car, queries in TARGETS.items()}
    finally:
        # Runs on errors too. Only a hard crash skips it, which overcounts: the safe direction.
        release_calls(conn, reserved - client.calls, today)
    return found, client.calls


def run(conn, scope: str, today: date, fetch) -> bool:
    """One pull from start to finish, recorded in job_runs."""
    with conn, conn.cursor() as cur:
        cur.execute("INSERT INTO job_runs (scope, run_on) VALUES (%s, %s) RETURNING id", (scope, today))
        run_id = cur.fetchone()["id"]
    try:
        result = fetch()
        if result is None:
            raise RuntimeError("Skipped: not enough API calls left this month")
        found, calls = result
        records = [r for car, items in found.items() for x in items if (r := to_record(car, x, scope, today))]
        with conn, conn.cursor() as cur:  # one transaction: all of this is saved, or none of it
            check_size(cur, scope, len(records))
            save(cur, records)
            scored = score(cur, today)
            cur.execute("UPDATE job_runs SET status = 'ok', calls = %s, cars = %s, finished_at = now() WHERE id = %s",
                        (calls, len(records), run_id))
    except Exception as e:
        with conn, conn.cursor() as cur:
            cur.execute("UPDATE job_runs SET status = 'failed', error = %s, finished_at = now() WHERE id = %s",
                        (str(e)[:500], run_id))
        print(f"{scope}: FAILED: {e}")
        return False
    skipped = sum(map(len, found.values())) - len(records)
    print(f"{scope}: saved {len(records)} cars, skipped {skipped} incomplete, scored {scored}, used {calls} API calls")
    return True


def nationwide_due(conn, today: date) -> bool:
    with conn, conn.cursor() as cur:
        cur.execute("SELECT max(run_on) AS last FROM job_runs WHERE scope = 'nationwide' AND status = 'ok'")
        last = cur.fetchone()["last"]
    return last is None or today - last >= NATIONWIDE_EVERY


def connect(url: str | None = None):
    url = url or setting("JOB_DATABASE_URL")
    if not url and os.getenv("REQUIRE_JOB_DATABASE_URL"):  # set in GitHub Actions, where there's no local database
        raise SystemExit("JOB_DATABASE_URL is missing: add it to the repository's secrets")
    if url and "-pooler." in url:
        # Neon's pooler can hand each transaction to a different connection, which breaks the job's lock.
        raise SystemExit("JOB_DATABASE_URL must be Neon's direct connection string, without '-pooler'")
    return psycopg2.connect(url or LOCAL_DB, cursor_factory=RealDictCursor)


def main():
    ap = argparse.ArgumentParser()
    group = ap.add_mutually_exclusive_group()
    group.add_argument("--local-only", action="store_true")
    group.add_argument("--from-file", type=Path, metavar="F")
    args = ap.parse_args()
    today = datetime.now(ZoneInfo("America/Los_Angeles")).date()  # servers run on UTC

    conn = connect()
    with conn, conn.cursor() as cur:
        # Held until we disconnect, so two copies of the job can't overlap.
        cur.execute("SELECT pg_try_advisory_lock(%s) AS ok", (LOCK_ID,))
        if not cur.fetchone()["ok"]:
            raise SystemExit("Another copy of the job is already running")

    if args.from_file:
        day = date.fromisoformat(re.search(r"\d{4}-\d{2}-\d{2}", args.from_file.name).group())
        ok = run(conn, "nationwide", day, lambda: (json.loads(args.from_file.read_text()), 0))
    else:
        ok = True
        if not args.local_only and nationwide_due(conn, today):
            ok = run(conn, "nationwide", today, lambda: pull(conn, "nationwide", today))
        ok = run(conn, "bay_area", today, lambda: pull(conn, "bay_area", today)) and ok
    conn.close()
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
