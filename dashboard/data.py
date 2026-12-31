"""
Everything the dashboard knows about the data: SQL in, DataFrames out. No Streamlit in here,
so it can all be tested without a browser.
"""

import re
import sys
from datetime import date
from pathlib import Path

import pandas as pd
import psycopg2

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "python"))
from budget import MONTHLY_LIMIT  # noqa: E402
from price_model import BRANDED_TITLE_DEALERS, error_table, is_test, pct_error  # noqa: E402

API_LIMIT = 1_000  # Auto.dev's free plan; the job stops itself at MONTHLY_LIMIT

# Six verdicts are too many colors to tell apart, so the charts use four groups.
GROUPS = {
    "Good price": "Good price",
    "Good price, accident": "Good price, check history",
    "Good price, no history": "Good price, check history",
    "Check title first": "Check title first",
    "Branded title dealer": "Check title first",
    "Typical": "Typical",
}


def connect(url: str):
    """A connection that can't write, on top of the read-only role it should be using."""
    conn = psycopg2.connect(url, connect_timeout=10)
    conn.set_session(readonly=True)
    return conn


def fetch(conn, sql: str, params=None) -> pd.DataFrame:
    with conn.cursor() as cur:
        cur.execute(sql, params)
        return pd.DataFrame(cur.fetchall(), columns=[c.name for c in cur.description])


# --- Listings and prices -----------------------------------------------------

def listings(conn) -> pd.DataFrame:
    """Cars seen in the two weeks up to the latest pull, the same window the job prices."""
    df = fetch(conn, """
        SELECT vin, car, year, trim, transmission, miles, accidents, price, fair_price, verdict,
               dealer, dealer_id, city, state, url, first_seen, last_seen,
               bay_area AND last_seen >= (
                   SELECT max(run_on) FROM job_runs WHERE scope = 'bay_area' AND status = 'ok') AS local
        FROM listings
        WHERE last_seen >= (SELECT max(last_seen) FROM listings) - 14
        ORDER BY vin""")
    df["local"] = df.local.fillna(False).astype(bool)  # empty until the first Bay Area pull
    return add_gap(df)


def add_gap(df: pd.DataFrame) -> pd.DataFrame:
    """How far each price is from fair. Negative means cheaper. Unpriced cars get no gap."""
    price, fair = pd.to_numeric(df.price), pd.to_numeric(df.fair_price)
    return df.assign(miles=pd.to_numeric(df.miles), price=price, fair_price=fair,
                     gap=price - fair, gap_pct=(price / fair - 1) * 100,
                     group=df.verdict.map(GROUPS).fillna("Not priced"))


def name(car: str, trim: str) -> str:
    """'Toyota GR86 Premium', but not 'Honda Civic Type R Type R'."""
    return car if car.endswith(trim) else f"{car} {trim}"


def chart_top(prices: pd.Series) -> float:
    """Where to end a price axis. One mistyped price, like $445,000 for a Civic, would flatten everything else."""
    return min(prices.max(), prices.quantile(0.99) * 1.5) * 1.03


def pick(df: pd.DataFrame, **choices) -> pd.DataFrame:
    """Keep rows matching every choice, e.g. pick(df, car="BMW M3", year=[2023, 2024]). Empty means any."""
    for column, wanted in choices.items():
        if wanted:
            df = df[df[column].isin([wanted] if isinstance(wanted, (str, int)) else wanted)]
    return df


def deals(df: pd.DataFrame) -> pd.DataFrame:
    """Bay Area cars for sale, furthest below fair price first."""
    return df[df.local].sort_values(["gap_pct", "vin"], na_position="last").reset_index(drop=True)


def price_history(conn, vin: str) -> pd.DataFrame:
    return fetch(conn, "SELECT seen_on, price FROM price_history WHERE vin = %s ORDER BY seen_on", (vin,))


def price_drops(conn, days: int = 7) -> pd.DataFrame:
    """Price cuts in the last few days on Bay Area cars still for sale, biggest first."""
    return fetch(conn, """
        WITH changes AS (
            SELECT vin, seen_on, price, LAG(price) OVER (PARTITION BY vin ORDER BY seen_on) AS old_price
            FROM price_history
        )
        SELECT l.vin, l.year, l.car, l.trim, l.city, c.seen_on, c.old_price, c.price, c.old_price - c.price AS dropped
        FROM changes c
        JOIN listings l ON l.vin = c.vin
        WHERE c.price < c.old_price
          AND c.seen_on > (SELECT max(seen_on) FROM price_history) - %s
          AND l.bay_area AND l.last_seen >= (
              SELECT max(run_on) FROM job_runs WHERE scope = 'bay_area' AND status = 'ok')
        ORDER BY dropped DESC, l.vin, c.seen_on""", (days,))


# --- Model accuracy ----------------------------------------------------------

def development(df: pd.DataFrame) -> pd.DataFrame:
    """
    Cars whose stored fair price is safe to check the model against.

    Every fair_price is already out-of-fold: predicted without that car or its dealer. The held-out
    test dealers are left out here, because looking at their errors every day would use up the test set.
    """
    dealer = df.dealer_id.fillna(df.dealer).fillna(df.vin)  # same key the model splits on
    branded = df.dealer.fillna("").map(lambda d: bool(BRANDED_TITLE_DEALERS.search(d)))
    keep = df.fair_price.notna() & ~branded & ~dealer.map(is_test).astype(bool)
    dev = df[keep].reset_index(drop=True)
    return dev.assign(error=pct_error(dev, dev.fair_price.to_numpy(dtype=float)) * 100)


def accuracy(dev: pd.DataFrame) -> dict:
    """Median and mean % error, share within 5%, and the median for each car."""
    return {} if dev.empty else error_table(dev, {"model": dev.fair_price.to_numpy(dtype=float)}).loc["model"].to_dict()


def error_by_trim(dev: pd.DataFrame, at_least: int = 10) -> pd.DataFrame:
    """Medians from only a few cars swing wildly, so small groups are left out."""
    out = dev.groupby(["car", "trim"], as_index=False).agg(cars=("vin", "size"), median_error=("error", "median"))
    return out[out.cars >= at_least].sort_values("median_error").reset_index(drop=True)


# --- Pipeline ----------------------------------------------------------------

def job_runs(conn) -> pd.DataFrame:
    df = fetch(conn, """
        SELECT id, scope, run_on, status, calls, cars, error, started_at, finished_at
        FROM job_runs ORDER BY started_at, id""")
    for column in ("started_at", "finished_at"):
        df[column] = pd.to_datetime(df[column], utc=True).dt.tz_convert("America/Los_Angeles")
    seconds = (df.finished_at - df.started_at).dt.total_seconds()  # empty while a run is still going
    return df.assign(seconds=seconds, error=df.error.map(hide_secrets, na_action="ignore"))


def hide_secrets(message: str) -> str:
    """Database and API errors can quote addresses and keys. This page may be public."""
    message = re.sub(r"\b[a-z][a-z+]*://\S+", "[address hidden]", message, flags=re.I)
    message = re.sub(r"\b(?:[\w-]+\.)+(?:tech|com|net|dev|io)\b", "[address hidden]", message, flags=re.I)
    message = re.sub(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", "[address hidden]", message)
    return re.sub(r"((?:password|key|token|user)\S*\s*[=:]?\s*)[\"']?[^\s\"',]+[\"']?", r"\1[hidden]", message, flags=re.I)


def budget(conn, today: date) -> dict:
    """API calls counted this month. No row yet means no calls yet."""
    df = fetch(conn, "SELECT calls FROM api_usage WHERE month = %s", (today.replace(day=1),))
    return budget_status(int(df.calls.iloc[0]) if len(df) else 0)


def budget_status(used: int) -> dict:
    return {"used": used, "stop": MONTHLY_LIMIT, "limit": API_LIMIT, "left": max(MONTHLY_LIMIT - used, 0)}
