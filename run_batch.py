import concurrent.futures
import datetime
import json
import os
import sqlite3
import subprocess
from urllib.parse import urlparse
import duckdb

BASE_DIR = "/opt/crawler-stack"
DOMAINS_FILE = f"{BASE_DIR}/domains.txt"
DB_PATH = f"{BASE_DIR}/crawler_state.db"
PAGES_DIR = f"{BASE_DIR}/data/parquet/pages"
REPORTS_DIR = f"{BASE_DIR}/data/parquet/reports"
MAX_PARALLEL_SITES = 4  # Safe for 2 OCPUs / 12 GB RAM without --browser


def init_db():
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS crawl_runs (
                domain TEXT,
                crawl_week TEXT,
                crawled_at TEXT,
                status TEXT,
                duration_sec REAL,
                PRIMARY KEY (domain, crawl_week)
            )
        """)


def load_urls():
    if not os.path.exists(DOMAINS_FILE):
        return []
    urls = []
    with open(DOMAINS_FILE) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#"):
                urls.append(line if line.startswith("http") else f"https://{line}")
    return urls


def crawl_site(url):
    domain = urlparse(url).netloc.replace(":", "_")
    week_str = datetime.date.today().strftime("%G-W%V")
    tmp_json = f"/tmp/{domain}_{week_str}.json"
    tmp_pages_json = f"/tmp/{domain}_{week_str}_pages.json"

    pages_out_dir = f"{PAGES_DIR}/crawl_week={week_str}"
    reports_out_dir = f"{REPORTS_DIR}/crawl_week={week_str}"
    os.makedirs(pages_out_dir, exist_ok=True)
    os.makedirs(reports_out_dir, exist_ok=True)

    pages_parquet = f"{pages_out_dir}/{domain}.parquet"
    reports_parquet = f"{reports_out_dir}/{domain}.parquet"

    start = datetime.datetime.now(datetime.timezone.utc)
    cmd = [
        "siteone-crawler",
        f"--url={url}",
        "--workers=6",
        "--max-reqs-per-sec=12", "--max-visited-urls=120", "--max-depth=3",
        f"--output-json-file={tmp_json}",
    ]

    try:
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=600)

        with open(tmp_json) as f:
            raw = json.load(f)
        rows = raw.get("results", [])
        with open(tmp_pages_json, "w") as f:
            json.dump(rows, f)

        con = duckdb.connect()
        if rows:
            con.execute(f"""
                COPY (
                    SELECT '{domain}' AS domain, '{week_str}' AS crawl_week, CURRENT_TIMESTAMP AS crawled_at,
                           url, status, type, size, elapsedTime, cacheLifetime, cacheTypeFlags, extras
                    FROM read_json_auto('{tmp_pages_json}')
                ) TO '{pages_parquet}' (FORMAT PARQUET, COMPRESSION ZSTD);
            """)
        con.execute(f"""
            COPY (
                SELECT '{domain}' AS domain, '{week_str}' AS crawl_week, CURRENT_TIMESTAMP AS crawled_at,
                       qualityScores, stats, summary, tables
                FROM read_json_auto('{tmp_json}')
            ) TO '{reports_parquet}' (FORMAT PARQUET, COMPRESSION ZSTD);
        """)
        con.close()
        status = "done"
    except Exception as e:
        print(f"[ERROR] {domain}: {e}")
        status = "failed"
    finally:
        for p in (tmp_json, tmp_pages_json):
            if os.path.exists(p):
                os.remove(p)

    duration = (datetime.datetime.now(datetime.timezone.utc) - start).total_seconds()
    return (domain, week_str, start.isoformat(), status, round(duration, 2))


def sync_to_sqlite():
    con = duckdb.connect(f"{BASE_DIR}/data/analytics.duckdb")
    con.execute("INSTALL sqlite; LOAD sqlite;")
    con.execute(f"ATTACH '{BASE_DIR}/data/metabase_analytics.db' AS sqlite_db (TYPE SQLITE);")
    con.execute("CREATE OR REPLACE TABLE sqlite_db.crawled_pages AS SELECT * FROM crawled_pages;")
    con.execute("""
        CREATE OR REPLACE TABLE sqlite_db.site_reports AS
        SELECT domain, crawl_week, crawled_at,
               CAST(qualityScores AS VARCHAR) AS quality_scores,
               CAST(stats AS VARCHAR) AS stats,
               CAST(summary AS VARCHAR) AS summary
        FROM site_reports;
    """)
    con.close()
    print("Synced Parquet views to metabase_analytics.db.")


def main():
    init_db()
    urls = load_urls()
    if not urls:
        print("No active URLs in domains.txt")
        return

    with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_PARALLEL_SITES) as pool:
        results = list(pool.map(crawl_site, urls))

    with sqlite3.connect(DB_PATH) as conn:
        conn.executemany("""
            INSERT OR REPLACE INTO crawl_runs (domain, crawl_week, crawled_at, status, duration_sec)
            VALUES (?, ?, ?, ?, ?)
        """, results)

    done = sum(1 for r in results if r[3] == "done")
    print(f"Batch complete: {done}/{len(results)} succeeded.")
    if done > 0:
        sync_to_sqlite()
        try:
            from vector_keywords import run_linear_algebra_pipeline
            run_linear_algebra_pipeline(target_domain="mykeywordrank.com")
        except Exception as e:
            print(f"[WARN] Vector keyword pipeline failed: {e}")



    try:
        from civic_scorer import run_civic_pipeline
        run_civic_pipeline()
    except Exception as e:
        print(f"[WARN] Civic scorer failed: {e}")



    try:
        import subprocess
        subprocess.run(["/opt/crawler-stack/venv/bin/python", "/opt/crawler-stack/verify_links.py"], check=False)
    except Exception as e:
        print(f"[WARN] verify_links.py failed: {e}")

if __name__ == "__main__":
    main()
