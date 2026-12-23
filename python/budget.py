"""Monthly API call budget, kept in Postgres so it survives restarts and is safe to share."""

from datetime import date

MONTHLY_LIMIT = 900  # Auto.dev allows 1,000; keep some spare


def reserve_calls(conn, n: int, today: date, limit: int = MONTHLY_LIMIT) -> bool:
    """
    Set aside n calls before sending any. Returns False, reserving nothing, if they don't fit.

    Checking and adding happen in one UPDATE: Postgres locks the row, so a second job
    waits and then rechecks against the new total. Reading first and updating later would
    let two jobs both see 850 and both go ahead.
    """
    month = today.replace(day=1)
    with conn, conn.cursor() as cur:  # commits here, so a later crash can't undo it
        cur.execute("INSERT INTO api_usage (month) VALUES (%s) ON CONFLICT DO NOTHING", (month,))
        cur.execute(
            """
            UPDATE api_usage
            SET calls = calls + %(n)s
            WHERE month = %(month)s AND calls + %(n)s <= %(limit)s
            RETURNING calls
            """,
            {"n": n, "month": month, "limit": limit},
        )
        return cur.fetchone() is not None


def release_calls(conn, n: int, today: date) -> None:
    """Give back reserved calls that were never sent."""
    with conn, conn.cursor() as cur:
        cur.execute("UPDATE api_usage SET calls = calls - %s WHERE month = %s", (n, today.replace(day=1)))
