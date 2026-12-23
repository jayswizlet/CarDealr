# CarDealr

**Live site: [car-dealr.vercel.app](https://car-dealr.vercel.app)**

CarDealr finds underpriced used cars in the Bay Area. Every morning it collects dealer listings for three cars, estimates what each one should cost from similar cars across the country, and shows the ones priced well below that.

It covers the Toyota GR86 (2022 and newer), BMW M3 (2021 and newer) and Honda Civic Type R (2023 and newer) within 100 miles of San Francisco.

## What it does

- **Estimates a fair price** for each car from its year, mileage, trim, transmission, accident history and ownership
- **Separates deals from red flags.** A car far below its estimate often has a reason, so it's set aside to check instead of being called a deal
- **Charts each car against its market**, showing asking price and mileage for the same version nationwide
- **Tracks price changes** day by day
- **Filters** by model, color, transmission and accident history

## How it works

```mermaid
flowchart LR
    A[Auto.dev<br>listings API] --> B[Daily job<br>Python on GitHub Actions]
    B --> C[(Postgres<br>on Neon)]
    C --> D[Website<br>Next.js on Vercel]
```

The daily job pulls Bay Area listings every morning and nationwide listings once a week. It saves the cars, records the day's prices and re-prices every car seen in the last two weeks. The website only reads from the database, so visitors never trigger an API call.

## How accurate it is

I compared the model with two simpler methods on 372 listings from dealers it had never seen. That test set was kept aside and scored once, after the model was chosen (December 2026).

| Method | Typical error | Within 5% |
|---|---|---|
| Loose comparison: similar year and mileage | 5.15% | 48% |
| Close comparison: same trim and transmission too | 4.00% | 59% |
| CarDealr's model | 3.73% | 58% |

"Typical error" is the median. The model clearly beats the loose comparison, but its lead over the close one is small enough to be chance. I use the model because it can account for accidents and exact mileage, even when a car has few close matches.

**Limits:**

- It uses asking prices, because what cars finally sell for isn't public.
- It doesn't know a car's options, modifications, condition or title status.
- It covers dealers only, not private sellers.

## Design decisions

**The API budget is reserved before any call is made.** The free plan allows 1,000 calls a month. Checking the total and then adding to it would let two overlapping runs both see room and overspend. Instead, one conditional `UPDATE` checks and reserves in a single step, and unused calls are handed back afterwards. See [`budget.py`](python/budget.py).

**The daily job is safe to run again.** Each car has one row, and each price is stored once per car per day, so a second run updates rows instead of duplicating them. Saving and pricing share one transaction: if either fails, the site keeps yesterday's data. See [`daily_job.py`](python/daily_job.py).

**A bad pull doesn't replace good data.** If a pull returns less than half as many cars as the last one, the job stops without saving. A sudden drop is more likely a broken feed than half the cars selling overnight.

**No car influences its own estimate.** Each car is priced by a version of the model trained without it or any other car from its dealer. Otherwise an underpriced car would pull its own estimate down and hide the deal. See [`price_model.py`](python/price_model.py).

**Salvage specialists are left out of pricing.** The biggest "deals" in early results came from a dealer chain that specializes in salvage and rebuilt titles, which the listing data doesn't mention. It made up about 6% of listings.

**Filtering happens in the site, not in SQL.** There are only about 100 local cars, so the site caches the whole list for 10 minutes and filters it in memory. With thousands of cars, I'd move this into indexed queries with pages of results. See [`filters.ts`](frontend/lib/filters.ts).

## Tech

| Part | Built with |
|---|---|
| Website | Next.js 15, React 19, TypeScript, Tailwind CSS |
| Daily job and pricing | Python 3.12, pandas, scikit-learn |
| Database | Postgres |
| Hosting | Vercel, Neon, GitHub Actions |

## Run it locally

You need Docker, Python 3.12, Node.js 22.18 or newer, and a free [Auto.dev](https://auto.dev) API key.

**1. Start the database and create the tables**

```bash
docker compose up -d db
docker compose exec -T db psql -U postgres -d cardealr < db/schema.sql
```

**2. Load listings.** The first run includes the nationwide pull and uses about 120 API calls.

```bash
python3.12 -m venv python/.venv
python/.venv/bin/pip install -r python/requirements.txt pytest
export AUTODEV_API_KEY=your-key
python/.venv/bin/python python/daily_job.py
```

**3. Start the site** at [localhost:3000](http://localhost:3000)

```bash
cd frontend
npm ci
npm run dev
```

**Run the tests** from the repo root. The database tests use the local Postgres and skip if it isn't running.

```bash
python/.venv/bin/python -m pytest python/tests
npm test --prefix frontend
```

## Where things are

```
frontend/              Website
python/daily_job.py    Pulls, saves and prices listings
python/price_model.py  Pricing model and its accuracy test
python/find_deals.py   Decides which cars count as deals
python/tests/          Tests for the job and pricing
db/schema.sql          Database tables
.github/workflows/     Daily schedule
```

## Data

Listings and photos come from [Auto.dev](https://auto.dev). Their terms don't allow passing on the raw data, so none of it is in this repo. Check price and condition with the dealer before relying on anything here.
