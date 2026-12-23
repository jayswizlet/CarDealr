"use client";

export default function ErrorPage({ reset }: { reset: () => void }) {
  return (
    <div className="wrap py-16">
      <h1>We couldn&apos;t load the listings</h1>
      <p className="mt-2 text-soft">The database may be starting up. Try again in a few seconds.</p>
      <button onClick={reset} className="mt-6 bg-ink px-5 py-3 font-semibold text-white">Try again</button>
    </div>
  );
}
