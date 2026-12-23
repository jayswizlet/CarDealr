import { unstable_cache } from "next/cache";
import { query } from "./db";

export interface Car {
  vin: string;
  car: string;
  year: number;
  trim: string;
  transmission: string;
  color: string;
  exterior_color: string | null;
  interior_color: string | null;
  miles: number | null;
  accidents: "yes" | "no" | "unknown";
  price: number;
  fair_price: number | null;
  saved: number | null;
  verdict: string | null;
  dealer: string;
  city: string;
  state: string;
  url: string;
  image_url: string | null;
  listed_on: string | null;
  last_seen: string;
}

export interface Drop {
  vin: string;
  car: string;
  year: number;
  trim: string;
  old_price: number;
  price: number;
  dropped: number;
}

// The data changes once a day, so visitors share cached results instead of each querying Postgres.
const TEN_MINUTES = { revalidate: 600 };

// Also part of the cache keys, so adding a column can't serve old results without it.
const CAR = `vin, car, year, trim, transmission, coalesce(color, 'Other') AS color, exterior_color, interior_color, miles, accidents, price, fair_price,
  fair_price - price AS saved, verdict, dealer, city, state, url, image_url,
  to_char(listed_on, 'YYYY-MM-DD') AS listed_on, to_char(last_seen, 'YYYY-MM-DD') AS last_seen`;

// A Bay Area car is still for sale if the latest successful Bay Area pull saw it.
const FOR_SALE = `bay_area AND last_seen >= (
  SELECT max(run_on) FROM job_runs WHERE scope = 'bay_area' AND status = 'ok')`;

/** Every Bay Area car for sale, furthest below its fair price first (by percentage). */
export const getBayAreaCars = unstable_cache(
  () => query<Car>(`SELECT ${CAR} FROM listings WHERE ${FOR_SALE}
    ORDER BY price::float / fair_price ASC NULLS LAST, vin`),
  ["bay-area-cars", CAR], TEN_MINUTES);

/** Price cuts in the last week on cars still for sale. */
export const getPriceDrops = unstable_cache(
  () => query<Drop>(`
    WITH changes AS (
      SELECT vin, seen_on, price,
             LAG(price) OVER (PARTITION BY vin ORDER BY seen_on) AS old_price
      FROM price_history
    )
    SELECT listings.vin, listings.car, listings.year, listings.trim,
           changes.old_price, changes.price, changes.old_price - changes.price AS dropped
    FROM changes
    JOIN listings ON listings.vin = changes.vin
    WHERE changes.price < changes.old_price
      AND changes.seen_on > (SELECT max(seen_on) FROM price_history) - 7
      AND ${FOR_SALE}
    ORDER BY dropped DESC`),
  ["price-drops"], TEN_MINUTES);

export const getLastUpdated = unstable_cache(
  async () => (await query<{ at: string | null }>(`
    SELECT to_char(max(finished_at) AT TIME ZONE 'America/Los_Angeles', 'FMMonth FMDD, YYYY') AS at
    FROM job_runs WHERE scope = 'bay_area' AND status = 'ok'`))[0].at,
  ["last-updated"], TEN_MINUTES);

export const getCar = unstable_cache(
  async (vin: string) => (await query<Car>(`SELECT ${CAR} FROM listings WHERE vin = $1`, [vin]))[0] ?? null,
  ["car", CAR], TEN_MINUTES);

/** First recorded price, then each day it changed. */
export const getPriceChanges = unstable_cache(
  (vin: string) => query<{ day: string; price: number; change: number | null }>(`
    WITH changes AS (
      SELECT seen_on, price, price - LAG(price) OVER (ORDER BY seen_on) AS change
      FROM price_history WHERE vin = $1
    )
    SELECT to_char(seen_on, 'FMMon FMDD, YYYY') AS day, price, change
    FROM changes WHERE change IS NULL OR change <> 0 ORDER BY seen_on DESC`, [vin]),
  ["price-changes"], TEN_MINUTES);

/** The five closest matches nationwide: same trim and transmission, then nearest year and mileage. */
export const getSimilarCars = unstable_cache(
  (vin: string) => query<Car>(`
    WITH closest AS (
      SELECT l.vin AS match, abs(l.year - me.year) * 12000 + abs(l.miles - coalesce(me.miles, l.miles)) AS distance
      FROM listings l
      JOIN listings me ON me.vin = $1
      WHERE l.vin <> me.vin AND l.car = me.car AND l.trim = me.trim AND l.transmission = me.transmission
        AND l.miles IS NOT NULL AND l.fair_price IS NOT NULL
        AND l.verdict NOT IN ('Branded title dealer', 'Check title first')
        AND l.last_seen >= (SELECT max(last_seen) FROM listings) - 14
      ORDER BY distance
      LIMIT 5
    )
    SELECT ${CAR} FROM listings JOIN closest ON match = vin ORDER BY distance`, [vin]),
  ["similar-cars", CAR], TEN_MINUTES);

export interface MarketPoint { miles: number; price: number }

/** Every current car of the same version, to show where one car's price sits. */
export const getMarket = unstable_cache(
  (vin: string) => query<MarketPoint>(`
    SELECT l.miles, l.price
    FROM listings l
    JOIN listings me ON me.vin = $1
    WHERE l.vin <> me.vin AND l.car = me.car AND l.trim = me.trim AND l.transmission = me.transmission
      AND l.miles IS NOT NULL AND l.fair_price IS NOT NULL AND l.verdict <> 'Branded title dealer'
      AND l.last_seen >= (SELECT max(last_seen) FROM listings) - 14`, [vin]),
  ["market"], TEN_MINUTES);
