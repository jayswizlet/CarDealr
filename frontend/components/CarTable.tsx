import Link from "next/link";
import CarPhoto from "./CarPhoto";
import { dollars, gap, history, miles, needsChecking, spec, title } from "@/lib/format";
import type { Car } from "@/lib/queries";

/** One row per car. Becomes photo-and-text rows on phones. */
export default function CarTable({ cars }: { cars: Car[] }) {
  return (
    <ul className="border-t-2 border-ink">
      {cars.map((car) => {
        const g = gap(car);
        const below = g && g.pct < 0 && !needsChecking(car);
        return (
          <li key={car.vin} className="border-b border-rule">
            <Link href={`/cars/${car.vin}`}
              className="group grid grid-cols-[104px_minmax(0,1fr)] gap-x-4 py-3 sm:grid-cols-[120px_minmax(0,1.5fr)_minmax(0,1fr)_auto] sm:items-center sm:gap-x-6">
              <CarPhoto src={car.image_url} name={title(car)} className="row-span-3 aspect-[4/3] w-full sm:row-span-1" />
              <span>
                <span className="block font-semibold group-hover:underline underline-offset-4">{title(car)}</span>
                <span className="block text-base text-soft">{spec(car)}, {miles(car.miles)}</span>
              </span>
              <span className="text-base text-soft">
                <span className="sm:block">{car.city}<span className="sm:hidden">, </span></span>
                <span className={car.accidents === "no" ? "" : "text-ink"}>{history[car.accidents]}</span>
              </span>
              <span className="flex flex-wrap items-baseline gap-x-2 tabular-nums sm:block sm:w-44 sm:text-right">
                <span className="font-semibold sm:block">{dollars(car.price)}</span>
                <span className={`text-base ${below ? "" : "text-soft"}`}>{g?.text ?? "Not priced"}</span>
              </span>
            </Link>
          </li>
        );
      })}
    </ul>
  );
}
