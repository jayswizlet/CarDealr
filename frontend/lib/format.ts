import type { Car } from "./queries";

const usd = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 });

export const dollars = (n: number) => usd.format(n);
export const miles = (n: number | null) => (n === null ? "Mileage not listed" : `${n.toLocaleString("en-US")} mi`);
export const title = (c: { year: number; car: string }) => `${c.year} ${c.car}`;
/** "Type R" is already in the car's name, and "Base" only helps next to other trims. */
export const spec = (c: Pick<Car, "trim" | "transmission">) =>
  [c.trim === "Type R" ? null : c.trim, c.transmission].filter(Boolean).join(", ").toLowerCase().replace(/^./, (c) => c.toUpperCase()).replace(/awd/, "AWD").replace(/\bcs\b/i, "CS");
export const history = { yes: "Accident reported", no: "No accidents reported", unknown: "No history report" };

export function gap(c: Pick<Car, "price" | "fair_price">) {
  if (!c.fair_price) return null;
  const pct = Math.round((c.price / c.fair_price - 1) * 100);
  if (pct === 0) return { pct, text: "At fair price" };
  return { pct, text: `${Math.abs(pct)}% ${pct < 0 ? "below" : "above"} fair price` };
}

/** Dealer links come from the feed, so only allow web addresses. */
export const safeUrl = (url: string) => (/^https?:\/\//i.test(url) ? url : null);

/** Cars this cheap, or from salvage specialists, shouldn't look like bargains. */
export const needsChecking = (c: Pick<Car, "verdict">) =>
  c.verdict === "Check title first" || c.verdict === "Branded title dealer";
