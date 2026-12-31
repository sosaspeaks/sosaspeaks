#!/usr/bin/env python3
"""
Generate Windows 7 Aero Glass SVG widgets (goodreads-dark.svg & goodreads-light.svg)
displaying the 4 most recently completed Goodreads books, styled to match SosaSpins.
"""

from __future__ import annotations

import base64
import datetime as dt
import html
import io
import math
import os
import re
import sys
import time
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

import requests
from PIL import Image, ImageDraw, ImageOps

REPO_ROOT = Path(__file__).resolve().parent.parent

# Matches gh-ascii & sosaspins SVG dimensions (981x320) for clean README alignment
SVG_WIDTH = 981
SVG_HEIGHT = 320
CARD_COUNT = 4
COVER_W = 86
COVER_H = 128
JPEG_QUALITY = 82

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:133.0) Gecko/20100101 Firefox/133.0",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}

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
        "status_bg_top": "#eef5fb",
        "status_bg_bot": "#ddebf6",
        "status_border": "#bfd4e6",
        "status_fg": "#475569",
        "link_fg": "#047857",
        "placeholder_bg": "#e2eef8",
        "placeholder_fg": "#059669",
    },
}


def get_user_id() -> str:
    raw = os.environ.get("GOODREADS_USER_ID", "").strip()
    if not raw or raw == "YOUR_USER_ID_HERE":
        print("Error: GOODREADS_USER_ID environment variable is required.", file=sys.stderr)
        sys.exit(1)
    m = re.search(r"(\d+)", raw)
    if not m:
        print("Error: Could not extract numeric Goodreads ID from GOODREADS_USER_ID.", file=sys.stderr)
        sys.exit(1)
    return m.group(1)


def truncate_text(text: str, max_chars: int) -> str:
    clean = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(clean) <= max_chars:
        return clean
    return clean[: max(1, max_chars - 1)].rstrip() + "…"


def strip_tags(fragment: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", fragment)).strip()


def clean_author(author: str) -> str:
    # Normalize whitespace and flip "Last, First" to "First Last" if present
    author = re.sub(r"\s+", " ", re.sub(r"\*$", "", author)).strip()
    if "," in author:
        parts = [p.strip() for p in author.split(",", 1)]
        if len(parts) == 2 and parts[1]:
            return f"{parts[1]} {parts[0]}"
    return author


def upgrade_cover_url(url: str) -> str:
    return re.sub(r"\._(?:S[XY]\d+_)+\.", "._SY318_.", url)


def extract_widget_html(js_body: str) -> str:
    m = re.search(r"var\s+widget_code\s*=\s*'((?:\\.|[^'\\])*)'", js_body, re.S)
    if not m:
        return ""
    escapes = {
        "n": "\n",
        "r": "\r",
        "t": "\t",
        "'": "'",
        '"': '"',
        "/": "/",
        "\\": "\\",
    }
    return re.sub(
        r"\\(.)",
        lambda match: escapes.get(match.group(1), match.group(1)),
        m.group(1),
    )


def parse_rating_stars(rating_html: str) -> float:
    active = len(re.findall(r"star_active\.png", rating_html))
    partial = sum(
        int(pct) / 100.0 for pct in re.findall(r"star_(\d+)pct\.png", rating_html)
    )
    return round(min(5.0, active + partial), 1)


def fetch_recent_books(user_id: str, limit: int = CARD_COUNT) -> list[dict[str, Any]]:
    # Use a fresh widget_id per run so Goodreads does not serve a stale cached widget.
    widget_id = int(time.time())
    url = (
        f"https://www.goodreads.com/review/custom_widget/{user_id}"
        f"?cover_size=medium&num_books={limit}&order=d&shelf=read"
        f"&show_author=1&show_cover=1&show_rating=1&show_review=0"
        f"&show_tags=0&show_title=1&sort=date_read&widget_id={widget_id}"
    )
    print(f"Fetching public Goodreads custom widget for user {user_id}")

    resp = requests.get(url, headers=HEADERS, timeout=20)
    resp.raise_for_status()

    widget_html = extract_widget_html(resp.text)
    if "gr_custom_container_" not in widget_html:
        raise RuntimeError(
            f"Unexpected Goodreads custom_widget response (HTTP {resp.status_code}, len={len(resp.text)})."
        )

    chunks = re.split(r'<div class="gr_custom_each_container_[^"]*">', widget_html)[1:]
    if not chunks:
        print("Warning: Goodreads widget returned 0 books on the 'read' shelf.", file=sys.stderr)
        return []

    books: list[dict[str, Any]] = []
    for chunk in chunks:
        cover_m = re.search(
            r'class="gr_custom_book_container_[^"]*".*?<img[^>]+src="([^"]+)"',
            chunk,
            re.S,
        )
        cover_url = html.unescape(cover_m.group(1)) if cover_m else ""

        title_m = re.search(
            r'class="gr_custom_title_[^"]*".*?<a[^>]*>(.*?)</a>',
            chunk,
            re.S,
        )
        if title_m:
            title = strip_tags(title_m.group(1))
        else:
            title_attr = re.search(
                r'class="gr_custom_book_container_[^"]*".*?<a[^>]+title="([^"]+)"',
                chunk,
                re.S,
            )
            title = html.unescape(title_attr.group(1)).strip() if title_attr else "Untitled"

        author_m = re.search(
            r'class="gr_custom_author_[^"]*".*?<a[^>]*>(.*?)</a>',
            chunk,
            re.S,
        )
        author = clean_author(strip_tags(author_m.group(1))) if author_m else "Unknown Author"

        rating_m = re.search(
            r'class="gr_custom_rating_[^"]*"(.*?)</div>',
            chunk,
            re.S,
        )
        rating = parse_rating_stars(rating_m.group(1)) if rating_m else 0.0

        books.append(
            {
                "title": title,
                "author": author,
                "rating": rating,
                "cover_url": cover_url,
                "date_read": "",
            }
        )
        if len(books) >= limit:
            break

    print(f"Parsed {len(books)} recently completed Goodreads books.")
    return books


def make_placeholder_data_uri(bg_hex: str, fg_hex: str) -> str:
    img = Image.new("RGB", (COVER_W, COVER_H), bg_hex)
    draw = ImageDraw.Draw(img)
    draw.rectangle((14, 18, COVER_W - 14, COVER_H - 18), outline=fg_hex, width=2)
    draw.line((24, 18, 24, COVER_H - 18), fill=fg_hex, width=2)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=JPEG_QUALITY, optimize=True)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/jpeg;base64,{b64}"


def fetch_cover_data_uri(url: str, fallback_bg: str, fallback_fg: str) -> str:
    if not url or not re.match(r"^https?://", url, re.IGNORECASE):
        return make_placeholder_data_uri(fallback_bg, fallback_fg)
    try:
        resp = requests.get(upgrade_cover_url(url), headers=HEADERS, timeout=15)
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
                (COVER_W, COVER_H),
                method=Image.Resampling.LANCZOS,
                centering=(0.5, 0.5),
            )
            buf = io.BytesIO()
            thumb.save(buf, format="JPEG", quality=JPEG_QUALITY, optimize=True)
            b64 = base64.b64encode(buf.getvalue()).decode("ascii")
            return f"data:image/jpeg;base64,{b64}"
    except Exception as exc:
        print(f"Warning: failed to fetch cover {url}: {exc}", file=sys.stderr)
        return make_placeholder_data_uri(fallback_bg, fallback_fg)


def star_polygon_points(cx: float, cy: float, outer_r: float = 5.8, inner_r: float = 2.55) -> str:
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


def build_svg(theme_name: str, books: list[dict[str, Any]], cover_uris: list[str], user_id: str) -> str:
    t = THEMES[theme_name]
    p = f"gr_{theme_name}"
    now_str = dt.datetime.now(dt.timezone.utc).strftime("%b %d, %Y").upper()

    margin_x = 18
    gap = 14
    card_w = (SVG_WIDTH - (margin_x * 2) - (gap * (CARD_COUNT - 1))) / CARD_COUNT
    card_y = 50
    card_h = 230

    extra_defs: list[str] = []
    cards_markup: list[str] = []

    for i in range(CARD_COUNT):
        cx = margin_x + i * (card_w + gap)
        if i < len(books):
            book = books[i]
            title = escape(truncate_text(book.get("title") or "Untitled", 25))
            author = escape(truncate_text(book.get("author") or "Unknown Author", 27))
            rating = float(book.get("rating") or 0.0)
            score_str = f"{rating:.1f}" if rating > 0 else "—"
            date_read = str(book.get("date_read") or "").strip()
            meta_line = escape(f"Read · {date_read}" if date_read else "Goodreads · Read")
            cover_uri = cover_uris[i]
        else:
            title = "Awaiting Book"
            author = "goodreads.com"
            rating = 0.0
            score_str = "—"
            meta_line = "Goodreads"
            cover_uri = make_placeholder_data_uri(t["placeholder_bg"], t["placeholder_fg"])

        cover_x = cx + (card_w - COVER_W) / 2
        cover_y = card_y + 13
        cover_clip_id = f"{p}_cov_{i}"
        extra_defs.append(
            f'<clipPath id="{cover_clip_id}"><rect x="{cover_x:.1f}" y="{cover_y:.1f}" width="{COVER_W}" height="{COVER_H}" rx="5"/></clipPath>'
        )

        pill_w = 118
        pill_h = 21
        pill_x = cx + (card_w - pill_w) / 2
        pill_y = cover_y + COVER_H + 10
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

        card_svg = f"""    <g>
      <rect x="{cx:.1f}" y="{card_y}" width="{card_w:.2f}" height="{card_h}" rx="9" fill="url(#{p}_card_bg)" stroke="{t['card_border']}" stroke-width="1"/>
      <line x1="{cx + 8:.1f}" y1="{card_y + 1}" x2="{cx + card_w - 8:.1f}" y2="{card_y + 1}" stroke="{t['card_highlight']}" stroke-width="1"/>
      <rect x="{cover_x - 1:.1f}" y="{cover_y - 1:.1f}" width="{COVER_W + 2}" height="{COVER_H + 2}" rx="6" fill="none" stroke="{t['cover_frame']}" stroke-width="1"/>
      <image x="{cover_x:.1f}" y="{cover_y:.1f}" width="{COVER_W}" height="{COVER_H}" href="{cover_uri}" preserveAspectRatio="xMidYMid slice" clip-path="url(#{cover_clip_id})"/>
      <path d="M {cover_x:.1f} {cover_y:.1f} H {cover_x + COVER_W:.1f} V {cover_y + 38:.1f} Q {cover_x + COVER_W / 2:.1f} {cover_y + 52:.1f} {cover_x:.1f} {cover_y + 34:.1f} Z" fill="url(#{p}_cover_gloss)" clip-path="url(#{cover_clip_id})"/>
      <rect x="{pill_x:.1f}" y="{pill_y:.1f}" width="{pill_w}" height="{pill_h}" rx="10.5" fill="url(#{p}_pill_bg)" stroke="{t['pill_border']}" stroke-width="1"/>
      <line x1="{pill_x + 10:.1f}" y1="{pill_y + 1:.1f}" x2="{pill_x + pill_w - 10:.1f}" y2="{pill_y + 1:.1f}" stroke="{t['card_highlight']}" stroke-width="0.9"/>
      {star_shapes}
      <text x="{pill_x + pill_w - 11:.1f}" y="{pill_y + 14.3:.1f}" text-anchor="end" fill="{t['score_text']}" font-family="'Consolas', 'Menlo', 'DejaVu Sans Mono', monospace" font-size="10.5" font-weight="700">{score_str}</text>
      <text x="{cx + 12:.1f}" y="{pill_y + 39:.1f}" fill="{t['title_fg']}" font-family="'Segoe UI', -apple-system, BlinkMacSystemFont, 'Helvetica Neue', sans-serif" font-size="13" font-weight="700">{title}</text>
      <text x="{cx + 12:.1f}" y="{pill_y + 56:.1f}" fill="{t['artist_fg']}" font-family="'Segoe UI', -apple-system, BlinkMacSystemFont, 'Helvetica Neue', sans-serif" font-size="11.2" font-weight="500">{author}</text>
      <text x="{cx + 12:.1f}" y="{card_y + card_h - 11:.1f}" fill="{t['meta_fg']}" font-family="'Consolas', 'Menlo', 'DejaVu Sans Mono', monospace" font-size="9.8">{meta_line}</text>
    </g>"""
        cards_markup.append(card_svg)

    defs_block = "\n    ".join(extra_defs)
    cards_block = "\n".join(cards_markup)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{SVG_WIDTH}" height="{SVG_HEIGHT}" viewBox="0 0 {SVG_WIDTH} {SVG_HEIGHT}" role="img" aria-label="Recently completed Goodreads books">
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
    <rect x="0.5" y="0.5" width="{SVG_WIDTH - 1}" height="{SVG_HEIGHT - 1}" rx="10" fill="url(#{p}_outer_bg)"/>
    <rect x="0.5" y="0.5" width="{SVG_WIDTH - 1}" height="{SVG_HEIGHT - 1}" fill="url(#{p}_aurora_em)"/>
    <rect x="0.5" y="0.5" width="{SVG_WIDTH - 1}" height="{SVG_HEIGHT - 1}" fill="url(#{p}_aurora_sky)"/>

    <rect x="0.5" y="0.5" width="{SVG_WIDTH - 1}" height="36" fill="url(#{p}_titlebar)"/>
    <line x1="1" y1="36.5" x2="{SVG_WIDTH - 1}" y2="36.5" stroke="{t['titlebar_border']}" stroke-width="1"/>
    <line x1="8" y1="1.5" x2="{SVG_WIDTH - 8}" y2="1.5" stroke="{t['outer_inner_rim']}" stroke-width="1"/>

    <circle cx="22" cy="18.5" r="7.5" fill="url(#{p}_orb)" stroke="rgba(255,255,255,0.65)" stroke-width="0.8"/>
    <circle cx="22" cy="18.5" r="2.2" fill="#ffffff" fill-opacity="0.9"/>

    <text x="38" y="22.5" fill="{t['title_text']}" font-family="'Consolas', 'Menlo', 'DejaVu Sans Mono', monospace" font-size="12.2" font-weight="700" letter-spacing="1.1">RECENTLY COMPLETED BOOKS</text>
    <text x="260" y="22.2" fill="{t['title_sub']}" font-family="'Consolas', 'Menlo', 'DejaVu Sans Mono', monospace" font-size="10.5">· latest {len(books)} reads</text>

    <rect x="866" y="9" width="24" height="18" rx="4" fill="url(#{p}_win_btn)" stroke="{t['win_btn_border']}" stroke-width="0.9"/>
    <line x1="874" y1="20" x2="882" y2="20" stroke="{t['win_btn_fg']}" stroke-width="1.4" stroke-linecap="round"/>
    <rect x="895" y="9" width="24" height="18" rx="4" fill="url(#{p}_win_btn)" stroke="{t['win_btn_border']}" stroke-width="0.9"/>
    <rect x="903" y="14" width="8" height="7" fill="none" stroke="{t['win_btn_fg']}" stroke-width="1.2"/>
    <rect x="924" y="9" width="38" height="18" rx="9" fill="url(#{p}_close_btn)" stroke="#7c1a10" stroke-width="0.9"/>
    <line x1="939.5" y1="14.5" x2="946.5" y2="21.5" stroke="#ffffff" stroke-width="1.5" stroke-linecap="round"/>
    <line x1="946.5" y1="14.5" x2="939.5" y2="21.5" stroke="#ffffff" stroke-width="1.5" stroke-linecap="round"/>

{cards_block}

    <rect x="0.5" y="{SVG_HEIGHT - 27}" width="{SVG_WIDTH - 1}" height="27" fill="url(#{p}_status_bg)"/>
    <line x1="1" y1="{SVG_HEIGHT - 27.5}" x2="{SVG_WIDTH - 1}" y2="{SVG_HEIGHT - 27.5}" stroke="{t['status_border']}" stroke-width="1"/>
    <circle cx="20" cy="{SVG_HEIGHT - 13.5}" r="3.2" fill="{t['accent']}"/>
    <text x="30" y="{SVG_HEIGHT - 9.8}" fill="{t['status_fg']}" font-family="'Consolas', 'Menlo', 'DejaVu Sans Mono', monospace" font-size="10">SYNCED FROM GOODREADS · UPDATED {now_str}</text>
    <text x="{SVG_WIDTH - 18}" y="{SVG_HEIGHT - 9.8}" text-anchor="end" fill="{t['link_fg']}" font-family="'Consolas', 'Menlo', 'DejaVu Sans Mono', monospace" font-size="10.2" font-weight="700">goodreads.com/user/show/{user_id} ↗</text>
  </g>

  <rect x="0.5" y="0.5" width="{SVG_WIDTH - 1}" height="{SVG_HEIGHT - 1}" rx="10" fill="none" stroke="{t['outer_border']}" stroke-width="1"/>
</svg>
"""


def main() -> int:
    user_id = get_user_id()
    books = fetch_recent_books(user_id, limit=CARD_COUNT)

    dark_covers = [
        fetch_cover_data_uri(
            b.get("cover_url", ""),
            THEMES["dark"]["placeholder_bg"],
            THEMES["dark"]["placeholder_fg"],
        )
        for b in books
    ]
    light_covers = [
        dark_covers[i]
        if b.get("cover_url")
        else make_placeholder_data_uri(
            THEMES["light"]["placeholder_bg"], THEMES["light"]["placeholder_fg"]
        )
        for i, b in enumerate(books)
    ]

    (REPO_ROOT / "goodreads-dark.svg").write_text(
        build_svg("dark", books, dark_covers, user_id), encoding="utf-8"
    )
    (REPO_ROOT / "goodreads-light.svg").write_text(
        build_svg("light", books, light_covers, user_id), encoding="utf-8"
    )
    print("Wrote goodreads-dark.svg and goodreads-light.svg.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
