import sqlite3
import urllib.request
import urllib.error
from urllib.parse import urlparse

DB = "/opt/crawler-stack/data/metabase_analytics.db"
ALLOWLIST_SUFFIXES = (
    ".gov", ".us", "ladwp.com", "sce.com", "socalgas.com",
    "burbankwaterandpower.com", "lbutilities.org", "lacitysan.org"
)

def check_url(url: str) -> str:
    if not url or not url.startswith("http"):
        return "MISSING"
    host = (urlparse(url).hostname or "").lower()
    if not any(host == s.lstrip(".") or host.endswith(s) for s in ALLOWLIST_SUFFIXES):
        return "UNLISTED_DOMAIN"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "AskMyCityLinkCheck/1.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            code = resp.getcode()
            body = resp.read(8192).decode("utf-8", errors="ignore").lower()
            if code >= 400 or "page not found" in body or "<title>404" in body:
                return f"BROKEN_{code}"
            return f"OK_{code}"
    except urllib.error.HTTPError as e:
        return f"HTTP_{e.code}"
    except Exception:
        return "UNREACHABLE"

conn = sqlite3.connect(DB)
conn.execute("PRAGMA journal_mode=WAL;")

tables = ["civic_utilities", "civic_electric_rates", "civic_water_rates", "civic_gas_rates", "civic_trash_rates"]
for t in tables:
    cols = [r[1] for r in conn.execute(f"PRAGMA table_info({t})").fetchall()]
    if "pay_link_status" not in cols:
        conn.execute(f"ALTER TABLE {t} ADD COLUMN pay_link_status TEXT DEFAULT 'PENDING'")
    if "rate_link_status" not in cols:
        conn.execute(f"ALTER TABLE {t} ADD COLUMN rate_link_status TEXT DEFAULT 'PENDING'")

    rows = conn.execute(f"SELECT rowid, payment_url, rate_url FROM {t}").fetchall()
    ok_pay = ok_rate = 0
    for rid, purl, rurl in rows:
        ps = check_url(purl)
        rs = check_url(rurl)
        conn.execute(f"UPDATE {t} SET pay_link_status=?, rate_link_status=? WHERE rowid=?", (ps, rs, rid))
        if ps.startswith("OK"): ok_pay += 1
        if rs.startswith("OK"): ok_rate += 1
    print(f"{t}: {len(rows)} rows | pay OK: {ok_pay}/{len(rows)} | rate OK: {ok_rate}/{len(rows)}")

conn.commit()
conn.close()
