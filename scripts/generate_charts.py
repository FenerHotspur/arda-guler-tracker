#!/usr/bin/env python3
"""
Generates original, GitHub-compatible SVG brand assets and verified charts
from data/stats.json using only the Python standard library.
"""
import json
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
DATA_PATH = ROOT / "data" / "stats.json"
ASSETS_DIR = ROOT / "assets"

BG = "#08090C"
SURFACE = "#101217"
BORDER = "#242833"
GRID = "#1D212B"
WHITE = "#F7F8FA"
SILVER = "#B8C0CC"
MUTED = "#7B8494"
GOLD = "#C9A44C"
GOLD_SOFT = "#DFC378"


def build_hero_banner(data: dict) -> str:
    p = data["player"]
    ll = data["competitions_2026_27"]["la_liga"]
    updated = escape(str(data["last_updated"]))
    num = escape(str(p["number"]))
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 390" width="1280" height="390" role="img" aria-label="Arda Guler Football Performance Tracker">
  <defs>
    <linearGradient id="bgGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#0E1015"/>
      <stop offset="55%" stop-color="#090A0D"/>
      <stop offset="100%" stop-color="#14110B"/>
    </linearGradient>
    <radialGradient id="goldGlow" cx="85%" cy="40%" r="42%">
      <stop offset="0%" stop-color="{GOLD}" stop-opacity="0.18"/>
      <stop offset="62%" stop-color="{GOLD}" stop-opacity="0.03"/>
      <stop offset="100%" stop-color="{GOLD}" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="topRule" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{GOLD}"/>
      <stop offset="50%" stop-color="{GOLD_SOFT}"/>
      <stop offset="100%" stop-color="{GOLD}" stop-opacity="0"/>
    </linearGradient>
    <linearGradient id="titleGrad" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#FFFFFF"/>
      <stop offset="100%" stop-color="#DCE1E8"/>
    </linearGradient>
    <clipPath id="clip">
      <rect x="0" y="0" width="1280" height="390" rx="18"/>
    </clipPath>
  </defs>

  <g clip-path="url(#clip)">
    <rect width="1280" height="390" fill="url(#bgGrad)"/>
    <rect width="1280" height="390" fill="url(#goldGlow)"/>

    <!-- Minimal pitch geometry -->
    <g stroke="#FFFFFF" stroke-opacity="0.055" fill="none" stroke-width="1.4">
      <circle cx="1095" cy="195" r="225"/>
      <circle cx="1095" cy="195" r="118"/>
      <circle cx="1095" cy="195" r="14" stroke="{GOLD}" stroke-opacity="0.32"/>
      <line x1="870" y1="0" x2="870" y2="390"/>
      <line x1="0" y1="312" x2="1280" y2="312" stroke-opacity="0.06"/>
    </g>

    <!-- Stylized numeral watermark -->
    <text x="1092" y="276" text-anchor="middle"
          font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"
          font-size="228" font-weight="800" letter-spacing="-10"
          fill="#FFFFFF" fill-opacity="0.036">{num}</text>

    <rect x="0" y="0" width="1280" height="3" fill="url(#topRule)"/>

    <!-- Original AG monogram -->
    <g transform="translate(64, 52)">
      <rect x="0" y="0" width="38" height="38" rx="8" fill="#FFFFFF"/>
      <text x="19" y="25" text-anchor="middle"
            font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"
            font-size="16" font-weight="800" letter-spacing="0.4" fill="#0B0C10">AG</text>
      <text x="52" y="24"
            font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"
            font-size="12" font-weight="700" letter-spacing="3.2" fill="{SILVER}">
        REAL MADRID CF  ·  MIDFIELDER  ·  #{num}
      </text>
    </g>

    <!-- Right pill -->
    <g transform="translate(960, 52)">
      <rect x="0" y="0" width="256" height="36" rx="18" fill="#FFFFFF" fill-opacity="0.04" stroke="{GOLD}" stroke-opacity="0.38"/>
      <circle cx="20" cy="18" r="4" fill="{GOLD_SOFT}"/>
      <text x="34" y="22.5"
            font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"
            font-size="11.5" font-weight="700" letter-spacing="1.7" fill="{WHITE}">
        2026–27 SEASON  ·  VERIFIED
      </text>
    </g>

    <text x="64" y="182"
          font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"
          font-size="78" font-weight="800" letter-spacing="-2" fill="url(#titleGrad)">
      ARDA GÜLER
    </text>

    <text x="66" y="222"
          font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"
          font-size="15.5" font-weight="700" letter-spacing="3.6" fill="{GOLD_SOFT}">
      THE TURKISH MAGICIAN — FOOTBALL PERFORMANCE TRACKER
    </text>

    <text x="66" y="264"
          font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"
          font-size="16" font-weight="400" fill="{SILVER}">
      Tracking the performances, development, creativity, and statistical evolution of one of Europe’s most exciting Turkish football talents.
    </text>

    <line x1="64" y1="312" x2="1216" y2="312" stroke="#FFFFFF" stroke-opacity="0.09"/>
    <text x="64" y="349"
          font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"
          font-size="12" font-weight="700" letter-spacing="2.6" fill="{SILVER}">
      THE ART OF FOOTBALL, MEASURED.
    </text>
    <text x="1216" y="349" text-anchor="end"
          font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"
          font-size="12" font-weight="500" letter-spacing="0.6" fill="{MUTED}">
      Snapshot: {updated}  ·  La Liga: {ll["apps"]} apps / {ll["minutes"]} min
    </text>

    <rect x="0.75" y="0.75" width="1278.5" height="388.5" rx="17.5" fill="none" stroke="{BORDER}" stroke-width="1.5"/>
  </g>
</svg>
"""


def build_divider() -> str:
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 12" width="1200" height="12" aria-hidden="true">
  <defs>
    <linearGradient id="divG" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{GOLD}" stop-opacity="0.85"/>
      <stop offset="22%" stop-color="{GOLD}" stop-opacity="0.28"/>
      <stop offset="68%" stop-color="#2D3240" stop-opacity="0.65"/>
      <stop offset="100%" stop-color="#2D3240" stop-opacity="0"/>
    </linearGradient>
  </defs>
  <rect x="0" y="5" width="1200" height="2" rx="1" fill="url(#divG)"/>
</svg>
"""


def build_ga_chart(data: dict) -> str:
    seasons = data["real_madrid_la_liga_seasons"]
    w, h = 1120, 410
    pl, pr, pt, pb = 68, 44, 86, 62
    cw, ch = w - pl - pr, h - pt - pb
    ymax = 11.0
    n = len(seasons)
    gw = cw / n
    bw = 36
    bg = 10

    def yp(v: float) -> float:
        return pt + ch - (v / ymax) * ch

    grid = []
    for tick in [0, 2, 4, 6, 8, 10]:
        yt = yp(tick)
        grid.append(
            f'<line x1="{pl}" y1="{yt:.1f}" x2="{w - pr}" y2="{yt:.1f}" stroke="{GRID}" stroke-width="1"/>'
            f'<text x="{pl - 14}" y="{yt + 4:.1f}" text-anchor="end" font-size="11.5" fill="{MUTED}">{tick}</text>'
        )

    bars = []
    labels = []
    total_w = bw * 2 + bg
    for i, s in enumerate(seasons):
        gx = pl + i * gw + (gw - total_w) / 2
        cx = pl + i * gw + gw / 2
        suffix = "*" if i == n - 1 else ""
        labels.append(f'<text x="{cx:.1f}" y="{h - 24}" text-anchor="middle" font-size="12" font-weight="600" fill="{SILVER}">{escape(s["season"])}{suffix}</text>')
        for j, (key, color) in enumerate([("goals", WHITE), ("assists", GOLD)]):
            val = s[key]
            bx = gx + j * (bw + bg)
            by = yp(val)
            bh = max(0.0, yp(0) - by)
            bars.append(
                f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bw}" height="{bh:.1f}" rx="5" fill="{color}"/>'
                f'<text x="{bx + bw/2:.1f}" y="{by - 8:.1f}" text-anchor="middle" font-size="11.5" font-weight="700" fill="{color}">{val}</text>'
            )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="La Liga Goals and Assists Progression">
  <rect width="{w}" height="{h}" rx="14" fill="{SURFACE}" stroke="{BORDER}" stroke-width="1.2"/>
  <g font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif">
    <text x="36" y="38" font-size="16" font-weight="800" letter-spacing="0.4" fill="{WHITE}">REAL MADRID — LA LIGA GOALS &amp; ASSISTS</text>
    <text x="36" y="58" font-size="12" fill="{MUTED}">Club league output only (excludes cups &amp; Europe)  ·  *2026–27 reflects 17 matches through {escape(data["last_updated"])}</text>
    <g transform="translate(886, 32)">
      <rect x="0" y="0" width="11" height="11" rx="2.5" fill="{WHITE}"/>
      <text x="18" y="10" font-size="11.5" font-weight="700" fill="{WHITE}">Goals</text>
      <rect x="76" y="0" width="11" height="11" rx="2.5" fill="{GOLD}"/>
      <text x="94" y="10" font-size="11.5" font-weight="700" fill="{GOLD_SOFT}">Assists</text>
    </g>
    {"".join(grid)}
    {"".join(bars)}
    {"".join(labels)}
  </g>
</svg>
"""


def build_minutes_passing_chart(data: dict) -> str:
    seasons = data["real_madrid_la_liga_seasons"]
    w, h = 1120, 410
    pl, pr, pt, pb = 72, 68, 86, 62
    cw, ch = w - pl - pr, h - pt - pb
    n = len(seasons)

    def xp(i: int) -> float:
        return pl + (i / max(1, n - 1)) * cw

    def yp_min(v: float) -> float:
        return pt + ch - (v / 2400.0) * ch

    def yp_pct(v: float) -> float:
        return pt + ch - ((v - 80.0) / 20.0) * ch

    grid = []
    for tick in [0, 600, 1200, 1800, 2400]:
        yt = yp_min(tick)
        grid.append(
            f'<line x1="{pl}" y1="{yt:.1f}" x2="{w - pr}" y2="{yt:.1f}" stroke="{GRID}" stroke-width="1"/>'
            f'<text x="{pl - 12}" y="{yt + 4:.1f}" text-anchor="end" font-size="11" fill="{MUTED}">{tick}</text>'
        )
    for tick in [80, 85, 90, 95, 100]:
        yt = yp_pct(tick)
        grid.append(f'<text x="{w - pr + 12}" y="{yt + 4:.1f}" text-anchor="start" font-size="11" fill="{GOLD_SOFT}">{tick}%</text>')

    min_pts = [(xp(i), yp_min(s["minutes"]), s["minutes"]) for i, s in enumerate(seasons)]
    pct_pts = [(xp(i), yp_pct(s["pass_pct"]), s["pass_pct"]) for i, s in enumerate(seasons)]
    d_min = " ".join(f"{'M' if i == 0 else 'L'} {x:.1f} {y:.1f}" for i, (x, y, _) in enumerate(min_pts))
    d_pct = " ".join(f"{'M' if i == 0 else 'L'} {x:.1f} {y:.1f}" for i, (x, y, _) in enumerate(pct_pts))
    area = f"{d_min} L {min_pts[-1][0]:.1f} {yp_min(0):.1f} L {min_pts[0][0]:.1f} {yp_min(0):.1f} Z"

    nodes = []
    labels = []
    for i, s in enumerate(seasons):
        suffix = "*" if i == n - 1 else ""
        labels.append(f'<text x="{xp(i):.1f}" y="{h - 24}" text-anchor="middle" font-size="12" font-weight="600" fill="{SILVER}">{escape(s["season"])}{suffix}</text>')
    for x, y, val in min_pts:
        nodes.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5" fill="{BG}" stroke="{WHITE}" stroke-width="2.5"/><text x="{x:.1f}" y="{y + 22:.1f}" text-anchor="middle" font-size="11" font-weight="700" fill="{WHITE}">{val}&#39;</text>')
    for x, y, val in pct_pts:
        nodes.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="5" fill="{BG}" stroke="{GOLD}" stroke-width="2.5"/><text x="{x:.1f}" y="{y - 14:.1f}" text-anchor="middle" font-size="11" font-weight="700" fill="{GOLD_SOFT}">{val}%</text>')

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="Minutes Played and Pass Completion Evolution">
  <defs>
    <linearGradient id="minFill" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0.14"/>
      <stop offset="100%" stop-color="#FFFFFF" stop-opacity="0"/>
    </linearGradient>
  </defs>
  <rect width="{w}" height="{h}" rx="14" fill="{SURFACE}" stroke="{BORDER}" stroke-width="1.2"/>
  <g font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif">
    <text x="36" y="38" font-size="16" font-weight="800" letter-spacing="0.4" fill="{WHITE}">PLAYING TIME &amp; PASSING ACCURACY</text>
    <text x="36" y="58" font-size="12" fill="{MUTED}">La Liga minutes (left axis) vs. pass completion % (right axis)  ·  *2026–27 in progress</text>
    <g transform="translate(830, 32)">
      <line x1="0" y1="6" x2="18" y2="6" stroke="{WHITE}" stroke-width="2.5"/>
      <text x="24" y="10" font-size="11.5" font-weight="700" fill="{WHITE}">Minutes</text>
      <line x1="92" y1="6" x2="110" y2="6" stroke="{GOLD}" stroke-width="2.5"/>
      <text x="116" y="10" font-size="11.5" font-weight="700" fill="{GOLD_SOFT}">Pass %</text>
    </g>
    {"".join(grid)}
    <path d="{area}" fill="url(#minFill)"/>
    <path d="{d_min}" fill="none" stroke="{WHITE}" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"/>
    <path d="{d_pct}" fill="none" stroke="{GOLD}" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>
    {"".join(nodes)}
    {"".join(labels)}
  </g>
</svg>
"""


def main() -> None:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    (ASSETS_DIR / "hero-banner.svg").write_text(build_hero_banner(data), encoding="utf-8")
    (ASSETS_DIR / "divider.svg").write_text(build_divider(), encoding="utf-8")
    (ASSETS_DIR / "chart-ga-progression.svg").write_text(build_ga_chart(data), encoding="utf-8")
    (ASSETS_DIR / "chart-minutes-passing.svg").write_text(build_minutes_passing_chart(data), encoding="utf-8")
    print(f"Generated 4 SVG assets in {ASSETS_DIR}")


if __name__ == "__main__":
    main()
