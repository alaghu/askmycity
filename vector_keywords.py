import concurrent.futures
import datetime
import json
import os
import re
import sqlite3
import sys
import urllib.request
from urllib.parse import urlparse

import duckdb
import numpy as np
from bs4 import BeautifulSoup
from scipy.sparse import csr_matrix
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, CountVectorizer
from sklearn.preprocessing import normalize

BASE_DIR = "/opt/crawler-stack"
PARQUET_PAGES = f"{BASE_DIR}/data/parquet/pages/**/*.parquet"
OUT_KW_DIR = f"{BASE_DIR}/data/parquet/vector_keywords"
OUT_SIM_DIR = f"{BASE_DIR}/data/parquet/domain_similarity"
OUT_FACTORS_DIR = f"{BASE_DIR}/data/parquet/topic_factors"
OUT_GAPS_DIR = f"{BASE_DIR}/data/parquet/domain_keyword_gaps"
SQLITE_DB = f"{BASE_DIR}/data/metabase_analytics.db"

STOP_WORDS = list(set(ENGLISH_STOP_WORDS) | {
    "http", "https", "www", "com", "org", "net", "html", "php", "page", "home",
    "click", "here", "read", "more", "menu", "skip", "content", "copyright",
    "rights", "reserved", "privacy", "policy", "terms", "use", "contact", "us",
    "cookie", "cookies", "accept", "sign", "login", "log", "register"
})

ZONE_WEIGHTS = {
    "title": 5.0,
    "h1": 4.0,
    "meta": 3.0,
    "h2": 2.0,
    "url": 1.5,
    "body": 1.0,
}


def clean(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\s-]", " ", text.lower())).strip()


def fetch_and_parse_url(url: str) -> dict | None:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "MyKeywordRankBot/1.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            if "text/html" not in resp.headers.get("Content-Type", ""):
                return None
            html = resp.read().decode("utf-8", errors="ignore")
    except Exception:
        return None

    soup = BeautifulSoup(html, "lxml")
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    meta_tag = soup.find("meta", attrs={"name": re.compile(r"^description$", re.I)})
    meta = meta_tag.get("content", "") if meta_tag else ""
    h1 = " ".join(h.get_text(" ", strip=True) for h in soup.find_all("h1"))
    h2 = " ".join(h.get_text(" ", strip=True) for h in soup.find_all(["h2", "h3"]))
    slug = urlparse(url).path.replace("/", " ").replace("-", " ").replace("_", " ")

    for tag in soup(["script", "style", "noscript", "svg", "nav", "footer", "header"]):
        tag.decompose()
    body = soup.get_text(" ", strip=True)

    return {
        "title": clean(title),
        "h1": clean(h1),
        "meta": clean(meta),
        "h2": clean(h2),
        "url": clean(slug),
        "body": clean(body),
    }


def build_domain_corpora(max_pages_per_domain: int = 40) -> dict[str, dict[str, str]]:
    con = duckdb.connect()
    rows = con.execute(f"""
        WITH ranked AS (
            SELECT domain, url,
                   ROW_NUMBER() OVER (PARTITION BY domain ORDER BY LENGTH(url) ASC) AS rn
            FROM read_parquet('{PARQUET_PAGES}', hive_partitioning=true, union_by_name=true)
            WHERE LOWER(CAST(type AS VARCHAR)) IN ('html', '1') AND TRY_CAST(status AS INTEGER) = 200
        )
        SELECT domain, url FROM ranked WHERE rn <= {max_pages_per_domain}
    """).fetchall()
    con.close()

    domain_docs: dict[str, dict[str, list[str]]] = {}

    def worker(item):
        dom, u = item
        return dom, fetch_and_parse_url(u)

    with concurrent.futures.ThreadPoolExecutor(max_workers=16) as pool:
        for dom, parsed in pool.map(worker, rows):
            if not parsed:
                continue
            bucket = domain_docs.setdefault(dom, {z: [] for z in ZONE_WEIGHTS})
            for z in ZONE_WEIGHTS:
                if parsed[z]:
                    bucket[z].append(parsed[z])

    return {
        dom: {z: " ".join(texts) for z, texts in zones.items()}
        for dom, zones in domain_docs.items()
    }


def optimize_sqlite_indexes():
    if not os.path.exists(SQLITE_DB):
        return
    with sqlite3.connect(SQLITE_DB) as conn:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_kw_domain_kw ON domain_keywords_norm(domain, keyword);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_kw_keyword ON domain_keywords_norm(keyword);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_sim_domain ON domain_similarity(domain, cosine_similarity DESC);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_factors_id ON topic_factors(factor_id, domain_loading DESC);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_gaps_target ON domain_keyword_gaps(target_domain, gap_score DESC);")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_pages_dom_week ON crawled_pages(domain, crawl_week);")


def run_linear_algebra_pipeline(target_domain: str | None = "mykeywordrank.com", top_k: int = 30):
    corpora = build_domain_corpora(max_pages_per_domain=40)
    domains = sorted(corpora.keys())
    D = len(domains)
    if D == 0:
        print("No HTML pages found in Parquet dataset.")
        return

    print(f"Vectorizing {D} domains...")

    # 1. Fit shared 1- to 3-gram vocabulary across all domains
    all_zone_texts = [" ".join(corpora[d][z] for z in ZONE_WEIGHTS) for d in domains]
    vec = CountVectorizer(
        ngram_range=(1, 3),
        stop_words=STOP_WORDS,
        min_df=1 if D < 5 else 2,
        max_features=25000,
    )
    vec.fit(all_zone_texts)
    vocab = vec.get_feature_names_out()
    V = len(vocab)

    # 2. Zone-Weighted Document-Term Matrix W (D x V)
    W = csr_matrix((D, V), dtype=np.float64)
    zone_matrices = {}
    for zone, weight in ZONE_WEIGHTS.items():
        M_z = vec.transform([corpora[d][zone] for d in domains]).astype(np.float64)
        zone_matrices[zone] = M_z
        W = W + (weight * M_z)

    # 3. Sublinear Log-TF * Smooth-IDF
    W_log = W.copy()
    W_log.data = 1.0 + np.log(W_log.data)
    df = np.asarray((W > 0).sum(axis=0)).ravel()
    idf = np.log((1.0 + D) / (1.0 + df)) + 1.0
    X_tfidf = W_log.multiply(idf).tocsr()

    # 4. L2 Row Normalization (||x_d||_2 = 1)
    X_norm = normalize(X_tfidf, norm="l2", axis=1)

    # 5. Cosine Similarity Matrix S = X_norm @ X_norm.T (D x D)
    S = (X_norm @ X_norm.T).toarray()

    # 6. Truncated SVD Latent Topic Factors
    factor_rows = []
    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
    week_str = datetime.date.today().strftime("%G-W%V")
    n_factors = min(8, D - 1) if D > 1 else 0
    if n_factors >= 1:
        svd = TruncatedSVD(n_components=n_factors, random_state=42)
        U_sigma = svd.fit_transform(X_norm)
        Vt = svd.components_
        print("\n=== Top Latent Keyword Factors (SVD Eigen-Topics) ===")
        for f_idx in range(n_factors):
            top_terms = [str(vocab[i]) for i in Vt[f_idx].argsort()[::-1][:8]]
            var_ratio = float(svd.explained_variance_ratio_[f_idx])
            print(f"Factor {f_idx + 1} (var={var_ratio:.1%}): {', '.join(top_terms[:6])}")
            for d_idx, dom in enumerate(domains):
                factor_rows.append({
                    "domain": dom,
                    "crawl_week": week_str,
                    "factor_id": f_idx + 1,
                    "explained_variance": round(var_ratio, 5),
                    "domain_loading": round(float(U_sigma[d_idx, f_idx]), 5),
                    "top_terms": ", ".join(top_terms),
                    "crawled_at": now_iso,
                })

    # 7. Extract per-domain normalized keyword weights & similarity edges
    kw_rows = []
    sim_rows = []
    X_dense = X_norm.toarray()

    for d_idx, dom in enumerate(domains):
        row = X_dense[d_idx]
        top_idx = row.argsort()[::-1][:top_k]
        for v_idx in top_idx:
            score = float(row[v_idx])
            if score <= 0:
                continue
            kw_rows.append({
                "domain": dom,
                "crawl_week": week_str,
                "crawled_at": now_iso,
                "keyword": str(vocab[v_idx]),
                "ngram_len": len(str(vocab[v_idx]).split()),
                "norm_weight": round(score, 5),
                "doc_freq_sites": int(df[v_idx]),
                "title_hits": int(zone_matrices["title"][d_idx, v_idx]),
                "h1_hits": int(zone_matrices["h1"][d_idx, v_idx]),
                "meta_hits": int(zone_matrices["meta"][d_idx, v_idx]),
                "h2_hits": int(zone_matrices["h2"][d_idx, v_idx]),
                "url_hits": int(zone_matrices["url"][d_idx, v_idx]),
                "body_hits": int(zone_matrices["body"][d_idx, v_idx]),
            })

        for other_idx, other_dom in enumerate(domains):
            if d_idx != other_idx and S[d_idx, other_idx] > 0.01:
                sim_rows.append({
                    "domain": dom,
                    "peer_domain": other_dom,
                    "cosine_similarity": round(float(S[d_idx, other_idx]), 4),
                    "crawled_at": now_iso,
                })

    # 8. Competitive Gap Vector: Peer Centroid minus Target Domain
    gap_rows = []
    if target_domain and target_domain in domains and D > 1:
        t_idx = domains.index(target_domain)
        peer_mask = [i for i in range(D) if i != t_idx]
        peer_centroid = X_dense[peer_mask].mean(axis=0)
        gap_vec = peer_centroid - X_dense[t_idx]
        gap_idx = gap_vec.argsort()[::-1][:50]
        print(f"\n=== Competitive Keyword Gaps for {target_domain} (Peer Centroid - Target) ===")
        for rank, i in enumerate(gap_idx, start=1):
            g_score = float(gap_vec[i])
            if g_score <= 0:
                continue
            if rank <= 15:
                print(f"  +{g_score:.4f} | {vocab[i]} (used by {int(df[i])}/{D} sites)")
            gap_rows.append({
                "target_domain": target_domain,
                "crawl_week": week_str,
                "crawled_at": now_iso,
                "keyword": str(vocab[i]),
                "ngram_len": len(str(vocab[i]).split()),
                "gap_score": round(g_score, 5),
                "peer_centroid_weight": round(float(peer_centroid[i]), 5),
                "target_weight": round(float(X_dense[t_idx, i]), 5),
                "doc_freq_sites": int(df[i]),
                "peer_title_hits": int(zone_matrices["title"][peer_mask, i].sum()),
                "peer_h1_hits": int(zone_matrices["h1"][peer_mask, i].sum()),
            })

    # 9. Persist ZSTD Parquet & Sync to Metabase SQLite
    for d in (OUT_KW_DIR, OUT_SIM_DIR, OUT_FACTORS_DIR, OUT_GAPS_DIR):
        os.makedirs(d, exist_ok=True)

    tmp_files = {
        "kw": ("/tmp/vec_kw.json", kw_rows),
        "sim": ("/tmp/vec_sim.json", sim_rows),
        "fac": ("/tmp/vec_fac.json", factor_rows),
        "gap": ("/tmp/vec_gap.json", gap_rows),
    }
    for path, data in tmp_files.values():
        with open(path, "w") as f:
            json.dump(data, f)

    con = duckdb.connect(f"{BASE_DIR}/data/analytics.duckdb")
    con.execute("INSTALL sqlite; LOAD sqlite;")
    con.execute(f"ATTACH '{SQLITE_DB}' AS sqlite_db (TYPE SQLITE);")

    if kw_rows:
        con.execute(f"COPY (SELECT * FROM read_json_auto('/tmp/vec_kw.json')) TO '{OUT_KW_DIR}/latest.parquet' (FORMAT PARQUET, COMPRESSION ZSTD);")
        con.execute(f"CREATE OR REPLACE TABLE sqlite_db.domain_keywords_norm AS SELECT * FROM read_parquet('{OUT_KW_DIR}/latest.parquet');")
    if sim_rows:
        con.execute(f"COPY (SELECT * FROM read_json_auto('/tmp/vec_sim.json')) TO '{OUT_SIM_DIR}/latest.parquet' (FORMAT PARQUET, COMPRESSION ZSTD);")
        con.execute(f"CREATE OR REPLACE TABLE sqlite_db.domain_similarity AS SELECT * FROM read_parquet('{OUT_SIM_DIR}/latest.parquet');")
    if factor_rows:
        con.execute(f"COPY (SELECT * FROM read_json_auto('/tmp/vec_fac.json')) TO '{OUT_FACTORS_DIR}/latest.parquet' (FORMAT PARQUET, COMPRESSION ZSTD);")
        con.execute(f"CREATE OR REPLACE TABLE sqlite_db.topic_factors AS SELECT * FROM read_parquet('{OUT_FACTORS_DIR}/latest.parquet');")
    if gap_rows:
        con.execute(f"COPY (SELECT * FROM read_json_auto('/tmp/vec_gap.json')) TO '{OUT_GAPS_DIR}/latest.parquet' (FORMAT PARQUET, COMPRESSION ZSTD);")
        con.execute(f"CREATE OR REPLACE TABLE sqlite_db.domain_keyword_gaps AS SELECT * FROM read_parquet('{OUT_GAPS_DIR}/latest.parquet');")

    con.close()
    optimize_sqlite_indexes()

    for path, _ in tmp_files.values():
        if os.path.exists(path):
            os.remove(path)
    print(f"\nSynced {len(kw_rows)} keyword vectors, {len(sim_rows)} similarity edges, {len(factor_rows)} SVD factor rows, and {len(gap_rows)} gap rows to Metabase.")


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "mykeywordrank.com"
    run_linear_algebra_pipeline(target_domain=target)
