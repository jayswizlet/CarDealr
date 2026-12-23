import type { Metadata } from "next";
import PoweredBy from "@/components/PoweredBy";

export const metadata: Metadata = { title: "How it works" };

// From `price_model.py --final`, run once on December 21, 2026. Update these together.
const RESULTS = [
  ["Loose comparison (similar year and mileage)", "5.15%", "48%"],
  ["Close comparison (same trim and transmission too)", "4.00%", "59%"],
  ["CarDealr's model", "3.73%", "58%"],
];

export default function HowItWorks() {
  return (
    <article className="wrap pt-8 sm:pt-12 space-y-12 [&_p]:max-w-2xl [&_ol]:max-w-2xl [&_ul]:max-w-2xl [&_h2]:mb-4">
      <header>
        <h1>How it works</h1>
        <p className="mt-4 text-lg">
          CarDealr estimates what a car should be listed for, then looks for ones that cost less with no obvious reason why.
        </p>
      </header>

      <section>
        <h2>From listing to deal</h2>
        <ol className="list-decimal pl-5 space-y-2">
          <li>A daily job collects Bay Area dealer listings, and a weekly one collects them nationwide.</li>
          <li>A regression model learns prices from the nationwide listings, using year, mileage, trim, transmission, accidents and ownership.</li>
          <li>Each car is priced by a version of the model that never saw it, or anything else from its dealer.</li>
          <li>Cars well below their estimate are marked as good deals, unless something needs checking first.</li>
        </ol>
      </section>

      <section>
        <div className="max-w-3xl flex flex-wrap items-center justify-between gap-4 mb-4">
          <h2 className="!mb-0">How accurate it is</h2>
          <PoweredBy />
        </div>
        <p>Tested on 372 listings from dealers the model had never seen:</p>
        <div className="mt-4 max-w-3xl border-t-2 border-ink">
          <table className="w-full">
            <thead className="text-left text-base text-soft align-bottom">
              <tr><th className="py-3 pr-4 font-normal">Method</th><th className="py-3 pr-4 font-normal">Typical error</th><th className="py-3 pr-4 font-normal">Within 5%</th></tr>
            </thead>
            <tbody className="tabular-nums">
              {RESULTS.map(([name, err, close]) => (
                <tr key={name} className={`border-t border-rule ${name.startsWith("CarDealr") ? "font-semibold" : ""}`}><td className="py-3 pr-4">{name}</td><td className="py-3 pr-4">{err}</td><td className="py-3 pr-4">{close}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="mt-4">
          The model and the close comparison are roughly tied: the difference is small enough to be chance. The model
          sets the price because it can account for accidents and exact mileage, even when a car has few close matches.
        </p>
      </section>

      <section>
        <h2>Why the cheapest cars aren&apos;t the best deals</h2>
        <p>
          The biggest apparent bargains are often cars with a salvage or rebuilt title, and the listing data doesn&apos;t
          say so. A dealer chain that specializes in them made up about 6% of listings, so its cars are left out of the
          pricing. Any car more than 15% below its estimate is set aside to check instead of being called a deal.
        </p>
      </section>

      <section>
        <h2>What it can&apos;t tell you</h2>
        <ul className="list-disc pl-5 space-y-2">
          <li>It uses asking prices. What cars finally sell for isn&apos;t public.</li>
          <li>It doesn&apos;t know about options, modifications or condition.</li>
          <li>It covers dealers only, not private sellers.</li>
          <li>When there&apos;s no history report, it says so instead of assuming the car is clean.</li>
        </ul>
      </section>
    </article>
  );
}
