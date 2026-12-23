import type { Car } from "./queries";

export const MODELS = { gr86: "Toyota GR86", m3: "BMW M3", "type-r": "Honda Civic Type R" } as const;
export const SORTS = { value: "Best value", price: "Lowest price", miles: "Lowest mileage", newest: "Newest listing" } as const;

/** What the visitor picked. An empty string means "any". Kept in the web address so a view can be shared. */
export interface Filters {
  model: "" | keyof typeof MODELS;
  color: string;
  gearbox: "" | "manual" | "automatic";
  clean: "" | "1";
  sort: keyof typeof SORTS;
}

type Params = Record<string, string | string[] | undefined>;

/** Read filters from the address, ignoring anything we don't recognise. */
export function parseFilters(params: Params, colors: string[]): Filters {
  const pick = <T extends string>(key: string, allowed: readonly T[]) => allowed.find((a) => a === params[key]);
  return {
    model: pick("model", Object.keys(MODELS) as (keyof typeof MODELS)[]) ?? "",
    color: pick("color", colors) ?? "",
    gearbox: pick("gearbox", ["manual", "automatic"] as const) ?? "",
    clean: pick("clean", ["1"] as const) ?? "",
    sort: pick("sort", Object.keys(SORTS) as (keyof typeof SORTS)[]) ?? "value",
  };
}

export function applyFilters(cars: Car[], f: Filters): Car[] {
  return cars.filter((c) =>
    (!f.model || c.car === MODELS[f.model]) &&
    (!f.color || c.color === f.color) &&
    (!f.gearbox || c.transmission.toLowerCase() === f.gearbox) &&
    (!f.clean || c.accidents === "no"));
}

/** How many cars each choice would show, given everything else already picked. */
export function countWith(cars: Car[], f: Filters, change: Partial<Filters>): number {
  return applyFilters(cars, { ...f, ...change }).length;
}

/** Cars arrive in best-value order. Array.sort keeps that order for ties. */
export function sortCars(cars: Car[], sort: Filters["sort"]): Car[] {
  const by: Record<Filters["sort"], ((a: Car, b: Car) => number) | null> = {
    value: null,
    price: (a, b) => a.price - b.price,
    miles: (a, b) => (a.miles ?? Infinity) - (b.miles ?? Infinity) || 0,
    newest: (a, b) => (b.listed_on ?? "").localeCompare(a.listed_on ?? ""),
  };
  const compare = by[sort];
  return compare ? [...cars].sort(compare) : cars;
}

export function filterHref(f: Filters, change: Partial<Filters> = {}): string {
  const next = { ...f, ...change };
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(next)) {
    if (value && !(key === "sort" && value === "value")) params.set(key, value);
  }
  const query = params.toString();
  return query ? `/?${query}` : "/";
}
