#!/usr/bin/env python3
"""
Generate Windows 7 Aero Glass SVG widgets (sosaspins-dark.svg & sosaspins-light.svg)
displaying the 4 most recent SosaSpins album ratings from Supabase.

Cover images are fetched from Cloudflare R2, resized to crisp 128x128 JPEGs via
Pillow, and embedded as base64 data URIs so GitHub's Camo proxy renders them reliably.
"""

from __future__ import annotations

import base64
import datetime as dt
import io
import os
import re
import sys
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

import requests
from PIL import Image, ImageDraw, ImageOps

REPO_ROOT = Path(__file__).resolve().parent.parent
R2_PUBLIC_BASE = "https://assets.sosaspeaks.org"
LEGACY_STORAGE_PREFIX = (
    "https://gxgfuomkjrhixcjfvhvj.supabase.co/storage/v1/object/public/"
)

# Matches gh-ascii dark_mode.svg / light_mode.svg width (981px) for clean README alignment
SVG_WIDTH = 981
SVG_HEIGHT = 320
CARD_COUNT = 4
THUMB_SIZE = 128
JPEG_QUALITY = 82

THEMES: dict[str, dict[str, str]] = {
    "dark": {
        "outer_bg_top": "#121a24",
        "outer_bg_mid": "#0d1117",
        "outer_bg_bot": "#0a0f14",
        "outer_border": "#30363d",
        "outer_inner_rim": "rgba(255,255,255,0.14)",
        "aurora_emerald": "#10b981",
        "aurora_emerald_op": "0.16",
        "aurora_sky": "#38bdf8",
        "aurora_sky_op": "0.10",
        "titlebar_top": "#2b394a",
        "titlebar_upper": "#1f2a38",
        "titlebar_lower": "#141c26",
        "titlebar_bot": "#1b2633",
        "titlebar_border": "#30363d",
        "title_text": "#a7f3d0",
        "title_sub": "#8b949e",
        "win_btn_top": "#3a4756",
        "win_btn_bot": "#1f2732",
        "win_btn_border": "#484f58",
        "win_btn_fg": "#c9d1d9",
        "card_bg_top": "#1c2430",
        "card_bg_mid": "#161b22",
        "card_bg_bot": "#12171e",
        "card_border": "#30363d",
        "card_highlight": "rgba(255,255,255,0.12)",
        "cover_frame": "#30363d",
        "pill_bg_top": "#212b38",
        "pill_bg_bot": "#131922",
        "pill_border": "#384454",
        "star_filled": "#fbbf24",
        "star_empty": "#30363d",
        "score_text": "#fde68a",
        "title_fg": "#f0f6fc",
        "artist_fg": "#9ba7b4",
        "meta_fg": "#6e7681",
        "accent": "#34d399",
        "relisten_fg": "#34d399",
        "status_bg_top": "#161d27",
        "status_bg_bot": "#10151d",
        "status_border": "#262e39",
        "status_fg": "#8b949e",
        "link_fg": "#34d399",
        "placeholder_bg": "#1f2937",
        "placeholder_fg": "#34d399",
    },
    "light": {
        "outer_bg_top": "#ffffff",
        "outer_bg_mid": "#f6f8fa",
        "outer_bg_bot": "#edf4f9",
        "outer_border": "#b6cce0",
        "outer_inner_rim": "rgba(255,255,255,0.92)",
        "aurora_emerald": "#10b981",
        "aurora_emerald_op": "0.14",
        "aurora_sky": "#38bdf8",
        "aurora_sky_op": "0.14",
        "titlebar_top": "#f2f8fd",
        "titlebar_upper": "#d8e9f7",
        "titlebar_lower": "#c3dcf0",
        "titlebar_bot": "#d9eaf8",
        "titlebar_border": "#a4c2dc",
        "title_text": "#064e3b",
        "title_sub": "#475569",
        "win_btn_top": "#ffffff",
        "win_btn_bot": "#d4e4f2",
        "win_btn_border": "#90b0cc",
        "win_btn_fg": "#334155",
        "card_bg_top": "#ffffff",
        "card_bg_mid": "#f8fbfe",
        "card_bg_bot": "#eef5fb",
        "card_border": "#c8dae9",
        "card_highlight": "rgba(255,255,255,0.95)",
        "cover_frame": "#c2d4e4",
        "pill_bg_top": "#ffffff",
        "pill_bg_bot": "#e7f1fa",
        "pill_border": "#b5cde2",
        "star_filled": "#f59e0b",
        "star_empty": "#d0dce8",
        "score_text": "#92400e",
        "title_fg": "#0f172a",
        "artist_fg": "#475569",
        "meta_fg": "#64748b",
        "accent": "#059669",
        "relisten_fg": "#059669",
        "status_bg_top": "#eef5fb",
        "status_bg_bot": "#ddebf6",
        "status_border": "#bfd4e6",
        "status_fg": "#475569",
        "link_fg": "#047857",
        "placeholder_bg": "#e2eef8",
        "placeholder_fg": "#059669",
    },
}


def normalize_cover_url(url: str | None) -> str:
    raw = str(url or "").strip()
    if not raw:
        return ""
    if raw.startswith(LEGACY_STORAGE_PREFIX):
        rest = raw[len(LEGACY_STORAGE_PREFIX) :]
        if rest.startswith(("covers/", "artists/")):
            return f"{R2_PUBLIC_BASE}/{rest}"
    if raw.startswith("assets/"):
        return f"https://sosaspeaks.org/{raw}"
    return raw


def parse_log_date(date_str: str | None) -> float:
    """Mirror SosaShared.parseLogDate (MM/DD/YY and YYYY-MM-DD)."""
    raw = str(date_str or "").strip()
    if not raw:
        return 0.0
    m = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{2,4})$", raw)
    if m:
        month, day, year = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if year < 100:
            year += 2000
        try:
            return dt.datetime(year, month, day, tzinfo=dt.timezone.utc).timestamp()
        except ValueError:
            return 0.0
    iso = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})", raw)
    if iso:
        try:
            return dt.datetime(
                int(iso.group(1)),
                int(iso.group(2)),
                int(iso.group(3)),
                tzinfo=dt.timezone.utc,
            ).timestamp()
        except ValueError:
            return 0.0
    return 0.0


def truncate_text(text: str, max_chars: int) -> str:
    clean = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(clean) <= max_chars:
        return clean
    return clean[: max(1, max_chars - 1)].rstrip() + "…"


def fetch_recent_spins(
    supabase_url: str,
    supabase_anon_key: str,
    limit: int = CARD_COUNT,
    allowed_types: set[str] | None = None,
) -> list[dict[str, Any]]:
    endpoint = f"{supabase_url.rstrip('/')}/rest/v1/spins"
    headers = {
        "apikey": supabase_anon_key,
        "Authorization": f"Bearer {supabase_anon_key}",
        "Accept": "application/json",
    }
    params = {
        "select": "id,artist,title,year,type,cover_url,rating,log_date,relisten",
        "rating": "not.is.null",
        "order": "id.desc",
        "limit": "120",
    }
    resp = requests.get(endpoint, headers=headers, params=params, timeout=20)
    resp.raise_for_status()
    rows = resp.json()
    if not isinstance(rows, list):
        return []

    filtered: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        rating_raw = row.get("rating")
        try:
            rating_num = float(rating_raw)
        except (TypeError, ValueError):
            continue
        if rating_num <= 0 or rating_num > 5.0:
            continue
        if allowed_types:
            row_type = str(row.get("type") or "Album").strip().lower()
            if row_type not in allowed_types:
                continue
        row["_rating_num"] = round(rating_num * 2) / 2
        row["_sort_ts"] = parse_log_date(row.get("log_date"))
        filtered.append(row)

    filtered.sort(
        key=lambda r: (r.get("_sort_ts", 0.0), int(r.get("id") or 0)),
        reverse=True,
    )
    return filtered[:limit]


def make_placeholder_data_uri(bg_hex: str, fg_hex: str) -> str:
    img = Image.new("RGB", (THUMB_SIZE, THUMB_SIZE), bg_hex)
    draw = ImageDraw.Draw(img)
    cx = cy = THUMB_SIZE // 2
    draw.ellipse((cx - 38, cy - 38, cx + 38, cy + 38), outline=fg_hex, width=4)
    draw.ellipse((cx - 11, cy - 11, cx + 11, cy + 11), fill=fg_hex)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=JPEG_QUALITY, optimize=True)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/jpeg;base64,{b64}"


def fetch_cover_data_uri(url: str, fallback_bg: str, fallback_fg: str) -> str:
    normalized = normalize_cover_url(url)
    if not normalized or not re.match(r"^https?://", normalized, re.IGNORECASE):
        return make_placeholder_data_uri(fallback_bg, fallback_fg)
    try:
        resp = requests.get(
            normalized,
            headers={"User-Agent": "SosaSpinsProfileWidget/1.0"},
            timeout=15,
        )
        resp.raise_for_status()
        with Image.open(io.BytesIO(resp.content)) as im:
            im = ImageOps.exif_transpose(im)
            if im.mode in ("RGBA", "LA", "P"):
                bg = Image.new("RGB", im.size, (16, 20, 26))
                rgba = im.convert("RGBA")
                bg.paste(rgba, mask=rgba.split()[-1])
                im = bg
            else:
                im = im.convert("RGB")
            thumb = ImageOps.fit(
                im,
                (THUMB_SIZE, THUMB_SIZE),
                method=Image.Resampling.LANCZOS,
                centering=(0.5, 0.5),
            )
            buf = io.BytesIO()
            thumb.save(buf, format="JPEG", quality=JPEG_QUALITY, optimize=True)
            b64 = base64.b64encode(buf.getvalue()).decode("ascii")
            return f"data:image/jpeg;base64,{b64}"
    except Exception as exc:
        print(f"Warning: failed to fetch cover {normalized}: {exc}", file=sys.stderr)
        return make_placeholder_data_uri(fallback_bg, fallback_fg)


def star_polygon_points(cx: float, cy: float, outer_r: float = 5.8, inner_r: float = 2.55) -> str:
    import math

    pts: list[str] = []
    for i in range(10):
        angle = math.radians(-90 + i * 36)
        r = outer_r if i % 2 == 0 else inner_r
        x = cx + r * math.cos(angle)
        y = cy + r * math.sin(angle)
        pts.append(f"{x:.2f},{y:.2f}")
    return " ".join(pts)


def render_stars_svg(
    start_x: float,
    cy: float,
    rating: float,
    filled_color: str,
    empty_color: str,
    clip_prefix: str,
) -> tuple[str, str]:
    defs_parts: list[str] = []
    shapes: list[str] = []
    spacing = 13.4

    for idx in range(5):
        cx = start_x + idx * spacing
        pts = star_polygon_points(cx, cy)
        star_num = idx + 1
        if rating >= star_num:
            shapes.append(f'<polygon points="{pts}" fill="{filled_color}"/>')
        elif rating >= star_num - 0.5:
            cid = f"{clip_prefix}_half_{idx}"
            defs_parts.append(
                f'<clipPath id="{cid}"><rect x="{cx - 7:.2f}" y="{cy - 7:.2f}" width="7.00" height="14.00"/></clipPath>'
            )
            shapes.append(f'<polygon points="{pts}" fill="{empty_color}"/>')
            shapes.append(
                f'<polygon points="{pts}" fill="{filled_color}" clip-path="url(#{cid})"/>'
            )
        else:
            shapes.append(f'<polygon points="{pts}" fill="{empty_color}"/>')

    return "\n    ".join(defs_parts), "\n      ".join(shapes)


def build_svg(theme_name: str, spins: list[dict[str, Any]], cover_uris: list[str]) -> str:
    t = THEMES[theme_name]
    p = f"sp_{theme_name}"
    now_str = dt.datetime.now(dt.timezone.utc).strftime("%b %d, %Y").upper()

    margin_x = 18
    gap = 14
    card_w = (SVG_WIDTH - (margin_x * 2) - (gap * (CARD_COUNT - 1))) / CARD_COUNT  # 225.75
    card_y = 50
    card_h = 230

    extra_defs: list[str] = []
    cards_markup: list[str] = []

    for i in range(CARD_COUNT):
        cx = margin_x + i * (card_w + gap)
        if i < len(spins):
            spin = spins[i]
            title = escape(truncate_text(spin.get("title") or "Untitled", 25))
            artist = escape(truncate_text(spin.get("artist") or "Unknown Artist", 27))
            rating = float(spin.get("_rating_num") or 0.0)
            score_str = f"{rating:.1f}"
            year = str(spin.get("year") or "").strip()
            log_date = str(spin.get("log_date") or "").strip()
            relisten = bool(spin.get("relisten"))
            meta_pieces = [x for x in (year, log_date) if x]
            meta_line = escape(" · ".join(meta_pieces) if meta_pieces else "SosaSpins")
            cover_uri = cover_uris[i]
        else:
            title = "Awaiting Spin"
            artist = "sosaspeaks.org"
            rating = 0.0
            score_str = "—"
            relisten = False
            meta_line = "SosaSpins"
            cover_uri = make_placeholder_data_uri(t["placeholder_bg"], t["placeholder_fg"])

        cover_x = cx + (card_w - THUMB_SIZE) / 2
        cover_y = card_y + 13
        cover_clip_id = f"{p}_cov_{i}"
        extra_defs.append(
            f'<clipPath id="{cover_clip_id}"><rect x="{cover_x:.1f}" y="{cover_y:.1f}" width="{THUMB_SIZE}" height="{THUMB_SIZE}" rx="5"/></clipPath>'
        )

        # Glossy Aero rating pill centered right below cover
        pill_w = 118
        pill_h = 21
        pill_x = cx + (card_w - pill_w) / 2
        pill_y = cover_y + THUMB_SIZE + 10
        star_defs, star_shapes = render_stars_svg(
            start_x=pill_x + 14.5,
            cy=pill_y + 10.6,
            rating=rating,
            filled_color=t["star_filled"],
            empty_color=t["star_empty"],
            clip_prefix=f"{p}_c{i}",
        )
        if star_defs:
            extra_defs.append(star_defs)

        relisten_badge = ""
        if relisten:
            relisten_badge = (
                f'<text x="{cx + card_w - 12:.1f}" y="{card_y + card_h - 11:.1f}" '
                f'text-anchor="end" fill="{t["relisten_fg"]}" '
                f'font-family="\'Segoe UI\', -apple-system, BlinkMacSystemFont, sans-serif" '
                f'font-size="10.5" font-weight="700">↻ Relisten</text>'
            )

        card_svg = f"""    <g>
      <!-- Frosted Aero Album Card -->
      <rect x="{cx:.1f}" y="{card_y}" width="{card_w:.2f}" height="{card_h}" rx="9" fill="url(#{p}_card_bg)" stroke="{t['card_border']}" stroke-width="1"/>
      <line x1="{cx + 8:.1f}" y1="{card_y + 1}" x2="{cx + card_w - 8:.1f}" y2="{card_y + 1}" stroke="{t['card_highlight']}" stroke-width="1"/>
      <!-- Cover Art Thumbnail (128x128 embedded JPEG) -->
      <rect x="{cover_x - 1:.1f}" y="{cover_y - 1:.1f}" width="{THUMB_SIZE + 2}" height="{THUMB_SIZE + 2}" rx="6" fill="none" stroke="{t['cover_frame']}" stroke-width="1"/>
      <image x="{cover_x:.1f}" y="{cover_y:.1f}" width="{THUMB_SIZE}" height="{THUMB_SIZE}" href="{cover_uri}" preserveAspectRatio="xMidYMid slice" clip-path="url(#{cover_clip_id})"/>
      <!-- Subtle Aero Jewel-Case Glass Sheen -->
      <path d="M {cover_x:.1f} {cover_y:.1f} H {cover_x + THUMB_SIZE:.1f} V {cover_y + 38:.1f} Q {cover_x + THUMB_SIZE / 2:.1f} {cover_y + 52:.1f} {cover_x:.1f} {cover_y + 34:.1f} Z" fill="url(#{p}_cover_gloss)" clip-path="url(#{cover_clip_id})"/>
      <!-- Glossy Aero Rating Pill -->
      <rect x="{pill_x:.1f}" y="{pill_y:.1f}" width="{pill_w}" height="{pill_h}" rx="10.5" fill="url(#{p}_pill_bg)" stroke="{t['pill_border']}" stroke-width="1"/>
      <line x1="{pill_x + 10:.1f}" y1="{pill_y + 1:.1f}" x2="{pill_x + pill_w - 10:.1f}" y2="{pill_y + 1:.1f}" stroke="{t['card_highlight']}" stroke-width="0.9"/>
      {star_shapes}
      <text x="{pill_x + pill_w - 11:.1f}" y="{pill_y + 14.3:.1f}" text-anchor="end" fill="{t['score_text']}" font-family="'Consolas', 'Menlo', 'DejaVu Sans Mono', monospace" font-size="10.5" font-weight="700">{score_str}</text>
      <!-- Album Title & Artist -->
      <text x="{cx + 12:.1f}" y="{pill_y + 39:.1f}" fill="{t['title_fg']}" font-family="'Segoe UI', -apple-system, BlinkMacSystemFont, 'Helvetica Neue', sans-serif" font-size="13" font-weight="700">{title}</text>
      <text x="{cx + 12:.1f}" y="{pill_y + 56:.1f}" fill="{t['artist_fg']}" font-family="'Segoe UI', -apple-system, BlinkMacSystemFont, 'Helvetica Neue', sans-serif" font-size="11.2" font-weight="500">{artist}</text>
      <text x="{cx + 12:.1f}" y="{card_y + card_h - 11:.1f}" fill="{t['meta_fg']}" font-family="'Consolas', 'Menlo', 'DejaVu Sans Mono', monospace" font-size="9.8">{meta_line}</text>
      {relisten_badge}
    </g>"""
        cards_markup.append(card_svg)

    defs_block = "\n    ".join(extra_defs)
    cards_block = "\n".join(cards_markup)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{SVG_WIDTH}" height="{SVG_HEIGHT}" viewBox="0 0 {SVG_WIDTH} {SVG_HEIGHT}" role="img" aria-label="Recent SosaSpins album ratings">
  <defs>
    <linearGradient id="{p}_outer_bg" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="{t['outer_bg_top']}"/>
      <stop offset="55%" stop-color="{t['outer_bg_mid']}"/>
      <stop offset="100%" stop-color="{t['outer_bg_bot']}"/>
    </linearGradient>
    <radialGradient id="{p}_aurora_em" cx="14%" cy="10%" r="48%">
      <stop offset="0%" stop-color="{t['aurora_emerald']}" stop-opacity="{t['aurora_emerald_op']}"/>
      <stop offset="100%" stop-color="{t['aurora_emerald']}" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="{p}_aurora_sky" cx="88%" cy="18%" r="44%">
      <stop offset="0%" stop-color="{t['aurora_sky']}" stop-opacity="{t['aurora_sky_op']}"/>
      <stop offset="100%" stop-color="{t['aurora_sky']}" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="{p}_titlebar" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="{t['titlebar_top']}"/>
      <stop offset="48%" stop-color="{t['titlebar_upper']}"/>
      <stop offset="52%" stop-color="{t['titlebar_lower']}"/>
      <stop offset="100%" stop-color="{t['titlebar_bot']}"/>
    </linearGradient>
    <linearGradient id="{p}_close_btn" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#e8877d"/>
      <stop offset="48%" stop-color="#c93e2e"/>
      <stop offset="52%" stop-color="#a62214"/>
      <stop offset="100%" stop-color="#c93b2a"/>
    </linearGradient>
    <linearGradient id="{p}_win_btn" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="{t['win_btn_top']}"/>
      <stop offset="100%" stop-color="{t['win_btn_bot']}"/>
    </linearGradient>
    <radialGradient id="{p}_orb" cx="35%" cy="30%" r="70%">
      <stop offset="0%" stop-color="#a7f3d0"/>
      <stop offset="48%" stop-color="#10b981"/>
      <stop offset="100%" stop-color="#065f46"/>
    </radialGradient>
    <linearGradient id="{p}_card_bg" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="{t['card_bg_top']}"/>
      <stop offset="50%" stop-color="{t['card_bg_mid']}"/>
      <stop offset="100%" stop-color="{t['card_bg_bot']}"/>
    </linearGradient>
    <linearGradient id="{p}_pill_bg" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="{t['pill_bg_top']}"/>
      <stop offset="100%" stop-color="{t['pill_bg_bot']}"/>
    </linearGradient>
    <linearGradient id="{p}_cover_gloss" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#ffffff" stop-opacity="0.22"/>
      <stop offset="100%" stop-color="#ffffff" stop-opacity="0.02"/>
    </linearGradient>
    <linearGradient id="{p}_status_bg" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="{t['status_bg_top']}"/>
      <stop offset="100%" stop-color="{t['status_bg_bot']}"/>
    </linearGradient>
    <clipPath id="{p}_win_clip">
      <rect x="0.5" y="0.5" width="{SVG_WIDTH - 1}" height="{SVG_HEIGHT - 1}" rx="10"/>
    </clipPath>
    {defs_block}
  </defs>

  <g clip-path="url(#{p}_win_clip)">
    <!-- Aero Glass Window Base + Vista Emerald/Sky Aurora -->
    <rect x="0.5" y="0.5" width="{SVG_WIDTH - 1}" height="{SVG_HEIGHT - 1}" rx="10" fill="url(#{p}_outer_bg)"/>
    <rect x="0.5" y="0.5" width="{SVG_WIDTH - 1}" height="{SVG_HEIGHT - 1}" fill="url(#{p}_aurora_em)"/>
    <rect x="0.5" y="0.5" width="{SVG_WIDTH - 1}" height="{SVG_HEIGHT - 1}" fill="url(#{p}_aurora_sky)"/>

    <!-- Windows 7 Aero Glass Title Bar -->
    <rect x="0.5" y="0.5" width="{SVG_WIDTH - 1}" height="36" fill="url(#{p}_titlebar)"/>
    <line x1="1" y1="36.5" x2="{SVG_WIDTH - 1}" y2="36.5" stroke="{t['titlebar_border']}" stroke-width="1"/>
    <line x1="8" y1="1.5" x2="{SVG_WIDTH - 8}" y2="1.5" stroke="{t['outer_inner_rim']}" stroke-width="1"/>

    <!-- Glowing Emerald Aero Disc Orb -->
    <circle cx="22" cy="18.5" r="7.5" fill="url(#{p}_orb)" stroke="rgba(255,255,255,0.65)" stroke-width="0.8"/>
    <circle cx="22" cy="18.5" r="2.2" fill="#ffffff" fill-opacity="0.9"/>

    <!-- Monospace Uppercase Section Header -->
    <text x="38" y="22.5" fill="{t['title_text']}" font-family="'Consolas', 'Menlo', 'DejaVu Sans Mono', monospace" font-size="12.2" font-weight="700" letter-spacing="1.1">RECENT SOSASPINS RATINGS</text>
    <text x="260" y="22.2" fill="{t['title_sub']}" font-family="'Consolas', 'Menlo', 'DejaVu Sans Mono', monospace" font-size="10.5">· latest {len(spins)} albums</text>

    <!-- Authentic Windows 7 Aero Caption Controls -->
    <rect x="866" y="9" width="24" height="18" rx="4" fill="url(#{p}_win_btn)" stroke="{t['win_btn_border']}" stroke-width="0.9"/>
    <line x1="874" y1="20" x2="882" y2="20" stroke="{t['win_btn_fg']}" stroke-width="1.4" stroke-linecap="round"/>
    <rect x="895" y="9" width="24" height="18" rx="4" fill="url(#{p}_win_btn)" stroke="{t['win_btn_border']}" stroke-width="0.9"/>
    <rect x="903" y="14" width="8" height="7" fill="none" stroke="{t['win_btn_fg']}" stroke-width="1.2"/>
    <rect x="924" y="9" width="38" height="18" rx="9" fill="url(#{p}_close_btn)" stroke="#7c1a10" stroke-width="0.9"/>
    <line x1="939.5" y1="14.5" x2="946.5" y2="21.5" stroke="#ffffff" stroke-width="1.5" stroke-linecap="round"/>
    <line x1="946.5" y1="14.5" x2="939.5" y2="21.5" stroke="#ffffff" stroke-width="1.5" stroke-linecap="round"/>

    <!-- 4 Album Rating Cards -->
{cards_block}

    <!-- Windows 7 Aero Bottom Status Bar -->
    <rect x="0.5" y="{SVG_HEIGHT - 27}" width="{SVG_WIDTH - 1}" height="27" fill="url(#{p}_status_bg)"/>
    <line x1="1" y1="{SVG_HEIGHT - 27.5}" x2="{SVG_WIDTH - 1}" y2="{SVG_HEIGHT - 27.5}" stroke="{t['status_border']}" stroke-width="1"/>
    <circle cx="20" cy="{SVG_HEIGHT - 13.5}" r="3.2" fill="{t['accent']}"/>
    <text x="30" y="{SVG_HEIGHT - 9.8}" fill="{t['status_fg']}" font-family="'Consolas', 'Menlo', 'DejaVu Sans Mono', monospace" font-size="10">SYNCED FROM SUPABASE · UPDATED {now_str}</text>
    <text x="{SVG_WIDTH - 18}" y="{SVG_HEIGHT - 9.8}" text-anchor="end" fill="{t['link_fg']}" font-family="'Consolas', 'Menlo', 'DejaVu Sans Mono', monospace" font-size="10.2" font-weight="700">sosaspeaks.org/sosaspins.html ↗</text>
  </g>

  <!-- Crisp 1px Outer Window Border -->
  <rect x="0.5" y="0.5" width="{SVG_WIDTH - 1}" height="{SVG_HEIGHT - 1}" rx="10" fill="none" stroke="{t['outer_border']}" stroke-width="1"/>
</svg>
"""


def main() -> int:
    supabase_url = os.environ.get("SUPABASE_URL", "").strip()
    supabase_anon_key = os.environ.get("SUPABASE_ANON_KEY", "").strip()
    if not supabase_url or not supabase_anon_key:
        print(
            "Error: SUPABASE_URL and SUPABASE_ANON_KEY environment variables are required.",
            file=sys.stderr,
        )
        return 1

    types_env = os.environ.get("SOSASPINS_TYPES", "Album,Mixtape").strip()
    allowed_types = (
        {t.strip().lower() for t in types_env.split(",") if t.strip()}
        if types_env and types_env.lower() != "all"
        else None
    )

    spins = fetch_recent_spins(
        supabase_url=supabase_url,
        supabase_anon_key=supabase_anon_key,
        limit=CARD_COUNT,
        allowed_types=allowed_types,
    )
    print(f"Fetched {len(spins)} recent SosaSpins album ratings.")

    dark_covers = [
        fetch_cover_data_uri(
            s.get("cover_url", ""),
            THEMES["dark"]["placeholder_bg"],
            THEMES["dark"]["placeholder_fg"],
        )
        for s in spins
    ]
    # Cover art JPEG bytes are identical across themes unless a fallback placeholder is needed
    light_covers = [
        dark_covers[i]
        if normalize_cover_url(s.get("cover_url"))
        else make_placeholder_data_uri(
            THEMES["light"]["placeholder_bg"], THEMES["light"]["placeholder_fg"]
        )
        for i, s in enumerate(spins)
    ]

    dark_svg = build_svg("dark", spins, dark_covers)
    light_svg = build_svg("light", spins, light_covers)

    (REPO_ROOT / "sosaspins-dark.svg").write_text(dark_svg, encoding="utf-8")
    (REPO_ROOT / "sosaspins-light.svg").write_text(light_svg, encoding="utf-8")
    print("Wrote sosaspins-dark.svg and sosaspins-light.svg.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
