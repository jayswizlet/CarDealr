import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import CarPhoto from "@/components/CarPhoto";
import CarTable from "@/components/CarTable";
import MarketChart from "@/components/MarketChart";
import PoweredBy from "@/components/PoweredBy";
import { dollars, history, miles, needsChecking, safeUrl, spec, title } from "@/lib/format";
import { getCar, getMarket, getPriceChanges, getSimilarCars } from "@/lib/queries";

export const dynamic = "force-dynamic";

type Props = { params: Promise<{ vin: string }> };

const find = (vin: string) => (/^[A-Z0-9]{17}$/.test(vin) ? getCar(vin) : null);

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const car = await find((await params).vin);
  return { title: car ? `${title(car)}, ${dollars(car.price)}` : "Car not found" };
}

const NOTES: Record<string, string> = {
  "Good price": "Cheaper than most similar cars, with no accidents reported.",
  "Good price, accident": "Cheaper than most similar cars, but an accident was reported.",
  "Good price, no history": "Cheaper than most similar cars, but there was no history report to check.",
  "Check title first": "This far below similar cars, there may be a reason, such as past damage. Check the title and history before going further.",
  "Branded title dealer": "This dealer specializes in cars with salvage or rebuilt titles, which sell for less than clean ones.",
  Typical: "Priced in line with similar cars.",
};

export default async function CarPage({ params }: Props) {
  const car = await find((await params).vin);
  if (!car) notFound();
  const [changes, similar, market] = await Promise.all([getPriceChanges(car.vin), getSimilarCars(car.vin), getMarket(car.vin)]);
  const url = safeUrl(car.url);
  const saved = car.saved ?? 0;

  return (
    <div className="wrap">
      <Link href="/" className="link inline-block py-2 mt-4 text-base">All cars</Link>
      <div className="mt-3 grid lg:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
        <CarPhoto src={car.image_url} name={title(car)} eager className="w-full aspect-[4/3] lg:h-full" />
        <div className="sticker flex flex-col">
          <div className="px-4 pt-4 pb-5">
            <h1>{title(car)}</h1>
            <p className="mt-1 text-soft">{spec(car)}</p>
          </div>
          <dl>
            <div><dt>Mileage</dt><dd>{miles(car.miles)}</dd></div>
            <div><dt>Exterior</dt><dd>{car.exterior_color ?? "Not listed"}</dd></div>
            <div><dt>Interior</dt><dd>{car.interior_color ?? "Not listed"}</dd></div>
            <div><dt>History</dt><dd>{history[car.accidents]}</dd></div>
            <div><dt>Dealer</dt><dd>{car.dealer}<br />{car.city}, {car.state}</dd></div>
            <div><dt>VIN</dt><dd>{car.vin}</dd></div>
            <div><dt>Fair price</dt><dd>{car.fair_price ? dollars(car.fair_price) : "Couldn't estimate"}</dd></div>
          </dl>
          <div className="mt-auto border-t-2 border-ink px-4 py-4">
            <p className="font-display font-semibold text-6xl tabular-nums">{dollars(car.price)}</p>
            {car.fair_price && saved !== 0 && (
              <p className="mt-2 font-semibold">
                <span className={saved > 0 && !needsChecking(car) ? "marker" : ""}>{dollars(Math.abs(saved))} {saved > 0 ? "under" : "over"}</span>
              </p>
            )}
            {car.verdict && <p className="mt-2 text-base">{NOTES[car.verdict]}</p>}
            {url && (
              <a href={url} target="_blank" rel="noopener noreferrer"
                className="mt-4 block bg-ink px-4 py-3 text-center font-semibold text-white hover:bg-black">
                See it at the dealer
              </a>
            )}
          </div>
        </div>
      </div>
      <div className="mt-4 flex justify-end"><PoweredBy /></div>

      {car.fair_price && car.miles !== null && market.length >= 5 && (
        <section className="mt-12">
          <h2 className="mb-6">How it compares</h2>
          <MarketChart points={market} car={{ miles: car.miles, price: car.price, fair: car.fair_price }} />
        </section>
      )}

      <section className="mt-16">
        <h2 className="mb-5">Price history</h2>
        <ul className="max-w-xl border-t-2 border-ink tabular-nums">
          {changes.map((c) => (
            <li key={c.day} className="flex justify-between gap-4 border-b border-rule py-3">
              <span>{c.day}</span>
              <span className="text-soft">
                {c.change === null ? "First seen" : `${c.change < 0 ? "Cut" : "Raised"} ${dollars(Math.abs(c.change))}`}
              </span>
              <span className="font-semibold">{dollars(c.price)}</span>
            </li>
          ))}
        </ul>
      </section>

      {similar.length > 0 && (
        <section className="mt-16">
          <h2>Closest matches nationwide</h2>
          <p className="mt-2 mb-5 text-soft">Same version, nearest in year and mileage.</p>
          <CarTable cars={similar} />
        </section>
      )}
    </div>
  );
}
