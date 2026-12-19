"use client";

import Link from "next/link";
import { useMemo, useState } from "react";

export interface ElectricCostInfo {
  provider_name: string | null;
  rate_summary: string | null;
  low_bill: number | null;
  mid_bill: number | null;
  high_bill: number | null;
  avg_cents_kwh: number | null;
  accepts_credit_card: string | null;
  cc_fee_note: string | null;
  payment_url: string | null;
}

export interface CityCardData {
  domain: string;
  cityName: string;
  citySlug: string;
  code: string;
  primary: string;
  accent: string;
  hasElectric: boolean;
  electric: ElectricCostInfo | null;
}

type Tier = "low" | "mid" | "high";

const TIERS: { key: Tier; label: string; kwh: string }[] = [
  { key: "low", label: "Low Usage", kwh: "350 kWh/mo" },
  { key: "mid", label: "Avg Home", kwh: "650 kWh/mo" },
  { key: "high", label: "High Usage", kwh: "1,200 kWh/mo" },
];

function formatMoney(val: number | null | undefined): string {
  if (val == null || Number.isNaN(Number(val))) return "—";
  return `$${Number(val).toFixed(0)}`;
}

export default function CityGridClient({ cities }: { cities: CityCardData[] }) {
  const [query, setQuery] = useState("");
  const [tier, setTier] = useState<Tier>("mid");
  const [onlyWithRates, setOnlyWithRates] = useState(false);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return cities.filter((c) => {
      if (onlyWithRates && !c.electric && !c.hasElectric) return false;
      if (!q) return true;
      return (
        c.cityName.toLowerCase().includes(q) ||
        c.domain.toLowerCase().includes(q) ||
        (c.electric?.provider_name || "").toLowerCase().includes(q)
      );
    });
  }, [cities, query, onlyWithRates]);

  return (
    <div className="space-y-6">
      {/* Search & Usage Tier Controls */}
      <div className="rounded-2xl bg-white border border-slate-200 p-4 sm:p-5 shadow-sm space-y-4">
        <div className="flex flex-col sm:flex-row gap-3">
          <div className="relative flex-1">
            <input
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search city or electric provider (e.g., Burbank, LADWP, Glendale)..."
              className="w-full rounded-xl border border-slate-300 bg-slate-50 px-4 py-2.5 text-sm text-slate-900 placeholder-slate-400 focus:border-blue-600 focus:bg-white focus:outline-none focus:ring-2 focus:ring-blue-100"
            />
          </div>

          <div className="flex items-center gap-1.5 shrink-0" role="group" aria-label="Monthly electricity usage tier">
            {TIERS.map((t) => (
              <button
                key={t.key}
                type="button"
                onClick={() => setTier(t.key)}
                className={`px-3 py-2 rounded-lg text-xs font-bold border transition cursor-pointer ${
                  tier === t.key
                    ? "bg-amber-500 text-slate-950 border-amber-600"
                    : "bg-white text-slate-700 border-slate-300 hover:bg-slate-100"
                }`}
              >
                {t.label}
                <span className="hidden md:inline font-normal ml-1 opacity-80">({t.kwh})</span>
              </button>
            ))}
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-slate-100 text-xs">
          <label className="inline-flex items-center gap-2 cursor-pointer font-semibold text-slate-700">
            <input
              type="checkbox"
              checked={onlyWithRates}
              onChange={(e) => setOnlyWithRates(e.target.checked)}
              className="w-4 h-4 rounded border-slate-300 text-blue-700 focus:ring-blue-500"
            />
            Show cities with live electric rates only
          </label>
          <span className="text-slate-500">
            Showing <strong className="text-slate-800">{filtered.length}</strong> of {cities.length} cities
          </span>
        </div>
      </div>

      {/* Greater LA Electricity Grid */}
      {filtered.length > 0 ? (
        <section
          aria-label="Greater LA Electricity Costs"
          className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4"
        >
          {filtered.map((city) => {
            const e = city.electric;
            const monthlyBill =
              tier === "low" ? e?.low_bill : tier === "high" ? e?.high_bill : e?.mid_bill;
            const activeKwh = tier === "low" ? "350 kWh" : tier === "high" ? "1,200 kWh" : "650 kWh";

            return (
              <article
                key={city.domain}
                className="flex flex-col justify-between rounded-2xl bg-white border border-slate-200 p-5 shadow-sm hover:border-amber-400 transition"
              >
                <div className="space-y-3">
                  {/* City Flag */}
                  <div className="flex items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-2 pr-2.5 rounded-md border border-slate-300 bg-white overflow-hidden text-xs font-black text-slate-900 shadow-xs">
                      <span
                        className="inline-flex items-center justify-center px-2 py-1 text-white tracking-wider"
                        style={{
                          background: city.primary,
                          borderRight: `3px solid ${city.accent}`,
                        }}
                      >
                        {city.code}
                      </span>
                      <span className="truncate max-w-[150px]">{city.cityName}</span>
                    </span>
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md border border-amber-300 bg-amber-50 text-amber-950 text-[11px] font-bold">
                      <span aria-hidden="true">⚡</span> Electric
                    </span>
                  </div>

                  {/* Provider / Domain */}
                  <p className="text-xs text-slate-500 truncate">
                    {e?.provider_name ? (
                      <span className="font-semibold text-slate-700">{e.provider_name}</span>
                    ) : (
                      <span className="font-mono">{city.domain}</span>
                    )}
                  </p>

                  {/* Electric Cost Block */}
                  {e && (monthlyBill != null || e.avg_cents_kwh != null || e.rate_summary) ? (
                    <div className="rounded-xl bg-amber-50/70 border border-amber-200 p-3.5 space-y-1.5">
                      <div className="flex items-baseline justify-between gap-2">
                        <span className="text-2xl font-black text-slate-950">
                          {monthlyBill != null ? `${formatMoney(monthlyBill)}/mo` : e.avg_cents_kwh != null ? `${e.avg_cents_kwh}¢/kWh` : "View Rate"}
                        </span>
                        <span className="text-[11px] font-bold text-amber-900">
                          {activeKwh}
                        </span>
                      </div>
                      {e.avg_cents_kwh != null && monthlyBill != null && (
                        <p className="text-[11px] text-slate-700">
                          Avg rate: <strong>{e.avg_cents_kwh}¢/kWh</strong>
                        </p>
                      )}
                      {e.rate_summary && (
                        <p className="text-xs text-slate-700 line-clamp-2">{e.rate_summary}</p>
                      )}
                      {e.accepts_credit_card && (
                        <p className="text-[11px] text-slate-600 pt-1 border-t border-amber-200/70">
                          Card: <strong>{e.accepts_credit_card}</strong>
                          {e.cc_fee_note ? ` • ${e.cc_fee_note}` : ""}
                        </p>
                      )}
                    </div>
                  ) : (
                    <div className="rounded-xl bg-slate-50 border border-slate-200 p-3.5 text-xs text-slate-500 italic">
                      Electric rate table pending crawl for {city.domain}.
                    </div>
                  )}
                </div>

                {/* Card Footer */}
                <div className="mt-4 pt-3 border-t border-slate-100 flex items-center justify-between text-xs">
                  {e?.payment_url ? (
                    <a
                      href={e.payment_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="font-semibold text-slate-600 hover:text-slate-900"
                    >
                      Pay Portal ↗
                    </a>
                  ) : (
                    <span className="text-slate-400 font-mono truncate max-w-[140px]">
                      {city.domain}
                    </span>
                  )}
                  <Link
                    href={`/${city.citySlug}/electricity`}
                    className="font-bold text-blue-700 hover:underline"
                  >
                    Electric Guide &rarr;
                  </Link>
                </div>
              </article>
            );
          })}
        </section>
      ) : (
        <div className="rounded-2xl bg-white border border-slate-200 p-8 text-center text-sm text-slate-500">
          No cities matched &ldquo;{query}&rdquo;.{" "}
          <button
            type="button"
            onClick={() => {
              setQuery("");
              setOnlyWithRates(false);
            }}
            className="font-bold text-blue-700 hover:underline"
          >
            Reset filters
          </button>
        </div>
      )}
    </div>
  );
}
