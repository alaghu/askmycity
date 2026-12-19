import type { MetadataRoute } from "next";
import { getCityUtilities, listCities } from "@/lib/db";

export const dynamic = "force-dynamic";

const BASE_URL = "https://askmycity.duckdns.org/askmycity-next";

const UTILITY_SLUGS: Record<string, string> = {
  Electricity: "electricity",
  Water: "water",
  Gas: "gas",
  "Trash / Sewer": "trash",
};

function domainToSlug(domain: string): string {
  return domain
    .toLowerCase()
    .replace(/^www\./, "")
    .replace(/\.(gov|org|net|com|us)$/i, "")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "");
}

export default function sitemap(): MetadataRoute.Sitemap {
  const entries: MetadataRoute.Sitemap = [
    {
      url: BASE_URL,
      lastModified: new Date(),
      changeFrequency: "weekly",
      priority: 1.0,
    },
  ];

  const cities = listCities();
  for (const city of cities) {
    const citySlug = domainToSlug(city.domain);
    const utilities = getCityUtilities(city.domain);

    for (const u of utilities) {
      const serviceSlug =
        UTILITY_SLUGS[u.utility_type] ||
        u.utility_type.toLowerCase().replace(/[^a-z0-9]+/g, "-");

      entries.push({
        url: `${BASE_URL}/${citySlug}/${serviceSlug}`,
        lastModified: u.last_verified ? new Date(u.last_verified) : new Date(),
        changeFrequency: "weekly",
        priority: 0.8,
      });
    }
  }

  return entries;
}
