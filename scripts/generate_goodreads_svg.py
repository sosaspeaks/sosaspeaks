import base64
import html
import os
import re
import time
import urllib.request
import xml.etree.ElementTree as ET

# Replace with your actual Goodreads numeric User ID
GOODREADS_USER_ID = os.environ.get("GOODREADS_USER_ID", "186650794")
LIMIT = 4  # Number of recently completed books to show

RSS_URL = (
    f"https://www.goodreads.com/review/list_rss/{GOODREADS_USER_ID}"
    f"?shelf=read&sort=date_read&order=d"
)

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; GitHubProfileWidget/1.0)"}


def fetch_bytes(url: str) -> bytes:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=15) as resp:
        return resp.read()


def upgrade_cover_url(url: str) -> str:
    # Goodreads RSS often returns tiny _SX50_ or _SY75_ thumbnails; bump to larger size
    return re.sub(r"\._S[XY]\d+_\.", "._SY240_.", url)


def image_to_data_uri(url: str) -> str:
    if not url:
        return ""
    try:
        data = fetch_bytes(upgrade_cover_url(url))
        b64 = base64.b64encode(data).decode("ascii")
        return f"data:image/jpeg;base64,{b64}"
    except Exception:
        return ""


def truncate(text: str, max_len: int) -> str:
    text = text.strip()
    return text if len(text) <= max_len else text[: max_len - 1].rstrip() + "…"


def parse_books():
    xml_data = fetch_bytes(RSS_URL)
    root = ET.fromstring(xml_data)
    books = []

    for item in root.findall("./channel/item"):
        title = item.findtext("title") or "Untitled"
        author = item.findtext("author_name") or "Unknown"
        rating_str = item.findtext("user_rating") or "0"
        rating = int(rating_str) if rating_str.isdigit() else 0
        cover_url = (
            item.findtext("book_large_image_url")
            or item.findtext("book_medium_image_url")
            or item.findtext("book_image_url")
            or ""
        )
        date_read = item.findtext("user_read_at") or ""

        books.append(
            {
                "title": html.escape(truncate(title, 28)),
                "author": html.escape(truncate(author, 26)),
                "rating": rating,
                "cover_uri": image_to_data_uri(cover_url),
                "date_read": date_read,
            }
        )
        if len(books) >= LIMIT:
            break

    return books


def render_stars(rating: int, fill_on: str, fill_off: str) -> str:
    if rating <= 0:
        return f'<tspan fill="{fill_off}">Unrated</tspan>'
    full = "★" * rating
    empty = "☆" * (5 - rating)
    return f'<tspan fill="{fill_on}">{full}</tspan><tspan fill="{fill_off}">{empty}</tspan>'


def build_svg(books, theme: str) -> str:
    is_dark = theme == "dark"
    bg = "#0d1117" if is_dark else "#ffffff"
    card_bg = "#161b22" if is_dark else "#f6f8fa"
    border = "#30363d" if is_dark else "#d0d7de"
    text_main = "#e6edf3" if is_dark else "#1f2328"
    text_sub = "#8b949e" if is_dark else "#57606a"
    star_on = "#e3b341" if is_dark else "#bf8700"
    star_off = "#484f58" if is_dark else "#afb8c1"
    accent = "#58a6ff" if is_dark else "#0969da"

    width = 840
    height = 225
    card_w = 190
    gap = 16
    start_x = 16

    cards_svg = []
    for i, b in enumerate(books):
        x = start_x + i * (card_w + gap)
        y = 52
        cover_tag = (
            f'<image href="{b["cover_uri"]}" x="{x + 12}" y="{y + 12}" '
            f'width="64" height="96" preserveAspectRatio="xMidYMid slice" '
            f'clip-path="url(#coverClip-{i})"/>'
            if b["cover_uri"]
            else f'<rect x="{x + 12}" y="{y + 12}" width="64" height="96" rx="4" fill="{border}"/>'
        )
        stars = render_stars(b["rating"], star_on, star_off)

        cards_svg.append(
            f"""
  <clipPath id="coverClip-{i}">
    <rect x="{x + 12}" y="{y + 12}" width="64" height="96" rx="4"/>
  </clipPath>
  <rect x="{x}" y="{y}" width="{card_w}" height="150" rx="8" fill="{card_bg}" stroke="{border}" stroke-width="1"/>
  {cover_tag}
  <text x="{x + 86}" y="{y + 34}" fill="{text_main}" font-family="-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif" font-size="11.5" font-weight="600">{b['title'][:15]}</text>
  <text x="{x + 86}" y="{y + 50}" fill="{text_main}" font-family="-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif" font-size="11.5" font-weight="600">{b['title'][15:]}</text>
  <text x="{x + 86}" y="{y + 72}" fill="{text_sub}" font-family="-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif" font-size="10.5">{b['author']}</text>
  <text x="{x + 12}" y="{y + 132}" font-family="-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif" font-size="13">{stars}</text>
"""
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
  <rect width="{width}" height="{height}" rx="10" fill="{bg}" stroke="{border}" stroke-width="1"/>
  <text x="20" y="32" fill="{text_main}" font-family="'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, monospace" font-size="13" font-weight="700">
    📚 RECENTLY COMPLETED <tspan fill="{accent}" font-weight="400">· goodreads</tspan>
  </text>
  {"".join(cards_svg)}
</svg>
"""


def update_readme_cache_buster():
    readme_path = "README.md"
    if not os.path.exists(readme_path):
        return
    with open(readme_path, "r", encoding="utf-8") as f:
        content = f.read()
    v = int(time.time())
    content = re.sub(
        r"(goodreads-(?:dark|light)\.svg)\?v=\d+", rf"\1?v={v}", content
    )
    with open(readme_path, "w", encoding="utf-8") as f:
        f.write(content)


if __name__ == "__main__":
    books = parse_books()
    with open("goodreads-dark.svg", "w", encoding="utf-8") as f:
        f.write(build_svg(books, "dark"))
    with open("goodreads-light.svg", "w", encoding="utf-8") as f:
        f.write(build_svg(books, "light"))
    update_readme_cache_buster()
