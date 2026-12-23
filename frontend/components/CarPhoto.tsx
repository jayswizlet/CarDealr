"use client";

import { useEffect, useRef, useState } from "react";

/** Dealer photos live on Auto.dev's servers and can disappear, so fall back to a plain panel. */
export default function CarPhoto({ src, name, className = "", eager = false }: {
  src: string | null; name: string; className?: string; eager?: boolean;
}) {
  const ref = useRef<HTMLImageElement>(null);
  const [broken, setBroken] = useState(false);

  // The photo may have already failed before React attached onError.
  useEffect(() => {
    const img = ref.current;
    if (img?.complete && img.naturalWidth === 0) setBroken(true);
  }, []);

  if (!src?.startsWith("https://") || broken) {
    return <div className={`grid place-items-center bg-neutral-100 text-center text-sm text-soft ${className}`}>No photo</div>;
  }
  return (
    // Plain <img>: resizing through Next.js would copy every dealer photo onto our own host.
    // eslint-disable-next-line @next/next/no-img-element
    <img ref={ref} src={src} alt={`Dealer photo of a ${name}`} loading={eager ? "eager" : "lazy"} decoding="async"
      onError={() => setBroken(true)} className={`object-cover bg-neutral-100 ${className}`} />
  );
}
