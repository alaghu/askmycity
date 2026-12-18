import sqlite3

DB = "/opt/crawler-stack/data/metabase_analytics.db"
conn = sqlite3.connect(DB)
conn.execute("PRAGMA journal_mode=WAL;")

conn.executescript("""
CREATE TABLE IF NOT EXISTS civic_electric_rates (
    domain TEXT PRIMARY KEY,
    provider_name TEXT,
    fixed_charge REAL,
    tier1_rate REAL,
    tier2_rate REAL,
    tier1_limit_kwh REAL,
    est_350_kwh REAL,
    est_650_kwh REAL,
    est_1200_kwh REAL,
    cc_fee_note TEXT,
    rate_url TEXT,
    payment_url TEXT,
    last_verified TEXT
);
CREATE TABLE IF NOT EXISTS civic_water_rates (
    domain TEXT PRIMARY KEY,
    provider_name TEXT,
    fixed_charge REAL,
    rate_per_hcf REAL,
    est_4_hcf REAL,
    est_10_hcf REAL,
    est_20_hcf REAL,
    cc_fee_note TEXT,
    rate_url TEXT,
    payment_url TEXT,
    last_verified TEXT
);
CREATE TABLE IF NOT EXISTS civic_gas_rates (
    domain TEXT PRIMARY KEY,
    provider_name TEXT,
    fixed_charge REAL,
    rate_per_therm REAL,
    est_15_therms REAL,
    est_40_therms REAL,
    est_80_therms REAL,
    cc_fee_note TEXT,
    rate_url TEXT,
    payment_url TEXT,
    last_verified TEXT
);
CREATE TABLE IF NOT EXISTS civic_trash_rates (
    domain TEXT PRIMARY KEY,
    provider_name TEXT,
    est_32_gal REAL,
    est_64_gal REAL,
    est_96_gal REAL,
    bulky_pickups_yr INTEGER,
    cc_fee_note TEXT,
    rate_url TEXT,
    payment_url TEXT,
    last_verified TEXT
);
""")

def calc_electric(fixed, t1, t2, limit_kwh, kwh):
    if kwh <= limit_kwh:
        return round(fixed + kwh * t1, 2)
    return round(fixed + limit_kwh * t1 + (kwh - limit_kwh) * t2, 2)

# Baseline illustrative tariff parameters for initial LA County comparison schema
electric_seed = [
    ("lacity.gov", "LADWP", 5.00, 0.24, 0.31, 350, "No card fee for residential accounts", "https://www.ladwp.com", "https://www.ladwp.com/ladwp/faces/ladwp/residential/r-paybill", "2026-12-17"),
    ("www.burbankca.gov", "Burbank Water & Power", 11.20, 0.16, 0.25, 350, "No fee via ACH; card fee may apply", "https://www.burbankwaterandpower.com", "https://www.burbankwaterandpower.com/billing-and-payments", "2026-12-17"),
    ("www.glendaleca.gov", "Glendale Water & Power", 14.00, 0.20, 0.28, 350, "Verify current portal fee", "https://www.glendaleca.gov/government/departments/glendale-water-and-power", "https://www.glendaleca.gov/government/departments/glendale-water-and-power/billing-and-payment", "2026-12-17"),
    ("www.cityofpasadena.net", "Pasadena Water & Power", 10.50, 0.21, 0.29, 350, "Verify current portal fee", "https://pwp.cityofpasadena.net", "https://pwp.cityofpasadena.net/myaccount/", "2026-12-17"),
    ("www.santamonica.gov", "SCE / Clean Power Alliance", 12.00, 0.33, 0.42, 350, "Small third-party convenience fee for cards", "https://www.sce.com/residential/rates", "https://www.sce.com/mysce/myaccount", "2026-12-17"),
    ("www.longbeach.gov", "SCE", 12.00, 0.33, 0.42, 350, "Small third-party convenience fee for cards", "https://www.sce.com/residential/rates", "https://www.sce.com/mysce/myaccount", "2026-12-17"),
]

for dom, prov, fixed, t1, t2, lim, fee, rurl, purl, lv in electric_seed:
    conn.execute("""
        INSERT OR REPLACE INTO civic_electric_rates VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
    """, (dom, prov, fixed, t1, t2, lim,
          calc_electric(fixed, t1, t2, lim, 350),
          calc_electric(fixed, t1, t2, lim, 650),
          calc_electric(fixed, t1, t2, lim, 1200),
          fee, rurl, purl, lv))

water_seed = [
    ("lacity.gov", "LADWP Water", 18.00, 7.80, "No card fee for residential accounts", "https://www.ladwp.com", "https://www.ladwp.com/ladwp/faces/ladwp/residential/r-paybill", "2026-12-17"),
    ("www.burbankca.gov", "Burbank Water & Power", 16.50, 5.20, "No fee via ACH", "https://www.burbankwaterandpower.com", "https://www.burbankwaterandpower.com/billing-and-payments", "2026-12-17"),
    ("www.glendaleca.gov", "Glendale Water & Power", 22.00, 6.40, "Verify current portal fee", "https://www.glendaleca.gov/government/departments/glendale-water-and-power", "https://www.glendaleca.gov/government/departments/glendale-water-and-power/billing-and-payment", "2026-12-17"),
    ("www.santamonica.gov", "Santa Monica Water", 20.00, 8.10, "Verify current portal fee", "https://www.santamonica.gov", "https://www.santamonica.gov/topic-explainers/utility-billing", "2026-12-17"),
    ("www.longbeach.gov", "Long Beach Utilities", 19.50, 6.90, "Verify current portal fee", "https://lbutilities.org", "https://lbutilities.org/services/billing-payments", "2026-12-17"),
]

for dom, prov, fixed, rate, fee, rurl, purl, lv in water_seed:
    conn.execute("""
        INSERT OR REPLACE INTO civic_water_rates VALUES (?,?,?,?,?,?,?,?,?,?,?)
    """, (dom, prov, fixed, rate,
          round(fixed + 4 * rate, 2),
          round(fixed + 10 * rate, 2),
          round(fixed + 20 * rate, 2),
          fee, rurl, purl, lv))

gas_seed = [
    ("lacity.gov", "SoCalGas", 5.00, 1.85, "Small fee via third-party card processor", "https://www.socalgas.com/pay-bill/understanding-your-bill/rates", "https://www.socalgas.com/pay-bill", "2026-12-17"),
    ("www.burbankca.gov", "SoCalGas", 5.00, 1.85, "Small fee via third-party card processor", "https://www.socalgas.com/pay-bill/understanding-your-bill/rates", "https://www.socalgas.com/pay-bill", "2026-12-17"),
    ("www.glendaleca.gov", "SoCalGas", 5.00, 1.85, "Small fee via third-party card processor", "https://www.socalgas.com/pay-bill/understanding-your-bill/rates", "https://www.socalgas.com/pay-bill", "2026-12-17"),
    ("www.santamonica.gov", "SoCalGas", 5.00, 1.85, "Small fee via third-party card processor", "https://www.socalgas.com/pay-bill/understanding-your-bill/rates", "https://www.socalgas.com/pay-bill", "2026-12-17"),
    ("www.longbeach.gov", "Long Beach Utilities (Gas)", 6.00, 1.60, "Verify current portal fee", "https://lbutilities.org", "https://lbutilities.org/services/billing-payments", "2026-12-17"),
]

for dom, prov, fixed, rate, fee, rurl, purl, lv in gas_seed:
    conn.execute("""
        INSERT OR REPLACE INTO civic_gas_rates VALUES (?,?,?,?,?,?,?,?,?,?,?)
    """, (dom, prov, fixed, rate,
          round(fixed + 15 * rate, 2),
          round(fixed + 40 * rate, 2),
          round(fixed + 80 * rate, 2),
          fee, rurl, purl, lv))

trash_seed = [
    ("lacity.gov", "LA Sanitation (LASAN)", 36.32, 36.32, 55.95, 2, "Billed on LADWP bill", "https://www.lacitysan.org", "https://www.ladwp.com/ladwp/faces/ladwp/residential/r-paybill", "2026-12-17"),
    ("www.burbankca.gov", "Burbank Recycle & Trash", 24.50, 32.00, 44.00, 4, "Billed on BWP bill", "https://www.burbankca.gov", "https://www.burbankwaterandpower.com/billing-and-payments", "2026-12-17"),
    ("www.glendaleca.gov", "Glendale Integrated Waste", 27.00, 35.50, 48.00, 4, "Verify current portal fee", "https://www.glendaleca.gov", "https://www.glendaleca.gov/government/departments/glendale-water-and-power/billing-and-payment", "2026-12-17"),
    ("www.santamonica.gov", "Santa Monica RRR", 34.00, 46.00, 68.00, 4, "Verify current portal fee", "https://www.santamonica.gov", "https://www.santamonica.gov/topic-explainers/utility-billing", "2026-12-17"),
    ("www.longbeach.gov", "Long Beach Environmental Services", 28.00, 36.00, 50.00, 2, "Verify current portal fee", "https://www.longbeach.gov", "https://lbutilities.org/services/billing-payments", "2026-12-17"),
]

for row in trash_seed:
    conn.execute("INSERT OR REPLACE INTO civic_trash_rates VALUES (?,?,?,?,?,?,?,?,?,?)", row)

conn.commit()
for t in ["civic_electric_rates", "civic_water_rates", "civic_gas_rates", "civic_trash_rates"]:
    print(f"{t}: {conn.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0]} rows")
conn.close()
