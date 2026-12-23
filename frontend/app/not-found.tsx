import Link from "next/link";

export default function NotFound() {
  return (
    <div className="wrap py-16">
      <h1>We couldn&apos;t find that page</h1>
      <p className="mt-2 text-soft">If you were looking for a car, its link may be wrong.</p>
      <Link href="/" className="link mt-6 inline-block">See all cars</Link>
    </div>
  );
}
