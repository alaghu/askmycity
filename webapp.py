from askmycity_routes import router as askmycity_router
from replace_logo import patch_report
import os, re, secrets, subprocess
from urllib.parse import urlparse
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse, RedirectResponse

app = FastAPI()
HTML_DIR = "/opt/crawler-stack/data/html/ondemand"
API_KEY = os.environ.get("CRAWLER_API_KEY", "")
os.makedirs(HTML_DIR, exist_ok=True)

@app.get("/", response_class=HTMLResponse)
def crawl(domain: str | None = Query(default=None), key: str | None = Query(default=None)):
    if not domain:
        return '<form><input name="domain" placeholder="example.com" required><input name="key" type="password" placeholder="API Key" required><button>Crawl</button></form>'
    if API_KEY and (not key or not secrets.compare_digest(key, API_KEY)):
        raise HTTPException(status_code=401, detail="Invalid key")
    raw = domain.strip() if domain.strip().startswith(("http://", "https://")) else f"https://{domain.strip()}"
    host = urlparse(raw).netloc.lower()
    if not host or not re.match(r"^[a-z0-9.-]+\.[a-z]{2,}$", host):
        raise HTTPException(status_code=400, detail="Invalid domain")
    slug = f"{host}-{secrets.token_hex(4)}.html"
    out = os.path.join(HTML_DIR, slug)
    cmd = ["siteone-crawler", f"--url=https://{host}", "--workers=6", "--max-reqs-per-sec=12", "--max-visited-urls=250", f"--output-html-report={out}"]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=300)
    patch_report(out)
    return RedirectResponse(url=f"/reports/{slug}", status_code=303)

app.include_router(askmycity_router)
