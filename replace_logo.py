import re
import sys

CUSTOM_LOGO_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100" width="44" height="44" style="vertical-align:middle;">
  <defs>
    <linearGradient id="mkrGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#c000ff"/>
      <stop offset="50%" stop-color="#6b11e8"/>
      <stop offset="100%" stop-color="#1928cf"/>
    </linearGradient>
  </defs>
  <rect width="100" height="100" rx="24" fill="url(#mkrGrad)"/>
  <g fill="#ffffff">
    <!-- Top M chevron & right stem -->
    <polygon points="24,21 34,21 50,41 66,21 76,21 76,79 65,79 65,37 50,56 24,35"/>
    <!-- Lower-left separated pillar with diagonal top cut -->
    <polygon points="24,47 35,56 35,79 24,79"/>
  </g>
</svg>"""


def patch_report(html_path: str):
    with open(html_path, "r", encoding="utf-8") as f:
        html = f.read()

    # Replace SiteOne's inline <svg> logo mark and any adjacent version badge
    patched, count = re.subn(
        r"<svg\b[^>]*>.*?</svg>\s*(?:<span[^>]*>[^<]*</span>)?",
        CUSTOM_LOGO_SVG,
        html,
        count=1,
        flags=re.DOTALL | re.IGNORECASE,
    )

    if count == 0:
        # Fallback if rendered as an <img> tag in the header
        patched = re.sub(
            r'<img\b[^>]*src="data:image/[^"]+"[^>]*>',
            CUSTOM_LOGO_SVG,
            html,
            count=1,
            flags=re.IGNORECASE,
        )

    with open(html_path, "w", encoding="utf-8") as f:
        f.write(patched)
    print(f"Updated logo in {html_path}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python replace_logo.py <path-to-report.html>")
        sys.exit(1)
    patch_report(sys.argv[1])
