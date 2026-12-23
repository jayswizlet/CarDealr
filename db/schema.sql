-- CarDealr schema. Safe to run more than once.

-- One row per car, showing its latest listing.
CREATE TABLE IF NOT EXISTS listings (
    vin          TEXT PRIMARY KEY CHECK (length(vin) = 17),

    -- The car
    car          TEXT    NOT NULL,              -- 'BMW M3'
    year         INTEGER NOT NULL,
    trim         TEXT    NOT NULL,              -- cleaned: 'Competition AWD'
    transmission TEXT    NOT NULL,
    color          TEXT,                        -- basic color for filtering: 'Blue'
    exterior_color TEXT,                        -- as the dealer wrote it: 'Boost Blue Pearl'
    interior_color TEXT,
    msrp         INTEGER CHECK (msrp > 0),
    miles        INTEGER CHECK (miles >= 0),    -- a few listings don't give it
    accidents    TEXT    NOT NULL CHECK (accidents IN ('yes', 'no', 'unknown')),
    owners       INTEGER CHECK (owners >= 0),   -- empty when there is no history
    cpo          BOOLEAN NOT NULL DEFAULT FALSE,
    fleet        BOOLEAN NOT NULL DEFAULT FALSE,

    -- The listing
    price        INTEGER NOT NULL CHECK (price > 0),  -- current price, whole dollars
    dealer       TEXT    NOT NULL,
    dealer_id    TEXT,
    city         TEXT    NOT NULL,
    state        TEXT    NOT NULL,
    zip          TEXT,                          -- text, so '02134' keeps its zero
    latitude     DOUBLE PRECISION,
    longitude    DOUBLE PRECISION,
    url          TEXT    NOT NULL,
    image_url    TEXT,                          -- main dealer photo, included with the listing
    listed_on    DATE,                          -- when the feed first had it
    bay_area     BOOLEAN NOT NULL DEFAULT FALSE,
    first_seen   DATE    NOT NULL,              -- first and last day our job saw it
    last_seen    DATE    NOT NULL,              -- stops moving once the car is gone

    -- Our score: empty until the car is priced
    fair_price   INTEGER CHECK (fair_price > 0),
    verdict      TEXT,

    CHECK (last_seen >= first_seen)
);

-- One row per car per day it was seen.
CREATE TABLE IF NOT EXISTS price_history (
    vin     TEXT    NOT NULL REFERENCES listings (vin) ON DELETE CASCADE,
    seen_on DATE    NOT NULL,
    price   INTEGER NOT NULL CHECK (price > 0),
    PRIMARY KEY (vin, seen_on)                  -- makes reruns safe: one price per day
);

-- One row per month. Counts calls before they are sent.
CREATE TABLE IF NOT EXISTS api_usage (
    month DATE    PRIMARY KEY CHECK (EXTRACT(DAY FROM month) = 1),
    calls INTEGER NOT NULL DEFAULT 0 CHECK (calls >= 0)
);

-- One row per pull, so we can tell when the data was last refreshed and what failed.
CREATE TABLE IF NOT EXISTS job_runs (
    id          BIGINT  GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    scope       TEXT    NOT NULL CHECK (scope IN ('bay_area', 'nationwide')),
    run_on      DATE    NOT NULL,
    status      TEXT    NOT NULL DEFAULT 'running' CHECK (status IN ('running', 'ok', 'failed')),
    calls       INTEGER NOT NULL DEFAULT 0,
    cars        INTEGER,
    error       TEXT,
    started_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at TIMESTAMPTZ
);
