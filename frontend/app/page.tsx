import Link from "next/link";
import CarPhoto from "@/components/CarPhoto";
import CarTable from "@/components/CarTable";
import FilterBar from "@/components/FilterBar";
import PoweredBy from "@/components/PoweredBy";
import { dollars, history, miles, needsChecking, spec, title } from "@/lib/format";
import { MODELS, SORTS, applyFilters, countWith, filterHref, parseFilters, sortCars, type Filters } from "@/lib/filters";
import { getBayAreaCars, getLastUpdated, getPriceDrops, type Car } from "@/lib/queries";

export const dynamic = "force-dynamic"; // don't query the database at build time

const PLURAL = { "": "cars", gr86: "GR86s", m3: "M3s", "type-r": "Type Rs" };
const WORDS = ["None", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine"];

function Deal({ car, lead }: { car: Car; lead: boolean }) {
  return (
    <Link href={`/cars/${car.vin}`} className={`group grid ${lead ? "lg:grid-cols-[minmax(0,1.7fr)_minmax(0,1fr)]" : "sm:grid-cols-2"}`}>
      <CarPhoto src={car.image_url} name={title(car)} eager={lead}
        className={`w-full ${lead ? "aspect-[4/3] lg:aspect-auto lg:h-full lg:max-h-[480px]" : "aspect-[4/3]"}`} />
      <div className="sticker flex flex-col">
        <div className="px-4 pt-4 pb-5">
          <h2 className="group-hover:underline underline-offset-4 decoration-2">{title(car)}</h2>
          <p className="mt-1 text-soft">{spec(car)}</p>
        </div>
        <dl>
          <div><dt>Mileage</dt><dd>{miles(car.miles)}</dd></div>
          <div><dt>Location</dt><dd>{car.city}</dd></div>
          <div><dt>History</dt><dd>{history[car.accidents]}</dd></div>
          <div><dt>Fair price</dt><dd>{dollars(car.fair_price ?? 0)}</dd></div>
        </dl>
        <div className="mt-auto border-t-2 border-ink px-4 py-4">
          <p className="font-display font-semibold text-5xl tabular-nums">{dollars(car.price)}</p>
          <p className="mt-1.5 font-semibold"><span className="marker">{dollars(car.saved ?? 0)} under</span></p>
        </div>
      </div>
    </Link>
  );
}

/** "blue manual GR86s in the Bay Area" */
function describe(f: Filters, count: number) {
  const other = f.color === "Other";
  const model = count === 1 ? PLURAL[f.model].slice(0, -1) : PLURAL[f.model];
  return [other ? "" : f.color.toLowerCase(), f.gearbox, model, other && "in other colors", "in the Bay Area", f.clean && "with no accidents reported"]
    .filter(Boolean).join(" ");
}

export default async function HomePage({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const [all, allDrops, updated] = await Promise.all([getBayAreaCars(), getPriceDrops(), getLastUpdated()]);
  const colors = [...new Set(all.map((c) => c.color))].sort((a, b) => Number(a === "Other") - Number(b === "Other") || a.localeCompare(b));
  const filters = parseFilters(await searchParams, colors);
  const cars = applyFilters(all, filters);
  const shown = new Set(cars.map((c) => c.vin));
  const drops = allDrops.filter((d) => shown.has(d.vin)).slice(0, 6);

  const good = cars.filter((c) => c.verdict === "Good price").sort((a, b) => (b.saved ?? 0) - (a.saved ?? 0));
  const suspicious = sortCars(cars.filter(needsChecking), filters.sort);
  const rest = sortCars(cars.filter((c) => !good.includes(c) && !needsChecking(c)), filters.sort);
  const count = WORDS[good.length] ?? good.length;
  const narrowed = Boolean(filters.color || filters.gearbox || filters.clean);
  const tabs = (["", ...Object.keys(MODELS)] as Filters["model"][]).map((model) => ({
    model, name: model ? MODELS[model] : "All", n: countWith(all, filters, { model }),
  }));

  return (
    <div className="wrap">
      <div className="pt-8 sm:pt-12">
        <h1 className="max-w-3xl">
          {cars.length === 0 ? `No ${describe(filters, 0)} right now`
            : good.length === 0 ? `No standout deals among ${cars.length} ${describe(filters, cars.length)}`
            : `${count} of ${cars.length} ${describe(filters, cars.length)} ${good.length === 1 ? "is" : "are"} priced well below the rest`}
        </h1>
        <p className="mt-4 max-w-2xl text-lg">
          Dealer listings for three cars, each compared with similar ones for sale across the country. <Link href="/how-it-works" className="link">How prices are estimated</Link>
        </p>
      </div>

      <div className="mt-8 mb-6 flex flex-wrap items-end justify-between gap-x-8 gap-y-4">
        <nav aria-label="Filter by model" className="flex flex-wrap gap-x-6">
          {tabs.map(({ model, name, n }) => {
            const active = model === filters.model;
            return (
              <Link key={model} href={filterHref(filters, { model })} aria-current={active ? "page" : undefined} scroll={false}
                className={`py-2.5 border-b-[3px] ${active ? "border-ink font-semibold" : "border-transparent hover:border-rule"}`}>
                {name} <span className="text-soft font-normal tabular-nums">{n}</span>
              </Link>
            );
          })}
        </nav>
        <div className="flex flex-wrap items-center gap-x-5 gap-y-2 py-2.5 text-base text-soft">
          {updated && <span>Updated {updated}</span>}
          <PoweredBy />
        </div>
      </div>

      <div className="mb-8 flex flex-wrap items-end gap-x-6 gap-y-3">
        <FilterBar filters={filters} clean={countWith(all, filters, { clean: "1" })}
          colors={colors.map((c) => ({ value: c, label: c, count: countWith(all, filters, { color: c }) }))}
          gearboxes={(["manual", "automatic"] as const).map((g) => ({
            value: g, label: g === "manual" ? "Manual" : "Automatic", count: countWith(all, filters, { gearbox: g }),
          }))} />
        {narrowed && <Link href={filterHref(filters, { color: "", gearbox: "", clean: "" })} scroll={false} className="link py-2.5 text-base">Clear filters</Link>}
      </div>

      {cars.length === 0 && (
        <p className="border-t-2 border-ink pt-5 text-lg">Try another color or model, or clear the filters. New listings are added every day.</p>
      )}

      {good.length > 0 && (
        <section aria-label="Good prices" className="space-y-8">
          <Deal car={good[0]} lead />
          {good.length > 1 && (
            <div className={`grid gap-8 ${good.length > 2 ? "lg:grid-cols-2" : ""}`}>
              {good.slice(1).map((c) => <Deal key={c.vin} car={c} lead={good.length === 2} />)}
            </div>
          )}
        </section>
      )}

      {drops.length > 0 && (
        <section className="mt-16">
          <h2 className="mb-5">Price cuts this week</h2>
          <ul className="grid gap-x-8 border-t-2 border-ink sm:grid-cols-2 lg:grid-cols-3">
            {drops.map((d) => (
              <li key={d.vin} className="border-b border-rule">
                <Link href={`/cars/${d.vin}`} className="group flex items-baseline justify-between gap-4 py-3">
                  <span className="group-hover:underline underline-offset-4">{title(d)}</span>
                  <span className="text-right tabular-nums shrink-0">
                    <span className="block font-semibold">{dollars(d.price)}</span>
                    <span className="block text-base text-soft">was {dollars(d.old_price)}</span>
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}

      {rest.length > 0 && (
        <section className="mt-16">
          <h2>{good.length > 0 ? "Everything else" : "All matches"}</h2>
          <p className="mt-2 mb-5 text-soft">
            {filters.sort === "value" ? "Furthest below fair price first." : `Sorted by ${SORTS[filters.sort].toLowerCase()}.`}
          </p>
          <CarTable cars={rest} />
        </section>
      )}

      {suspicious.length > 0 && (
        <section className="mt-16">
          <h2>Too cheap to call a deal</h2>
          <p className="mt-2 mb-5 max-w-2xl text-soft">
            A price this far below similar cars often has a reason, such as past damage. Our data doesn&apos;t include
            title status, so check the title and history before considering these.
          </p>
          <CarTable cars={suspicious} />
        </section>
      )}
    </div>
  );
}
