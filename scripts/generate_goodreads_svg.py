import base64
import html
import os
import re
import sys
from pathlib import Path

import requests

# Always write SVGs to the repository root (parent of scripts/)
REPO_ROOT = Path(__file__).resolve().parent.parent
OUT_DARK = REPO_ROOT / "goodreads-dark.svg"
OUT_LIGHT = REPO_ROOT / "goodreads-light.svg"

LIMIT = 4
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:133.0) Gecko/20100101 Firefox/133.0",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


def get_user_id() -> str:
    raw = os.environ.get("GOODREADS_USER_ID", "").strip()
    if not raw or raw == "YOUR_USER_ID_HERE":
        print("ERROR: GOODREADS_USER_ID environment variable is missing.", file=sys.stderr)
        sys.exit(1)

    match = re.search(r"(\d+)", raw)
    if not match:
        print("ERROR: Could not extract numeric Goodreads ID from GOODREADS_USER_ID.", file=sys.stderr)
        sys.exit(1)
    return match.group(1)


def upgrade_cover_url(url: str) -> str:
    return re.sub(r"\._S[XY]\d+_\.", "._SY318_.", url)


def image_to_data_uri(url: str) -> str:
    if not url:
        return ""
    try:
        resp = requests.get(upgrade_cover_url(url), headers=HEADERS, timeout=20)
        resp.raise_for_status()
        b64 = base64.b64encode(resp.content).decode("ascii")
        content_type = resp.headers.get("Content-Type", "image/jpeg").split(";")[0]
        return f"data:{content_type};base64,{b64}"
    except Exception as e:
        print(f"WARN: Could not fetch cover {url}: {e}", file=sys.stderr)
        return ""


def truncate(text: str, max_len: int) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= max_len else text[: max_len - 1].rstrip() + "…"


def strip_tags(fragment: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", fragment)).strip()


def parse_books(user_id: str) -> list[dict]:
    url = f"https://www.goodreads.com/review/list/{user_id}?shelf=read&sort=date_read&order=d"
    print(f"Fetching public shelf: {url}")
    resp = requests.get(url, headers=HEADERS, timeout=20)
    resp.raise_for_status()
    page = resp.text

    rows = re.findall(r'<tr[^>]*class="[^"]*bookalike review[^"]*"[^>]*>(.*?)</tr>', page, re.S)
    books = []

    for row in rows:
        # Cover image
        cover_m = re.search(r'<td class="field cover".*?<img[^>]+src="([^"]+)"', row, re.S)
        cover_url = html.unescape(cover_m.group(1)) if cover_m else ""

        # Title
        title_m = re.search(r'<td class="field title".*?<a[^>]*>(.*?)</a>', row, re.S)
        title = strip_tags(title_m.group(1)) if title_m else "Untitled"

        # Author
        author_m = re.search(r'<td class="field author".*?<a[^>]*>(.*?)</a>', row, re.S)
        author = strip_tags(author_m.group(1)) if author_m else "Unknown"

        # User rating (count filled stars: class="staticStar p10")
        rating_td = re.search(r'<td class="field rating"(.*?)</td>', row, re.S)
        rating = len(re.findall(r'staticStar p10', rating_td.group(1))) if rating_td else 0

        books.append(
            {
                "title": html.escape(truncate(title, 22)),
                "author": html.escape(truncate(author, 22)),
                "rating": rating,
                "cover_uri": image_to_data_uri(cover_url),
            }
        )
        if len(books) >= LIMIT:
            break

    print(f"Parsed {len(books)} completed books.")
    return books


def render_star_pill(x: float, y: float, w: float, h: float, rating: int, is_dark: bool, uid: str) -> str:
    pill_border = "#3d556e" if is_dark else "#b9cde3"
    star_on = "#ffb020" if is_dark else "#ff9900"
    star_off = "#3b4654" if is_dark else "#d6e0eb"
    star_path = "M6 0.5 L7.55 4.05 L11.4 4.4 L8.48 6.95 L9.35 10.7 L6 8.72 L2.65 10.7 L3.52 6.95 L0.6 4.4 L4.45 4.05 Z"

    stars = []
    start_x = x + (w - (5 * 14)) / 2 + 1
    star_y = y + (h - 11) / 2
    for i in range(5):
        fill = star_on if i < rating else star_off
        stars.append(
            f'<g transform="translate({start_x + i * 14:.1f}, {star_y:.1f})">'
            f'<path d="{star_path}" fill="{fill}"/></g>'
        )

    return f"""
    <rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{h/2:.1f}"
          fill="url(#pillBg-{uid})" stroke="{pill_border}" stroke-width="1"/>
    {''.join(stars)}
    """


def build_svg(books: list[dict], theme: str) -> str:
    is_dark = theme == "dark"
    uid = "d" if is_dark else "l"

    width, height = 880, 300
    outer_border = "#2d4356" if is_dark else "#98b8d6"
    card_bg = "#131c26" if is_dark else "#f8fbff"
    card_border = "#283b4e" if is_dark else "#d4e3f0"
    text_main = "#e8f1fa" if is_dark else "#1f2d3d"
    text_sub = "#8fa6bd" if is_dark else "#5b7083"
    orb_fill = "#19a974" if is_dark else "#0e8a6b"
    status_border = "#24374a" if is_dark else "#c6d9ea"

    card_w = 196
    card_h = 212
    gap = 16
    start_x = 24
    start_y = 48

    cards_svg = []
    for i, b in enumerate(books):
        cx = start_x + i * (card_w + gap)
        cy = start_y

        cov_w, cov_h = 92, 138
        cov_x = cx + (card_w - cov_w) / 2
        cov_y = cy + 16

        if b["cover_uri"]:
            cover_el = (
                f'<clipPath id="cov-{uid}-{i}">'
                f'<rect x="{cov_x:.1f}" y="{cov_y:.1f}" width="{cov_w}" height="{cov_h}" rx="5"/>'
                f'</clipPath>'
                f'<image href="{b["cover_uri"]}" x="{cov_x:.1f}" y="{cov_y:.1f}" '
                f'width="{cov_w}" height="{cov_h}" preserveAspectRatio="xMidYMid slice" '
                f'clip-path="url(#cov-{uid}-{i})"/>'
                f'<rect x="{cov_x:.1f}" y="{cov_y:.1f}" width="{cov_w}" height="{cov_h}" rx="5" '
                f'fill="none" stroke="{card_border}" stroke-width="1"/>'
            )
        else:
            cover_el = (
                f'<rect x="{cov_x:.1f}" y="{cov_y:.1f}" width="{cov_w}" height="{cov_h}" rx="5" '
                f'fill="{card_border}"/>'
            )

        pill = render_star_pill(cx + 42, cy + 166, 112, 22, b["rating"], is_dark, uid)

        cards_svg.append(
            f"""
        <rect x="{cx}" y="{cy}" width="{card_w}" height="{card_h}" rx="8"
              fill="{card_bg}" stroke="{card_border}" stroke-width="1"/>
        {cover_el}
        {pill}
        <text x="{cx + card_w/2:.1f}" y="{cy + 202}" text-anchor="middle"
              fill="{text_sub}" font-family="'Segoe UI', -apple-system, sans-serif" font-size="9.5">
          {b['title']}
        </text>
        """
        )

    titlebar_grad = (
        """
        <stop offset="0%" stop-color="#223447"/>
        <stop offset="48%" stop-color="#192836"/>
        <stop offset="50%" stop-color="#131f2b"/>
        <stop offset="100%" stop-color="#1a2938"/>
        """
        if is_dark
        else """
        <stop offset="0%" stop-color="#edf5fc"/>
        <stop offset="48%" stop-color="#dbe9f6"/>
        <stop offset="50%" stop-color="#c9dff2"/>
        <stop offset="100%" stop-color="#e3effa"/>
        """
    )

    body_grad = (
        """
        <stop offset="0%" stop-color="#101820"/>
        <stop offset="100%" stop-color="#0b1117"/>
        """
        if is_dark
        else """
        <stop offset="0%" stop-color="#eef8f5"/>
        <stop offset="35%" stop-color="#f2f7fc"/>
        <stop offset="100%" stop-color="#e8f2fa"/>
        """
    )

    pill_grad = (
        """
        <stop offset="0%" stop-color="#253647"/>
        <stop offset="50%" stop-color="#1a2735"/>
        <stop offset="100%" stop-color="#1f2f3f"/>
        """
        if is_dark
        else """
        <stop offset="0%" stop-color="#ffffff"/>
        <stop offset="55%" stop-color="#eef5fb"/>
        <stop offset="100%" stop-color="#dce9f5"/>
        """
    )

    btn_bg = "#243546" if is_dark else "#eef5fb"
    btn_stroke = "#3d556e" if is_dark else "#a3bed8"
    btn_icon = "#c9d9e8" if is_dark else "#3b5268"

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
  <defs>
    <linearGradient id="tb-{uid}" x1="0" y1="0" x2="0" y2="1">{titlebar_grad}</linearGradient>
    <linearGradient id="bg-{uid}" x1="0" y1="0" x2="0" y2="1">{body_grad}</linearGradient>
    <linearGradient id="pillBg-{uid}" x1="0" y1="0" x2="0" y2="1">{pill_grad}</linearGradient>
    <linearGradient id="closeGrad-{uid}" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#e36d57"/>
      <stop offset="50%" stop-color="#c9432a"/>
      <stop offset="100%" stop-color="#a8321d"/>
    </linearGradient>
    <clipPath id="winClip-{uid}">
      <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="8"/>
    </clipPath>
  </defs>

  <g clip-path="url(#winClip-{uid})">
    <rect x="0" y="0" width="{width}" height="{height}" fill="url(#bg-{uid})"/>

    <rect x="0" y="0" width="{width}" height="32" fill="url(#tb-{uid})"/>
    <line x1="0" y1="32" x2="{width}" y2="32" stroke="{outer_border}" stroke-width="1"/>

    <circle cx="20" cy="16" r="6.5" fill="{orb_fill}"/>
    <circle cx="20" cy="16" r="2" fill="#ffffff" opacity="0.85"/>

    <text x="34" y="20" fill="{text_main}" font-family="'Segoe UI', -apple-system, sans-serif" font-size="11.5" font-weight="600">
      Goodreads — Recently Completed
    </text>

    <rect x="{width - 102}" y="7" width="22" height="18" rx="4" fill="{btn_bg}" stroke="{btn_stroke}" stroke-width="1"/>
    <line x1="{width - 96}" y1="19" x2="{width - 86}" y2="19" stroke="{btn_icon}" stroke-width="1.6"/>

    <rect x="{width - 75}" y="7" width="22" height="18" rx="4" fill="{btn_bg}" stroke="{btn_stroke}" stroke-width="1"/>
    <rect x="{width - 69}" y="12" width="10" height="8" rx="1" fill="none" stroke="{btn_icon}" stroke-width="1.4"/>

    <rect x="{width - 48}" y="7" width="34" height="18" rx="4" fill="url(#closeGrad-{uid})" stroke="#7d2515" stroke-width="1"/>
    <path d="M{width - 35} 12.5 L{width - 27} 19.5 M{width - 27} 12.5 L{width - 35} 19.5" stroke="#ffffff" stroke-width="1.6" stroke-linecap="round"/>

    {''.join(cards_svg)}

    <line x1="0" y1="{height - 24}" x2="{width}" y2="{height - 24}" stroke="{status_border}" stroke-width="1"/>
    <circle cx="18" cy="{height - 12}" r="3.5" fill="{orb_fill}"/>
    <text x="28" y="{height - 8.5}" fill="{text_sub}" font-family="'JetBrains Mono', ui-monospace, monospace" font-size="9.5">
      shelf: read · {len(books)} books synced
    </text>
  </g>

  <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="8"
        fill="none" stroke="{outer_border}" stroke-width="1.2"/>
</svg>
"""


if __name__ == "__main__":
    uid = get_user_id()
    books = parse_books(uid)
    OUT_DARK.write_text(build_svg(books, "dark"), encoding="utf-8")
    OUT_LIGHT.write_text(build_svg(books, "light"), encoding="utf-8")
    print(f"Wrote {OUT_DARK} and {OUT_LIGHT}")
