// Auto.dev's terms require this badge beside the data on every public page that shows it,
// loaded from their site and at least 20px tall: https://www.auto.dev/attribution
export default function PoweredBy() {
  return (
    <a href="https://auto.dev" className="inline-block p-2.5 -m-2.5 shrink-0">
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src="https://auto.dev/badge/powered-by-light.svg" alt="Powered by Auto.dev" height={20} className="h-5 w-auto" />
    </a>
  );
}
