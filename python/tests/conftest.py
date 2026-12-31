import os
import sys
import uuid
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = ROOT / "db" / "schema.sql"
sys.path[:0] = [str(ROOT / "python"), str(ROOT / "dashboard")]


@pytest.fixture
def connect():
    """Opens connections to a throwaway schema in the local Docker database. Skips the test if it isn't running."""
    psycopg2 = pytest.importorskip("psycopg2")
    from daily_job import LOCAL_DB, RealDictCursor
    url, name, conns = os.getenv("TEST_DATABASE_URL", LOCAL_DB), f"test_{uuid.uuid4().hex}", []

    def new(cursor=RealDictCursor):
        c = psycopg2.connect(url, cursor_factory=cursor, connect_timeout=3,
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
