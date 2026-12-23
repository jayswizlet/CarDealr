"use client";

import { useRouter } from "next/navigation";
import { useTransition } from "react";
import { SORTS, filterHref, type Filters } from "@/lib/filters";

type Option = { value: string; label: string; count: number };

/** Applies each choice right away. It's still a normal form, so it works before scripts load. */
export default function FilterBar({ filters, colors, gearboxes, clean }: {
  filters: Filters; colors: Option[]; gearboxes: Option[]; clean: number;
}) {
  const router = useRouter();
  const [pending, start] = useTransition();
  const change = (next: Partial<Filters>) => start(() => router.push(filterHref(filters, next), { scroll: false }));
  const field = "h-11 border border-ink bg-white px-3 text-base";

  const select = (name: "color" | "gearbox", label: string, any: string, options: Option[]) => (
    <label className="flex flex-col gap-1 text-base">
      {label}
      <select name={name} value={filters[name]} onChange={(e) => change({ [name]: e.target.value })} className={field}>
        <option value="">{any}</option>
        {options.map((o) => (
          <option key={o.value} value={o.value} disabled={o.count === 0 && o.value !== filters[name]}>{o.label} ({o.count})</option>
        ))}
      </select>
    </label>
  );

  return (
    <form action="/" aria-busy={pending}
      className={`grid grid-cols-2 gap-4 sm:flex sm:flex-wrap sm:items-end sm:gap-5 ${pending ? "opacity-60" : ""}`}>
      {filters.model && <input type="hidden" name="model" value={filters.model} />}
      {select("color", "Color", "Any color", colors)}
      {select("gearbox", "Transmission", "Either", gearboxes)}
      <label className="flex flex-col gap-1 text-base">
        Sort by
        <select name="sort" value={filters.sort} onChange={(e) => change({ sort: e.target.value as Filters["sort"] })} className={field}>
          {Object.entries(SORTS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>
      </label>
      <label className="flex h-11 items-center gap-2.5 self-end text-base">
        <input type="checkbox" name="clean" value="1" checked={filters.clean === "1"} className="size-5 shrink-0 accent-ink"
          onChange={(e) => change({ clean: e.target.checked ? "1" : "" })} />
        <span>No accidents reported <span className="text-soft">({clean})</span></span>
      </label>
      <noscript><button className="h-11 bg-ink px-5 font-semibold text-white">Apply</button></noscript>
    </form>
  );
}
