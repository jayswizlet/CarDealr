import { dollars, miles } from "@/lib/format";
import type { MarketPoint } from "@/lib/queries";

const quantile = (sorted: number[], q: number) => sorted[Math.round((sorted.length - 1) * q)];

function ticks(min: number, max: number, steps: number[]) {
  const step = steps.find((s) => (max - min) / s <= 5) ?? steps[steps.length - 1];
  const out = [];
  for (let v = Math.ceil(min / step) * step; v <= max; v += step) out.push(v);
  return out;
}

/** Asking price against mileage for every car of the same version, with this one marked. */
export default function MarketChart({ points, car }: {
  points: MarketPoint[]; car: { miles: number; price: number; fair: number };
}) {
  // Leave out the most extreme 2% each way so one odd listing doesn't squash the rest.
  const prices = points.map((p) => p.price).sort((a, b) => a - b);
  const odos = points.map((p) => p.miles).sort((a, b) => a - b);
  const lo = Math.min(quantile(prices, 0.02), car.price, car.fair), hi = Math.max(quantile(prices, 0.98), car.price, car.fair);
  const pad = (hi - lo) * 0.08;
  const yMin = lo - pad, yMax = hi + pad, xMax = Math.max(quantile(odos, 0.98), car.miles) * 1.05;
  const x = (m: number) => `${(14 + (m / xMax) * 82).toFixed(2)}%`;
  const y = (p: number) => `${(4 + ((yMax - p) / (yMax - yMin)) * 84).toFixed(2)}%`;
  const shown = points.filter((p) => p.price >= yMin && p.price <= yMax && p.miles <= xMax);
  const labelLeft = car.miles / xMax > 0.6;

  return (
    <figure>
      <svg role="img" className="block w-full h-[340px] sm:h-[420px] overflow-visible text-sm"
        aria-label={`${points.length} similar cars by mileage and price. This one is ${dollars(car.price)} at ${miles(car.miles)}; its fair price is ${dollars(car.fair)}.`}>
        {ticks(yMin, yMax, [1000, 2500, 5000, 10000, 20000, 50000]).map((t) => (
          <g key={t}>
            <line x1="0" x2="100%" y1={y(t)} y2={y(t)} className="stroke-rule" />
            <text x="0" y={y(t)} dy="-5" className="fill-soft tabular-nums">${t / 1000}k</text>
          </g>
        ))}
        {ticks(0, xMax, [5000, 10000, 20000, 25000, 50000]).slice(1).map((t) => (
          <text key={t} x={x(t)} y="95%" textAnchor="middle" className="fill-soft tabular-nums">{t / 1000}k mi</text>
        ))}
        {shown.map((p, i) => <circle key={i} cx={x(p.miles)} cy={y(p.price)} r="3.5" className="fill-ink/25" />)}
        <line x1={x(car.miles)} x2={x(car.miles)} y1={y(car.fair)} y2={y(car.price)} className="stroke-ink" strokeWidth="2" />
        <circle cx={x(car.miles)} cy={y(car.fair)} r="5" className="fill-white stroke-ink" strokeWidth="2" />
        <circle cx={x(car.miles)} cy={y(car.price)} r="9" className="fill-marker stroke-ink" strokeWidth="2.5" />
        {[["This car", car.price, 16], ["Fair price", car.fair, 12]].map(([label, price, dx]) => (
          <text key={label} x={x(car.miles)} y={y(price as number)} dx={labelLeft ? -dx : dx} dy="5"
            textAnchor={labelLeft ? "end" : "start"} paintOrder="stroke" stroke="white" strokeWidth="5"
            className="fill-ink font-semibold text-base">{label}</text>
        ))}
      </svg>
      <figcaption className="mt-2 text-base text-soft">Each dot is a car for sale nationwide with the same version and transmission. {shown.length < points.length && `${points.length - shown.length} with extreme prices or mileage are left out.`}</figcaption>
    </figure>
  );
}
