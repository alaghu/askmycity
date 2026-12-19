import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { getCityUtilities, listCities } from "@/lib/db";

export const dynamic = "force-dynamic";

type PageProps = {
  params: Promise<{ city_slug: string; service_slug: string }>;
};

function slugToDomain(slug: string, domains: string[]): string | undefined {
  const norm = slug.toLowerCase().replace(/[^a-z0-9]/g, "");
  return domains.find((d) => {
    const clean = d.toLowerCase().replace(/^www\./, "").replace(/\.(gov|org|net|com|us)$/i, "").replace(/[^a-z0-9]/g, "");
    return clean === norm || d.toLowerCase() === slug.toLowerCase();
  });
}

export async function generateMetadata({ params }: PageProps): Promise<Metadata> {
  const { city_slug, service_slug } = await params;
  const label = city_slug.replace(/-/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
  const serviceLabel = service_slug.replace(/-/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
  return {
    title: `${label} ${serviceLabel} — Rates, Fees & Official Link | AskMyCity`,
    description: `Verified 3-step guide to ${label} ${serviceLabel}: rates, credit card fees, and official .gov portal link.`,
  };
}

export default async function CityServicePage({ params }: PageProps) {
  const { city_slug, service_slug } = await params;
  const cities = listCities();
  const domain = slugToDomain(city_slug, cities.map((c) => c.domain));

  if (!domain) {
    notFound();
  }

  const city = cities.find((c) => c.domain === domain);
  const utilities = getCityUtilities(domain);
  const serviceNorm = service_slug.toLowerCase().replace(/-/g, " ");
  const matched =
    utilities.find((u) => u.utility_type.toLowerCase().includes(serviceNorm)) || utilities[0];

  const cityName = domain
    .replace(/^www\./, "")
    .replace(/\.(gov|org|net|com|us)$/i, "")
    .replace(/\b\w/g, (c) => c.toUpperCase());

  return (
    <main className="min-h-screen bg-slate-50 text-slate-900 px-4 py-10">
      <div className="max-w-3xl mx-auto space-y-6">
        {/* Top Breadcrumb + Verified Seal */}
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Link href="/" className="text-sm font-semibold text-blue-700 hover:underline">
            &larr; All Greater LA Cities
          </Link>
          <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 border border-emerald-200 px-3 py-1 text-xs font-bold text-emerald-800">
            <svg width="14" height="14" className="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5">
              <circle cx="11" cy="11" r="7" />
              <path d="m20 20-3.5-3.5" />
            </svg>
            Verified by AskMyCity
          </span>
        </div>

        {/* City Header & Flags */}
        <header className="rounded-2xl bg-white border border-slate-200 p-6 shadow-sm">
          <div className="flex flex-wrap items-center gap-2 mb-3">
            <span className="rounded-md bg-slate-900 text-white px-2.5 py-0.5 text-xs font-semibold">
              {domain}
            </span>
            {city?.clarity_grade && (
              <span className="rounded-md bg-blue-50 text-blue-800 border border-blue-200 px-2.5 py-0.5 text-xs font-bold">
                Clarity Grade: {city.clarity_grade}
              </span>
            )}
            {matched?.accepts_credit_card && (
              <span className="rounded-md bg-amber-50 text-amber-800 border border-amber-200 px-2.5 py-0.5 text-xs font-semibold">
                Card Accepted: {matched.accepts_credit_card}
              </span>
            )}
          </div>
          <h1 className="text-2xl sm:text-3xl font-black tracking-tight text-slate-900">
            {cityName} — {matched ? matched.utility_type : service_slug}
          </h1>
          {matched?.provider_name && (
            <p className="text-sm text-slate-600 mt-1">Provider: {matched.provider_name}</p>
          )}
        </header>

        {/* 1-2-3 Click Gradient Rail */}
        <section className="rounded-2xl bg-white border border-slate-200 p-6 shadow-sm space-y-5">
          <div className="h-2 w-full rounded-full bg-gradient-to-r from-emerald-500 via-amber-400 to-blue-600" />
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div className="rounded-xl bg-emerald-50/70 border border-emerald-200 p-4">
              <div className="text-[11px] font-bold uppercase tracking-wider text-emerald-700">
                1. Cost / Rule
              </div>
              <p className="text-sm font-semibold text-slate-900 mt-1.5">
                {matched?.rate_summary || "Check official tariff schedule for current rates."}
              </p>
            </div>

            <div className="rounded-xl bg-amber-50/70 border border-amber-200 p-4">
              <div className="text-[11px] font-bold uppercase tracking-wider text-amber-700">
                2. Catch / Limit
              </div>
              <p className="text-sm font-semibold text-slate-900 mt-1.5">
                {matched?.cc_fee_note || "Confirm convenience fees before paying by card."}
              </p>
            </div>

            <div className="rounded-xl bg-blue-50/70 border border-blue-200 p-4 flex flex-col justify-between">
              <div>
                <div className="text-[11px] font-bold uppercase tracking-wider text-blue-700">
                  3. Official Link
                </div>
                <p className="text-xs text-slate-600 mt-1.5">
                  Last verified: {matched?.last_verified || "Pending weekly refresh"}
                </p>
              </div>
              {matched?.payment_url ? (
                <a
                  href={matched.payment_url}
                  target="_blank"
                  rel="noreferrer"
                  className="mt-3 inline-flex items-center justify-center rounded-lg bg-blue-700 hover:bg-blue-800 text-white text-xs font-bold px-3 py-2 transition"
                >
                  Open Official Portal &rarr;
                </a>
              ) : (
                <span className="mt-3 text-xs font-semibold text-slate-500">
                  Portal link pending verification
                </span>
              )}
            </div>
          </div>
        </section>
      </div>
    </main>
  );
}
