"use client";

import Link from "next/link";
import { useMemo, useState } from "react";

export interface CityCardUtility {
  utility_type: string;
  slug: string;
  label: string;
  icon: string;
  cls: string;
}

export interface CityCardData {
  domain: string;
  cityName: string;
  citySlug: string;
  code: string;
  primary: string;
  accent: string;
  provider_name?: string | null;
  est_350_kwh?: number | null;
  est_650_kwh?: number | null;
  est_1200_kwh?: number | null;
  payment_url?: string | null;
  utilities?: CityCardUtility[];
}

type TierKey = "350" | "650" | "1200";

const TIERS: { key: TierKey; label: string; sub: string }[] = [
  { key: "350", label: "Low Usage", sub: "350 kWh/mo" },
  { key: "650", label: "Avg Home", sub: "650 kWh/mo" },
  { key: "1200", label: "High Usage", sub: "1,200 kWh/mo" },
];

function getTierBill(c: CityCardData, tier: TierKey): number | null {
  if (tier === "350") return c.est_350_kwh ?? null;
  if (tier === "650") return c.est_650_kwh ?? null;
  return c.est_1200_kwh ?? null;
}

export default function CityGridClient({ cities }: { cities: CityCardData[] }) {
  const [query, setQuery] = useState("");
  const [tier, setTier] = useState<TierKey>("650");
  const [liveOnly, setLiveOnly] = useState(false);

  const stats = useMemo(() => {
    const withRates = cities
      .map((c) => ({ city: c, bill: getTierBill(c, tier) }))
      .filter((x): x is { city: CityCardData; bill: number } => x.bill != null && x.bill > 0)
      .sort((a, b) => a.bill - b.bill);
    if (withRates.length === 0) return null;
    const cheapest = withRates[0];
    const priciest = withRates[withRates.length - 1];
    return {
      cheapest,
      priciest,
      diff: priciest.bill - cheapest.bill,
    };
  }, [cities, tier]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return cities.filter((c) => {
      const bill = getTierBill(c, tier);
      if (liveOnly && bill == null) return false;
      if (!q) return true;
      return (
        c.cityName.toLowerCase().includes(q) ||
        c.domain.toLowerCase().includes(q) ||
        (c.provider_name || "").toLowerCase().includes(q)
      );
    });
  }, [cities, query, tier, liveOnly]);

  return (
    <div className="space-y-6">
      {/* Hairline Control Panel */}
      <div className="rounded-xl bg-[#1D3A2E] border border-[#EFECE1]/25 overflow-hidden">
        {/* Cheapest vs. Most Expensive Strip */}
        {stats && (
          <div className="grid grid-cols-1 md:grid-cols-3 divide-y md:divide-y-0 md:divide-x divide-[#EFECE1]/20 border-b border-[#EFECE1]/20">
            <div className="p-4 sm:p-5">
              <div className="text-[11px] font-semibold uppercase tracking-[0.14em] text-[#A7B8AE]">
                Lowest Est. Bill ({tier} kWh)
              </div>
              <div className="mt-1 flex items-baseline gap-2">
                <span className="font-serif text-3xl font-normal tracking-tight text-[#EFECE1]">
                  ${Math.round(stats.cheapest.bill)}/mo
                </span>
                <span className="text-xs text-[#D9C9A3]">
                  {stats.cheapest.city.cityName}
                </span>
              </div>
            </div>
            <div className="p-4 sm:p-5">
              <div className="text-[11px] font-semibold uppercase tracking-[0.14em] text-[#A7B8AE]">
                Highest Est. Bill ({tier} kWh)
              </div>
              <div className="mt-1 flex items-baseline gap-2">
                <span className="font-serif text-3xl font-normal tracking-tight text-[#EFECE1]">
                  ${Math.round(stats.priciest.bill)}/mo
                </span>
                <span className="text-xs text-[#A7B8AE]">
                  {stats.priciest.city.cityName}
                </span>
              </div>
            </div>
            <div className="p-4 sm:p-5">
              <div className="text-[11px] font-semibold uppercase tracking-[0.14em] text-[#A7B8AE]">
                Monthly Spread
              </div>
              <div className="mt-1 flex items-baseline gap-2">
                <span className="font-serif text-3xl font-normal tracking-tight text-[#D9C9A3]">
                  ${Math.round(stats.diff)}/mo
                </span>
                <span className="text-xs text-[#A7B8AE]">
                  (${Math.round(stats.diff * 12).toLocaleString()}/yr gap)
                </span>
              </div>
            </div>
          </div>
        )}

        {/* Search & Usage Tier Switcher */}
        <div className="p-4 sm:p-5 space-y-4">
          <div className="flex flex-col lg:flex-row gap-3">
            <div className="flex flex-1 border border-[#EFECE1]/30 rounded-lg overflow-hidden bg-[#132920]">
              <input
                type="search"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search city or provider (e.g., Burbank, LADWP, SCE)..."
                className="flex-1 bg-transparent px-4 py-2.5 text-sm text-[#EFECE1] placeholder-[#A7B8AE]/70 focus:outline-none"
              />
              {query && (
                <button
                  type="button"
                  onClick={() => setQuery("")}
                  className="px-3 text-xs font-semibold text-[#A7B8AE] hover:text-[#EFECE1]"
                >
                  Clear
                </button>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-2 shrink-0">
              {TIERS.map((t) => {
                const active = tier === t.key;
                return (
                  <button
                    key={t.key}
                    type="button"
                    onClick={() => setTier(t.key)}
                    className={`px-3.5 py-2 rounded-lg text-xs border transition ${
                      active
                        ? "bg-[#EFECE1] text-[#132920] border-[#EFECE1] font-bold"
                        : "bg-transparent text-[#EFECE1] border-[#EFECE1]/30 hover:bg-[#244739]"
                    }`}
                  >
                    {t.label} <span className={active ? "text-[#132920]/75 font-normal" : "text-[#A7B8AE]"}>({t.sub})</span>
                  </button>
                );
              })}
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 pt-3 border-t border-[#EFECE1]/15 text-xs text-[#A7B8AE]">
            <label className="inline-flex items-center gap-2 cursor-pointer select-none hover:text-[#EFECE1]">
              <input
                type="checkbox"
                checked={liveOnly}
                onChange={(e) => setLiveOnly(e.target.checked)}
                className="rounded border-[#EFECE1]/40 bg-[#132920] accent-[#EFECE1]"
              />
              Show cities with live electric rates only
            </label>
            <span className="uppercase tracking-[0.1em]">
              Showing <strong className="text-[#EFECE1]">{filtered.length}</strong> of {cities.length} cities
            </span>
          </div>
        </div>
      </div>

      {/* Greater LA Editorial City Grid */}
      <section
        aria-label="Greater LA Cities"
        className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4"
      >
        {filtered.map((city) => {
          const bill = getTierBill(city, tier);
          return (
            <article
              key={city.domain}
              className="flex flex-col justify-between rounded-xl bg-[#1D3A2E] border border-[#EFECE1]/25 p-5 hover:bg-[#244739] transition"
            >
              <div className="space-y-4">
                <div className="flex items-start justify-between gap-2">
                  <div className="inline-flex items-center gap-2.5">
                    <span className="inline-flex items-center justify-center w-8 h-8 rounded border border-[#EFECE1]/40 bg-[#132920] text-[11px] font-bold tracking-wider text-[#EFECE1]">
                      {city.code}
                    </span>
                    <div>
                      <h2 className="text-base font-medium text-[#EFECE1] leading-tight">
                        {city.cityName}
                      </h2>
                      <p className="text-xs text-[#A7B8AE] mt-0.5 truncate max-w-[165px]">
                        {city.provider_name || "Electric Utility"}
                      </p>
                    </div>
                  </div>
                  <span className="shrink-0 rounded border border-[#EFECE1]/25 bg-[#132920] px-2 py-0.5 text-[10px] font-semibold uppercase tracking-[0.12em] text-[#D9C9A3]">
                    Electric
                  </span>
                </div>

                {/* Big Serif Monthly Bill Readout */}
                <div className="border border-[#EFECE1]/20 rounded-lg bg-[#132920]/70 px-4 py-3 flex items-baseline justify-between">
                  <span className="font-serif text-3xl font-normal tracking-tight text-[#EFECE1]">
                    {bill != null ? `$${Math.round(bill)}/mo` : "Pending"}
                  </span>
                  <span className="text-[11px] uppercase tracking-[0.12em] text-[#A7B8AE]">
                    {tier} kWh
                  </span>
                </div>
              </div>

              <div className="mt-4 pt-3 border-t border-[#EFECE1]/15 flex items-center justify-between gap-2 text-xs">
                {city.payment_url ? (
                  <a
                    href={city.payment_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1 rounded border border-[#EFECE1]/35 px-2.5 py-1 text-[#EFECE1] hover:bg-[#EFECE1] hover:text-[#132920] transition font-medium"
                  >
                    Pay Portal <span aria-hidden="true">↗</span>
                  </a>
                ) : (
                  <span className="text-[#A7B8AE]">Portal pending</span>
                )}
                <Link
                  href={`/${city.citySlug}/electricity`}
                  className="font-semibold text-[#D9C9A3] hover:text-[#EFECE1] transition"
                >
                  Electric Guide &rarr;
                </Link>
              </div>
            </article>
          );
        })}
      </section>
    </div>
  );
}
