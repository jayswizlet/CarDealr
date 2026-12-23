import assert from "node:assert/strict";
import { test } from "node:test";
import { applyFilters, countWith, filterHref, parseFilters, sortCars, type Filters } from "./filters.ts";
import type { Car } from "./queries.ts";

const none: Filters = { model: "", color: "", gearbox: "", clean: "", sort: "value" };
const car = (vin: string, over: Partial<Car>) => ({
  vin, car: "BMW M3", color: "Blue", transmission: "Manual", accidents: "no", price: 70000, miles: 10000, listed_on: "2026-12-01", ...over,
}) as Car;
const cars = [
  car("a", {}),
  car("b", { color: "Red", accidents: "unknown", price: 60000, miles: null }),
  car("c", { transmission: "Automatic", accidents: "yes", price: 80000, miles: 5000, listed_on: null }),
  car("d", { car: "Toyota GR86", price: 30000, miles: 10000, listed_on: "2026-12-20" }),
];
const vins = (list: Car[]) => list.map((c) => c.vin).join("");

test("filters combine", () => {
  assert.equal(vins(applyFilters(cars, none)), "abcd");
  assert.equal(vins(applyFilters(cars, { ...none, color: "Blue", gearbox: "manual" })), "ad");
  assert.equal(vins(applyFilters(cars, { ...none, model: "m3", gearbox: "automatic" })), "c");
});

test("no accidents leaves out cars with unknown history", () => {
  assert.equal(vins(applyFilters(cars, { ...none, clean: "1" })), "ad");
});

test("counts respect the other filters", () => {
  assert.equal(countWith(cars, { ...none, model: "m3", color: "Red" }, { color: "Blue" }), 2);
});

test("sorting puts missing values last and leaves the original alone", () => {
  assert.equal(vins(sortCars(cars, "price")), "dbac");
  assert.equal(vins(sortCars(cars, "miles")), "cadb");
  assert.equal(vins(sortCars(cars, "newest")), "dabc");
  assert.equal(vins(cars), "abcd");
});

test("unrecognised values in the address are ignored", () => {
  assert.deepEqual(parseFilters({ model: "bogus", color: "<b>", gearbox: ["manual", "x"], sort: "toString" }, ["Blue"]), none);
  assert.equal(parseFilters({ color: "Blue" }, ["Blue"]).color, "Blue");
});

test("addresses leave out defaults and survive a round trip", () => {
  assert.equal(filterHref(none), "/");
  const f: Filters = { model: "m3", color: "Blue", gearbox: "manual", clean: "1", sort: "price" };
  const params = Object.fromEntries(new URLSearchParams(filterHref(f).slice(2)));
  assert.deepEqual(parseFilters(params, ["Blue"]), f);
  assert.equal(filterHref(f, { color: "" }).includes("color"), false);
});
