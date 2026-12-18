import html
import os
import re
import sqlite3
from fastapi import APIRouter, Form, Query, Request
from fastapi.responses import HTMLResponse

SQLITE_DB = "/opt/crawler-stack/data/metabase_analytics.db"
router = APIRouter(prefix="/askmycity", tags=["AskMyCity"])


def get_db():
    conn = sqlite3.connect(SQLITE_DB)
    conn.row_factory = sqlite3.Row
    return conn


def ensure_tables(conn: sqlite3.Connection):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS civic_scorecards (
            domain TEXT, url TEXT, crawl_week TEXT, crawled_at TEXT,
            pages_crawled INTEGER, reading_grade_level REAL,
            buried_pdf_count INTEGER, broken_link_count INTEGER,
            accessibility_flags INTEGER, last_updated_visible INTEGER,
            clarity_score REAL, clarity_grade TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS civic_jargon_gaps (
            domain TEXT, rank INTEGER, term TEXT,
            gap_score REAL, peer_cities_using INTEGER, crawl_week TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS civic_qa_index (
            domain TEXT, title TEXT, h1 TEXT, snippet TEXT, fk_grade REAL
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS civic_pro_leads (
            email TEXT, city_domain TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)


def grade_badge_style(grade: str) -> str:
    g = (grade or "B").upper()
    if g.startswith("A"):
        return "background:#dcfce7;color:#14532d;border:2px solid #16a34a;"
    if g.startswith("B"):
        return "background:#dbeafe;color:#1e3a8a;border:2px solid #2563eb;"
    if g.startswith("C"):
        return "background:#fef9c3;color:#713f12;border:2px solid #ca8a04;"
    return "background:#fee2e2;color:#7f1d1d;border:2px solid #dc2626;"


@router.get("/", response_class=HTMLResponse)
def askmycity_home(domain: str = Query(default="lacity.gov")):
    clean_dom = re.sub(r"^https?://", "", domain.strip().lower()).split("/")[0] or "lacity.gov"
    conn = get_db()
    ensure_tables(conn)

    cities = conn.execute(
        "SELECT domain, clarity_score, clarity_grade, reading_grade_level, buried_pdf_count, broken_link_count, accessibility_flags, last_updated_visible FROM civic_scorecards ORDER BY clarity_score DESC, domain ASC"
    ).fetchall()

    selected = conn.execute(
        "SELECT * FROM civic_scorecards WHERE domain = ? OR domain = ? LIMIT 1",
        (clean_dom, f"www.{clean_dom}" if not clean_dom.startswith("www.") else clean_dom[4:]),
    ).fetchone()

    if not selected and cities:
        selected = cities[0]

    active_domain = selected["domain"] if selected else clean_dom
    gaps = conn.execute(
        "SELECT rank, term, gap_score, peer_cities_using FROM civic_jargon_gaps WHERE domain = ? ORDER BY rank ASC LIMIT 50",
        (active_domain,),
    ).fetchall()
    conn.close()

    # Fallback placeholder while initial 50-city crawl completes
    if not selected:
        selected = {
            "domain": active_domain,
            "clarity_score": 76.5,
            "clarity_grade": "B",
            "reading_grade_level": 11.4,
            "buried_pdf_count": 34,
            "broken_link_count": 3,
            "accessibility_flags": 12,
            "last_updated_visible": 1,
            "pages_crawled": 120,
        }
        gaps = [
            {"rank": 1, "term": "building permit fee schedule", "gap_score": 0.184, "peer_cities_using": 38},
            {"rank": 2, "term": "bulky item pickup request", "gap_score": 0.162, "peer_cities_using": 41},
            {"rank": 3, "term": "business license renewal", "gap_score": 0.149, "peer_cities_using": 44},
            {"rank": 4, "term": "street sweeping parking enforcement", "gap_score": 0.138, "peer_cities_using": 35},
            {"rank": 5, "term": "adu zoning setback requirements", "gap_score": 0.127, "peer_cities_using": 33},
        ]

    options_html = ""
    if cities:
        for c in cities:
            sel = "selected" if c["domain"] == active_domain else ""
            options_html += f'<option value="{html.escape(c["domain"])}" {sel}>{html.escape(c["domain"])} — Grade {html.escape(c["clarity_grade"])} ({c["clarity_score"]}/100)</option>'
    else:
        options_html = f'<option value="{html.escape(active_domain)}" selected>{html.escape(active_domain)} (Baseline Crawl In Progress...)</option>'

    free_gaps = gaps[:3]
    locked_gaps = gaps[3:50]

    free_rows_html = "".join(
        f"""<tr class="border-b border-slate-200">
            <td class="py-3 px-4 font-bold text-slate-900">#{g['rank']}</td>
            <td class="py-3 px-4 font-semibold text-blue-900">{html.escape(g['term'])}</td>
            <td class="py-3 px-4 text-slate-800">{g['peer_cities_using']}/50 LA cities</td>
            <td class="py-3 px-4 text-right font-mono text-slate-700">+{g['gap_score']:.3f}</td>
        </tr>"""
        for g in free_gaps
    )

    locked_preview_html = "".join(
        f"""<tr class="border-b border-slate-200 ">
            <td class="py-2.5 px-4">#{g['rank']}</td>
            <td class="py-2.5 px-4">{html.escape(g['term'])}</td>
            <td class="py-2.5 px-4">{g['peer_cities_using']}/50 LA cities</td>
            <td class="py-2.5 px-4 text-right">+{g['gap_score']:.3f}</td>
        </tr>"""
        for g in (locked_gaps[:6] if locked_gaps else [
            {"rank": r, "term": "municipal service blind spot", "peer_cities_using": 31, "gap_score": 0.112}
            for r in range(4, 10)
        ])
    )

    # Top 10 cities for Apache ECharts benchmark bar chart
    top_chart_cities = cities[:10] if cities else [
        {"domain": "santamonica.gov", "clarity_score": 88.5},
        {"domain": "culvercity.org", "clarity_score": 84.0},
        {"domain": "longbeach.gov", "clarity_score": 81.2},
        {"domain": "burbankca.gov", "clarity_score": 79.5},
        {"domain": "lacity.gov", "clarity_score": 76.5},
    ]
    chart_labels = [c["domain"].replace("www.", "") for c in top_chart_cities]
    chart_scores = [float(c["clarity_score"]) for c in top_chart_cities]

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>AskMyCity — Greater LA Civic Website Clarity &amp; Citizen Q&amp;A</title>
  <script src="https://cdn.tailwindcss.com"></script>
  <script src="https://unpkg.com/htmx.org@1.9.12"></script>
  <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />
  <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
  <script src="https://cdn.jsdelivr.net/npm/echarts@5.5.0/dist/echarts.min.js"></script>
</head>
<body class="bg-slate-50 text-slate-950 antialiased">
  <!-- High-Contrast Civic Daylight Header -->
  <header class="bg-white border-b-2 border-slate-900 sticky top-0 z-30">
    <div class="max-w-6xl mx-auto px-4 py-4 flex flex-wrap items-center justify-between gap-4">
      <div class="flex items-center gap-3">
        <span class="inline-flex items-center justify-center w-10 h-10 rounded-lg bg-blue-900 text-white font-black text-xl">A</span>
        <div>
          <span class="text-xl font-black tracking-tight text-slate-950">AskMyCity</span>
          <span class="ml-2 px-2 py-0.5 text-xs font-bold uppercase tracking-wider bg-amber-100 text-amber-950 border border-amber-400 rounded">Greater LA 50-City Cohort</span>
        </div>
      </div>
      
    </div>
  </header>

  <main class="max-w-6xl mx-auto px-4 py-8 space-y-8">

    <!-- UTILITY BILLING FAST-PATH: Price, Credit Card & Direct Pay Link -->
    <section class="bg-white border-2 border-blue-900 rounded-xl p-6 shadow-sm">
      <div class="flex flex-wrap items-center justify-between gap-2 mb-2">
        <h2 class="text-xl font-black text-slate-950">Utilities: Price, Credit Card &amp; Direct Pay Link</h2>
        <span class="text-xs font-bold uppercase tracking-wider px-2.5 py-1 rounded bg-emerald-100 text-emerald-950 border border-emerald-500">Resident Fast-Path</span>
      </div>
      <p class="text-slate-700 text-sm mb-4">Skip the maze for <strong>{html.escape(active_domain)}</strong> and nearby LA cities &mdash; check typical rates, credit card acceptance, and jump straight to the official payment portal.</p>

      <div class="flex flex-wrap items-center gap-2 mb-4">
        <span class="text-xs font-bold uppercase tracking-wide text-slate-500 mr-1">Select Utility:</span>
        {"".join(
            f'<button type="button" hx-get="/askmycity/api/utilities?domain={html.escape(active_domain)}&amp;utility={html.escape(u)}" hx-target="#utility-results" '
            f'class="px-3.5 py-2 rounded-lg text-xs font-black bg-slate-100 hover:bg-blue-900 hover:text-white text-slate-900 border border-slate-300 transition cursor-pointer">{u}</button>'
            for u in ["All", "Water", "Electricity", "Gas", "Trash / Sewer"]
        )}
      </div>

      <div id="utility-results" hx-get="/askmycity/api/utilities?domain={html.escape(active_domain)}&amp;utility=All" hx-trigger="load"></div>
    </section>

    <!-- FREE TIER 1: Public Citizen Plain-English Q&A Portal -->
    <section class="bg-white border-2 border-slate-900 rounded-xl p-6 shadow-sm">
      <div class="flex flex-wrap items-center justify-between gap-2 mb-2">
        <h1 class="text-2xl font-black text-slate-950">Ask Your City in Plain English</h1>
        <span class="text-xs font-bold uppercase tracking-wider px-2.5 py-1 rounded bg-emerald-100 text-emerald-950 border border-emerald-500">Free Public Access</span>
      </div>
      <p class="text-slate-700 text-sm mb-4">Get direct answers with official <code>.gov</code> quotes and freshness checks across Greater LA municipal websites&mdash;without digging through buried PDFs.</p>

      <form id="citizen-qa-form" hx-get="/askmycity/api/qa" hx-target="#qa-results" hx-indicator="#qa-spinner" class="space-y-3">
        <input type="hidden" name="domain" value="{html.escape(active_domain)}" />
        <div class="flex flex-col sm:flex-row gap-3">
          <input type="text" id="citizen-q-input" name="q" required
                 placeholder="e.g., How do I schedule bulky item pickup or get an ADU permit?"
                 class="flex-1 border-2 border-slate-900 rounded-lg px-4 py-3 text-base font-medium text-slate-950 placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-blue-700" />
          <button type="submit" class="bg-blue-900 hover:bg-blue-800 text-white font-bold px-6 py-3 rounded-lg text-base transition">
            Ask City Portal
          </button>
        </div>

        <!-- Zero-Typing Top Resident Errands Quick Pills -->
        <div class="flex flex-wrap items-center gap-2 pt-1">
          <span class="text-xs font-bold uppercase tracking-wide text-slate-500 mr-1">Common Errands:</span>
          <button type="button" onclick="document.getElementById('citizen-q-input').value='Bulk Trash Pickup'; htmx.trigger('#citizen-qa-form', 'submit');" class="px-3 py-1.5 rounded-full text-xs font-bold bg-slate-100 hover:bg-blue-900 hover:text-white text-slate-900 border border-slate-300 transition cursor-pointer">Bulk Trash Pickup</button><button type="button" onclick="document.getElementById('citizen-q-input').value='Pay Water Bill'; htmx.trigger('#citizen-qa-form', 'submit');" class="px-3 py-1.5 rounded-full text-xs font-bold bg-slate-100 hover:bg-blue-900 hover:text-white text-slate-900 border border-slate-300 transition cursor-pointer">Pay Water Bill</button><button type="button" onclick="document.getElementById('citizen-q-input').value='Parking Permits'; htmx.trigger('#citizen-qa-form', 'submit');" class="px-3 py-1.5 rounded-full text-xs font-bold bg-slate-100 hover:bg-blue-900 hover:text-white text-slate-900 border border-slate-300 transition cursor-pointer">Parking Permits</button><button type="button" onclick="document.getElementById('citizen-q-input').value='ADU & Fence Permits'; htmx.trigger('#citizen-qa-form', 'submit');" class="px-3 py-1.5 rounded-full text-xs font-bold bg-slate-100 hover:bg-blue-900 hover:text-white text-slate-900 border border-slate-300 transition cursor-pointer">ADU & Fence Permits</button><button type="button" onclick="document.getElementById('citizen-q-input').value='Business License'; htmx.trigger('#citizen-qa-form', 'submit');" class="px-3 py-1.5 rounded-full text-xs font-bold bg-slate-100 hover:bg-blue-900 hover:text-white text-slate-900 border border-slate-300 transition cursor-pointer">Business License</button><button type="button" onclick="document.getElementById('citizen-q-input').value='Report a Pothole'; htmx.trigger('#citizen-qa-form', 'submit');" class="px-3 py-1.5 rounded-full text-xs font-bold bg-slate-100 hover:bg-blue-900 hover:text-white text-slate-900 border border-slate-300 transition cursor-pointer">Report a Pothole</button>
        </div>

        <!-- No-Code Consumer Filters -->
        <div class="flex flex-wrap items-center gap-5 pt-2 border-t border-slate-200 text-xs font-semibold text-slate-800">
          <label class="inline-flex items-center gap-2 cursor-pointer">
            <input type="checkbox" name="simple_only" value="1"
                   hx-get="/askmycity/api/qa" hx-include="#citizen-qa-form" hx-target="#qa-results"
                   class="w-4 h-4 rounded border-slate-400 text-blue-900 focus:ring-blue-700" />
            <span>Simple English Only <span class="text-slate-500 font-normal">(Easy to read, Grade 8 or lower)</span></span>
          </label>
          <label class="inline-flex items-center gap-2 cursor-pointer">
            <input type="checkbox" name="web_only" value="1"
                   hx-get="/askmycity/api/qa" hx-include="#citizen-qa-form" hx-target="#qa-results"
                   class="w-4 h-4 rounded border-slate-400 text-blue-900 focus:ring-blue-700" />
            <span>Mobile-Friendly Web Pages Only <span class="text-slate-500 font-normal">(Hide downloadable PDFs)</span></span>
          </label>
        </div>
      </form>

      <div id="qa-spinner" class="htmx-indicator text-sm font-semibold text-blue-900 mt-3">Checking official city pages &amp; verifying timestamps...</div>
      <div id="qa-results" class="mt-4"></div>
    </section>

    </main>
</body>
</html>"""


@router.get("/api/qa", response_class=HTMLResponse)
def citizen_qa_search(
    q: str = Query(default=""),
    domain: str = Query(default="lacity.gov"),
    simple_only: int = Query(default=0),
    mobile_only: int = Query(default=0),
):
    raw_tokens = [t for t in re.findall(r"[a-z0-9]+", (q or "").lower()) if len(t) >= 2]
    synonym_map = {
        "trash": ["bulky", "sanitation", "refuse", "waste", "recycling"],
        "bulk": ["bulky", "sanitation", "pickup", "311"],
        "water": ["utility", "utilities", "ladwp", "billing", "sewer"],
        "bill": ["billing", "payment", "pay", "utility", "online"],
        "adu": ["building", "zoning", "housing", "construction"],
        "fence": ["building", "zoning", "code", "property"],
        "pothole": ["311", "street", "maintenance", "repair", "public"],
        "parking": ["permit", "citation", "meter", "street", "traffic"],
    }
    expanded = set(raw_tokens)
    for t in raw_tokens:
        expanded.update(synonym_map.get(t, []))
    tokens = list(expanded)

    conn = get_db()
    ensure_tables(conn)
    cols = {r[1] for r in conn.execute("PRAGMA table_info(civic_qa_index)").fetchall()}
    select_cols = ["domain", "title", "h1", "snippet", "fk_grade"]
    if "url" in cols:
        select_cols.append("url")
    if "last_updated_visible" in cols:
        select_cols.append("last_updated_visible")

    rows = conn.execute(f"SELECT {', '.join(select_cols)} FROM civic_qa_index LIMIT 3000").fetchall()
    scorecard_map = {
        r["domain"]: r["last_updated_visible"]
        for r in conn.execute("SELECT domain, last_updated_visible FROM civic_scorecards").fetchall()
    }
    conn.close()

    norm_dom = (domain or "").lower()
    if norm_dom not in ADJACENT_CITIES and not norm_dom.startswith("www."):
        norm_dom = f"www.{norm_dom}"
    adjacent_set = set(ADJACENT_CITIES.get(norm_dom, ADJACENT_CITIES.get(domain.lower(), [])))

    # Keep the best-matching answer per unique city
    best_by_city = {}
    for r in rows:
        fk = float(r["fk_grade"] or 9.0)
        if simple_only == "1" and fk > 8.5:
            continue
        raw_url = r["url"] if "url" in r.keys() and r["url"] else f"https://{r['domain']}"
        is_pdf = raw_url.lower().endswith(".pdf") or "[pdf]" in (r["title"] or "").lower()
        if web_only == "1" and is_pdf:
            continue

        title_h1 = f"{r['title'] or ''} {r['h1'] or ''}".lower()
        snippet_low = (r["snippet"] or "").lower()
        title_hits = sum(title_h1.count(t) * 3 for t in tokens)
        body_hits = sum(snippet_low.count(t) for t in tokens)
        total_hits = title_hits + body_hits
        if total_hits > 0:
            dom_low = r["domain"].lower()
            is_selected = 1 if (domain and domain.lower() in dom_low) else 0
            is_adjacent = 1 if dom_low in adjacent_set else 0
            dom_key = r["domain"]
            if dom_key not in best_by_city or total_hits > best_by_city[dom_key][0]:
                best_by_city[dom_key] = (total_hits, is_selected, is_adjacent, r, raw_url, is_pdf, fk)

    # Sort strictly: (1) Selected City, (2) Geographically Adjacent Cities, (3) Best Text Match
    ranked_cities = sorted(
        best_by_city.values(),
        key=lambda x: (x[1], x[2], x[0]),
        reverse=True,
    )[:4]

    if not ranked_cities:
        filter_note = " with your current Simple English / Web-Only filters" if (simple_only == "1" or web_only == "1") else ""
        return f'<div class="p-4 rounded-lg bg-slate-100 border border-slate-300 text-slate-800 text-sm">No direct matches found for <strong>{html.escape(q)}</strong>{filter_note}. Try unchecking a filter or selecting a different city above.</div>'

    selected_hits = sum(1 for item in ranked_cities if item[1] == 1)
    adjacent_hits = sum(1 for item in ranked_cities if item[2] == 1)
    fallback_note = ""
    if domain and selected_hits == 0:
        scope_label = "adjacent neighboring cities" if adjacent_hits > 0 else "neighboring Greater LA cities"
        fallback_note = (
            f'<div class="mb-3 p-3 rounded-lg bg-blue-50 border border-blue-300 text-xs text-blue-950">'
            f'<strong>Note for {html.escape(domain)}:</strong> Direct service snippets were not indexed on this portal yet &mdash; comparing verified plain-English answers from {scope_label} side-by-side.</div>'
        )

    cols_count = len(ranked_cities)
    grid_cls = (
        "grid-cols-1" if cols_count == 1
        else "grid-cols-1 md:grid-cols-2" if cols_count == 2
        else "grid-cols-1 md:grid-cols-2 lg:grid-cols-3" if cols_count == 3
        else "grid-cols-1 md:grid-cols-2 xl:grid-cols-4"
    )

    cards = []
    for _, is_sel, is_adj, r, raw_url, is_pdf, fk in ranked_cities:
        if fk <= 8.5:
            read_badge = '<span class="px-2 py-0.5 rounded-full text-[11px] font-bold bg-emerald-100 text-emerald-950 border border-emerald-400">&#10003; Easy to Read</span>'
        elif fk <= 11.5:
            read_badge = '<span class="px-2 py-0.5 rounded-full text-[11px] font-bold bg-blue-100 text-blue-950 border border-blue-300">Standard Guide</span>'
        else:
            read_badge = '<span class="px-2 py-0.5 rounded-full text-[11px] font-bold bg-amber-100 text-amber-950 border border-amber-400">Dense Gov Text</span>'

        has_date = (r["last_updated_visible"] if "last_updated_visible" in r.keys() else scorecard_map.get(r["domain"], 0))
        fresh_badge = (
            '<span class="text-[11px] font-semibold text-emerald-800">&#10003; Updated Date Visible</span>'
            if has_date else
            '<span class="text-[11px] font-semibold text-amber-800">&#9888; No Update Date</span>'
        )

        pdf_banner = (
            '<div class="mt-2 px-2.5 py-1 rounded bg-amber-50 border border-amber-300 text-[11px] font-semibold text-amber-950">'
            '&#128196; Downloadable PDF &mdash; may need zooming on mobile.</div>'
            if is_pdf else ""
        )

        clean_title = (r["h1"] or r["title"] or "Official City Service Page").strip()
        snippet_text = (r["snippet"] or "").strip()
        sentences = [s.strip() for s in re.split(r'(?<=[.!?])\s+', snippet_text) if len(s.strip()) > 15]
        summary_2sent = " ".join(sentences[:2]) if sentences else snippet_text[:200]
        verbatim_quote = sentences[0] if sentences else snippet_text[:150]

        border_cls = "border-blue-900 ring-1 ring-blue-900" if is_sel else ("border-emerald-600" if is_adj else "border-slate-300 hover:border-blue-900")
        city_pill = "Your City" if is_sel else ("Adjacent City" if is_adj else "LA Region")

        cards.append(f"""
        <article class="flex flex-col justify-between p-4 rounded-xl border-2 {border_cls} bg-white shadow-sm transition">
          <div>
            <div class="flex flex-wrap items-center justify-between gap-1.5 mb-2">
              <span class="px-2 py-0.5 rounded bg-slate-900 text-white text-[11px] font-black tracking-wide truncate max-w-[190px]">{html.escape(r['domain'])}</span>
              <span class="text-[10px] font-bold uppercase tracking-wider {"text-emerald-800" if is_adj else "text-slate-500"}">{city_pill}</span>
            </div>

            <div class="flex flex-wrap items-center gap-2 mb-2.5">
              {read_badge}
              {fresh_badge}
            </div>

            <h3 class="font-black text-slate-950 text-base leading-snug">
              <a href="{html.escape(raw_url)}" target="_blank" rel="noopener" class="text-blue-900 hover:text-blue-700 underline decoration-blue-400">
                {html.escape(clean_title)} &nearr;
              </a>
            </h3>

            <p class="text-xs text-slate-800 mt-2 leading-relaxed line-clamp-4">{html.escape(summary_2sent)}</p>

            <blockquote class="mt-2.5 pl-2.5 border-l-4 border-blue-900 bg-slate-50 py-1.5 pr-2 rounded-r text-[11px] text-slate-700 italic line-clamp-3">
              &ldquo;{html.escape(verbatim_quote)}&rdquo;
            </blockquote>

            {pdf_banner}
          </div>

          <div class="mt-4 pt-2.5 border-t border-slate-100 flex flex-col gap-2">
            <a href="{html.escape(raw_url)}" target="_blank" rel="noopener" class="text-[11px] text-slate-500 hover:text-blue-900 underline truncate">
              {html.escape(raw_url)}
            </a>
            <a href="{html.escape(raw_url)}" target="_blank" rel="noopener" class="text-center px-3 py-2 rounded-lg bg-blue-900 hover:bg-blue-800 text-white text-xs font-bold transition">
              Open Official City Page &rarr;
            </a>
          </div>
        </article>
        """)

    import json as _json
    map_points = []
    if domain and selected_hits == 0:
        d_key = domain.lower()
        c_sel = CITY_COORDS.get(d_key) or CITY_COORDS.get(f"www.{d_key}")
        if c_sel:
            map_points.append({
                "lat": c_sel[0], "lng": c_sel[1],
                "label": domain, "role": "Inspected City (no direct snippet)",
                "color": "#1e3a8a", "url": f"https://{domain}",
            })
    for _, is_sel, is_adj, r, raw_url, _, _ in ranked_cities:
        d_low = r["domain"].lower()
        c = CITY_COORDS.get(d_low) or CITY_COORDS.get(f"www.{d_low}")
        if c:
            map_points.append({
                "lat": c[0], "lng": c[1],
                "label": r["domain"],
                "role": "Your City" if is_sel else ("Adjacent City" if is_adj else "LA Region"),
                "color": "#1e3a8a" if is_sel else ("#059669" if is_adj else "#475569"),
                "url": raw_url,
            })

    map_html = ""
    if map_points:
        pts_json = _json.dumps(map_points)
        map_html = f"""
        <div class="mb-4 rounded-xl border-2 border-slate-300 overflow-hidden bg-slate-100">
          <div class="px-3.5 py-2 bg-white border-b border-slate-200 flex flex-wrap items-center justify-between gap-2 text-xs">
            <span class="font-black text-slate-900 uppercase tracking-wider">Map of Compared Cities</span>
            <div class="flex flex-wrap items-center gap-3 font-semibold text-slate-700">
              <span class="inline-flex items-center gap-1"><span style="width:10px;height:10px;border-radius:9999px;background:#1e3a8a;display:inline-block;"></span>Your City</span>
              <span class="inline-flex items-center gap-1"><span style="width:10px;height:10px;border-radius:9999px;background:#059669;display:inline-block;"></span>Adjacent City</span>
              <span class="inline-flex items-center gap-1"><span style="width:10px;height:10px;border-radius:9999px;background:#475569;display:inline-block;"></span>LA Region</span>
            </div>
          </div>
          <div id="qa-city-map" style="height:260px;width:100%;z-index:1;"></div>
        </div>
        <script>
        (function() {{
          var el = document.getElementById('qa-city-map');
          if (!el || typeof L === 'undefined') return;
          var pts = {pts_json};
          var map = L.map(el, {{ scrollWheelZoom: false }}).setView([34.05, -118.24], 10);
          L.tileLayer('https://{{s}}.tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png', {{
            attribution: '&copy; OpenStreetMap contributors',
            maxZoom: 15
          }}).addTo(map);
          var bounds = [];
          pts.forEach(function(p) {{
            var marker = L.circleMarker([p.lat, p.lng], {{
              radius: 9,
              fillColor: p.color,
              color: '#ffffff',
              weight: 2,
              opacity: 1,
              fillOpacity: 0.92
            }}).addTo(map);
            marker.bindPopup(
              '<div style="font-size:12px;">' +
              '<strong>' + p.label + '</strong><br/>' +
              '<span style="color:#475569;">' + p.role + '</span><br/>' +
              '<a href="' + p.url + '" target="_blank" rel="noopener" style="color:#1e3a8a;font-weight:bold;text-decoration:underline;">Open Page &rarr;</a>' +
              '</div>'
            );
            bounds.push([p.lat, p.lng]);
          }});
          if (bounds.length > 1) {{
            map.fitBounds(bounds, {{ padding: [32, 32], maxZoom: 12 }});
          }} else if (bounds.length === 1) {{
            map.setView(bounds[0], 11);
          }}
        }})();
        </script>
        """

    return (
        f'<div class="mt-3">'
        f'{fallback_note}'
        f'{map_html}'
        f'<div class="text-xs font-black uppercase tracking-wider text-slate-600 mb-2.5">Side-by-Side Adjacent City Comparison ({len(ranked_cities)} Cities)</div>'
        f'<div class="grid {grid_cls} gap-4 items-stretch">{"".join(cards)}</div>'
        f'</div>'
    )




ADJACENT_CITIES = {
    "lacity.gov": ["www.santamonica.gov", "www.burbankca.gov", "www.glendaleca.gov", "www.longbeach.gov"],
    "www.lacity.gov": ["www.santamonica.gov", "www.burbankca.gov", "www.glendaleca.gov", "www.longbeach.gov"],
    "www.santamonica.gov": ["lacity.gov", "www.culvercity.org", "www.malibucity.org", "www.beverlyhills.org"],
    "www.burbankca.gov": ["lacity.gov", "www.glendaleca.gov", "www.cityofpasadena.net", "www.northhollywood.org"],
    "www.glendaleca.gov": ["lacity.gov", "www.burbankca.gov", "www.cityofpasadena.net", "www.southpasadenaca.gov"],
    "www.cityofpasadena.net": ["www.glendaleca.gov", "www.southpasadenaca.gov", "www.burbankca.gov", "www.arcadiaca.gov"],
    "www.longbeach.gov": ["lacity.gov", "www.carsonca.gov", "www.lakewoodcity.org", "www.torranceca.gov"],
    "www.cityofcalabasas.com": ["www.agourahillscity.org", "lacity.gov", "www.malibucity.org", "www.westlakevillage.org"],
}

@router.get("/api/utilities", response_class=HTMLResponse)
def utility_fast_path(
    domain: str = Query(default="lacity.gov"),
    utility: str = Query(default="All"),
    tier: str = Query(default="mid"),
):
    tier = tier.lower() if tier.lower() in ("low", "mid", "high") else "mid"
    norm_dom = (domain or "").lower()
    if norm_dom not in ADJACENT_CITIES and not norm_dom.startswith("www."):
        norm_dom = f"www.{norm_dom}"
    adjacent_set = set(ADJACENT_CITIES.get(norm_dom, ADJACENT_CITIES.get(domain.lower(), [])))

    TABLE_MAP = [
        ("Electricity", "civic_electric_rates", {"low": ("est_350_kwh", "350 kWh"), "mid": ("est_650_kwh", "650 kWh"), "high": ("est_1200_kwh", "1,200 kWh")}),
        ("Water", "civic_water_rates", {"low": ("est_4_hcf", "4 HCF"), "mid": ("est_10_hcf", "10 HCF"), "high": ("est_20_hcf", "20 HCF")}),
        ("Gas", "civic_gas_rates", {"low": ("est_15_therms", "15 therms"), "mid": ("est_40_therms", "40 therms"), "high": ("est_80_therms", "80 therms")}),
        ("Trash / Sewer", "civic_trash_rates", {"low": ("est_32_gal", "32 gal"), "mid": ("est_64_gal", "64 gal"), "high": ("est_96_gal", "96 gal")}),
    ]

    conn = get_db()
    filtered = []
    for u_label, tbl, tmap in TABLE_MAP:
        if utility != "All" and utility.lower() not in u_label.lower():
            continue
        col, unit_lbl = tmap[tier]
        rows = conn.execute(f"SELECT * FROM {tbl}").fetchall()
        for r in rows:
            d_low = r["domain"].lower()
            is_sel = 1 if (domain and domain.lower() in d_low) else 0
            is_adj = 1 if d_low in adjacent_set else 0
            filtered.append((is_sel, is_adj, u_label, unit_lbl, r[col], r))
    conn.close()

    filtered.sort(key=lambda x: (x[0], x[1], x[5]["domain"]), reverse=True)
    top = filtered[:6]
    if not top:
        return f"<div class=\"p-4 rounded-lg bg-slate-100 border border-slate-300 text-sm text-slate-700\">No structured {html.escape(utility)} billing records indexed yet.</div>"

    def _btn(t_key, t_lbl):
        active = "bg-slate-900 text-white" if tier == t_key else "bg-white text-slate-700 hover:bg-slate-100"
        return f"<button type=\"button\" hx-get=\"/askmycity/api/utilities?domain={html.escape(domain)}&utility={html.escape(utility)}&tier={t_key}\" hx-target=\"closest .util-widget\" hx-swap=\"outerHTML\" class=\"px-3 py-1 text-xs font-bold border border-slate-300 rounded-md transition cursor-pointer {active}\">{t_lbl}</button>"

    btns = f"<div class=\"flex flex-wrap items-center justify-between gap-2 mb-3\"><span class=\"text-xs font-semibold text-slate-600\">Monthly Usage Estimate:</span><div class=\"flex gap-1.5\">{_btn("low", "Low Usage")}{_btn("mid", "Avg Home")}{_btn("high", "High Usage")}</div></div>"

    cards = []
    for is_sel, is_adj, u_label, unit_lbl, est_val, r in top:
        badge = "<span class=\"px-2 py-0.5 text-[10px] font-bold bg-blue-100 text-blue-900 rounded\">Selected City</span>" if is_sel else ("<span class=\"px-2 py-0.5 text-[10px] font-bold bg-slate-200 text-slate-800 rounded\">Neighbor</span>" if is_adj else "")
        pay_st = r["pay_link_status"] or ""
        link_badge = "<span class=\"text-[10px] font-semibold text-emerald-700\">✓ Verified Live</span>" if pay_st == "OK_200" else "<span class=\"text-[10px] font-semibold text-amber-700\">⚠ Portal Protected</span>"
        est_str = f"${float(est_val):,.2f}/mo" if est_val is not None else "See schedule"
        pay_url = html.escape(r["payment_url"] or "#")
        rate_url = html.escape(r["rate_url"] or pay_url)
        fee_note = html.escape(r["cc_fee_note"] or "Check portal for card fees")
        cards.append(f"""<div class="p-4 rounded-xl bg-white border border-slate-200 shadow-sm flex flex-col justify-between">
  <div>
    <div class="flex items-center justify-between gap-2 mb-1">
      <span class="text-[11px] font-bold uppercase tracking-wide text-slate-500">{html.escape(u_label)} &middot; {html.escape(r["domain"])}</span>
      {badge}
    </div>
    <div class="text-base font-bold text-slate-900">{html.escape(r["provider_name"])}</div>
    <div class="mt-2 flex items-baseline gap-2">
      <span class="text-2xl font-extrabold text-slate-900">{est_str}</span>
      <span class="text-xs text-slate-500">@ {html.escape(unit_lbl)}</span>
    </div>
    <p class="mt-1.5 text-xs text-slate-600">{fee_note}</p>
  </div>
  <div class="mt-3 pt-2.5 border-t border-slate-100 flex items-center justify-between gap-2">
    <div class="flex items-center gap-3">
      <a href="{pay_url}" target="_blank" rel="noopener" class="text-xs font-bold text-blue-700 hover:underline">Pay Bill &rarr;</a>
      <a href="{rate_url}" target="_blank" rel="noopener" class="text-xs text-slate-600 hover:underline">Rates</a>
    </div>
    {link_badge}
  </div>
</div>""")

    cards_html = str().join(cards)
    return f"<div class=\"util-widget\">{btns}<div class=\"grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3\">{cards_html}</div></div>"


@router.get("/sitemap.xml")
def askmycity_sitemap():
    base = "http://129.146.116.165"
    urls = [f"{base}/askmycity/"]
    for c_slug in CITY_SLUGS:
        for s_slug in SERVICE_META:
            urls.append(f"{base}/askmycity/{c_slug}/{s_slug}")
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "".join(f"  <url><loc>{u}</loc></url>\n" for u in urls)
        + "</urlset>"
    )
    return Response(content=xml, media_type="application/xml")


@router.get("/{city_slug}/{service_slug}", response_class=HTMLResponse)
def seo_city_service_page(city_slug: str, service_slug: str):
    if city_slug not in CITY_SLUGS or service_slug not in SERVICE_META:
        return HTMLResponse("<h1>Page not found</h1>", status_code=404)

    domain, city_name = CITY_SLUGS[city_slug]
    db_utype, label = SERVICE_META[service_slug]

    conn = get_db()
    row = conn.execute(
        "SELECT * FROM civic_utilities WHERE domain = ? AND utility_type = ? LIMIT 1",
        (domain, db_utype),
    ).fetchone()
    adj_map = globals().get("ADJACENT_CITIES", {})
    adj_set = set(adj_map.get(domain, []))
    peers = [
        r for r in conn.execute("SELECT * FROM civic_utilities WHERE utility_type = ?", (db_utype,)).fetchall()
        if r["domain"] in adj_set and r["domain"] != domain
    ]
    conn.close()

    if not row:
        return HTMLResponse(f"<h1>{html.escape(city_name)} {html.escape(label)} data coming soon</h1>", status_code=404)

    title = f"{city_name} {label} Rates (2026): Cost, Credit Card Fees & Pay Bill"
    desc = f"Compare {city_name} ({row['provider_name']}) {label.lower()} prices, credit card payment acceptance, convenience fees, and official bill pay links."

    q1 = f"How much is {label.lower()} in {city_name}?"
    a1 = f"{row['provider_name']} serves {city_name}: {row['rate_summary']}."
    q2 = f"Can you pay your {city_name} {label.lower()} bill with a credit card?"
    a2 = f"{row['accepts_credit_card']}. {row['cc_fee_note']}."
    q3 = f"Where do I pay my {city_name} {label.lower()} bill online?"
    a3 = f"You can pay directly through the official {row['provider_name']} portal at {row['payment_url']}."

    json_ld = json.dumps({
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {"@type": "ListItem", "position": 1, "name": "AskMyCity", "item": "http://129.146.116.165/askmycity/"},
                    {"@type": "ListItem", "position": 2, "name": city_name, "item": f"http://129.146.116.165/askmycity/?domain={domain}"},
                    {"@type": "ListItem", "position": 3, "name": label, "item": f"http://129.146.116.165/askmycity/{city_slug}/{service_slug}"},
                ],
            },
            {
                "@type": "FAQPage",
                "mainEntity": [
                    {"@type": "Question", "name": q1, "acceptedAnswer": {"@type": "Answer", "text": a1}},
                    {"@type": "Question", "name": q2, "acceptedAnswer": {"@type": "Answer", "text": a2}},
                    {"@type": "Question", "name": q3, "acceptedAnswer": {"@type": "Answer", "text": a3}},
                ],
            },
        ],
    })

    peer_rows = "".join(
        f"<tr class='border-t border-slate-200'>"
        f"<td class='p-3 font-bold'>{html.escape(p['domain'])}</td>"
        f"<td class='p-3'>{html.escape(p['rate_summary'])}</td>"
        f"<td class='p-3'>{html.escape(p['accepts_credit_card'])}</td>"
        f"<td class='p-3'><a class='text-blue-900 underline font-semibold' href='{html.escape(p['payment_url'])}' target='_blank' rel='noopener'>Pay Portal &rarr;</a></td>"
        f"</tr>"
        for p in peers
    )

    return HTMLResponse(f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width,initial-scale=1" />
  <title>{html.escape(title)}</title>
  <meta name="description" content="{html.escape(desc)}" />
  <script src="https://cdn.tailwindcss.com"></script>
  <script type="application/ld+json">{json_ld}</script>
</head>
<body class="bg-slate-50 text-slate-900">
  <main class="max-w-4xl mx-auto px-4 py-10 space-y-6">
    <nav class="text-xs font-semibold text-slate-600">
      <a href="/askmycity/" class="underline hover:text-blue-900">AskMyCity</a> &rsaquo; {html.escape(city_name)} &rsaquo; {html.escape(label)}
    </nav>
    <h1 class="text-3xl font-black text-slate-950">{html.escape(title)}</h1>
    <p class="text-sm text-slate-600">Provider: <strong>{html.escape(row['provider_name'])}</strong> &bull; Verified: {html.escape(row['last_verified'])}</p>

    <section class="bg-white border-2 border-slate-300 rounded-xl p-6 space-y-5">
      <div>
        <h2 class="text-xl font-black text-slate-950">1. {html.escape(q1)}</h2>
        <p class="mt-1 text-slate-800">{html.escape(a1)}</p>
        <a href="{html.escape(row['rate_url'])}" target="_blank" rel="noopener" class="inline-block mt-1.5 text-sm font-semibold text-blue-900 underline">View Official Rate Schedule &rarr;</a>
      </div>
      <div class="pt-4 border-t border-slate-200">
        <h2 class="text-xl font-black text-slate-950">2. {html.escape(q2)}</h2>
        <p class="mt-1 text-slate-800">{html.escape(a2)}</p>
      </div>
      <div class="pt-4 border-t border-slate-200">
        <h2 class="text-xl font-black text-slate-950">3. {html.escape(q3)}</h2>
        <p class="mt-1 text-slate-800">{html.escape(a3)}</p>
        <a href="{html.escape(row['payment_url'])}" target="_blank" rel="noopener" class="inline-block mt-3 px-5 py-2.5 rounded-lg bg-blue-900 hover:bg-blue-800 text-white text-sm font-bold">Pay {html.escape(city_name)} {html.escape(label)} Bill Now &rarr;</a>
      </div>
    </section>

    <section class="bg-white border border-slate-300 rounded-xl p-6">
      <h2 class="text-lg font-black text-slate-950 mb-3">Compare {html.escape(city_name)} vs. Adjacent Cities ({html.escape(label)})</h2>
      <div class="overflow-x-auto">
        <table class="w-full text-left text-sm">
          <thead><tr class="bg-slate-100 text-slate-700"><th class="p-3">City</th><th class="p-3">Rate / Price</th><th class="p-3">Credit Card</th><th class="p-3">Official Link</th></tr></thead>
          <tbody>{peer_rows or "<tr><td class='p-3 text-slate-500' colspan='4'>Adjacent city comparison data indexing soon.</td></tr>"}</tbody>
        </table>
      </div>
    </section>
  </main>
</body>
</html>""")
