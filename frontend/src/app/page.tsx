import { getCityUtilities, getElectricRate, listCities } from "@/lib/db";
import CityGridClient, { type CityCardData } from "@/components/CityGridClient";

export const dynamic = "force-dynamic";

const CITY_FLAG_TOKENS: Record<
  string,
  { code: string; primary: string; accent: string; name: string }
> = {
  "lacity.gov": { code: "LA", primary: "#003087", accent: "#F2A900", name: "Los Angeles" },
  "www.santamonica.gov": { code: "SM", primary: "#005A8B", accent: "#00A3AD", name: "Santa Monica" },
  "www.burbankca.gov": { code: "BB", primary: "#1B365D", accent: "#E35205", name: "Burbank" },
  "www.glendaleca.gov": { code: "GL", primary: "#003A70", accent: "#78BE20", name: "Glendale" },
  "www.cityofpasadena.net": { code: "PA", primary: "#002B5C", accent: "#D4A017", name: "Pasadena" },
  "www.longbeach.gov": { code: "LB", primary: "#005587", accent: "#00B5E2", name: "Long Beach" },
  "www.agourahillscity.org": { code: "AH", primary: "#1E3A8A", accent: "#10B981", name: "Agoura Hills" },
  "www.cityofalhambra.org": { code: "AL", primary: "#1E3A8A", accent: "#F59E0B", name: "Alhambra" },
  "www.cityofgardena.org": { code: "GA", primary: "#0F766E", accent: "#F59E0B", name: "Gardena" },
  "www.cityoflaverne.org": { code: "LV", primary: "#1D4ED8", accent: "#10B981", name: "La Verne" },
  "www.cityofmontebello.com": { code: "MB", primary: "#1E40AF", accent: "#EF4444", name: "Montebello" },
  "www.culvercity.org": { code: "CC", primary: "#0369A1", accent: "#F59E0B", name: "Culver City" },
  "www.lakewoodcity.org": { code: "LW", primary: "#047857", accent: "#38BDF8", name: "Lakewood" },
  "www.santa-clarita.com": { code: "SC", primary: "#1E3A8A", accent: "#F97316", name: "Santa Clarita" },
  "www.westcovina.org": { code: "WC", primary: "#0F172A", accent: "#10B981", name: "West Covina" },
  "www.beverlyhills.org": { code: "BH", primary: "#1E3A8A", accent: "#D97706", name: "Beverly Hills" },
  "www.torranceca.gov": { code: "TO", primary: "#1E3A8A", accent: "#0EA5E9", name: "Torrance" },
  "www.redondo.org": { code: "RB", primary: "#0284C7", accent: "#10B981", name: "Redondo Beach" },
  "www.manhattanbeach.gov": { code: "MB", primary: "#0369A1", accent: "#F59E0B", name: "Manhattan Beach" },
  "www.hermosabeach.gov": { code: "HB", primary: "#0EA5E9", accent: "#F97316", name: "Hermosa Beach" },
  "www.elsegundo.org": { code: "ES", primary: "#1E3A8A", accent: "#0EA5E9", name: "El Segundo" },
  "www.inglewood.org": { code: "IN", primary: "#1E3A8A", accent: "#EAB308", name: "Inglewood" },
  "www.hawthorneca.gov": { code: "HW", primary: "#0F172A", accent: "#38BDF8", name: "Hawthorne" },
  "www.carsonca.gov": { code: "CA", primary: "#1E3A8A", accent: "#10B981", name: "Carson" },
  "www.comptoncity.org": { code: "CO", primary: "#1E3A8A", accent: "#F59E0B", name: "Compton" },
  "www.downeyca.org": { code: "DW", primary: "#0369A1", accent: "#10B981", name: "Downey" },
  "www.norwalk.org": { code: "NW", primary: "#1E40AF", accent: "#F59E0B", name: "Norwalk" },
  "www.montereypark.ca.gov": { code: "MP", primary: "#0F766E", accent: "#F59E0B", name: "Monterey Park" },
  "www.southpasadenaca.gov": { code: "SP", primary: "#065F46", accent: "#D97706", name: "South Pasadena" },
  "www.arcadiaca.gov": { code: "AR", primary: "#1E3A8A", accent: "#10B981", name: "Arcadia" },
  "www.monroviaca.gov": { code: "MV", primary: "#0369A1", accent: "#F59E0B", name: "Monrovia" },
  "www.azusaca.gov": { code: "AZ", primary: "#1D4ED8", accent: "#0EA5E9", name: "Azusa" },
  "www.covinaca.gov": { code: "CV", primary: "#1E3A8A", accent: "#10B981", name: "Covina" },
  "www.pomonaca.gov": { code: "PM", primary: "#1E3A8A", accent: "#F59E0B", name: "Pomona" },
  "www.claremontca.gov": { code: "CL", primary: "#065F46", accent: "#F59E0B", name: "Claremont" },
  "www.sandimasca.gov": { code: "SD", primary: "#0F766E", accent: "#38BDF8", name: "San Dimas" },
  "www.walnutca.gov": { code: "WN", primary: "#1E3A8A", accent: "#10B981", name: "Walnut" },
  "www.diamondbarca.gov": { code: "DB", primary: "#0369A1", accent: "#F59E0B", name: "Diamond Bar" },
  "www.elmonteca.gov": { code: "EM", primary: "#1E40AF", accent: "#10B981", name: "El Monte" },
  "www.baldwinpark.com": { code: "BP", primary: "#0F766E", accent: "#F59E0B", name: "Baldwin Park" },
  "www.weho.org": { code: "WH", primary: "#4F46E5", accent: "#EC4899", name: "West Hollywood" },
  "www.malibucity.org": { code: "ML", primary: "#0284C7", accent: "#F59E0B", name: "Malibu" },
  "www.cityofcalabasas.com": { code: "CB", primary: "#065F46", accent: "#38BDF8", name: "Calabasas" },
  "www.cityofpalmdaleca.gov": { code: "PD", primary: "#1E3A8A", accent: "#F97316", name: "Palmdale" },
};

function domainToSlug(domain: string): string {
  return domain
    .toLowerCase()
    .replace(/^www\./, "")
    .replace(/\.(gov|org|net|com|us)$/i, "")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "");
}

function formatCityName(domain: string): string {
  const token = CITY_FLAG_TOKENS[domain.toLowerCase()];
  if (token) return token.name;
  return domain
    .replace(/^www\./, "")
    .replace(/\.(gov|org|net|com|us)$/i, "")
    .replace(/^cityof/i, "")
    .replace(/city$/i, "")
    .replace(/ca$/i, "")
    .replace(/[-_]/g, " ")
    .trim()
    .replace(/\b\w/g, (c) => c.toUpperCase());
}

function deriveCode(name: string): string {
  const parts = name.trim().split(/\s+/);
  if (parts.length >= 2) return (parts[0][0] + parts[1][0]).toUpperCase();
  return name.slice(0, 2).toUpperCase();
}

export default function HomePage() {
  const cities = listCities();

  const cardData: CityCardData[] = cities
    .map((city) => {
      const dLow = city.domain.toLowerCase();
      const token = CITY_FLAG_TOKENS[dLow];
      const cityName = formatCityName(city.domain);
      const electricRow = getElectricRate(city.domain);
      const electricUtil = getCityUtilities(city.domain).find(
        (u) => u.utility_type === "Electricity"
      );

      const hasElectric = Boolean(electricRow || electricUtil);
      const electric =
        electricRow || electricUtil
          ? {
              provider_name:
                (electricRow?.provider_name as string | null) ??
                electricUtil?.provider_name ??
                null,
              rate_summary:
                (electricRow?.rate_summary as string | null) ??
                electricUtil?.rate_summary ??
                null,
              low_bill:
                electricRow?.est_350_kwh != null ? Number(electricRow.est_350_kwh) : (electricRow?.low_bill != null ? Number(electricRow.low_bill) : null),
              mid_bill:
                electricRow?.est_650_kwh != null ? Number(electricRow.est_650_kwh) : (electricRow?.mid_bill != null ? Number(electricRow.mid_bill) : null),
              high_bill:
                electricRow?.est_1200_kwh != null ? Number(electricRow.est_1200_kwh) : (electricRow?.high_bill != null ? Number(electricRow.high_bill) : null),
              avg_cents_kwh:
                electricRow?.avg_cents_kwh != null
                  ? Number(electricRow.avg_cents_kwh)
                  : null,
              accepts_credit_card:
                (electricRow?.accepts_credit_card as string | null) ??
                electricUtil?.accepts_credit_card ??
                null,
              cc_fee_note:
                (electricRow?.cc_fee_note as string | null) ??
                electricUtil?.cc_fee_note ??
                null,
              payment_url:
                (electricRow?.payment_url as string | null) ??
                electricUtil?.payment_url ??
                null,
            }
          : null;

      return {
        domain: city.domain,
        cityName,
        citySlug: domainToSlug(city.domain),
        code: token?.code || deriveCode(cityName),
        primary: token?.primary || "#1e3a8a",
        accent: token?.accent || "#f59e0b",
        provider_name: electric?.provider_name ?? null,
        est_350_kwh: electricRow?.est_350_kwh != null ? Number(electricRow.est_350_kwh) : null,
        est_650_kwh: electricRow?.est_650_kwh != null ? Number(electricRow.est_650_kwh) : null,
        est_1200_kwh: electricRow?.est_1200_kwh != null ? Number(electricRow.est_1200_kwh) : null,
        cc_fee_note: electric?.cc_fee_note ?? null,
        payment_url: electric?.payment_url ?? null,
        rate_url: (electricRow?.rate_url as string | null) ?? null,
        pay_link_status: (electricRow?.pay_link_status as string | null) ?? null,
        rate_link_status: (electricRow?.rate_link_status as string | null) ?? null,
      };
    })
    .sort((a, b) => {
      // Cities with live electric costs/rates first, then alphabetical
      const aHasBill = a.est_650_kwh != null || a.est_350_kwh != null || a.est_1200_kwh != null ? 2 : a.provider_name ? 1 : 0;
      const bHasBill = b.est_650_kwh != null || b.est_350_kwh != null || b.est_1200_kwh != null ? 2 : b.provider_name ? 1 : 0;
      if (aHasBill !== bHasBill) return bHasBill - aHasBill;
      return a.cityName.localeCompare(b.cityName);
    });

  return (
    <main className="min-h-screen bg-slate-50 text-slate-900 px-4 py-10">
      <div className="max-w-5xl mx-auto space-y-8">
        <header className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <span className="inline-flex items-center gap-2 rounded-full bg-slate-900 text-white px-3 py-1 text-xs font-bold tracking-wide uppercase">
              AskMyCity • Greater LA Electricity
            </span>
            <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 border border-emerald-200 px-3 py-1 text-xs font-bold text-emerald-800">
              <svg
                width="14"
                height="14"
                className="w-3.5 h-3.5"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2.5"
              >
                <circle cx="11" cy="11" r="7" />
                <path d="m20 20-3.5-3.5" />
              </svg>
              Verified by AskMyCity
            </span>
          </div>

          <div>
            <h1 className="text-3xl sm:text-4xl font-black tracking-tight text-slate-900">
              Compare Greater LA Electricity Costs
            </h1>
            <p className="text-sm sm:text-base text-slate-600 mt-1.5 max-w-2xl">
              Check monthly electric bills, credit card fees, and official payment portals across{" "}
              {cities.length} Greater LA cities—without digging through buried utility PDFs.
            </p>
          </div>

          {/* 1–2–3 Click Gradient Rail */}
          <div className="rounded-2xl bg-white border border-slate-200 p-4 shadow-sm space-y-3">
            <div className="h-2 w-full rounded-full bg-gradient-to-r from-emerald-500 via-sky-500 to-blue-900" />
            <div className="grid grid-cols-3 gap-2 text-xs">
              <div>
                <span className="font-black text-emerald-700">1. Pick Your City</span>
                <p className="text-slate-500 hidden sm:block">Search by city or provider</p>
              </div>
              <div className="text-center">
                <span className="font-black text-sky-700">2. Check Your Bill</span>
                <p className="text-slate-500 hidden sm:block">Toggle 350 / 650 / 1,200 kWh</p>
              </div>
              <div className="text-right">
                <span className="font-black text-blue-900">3. Pay / Done</span>
                <p className="text-slate-500 hidden sm:block">Open verified official portal</p>
              </div>
            </div>
          </div>
        </header>

        <CityGridClient cities={cardData} />
      </div>
    </main>
  );
}
