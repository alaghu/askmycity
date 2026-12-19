import Database from "better-sqlite3";

const DB_PATH = "/opt/crawler-stack/data/metabase_analytics.db";

let _db: Database.Database | null = null;

export function getDb(): Database.Database {
  if (!_db) {
    _db = new Database(DB_PATH, { readonly: true, fileMustExist: true });
    _db.pragma("query_only = ON");
  }
  return _db;
}

export interface CityScorecard {
  domain: string;
  clarity_score: number | null;
  clarity_grade: string | null;
  reading_grade_level: number | null;
  buried_pdf_count: number | null;
  accessibility_flags: number | null;
  broken_link_count: number | null;
  last_updated_visible: number | null;
  crawl_week: string | null;
}

export interface CityUtility {
  domain: string;
  utility_type: string;
  provider_name: string | null;
  rate_summary: string | null;
  accepts_credit_card: string | null;
  cc_fee_note: string | null;
  payment_url: string | null;
  rate_url: string | null;
  last_verified: string | null;
}

export function listCities(): CityScorecard[] {
  return getDb()
    .prepare(
      `SELECT domain, clarity_score, clarity_grade, reading_grade_level,
              buried_pdf_count, accessibility_flags, broken_link_count,
              last_updated_visible, crawl_week
       FROM civic_scorecards
       ORDER BY clarity_score DESC, domain ASC`
    )
    .all() as CityScorecard[];
}

export function getCityUtilities(domain: string): CityUtility[] {
  return getDb()
    .prepare(
      `SELECT * FROM civic_utilities
       WHERE domain = ?
       ORDER BY utility_type ASC`
    )
    .all(domain.trim().toLowerCase()) as CityUtility[];
}


export interface ElectricRateRow {
  domain: string;
  provider_name?: string | null;
  rate_summary?: string | null;
  low_bill?: number | null;
  mid_bill?: number | null;
  high_bill?: number | null;
  avg_cents_kwh?: number | null;
  fixed_charge?: number | null;
  accepts_credit_card?: string | null;
  cc_fee_note?: string | null;
  payment_url?: string | null;
  rate_url?: string | null;
  [key: string]: unknown;
}

export function getElectricRate(domain: string): ElectricRateRow | null {
  try {
    const db = getDb();
    const row = db
      .prepare("SELECT * FROM civic_electric_rates WHERE LOWER(domain) = LOWER(?) LIMIT 1")
      .get(domain) as ElectricRateRow | undefined;
    return row ?? null;
  } catch {
    return null;
  }
}
