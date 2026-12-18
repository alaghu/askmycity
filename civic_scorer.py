import concurrent.futures
import datetime
import json
import os
import re
import sqlite3
import subprocess
from urllib.parse import urlparse

import duckdb
import numpy as np
from bs4 import BeautifulSoup
from scipy.sparse import csr_matrix
from sklearn.feature_extraction.text import CountVectorizer
from sklearn.preprocessing import normalize

BASE_DIR = "/opt/crawler-stack"
PROFILE_PATH = f"{BASE_DIR}/profiles/civic.json"
SQLITE_DB = f"{BASE_DIR}/data/metabase_analytics.db"
MAX_PARALLEL_CITIES = 4


def load_profile():
    with open(PROFILE_PATH) as f:
        return json.load(f)



def extract_pdf_snippet(pdf_url: str) -> str:
    """Memory-bounded PDF text extractor (<=1.5MB, first 4 pages) for 12GB RAM safety."""
    try:
        from pypdf import PdfReader
        import io
        req = urllib.request.Request(pdf_url, headers={"User-Agent": "AskMyCityBot/1.0"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            ctype = (resp.headers.get("Content-Type") or "").lower()
            if "pdf" not in ctype and not pdf_url.lower().endswith(".pdf"):
                return ""
            raw_bytes = resp.read(1_500_000)  # Hard 1.5 MB cap
        reader = PdfReader(io.BytesIO(raw_bytes))
        chunks = []
        for page in reader.pages[:4]:  # Hard 4-page cap
            txt = page.extract_text() or ""
            if txt.strip():
                chunks.append(txt.strip())
        merged = re.sub(r"\s+", " ", " ".join(chunks)).strip()
        return merged[:900]
    except Exception:
        return ""


def count_syllables(word: str) -> int:
    word = re.sub(r"[^a-z]", "", word.lower())
    if not word:
        return 0
    if len(word) <= 3:
        return 1
    word = re.sub(r"(?:[^laeiouy]es|ed|[^laeiouy]e)$", "", word)
    word = re.sub(r"^y", "", word)
    vowels = re.findall(r"[aeiouy]{1,2}", word)
    return max(1, len(vowels))


def flesch_kincaid_grade(text: str) -> float:
    sentences = [s.strip() for s in re.split(r"[.!?]+", text) if len(s.strip().split()) >= 3]
    words = re.findall(r"\b[a-zA-Z]{2,}\b", text)
    if not sentences or len(words) < 20:
        return 8.0
    syllables = sum(count_syllables(w) for w in words)
    grade = 0.39 * (len(words) / len(sentences)) + 11.8 * (syllables / len(words)) - 15.59
    return round(max(1.0, min(20.0, grade)), 2)


def compute_clarity_grade(fk_grade: float, buried_pdfs: int, broken_links: int, ada_flags: int, updated_visible: bool) -> tuple[float, str]:
    score = 100.0
    # Penalize reading level above 8th grade
    if fk_grade > 8.0:
        score -= min(30.0, (fk_grade - 8.0) * 4.5)
    # Penalize buried PDFs, broken links, and ADA Title II violations
    score -= min(25.0, buried_pdfs * 0.75)
    score -= min(20.0, broken_links * 2.0)
    score -= min(20.0, ada_flags * 1.5)
    if not updated_visible:
        score -= 5.0

    score = round(max(0.0, min(100.0, score)), 1)
    if score >= 93:
        letter = "A+"
    elif score >= 85:
        letter = "A"
    elif score >= 78:
        letter = "B+"
    elif score >= 70:
        letter = "B"
    elif score >= 60:
        letter = "C"
    else:
        letter = "D"
    return score, letter


def parse_civic_html(html_str: str, url: str) -> dict:
    soup = BeautifulSoup(html_str or "", "lxml")
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    h1_tags = [h.get_text(" ", strip=True) for h in soup.find_all("h1")]
    h2_tags = [h.get_text(" ", strip=True) for h in soup.find_all(["h2", "h3"])]
    meta_tag = soup.find("meta", attrs={"name": re.compile(r"^description$", re.I)})
    meta_desc = meta_tag.get("content", "").strip() if meta_tag else ""

    # ADA Title II accessibility checks
    missing_h1 = 1 if len(h1_tags) == 0 else 0
    missing_alt = sum(1 for img in soup.find_all("img") if not (img.get("alt") or "").strip())
    empty_links = sum(
        1 for a in soup.find_all("a", href=True)
        if not a.get_text(strip=True) and not (a.get("aria-label") or "").strip() and not a.find("img", alt=True)
    )

    # Buried PDFs count
    pdf_links = [
        a["href"] for a in soup.find_all("a", href=True)
        if ".pdf" in a["href"].lower()
    ]

    for tag in soup(["script", "style", "nav", "footer", "noscript"]):
        tag.decompose()
    body_text = soup.get_text(" ", strip=True)

    # Visible last-updated / modified check
    updated_visible = bool(re.search(r"(?:last\s+updated|modified|revised|effective)\s*:?\s*(?:202[0-9]|jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)", body_text, re.I))

    return {
        "title": title,
        "h1": " ".join(h1_tags),
        "meta": meta_desc,
        "h2": " ".join(h2_tags),
        "url_tokens": re.sub(r"[^a-zA-Z0-9]+", " ", urlparse(url).path),
        "body": body_text[:15000],
        "fk_grade": flesch_kincaid_grade(body_text[:10000]),
        "pdf_count": len(set(pdf_links)),
        "ada_flags": missing_h1 + missing_alt + empty_links,
        "updated_visible": updated_visible,
    }


def crawl_and_extract_city(url: str, profile: dict, week_str: str) -> dict | None:
    domain = urlparse(url).netloc.replace(":", "_")
    tmp_json = f"/tmp/civic_{domain}_{week_str}.json"
    offline_dir = f"/tmp/civic_html_{domain}"
    os.makedirs(offline_dir, exist_ok=True)

    max_urls = profile["thresholds"]["max_crawl_urls_per_city"]
    max_depth = profile["thresholds"]["max_crawl_depth"]

    cmd = [
        "siteone-crawler",
        f"--url={url}",
        "--workers=4",
        "--max-reqs-per-sec=8",
        f"--max-visited-urls={max_urls}",
        f"--max-depth={max_depth}",
        "--timeout=15",
        "--user-agent=Mozilla/5.0 (compatible; AskMyCityCivicBot/1.0)",
        f"--offline-export-dir={offline_dir}",
        f"--output-json-file={tmp_json}",
    ]

    try:
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=300)
        with open(tmp_json) as f:
            raw = json.load(f)
    except Exception as e:
        print(f"[WARN] Crawl failed for {domain}: {e}")
        return None
    finally:
        if os.path.exists(tmp_json):
            os.remove(tmp_json)

    res = raw.get("results", [])
    rows = res if isinstance(res, list) else list(res.values())
    broken_links = sum(1 for r in rows if isinstance(r, dict) and str(r.get("status") or "0").isdigit() and int(r.get("status")) >= 400)
    html_pages = [r for r in rows if isinstance(r, dict) and r.get("type") == "html" and str(r.get("status") or "0") == "200"]

    zones = {z: [] for z in profile["zone_weights"]}
    fk_grades = []
    total_pdfs = 0
    total_ada = 0
    any_updated = False
    qa_snippets = []

    # Parse exported offline HTML files for rich zone + ADA + FK extraction
    parsed_files = 0
    for root, _, files in os.walk(offline_dir):
        for fname in files:
            if not fname.endswith((".html", ".htm")):
                continue
            fpath = os.path.join(root, fname)
            try:
                with open(fpath, errors="ignore") as hf:
                    parsed = parse_civic_html(hf.read(), fname)
                for z in zones:
                    zones[z].append(parsed[z if z != "url" else "url_tokens"])
                fk_grades.append(parsed["fk_grade"])
                total_pdfs += parsed["pdf_count"]
                total_ada += parsed["ada_flags"]
                any_updated = any_updated or parsed["updated_visible"]
                if parsed["title"] and len(parsed["body"]) > 120 and len(qa_snippets) < 40:
                    qa_snippets.append({
                        "domain": domain,
                        "title": parsed["title"][:160],
                        "h1": parsed["h1"][:160],
                        "snippet": parsed["body"][:420],
                        "fk_grade": parsed["fk_grade"],
                    })
                parsed_files += 1
                if parsed_files >= 50:
                    break
            except Exception:
                continue
        if parsed_files >= 50:
            break

    # Clean up offline HTML cache
    subprocess.run(["rm", "-rf", offline_dir], check=False)

    # Fallback to JSON metadata if offline export produced 0 HTML files
    if parsed_files == 0:
        for r in html_pages[:50]:
            t = str(r.get("title") or "")
            u = str(r.get("url") or "")
            zones["title"].append(t)
            zones["url"].append(re.sub(r"[^a-zA-Z0-9]+", " ", urlparse(u).path))
            if t:
                qa_snippets.append({
                    "domain": domain,
                    "title": t[:160],
                    "h1": t[:160],
                    "snippet": f"Official municipal resource on {domain}: {t}",
                    "fk_grade": 9.5,
                })
        total_pdfs = sum(1 for r in rows if isinstance(r, dict) and ".pdf" in str(r.get("url") or "").lower())

    avg_fk = round(float(np.mean(fk_grades)), 2) if fk_grades else 9.5
    clarity_score, clarity_grade = compute_clarity_grade(avg_fk, total_pdfs, broken_links, total_ada, any_updated)

    return {
        "domain": domain,
        "url": url,
        "pages_crawled": len(rows),
        "reading_grade_level": avg_fk,
        "buried_pdf_count": total_pdfs,
        "broken_link_count": broken_links,
        "accessibility_flags": total_ada,
        "last_updated_visible": int(any_updated),
        "clarity_score": clarity_score,
        "clarity_grade": clarity_grade,
        "zone_texts": {z: " ".join(zones[z]) for z in zones},
        "qa_snippets": qa_snippets,
    }


def run_civic_pipeline():
    profile = load_profile()
    week_str = datetime.date.today().strftime("%G-W%V")
    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()

    with open(profile["domains_file"]) as f:
        urls = [line.strip() for line in f if line.strip() and not line.startswith("#")]

    print(f"Crawling and scoring {len(urls)} LA municipal websites (vertical=civic)...")
    city_results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_PARALLEL_CITIES) as pool:
        futures = [pool.submit(crawl_and_extract_city, u, profile, week_str) for u in urls]
        for fut in concurrent.futures.as_completed(futures):
            res = fut.result()
            if res:
                city_results.append(res)

    city_results.sort(key=lambda x: x["domain"])
    D = len(city_results)
    if D == 0:
        print("No civic domains succeeded.")
        return

    domains = [c["domain"] for c in city_results]
    zone_weights = profile["zone_weights"]
    stop_words = list(set(w.lower() for w in profile["stop_words"]))

    # Zone-weighted TF-IDF + L2 Normalization across the 50-city cohort
    all_texts = [" ".join(c["zone_texts"][z] for z in zone_weights) for c in city_results]
    vec = CountVectorizer(ngram_range=(1, 3), stop_words=stop_words, min_df=1 if D < 5 else 2, max_features=20000)
    vec.fit(all_texts)
    vocab = vec.get_feature_names_out()
    V = len(vocab)

    W = csr_matrix((D, V), dtype=np.float64)
    for z, w in zone_weights.items():
        M_z = vec.transform([c["zone_texts"][z] for c in city_results]).astype(np.float64)
        W = W + (w * M_z)

    W_log = W.copy()
    W_log.data = 1.0 + np.log(W_log.data)
    df = np.asarray((W > 0).sum(axis=0)).ravel()
    idf = np.log((1.0 + D) / (1.0 + df)) + 1.0
    X_norm = normalize(W_log.multiply(idf).tocsr(), norm="l2", axis=1).toarray()

    scorecard_rows = []
    gap_rows = []
    qa_rows = []

    for idx, city in enumerate(city_results):
        scorecard_rows.append({
            "domain": city["domain"],
            "url": city["url"],
            "crawl_week": week_str,
            "crawled_at": now_iso,
            "pages_crawled": city["pages_crawled"],
            "reading_grade_level": city["reading_grade_level"],
            "buried_pdf_count": city["buried_pdf_count"],
            "broken_link_count": city["broken_link_count"],
            "accessibility_flags": city["accessibility_flags"],
            "last_updated_visible": city["last_updated_visible"],
            "clarity_score": city["clarity_score"],
            "clarity_grade": city["clarity_grade"],
        })
        qa_rows.extend(city["qa_snippets"])

        if D > 1:
            peer_mask = [j for j in range(D) if j != idx]
            peer_centroid = X_norm[peer_mask].mean(axis=0)
            gap_vec = peer_centroid - X_norm[idx]
            top_gap_idx = gap_vec.argsort()[::-1][:50]
            for rank, v_idx in enumerate(top_gap_idx, start=1):
                g_score = float(gap_vec[v_idx])
                if g_score <= 0:
                    continue
                gap_rows.append({
                    "domain": city["domain"],
                    "rank": rank,
                    "term": str(vocab[v_idx]),
                    "gap_score": round(g_score, 5),
                    "peer_cities_using": int(df[v_idx]),
                    "crawl_week": week_str,
                })

    # Write ZSTD Parquet partition & sync to SQLite
    part_dir = f"{profile['parquet_partition']}/crawl_week={week_str}"
    os.makedirs(part_dir, exist_ok=True)

    with open("/tmp/civic_scores.json", "w") as f:
        json.dump(scorecard_rows, f)
    with open("/tmp/civic_gaps.json", "w") as f:
        json.dump(gap_rows, f)
    with open("/tmp/civic_qa.json", "w") as f:
        json.dump(qa_rows, f)

    con = duckdb.connect(f"{BASE_DIR}/data/analytics.duckdb")
    con.execute("INSTALL sqlite; LOAD sqlite;")
    con.execute(f"ATTACH '{SQLITE_DB}' AS sqlite_db (TYPE SQLITE);")

    con.execute(f"COPY (SELECT * FROM read_json_auto('/tmp/civic_scores.json')) TO '{part_dir}/scorecards.parquet' (FORMAT PARQUET, COMPRESSION ZSTD);")
    con.execute(f"COPY (SELECT * FROM read_json_auto('/tmp/civic_gaps.json')) TO '{part_dir}/jargon_gaps.parquet' (FORMAT PARQUET, COMPRESSION ZSTD);")

    con.execute("CREATE OR REPLACE TABLE sqlite_db.civic_scorecards AS SELECT * FROM read_json_auto('/tmp/civic_scores.json');")
    con.execute("CREATE OR REPLACE TABLE sqlite_db.civic_jargon_gaps AS SELECT * FROM read_json_auto('/tmp/civic_gaps.json');")
    con.execute("CREATE OR REPLACE TABLE sqlite_db.civic_qa_index AS SELECT * FROM read_json_auto('/tmp/civic_qa.json');")
    con.close()

    with sqlite3.connect(SQLITE_DB) as conn:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_civic_sc_dom ON civic_scorecards(domain);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_civic_gap_dom ON civic_jargon_gaps(domain, rank);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_civic_qa_dom ON civic_qa_index(domain);")

    for p in ("/tmp/civic_scores.json", "/tmp/civic_gaps.json", "/tmp/civic_qa.json"):
        if os.path.exists(p):
            os.remove(p)

    print(f"Civic baseline complete: {D} cities scored, {len(gap_rows)} gap rows, {len(qa_rows)} citizen Q&A snippets indexed.")


if __name__ == "__main__":
    run_civic_pipeline()
