#!/usr/bin/env python3
"""
Generate dark and light Aero-styled editorial SVG cards for the 3 featured essays
on SosaSpeaks.org, matching the width (981px), color palette, border radius, and
typography of dark_mode.svg / light_mode.svg and sosaspins-dark.svg / sosaspins-light.svg.

Each card embeds its essay's hero photograph as a Pillow-resized base64 JPEG
fading smoothly out across the background behind frosted Aero surfaces so
GitHub's Camo proxy renders the imagery reliably.

Outputs 6 SVG files into the repository root:
  - article-kamala-dark.svg / article-kamala-light.svg
  - article-bibi-dark.svg   / article-bibi-light.svg
  - article-law-dark.svg    / article-law-light.svg
"""

from __future__ import annotations

import base64
import io
import sys
import textwrap
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from xml.sax.saxutils import escape

from PIL import Image, ImageEnhance, ImageOps

REPO_ROOT = Path(__file__).resolve().parent.parent
SITE_BASE_URL = "https://sosaspeaks.org"

# Matches dark_mode.svg, light_mode.svg, sosaspins-dark.svg, and sosaspins-light.svg
SVG_WIDTH = 981
HERO_X = 390
HERO_W = SVG_WIDTH - HERO_X  # 591px right-anchored panoramic backdrop
JPEG_QUALITY = 80

FONT_MONO = "'Consolas', 'Menlo', 'DejaVu Sans Mono', monospace"
FONT_SANS = "'Segoe UI', -apple-system, BlinkMacSystemFont, 'Helvetica Neue', sans-serif"


@dataclass(frozen=True)
class ArticleCard:
    slug: str
    title: str
    meta: str
    url: str
    blurb: str
    pull_quote: str
    hero_rel_path: str
    hero_centering: tuple[float, float] = (0.5, 0.35)
    # Optional normalized (left, top, right, bottom) source crop to frame key subjects cleanly
    hero_crop: tuple[float, float, float, float] | None = None


ARTICLES: list[ArticleCard] = [
    ArticleCard(
        slug="article-kamala",
        title="From Momentum to Mediocrity: A Campaign That Lost Its Spark",
        meta="Nov 4, 2024 • Politics • 15 min read",
        url="https://sosaspeaks.org/articles/kamalacampaign110424.html",
        blurb=(
            "A data-backed audit of Kamala Harris's 106-day presidential run—tracing "
            "how early post-dropout enthusiasm stalled as the campaign conceded ground "
            "to right-wing framing on border policy, fracking, housing deregulation, and Gaza."
        ),
        pull_quote=(
            "“Harris could care less about the facts on immigration. Instead, she’s "
            "operating on the assumption that Republicans are correct on the issue, "
            "but they’re just not cruel enough about it.”"
        ),
        hero_rel_path="assets/images/featured/kamala-speech-1.jpg",
        hero_centering=(0.42, 0.18),
        hero_crop=(0.0, 0.04, 1.0, 0.86),
    ),
    ArticleCard(
        slug="article-bibi",
        title="CFC: Netanyahu's Address to Congress",
        meta="Aug 19, 2024 • Politics & History • 20 min read",
        url="https://sosaspeaks.org/articles/bibicongressone081424.html",
        blurb=(
            "A line-by-line Context and Fact Check deconstructing Benjamin Netanyahu's "
            "July 24, 2024 joint address to Congress—examining rhetorical framing, "
            "biblical citations, First Amendment protections, and media fallacies."
        ),
        pull_quote=(
            "“I am, though, disgusted by the ‘holier-than-thou’ demeanor Netanyahu "
            "takes when condemning cruel acts by Hamas but failing to address the "
            "wrongs of the Israeli government.”"
        ),
        hero_rel_path="assets/images/featured/bibinetanyahu2.jpg",
        hero_centering=(0.45, 0.62),
        # Frame Netanyahu waving at the podium in front of the American flag
        hero_crop=(0.08, 0.36, 0.96, 1.0),
    ),
    ArticleCard(
        slug="article-law",
        title="The Moral Dilemma of Defying Law for One’s Convictions",
        meta="May 1, 2024 • Ethics • History • Politics • 9 min read • Cowritten with rawls",
        url="https://sosaspeaks.org/articles/defyinglaw050124.html",
        blurb=(
            "Weighing Kantian duty and Mill's utilitarianism against the histories of "
            "the Black Panther Party, Eugene V. Debs, Edward Snowden, and Elouise Cobell."
        ),
        pull_quote="“Protestors vow more civil disobedience.”",
        hero_rel_path="assets/images/featured/blackpanthers-sacramento.jpg",
        hero_centering=(0.72, 0.56),
        hero_crop=(0.06, 0.34, 1.0, 0.90),
    ),
]


THEMES: dict[str, dict[str, str]] = {
    "dark": {
        "outer_bg_top": "#10161f",
        "outer_bg_mid": "#0d1117",
        "outer_bg_bot": "#0b0f15",
        "fade_base": "#0d1117",
        "outer_border": "#30363d",
        "outer_inner_rim": "rgba(255,255,255,0.14)",
        "aurora_emerald": "#10b981",
        "aurora_emerald_op": "0.14",
        "aurora_sky": "#38bdf8",
        "aurora_sky_op": "0.08",
        "header_top": "#232e3c",
        "header_upper": "#1a232e",
        "header_lower": "#131a23",
        "header_bot": "#161b22",
        "header_border": "#30363d",
        "meta_fg": "#9ba7b4",
        "pill_bg_top": "#212b38",
        "pill_bg_bot": "#131922",
        "pill_border": "#384454",
        "pill_fg": "#34d399",
        "title_fg": "#f0f6fc",
        "blurb_fg": "#d0d7de",
        "quote_bg_top": "#1a212b",
        "quote_bg_bot": "#161b22",
        "quote_bg_op": "0.82",
        "quote_border": "#30363d",
        "quote_highlight": "rgba(255,255,255,0.10)",
        "quote_accent": "#34d399",
        "quote_fg": "#dce5ef",
        "hero_img_op": "0.68",
        "scrim_stop_22": "0.95",
        "scrim_stop_50": "0.62",
        "scrim_stop_78": "0.26",
        "scrim_stop_100": "0.16",
        "vscrim_top": "0.22",
        "vscrim_bot": "0.42",
    },
    "light": {
        "outer_bg_top": "#ffffff",
        "outer_bg_mid": "#ffffff",
        "outer_bg_bot": "#f6f8fa",
        "fade_base": "#ffffff",
        "outer_border": "#d0d7de",
        "outer_inner_rim": "rgba(255,255,255,0.94)",
        "aurora_emerald": "#10b981",
        "aurora_emerald_op": "0.08",
        "aurora_sky": "#38bdf8",
        "aurora_sky_op": "0.08",
        "header_top": "#f6f9fc",
        "header_upper": "#edf3f8",
        "header_lower": "#e4edf5",
        "header_bot": "#eef4f9",
        "header_border": "#d0d7de",
        "meta_fg": "#475569",
        "pill_bg_top": "#ffffff",
        "pill_bg_bot": "#eaf2f9",
        "pill_border": "#c5d4e2",
        "pill_fg": "#047857",
        "title_fg": "#0f172a",
        "blurb_fg": "#1f2328",
        "quote_bg_top": "#f8fafc",
        "quote_bg_bot": "#f6f8fa",
        "quote_bg_op": "0.86",
        "quote_border": "#d0d7de",
        "quote_highlight": "rgba(255,255,255,0.96)",
        "quote_accent": "#059669",
        "quote_fg": "#24292f",
        "hero_img_op": "0.56",
        "scrim_stop_22": "0.97",
        "scrim_stop_50": "0.68",
        "scrim_stop_78": "0.28",
        "scrim_stop_100": "0.14",
        "vscrim_top": "0.20",
        "vscrim_bot": "0.38",
    },
}


def load_hero_image_bytes(rel_path: str) -> bytes | None:
    """Load hero image from sibling sosaspeaks.github.io repo if present, else fetch live."""
    candidates = [
        REPO_ROOT.parent / "sosaspeaks.github.io" / rel_path,
        REPO_ROOT / rel_path,
    ]
    for path in candidates:
        if path.is_file():
            return path.read_bytes()

    url = f"{SITE_BASE_URL}/{rel_path.lstrip('/')}"
    try:
        req = urllib.request.Request(
            url, headers={"User-Agent": "SosaSpeaksProfileCards/1.0"}
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.read()
    except Exception as exc:
        print(f"Warning: could not fetch hero image {url}: {exc}", file=sys.stderr)
        return None


def build_hero_data_uri(
    raw_bytes: bytes | None,
    target_w: int,
    target_h: int,
    centering: tuple[float, float],
    crop_box: tuple[float, float, float, float] | None,
    theme_name: str,
) -> str | None:
    if not raw_bytes:
        return None
    with Image.open(io.BytesIO(raw_bytes)) as im:
        im = ImageOps.exif_transpose(im)
        if im.mode in ("RGBA", "LA", "P"):
            bg = Image.new("RGB", im.size, (13, 17, 23))
            rgba = im.convert("RGBA")
            bg.paste(rgba, mask=rgba.split()[-1])
            im = bg
        else:
            im = im.convert("RGB")

        if crop_box:
            w, h = im.size
            l, t, r, b = crop_box
            im = im.crop((int(w * l), int(h * t), int(w * r), int(h * b)))

        fitted = ImageOps.fit(
            im,
            (target_w, target_h),
            method=Image.Resampling.LANCZOS,
            centering=centering,
        )
        if theme_name == "light":
            fitted = ImageEnhance.Color(fitted).enhance(0.88)
            fitted = ImageEnhance.Contrast(fitted).enhance(1.04)
        else:
            fitted = ImageEnhance.Contrast(fitted).enhance(1.08)

        buf = io.BytesIO()
        fitted.save(buf, format="JPEG", quality=JPEG_QUALITY, optimize=True)
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        return f"data:image/jpeg;base64,{b64}"


def wrap_lines(text: str, width: int) -> list[str]:
    return textwrap.wrap(
        " ".join(text.split()),
        width=width,
        break_long_words=False,
        break_on_hyphens=False,
    )


def render_tspans(lines: list[str], x: float, first_y: float, line_height: float) -> str:
    parts: list[str] = []
    for idx, line in enumerate(lines):
        escaped = escape(line)
        if idx == 0:
            parts.append(f'<tspan x="{x:.1f}" y="{first_y:.1f}">{escaped}</tspan>')
        else:
            parts.append(f'<tspan x="{x:.1f}" dy="{line_height:.1f}">{escaped}</tspan>')
    return "".join(parts)


def build_article_svg(
    article: ArticleCard, theme_name: str, raw_hero_bytes: bytes | None
) -> str:
    t = THEMES[theme_name]
    uid = f"{article.slug.replace('-', '_')}_{theme_name}"

    pad_x = 26.0
    content_w = SVG_WIDTH - pad_x * 2  # 929px
    header_h = 34.0

    # Keep body text anchored cleanly over the left-to-center fade zone
    # while avoiding single-word orphans in the frosted pull-quote box
    title_lines = wrap_lines(article.title, width=68)
    blurb_lines = wrap_lines(article.blurb, width=96)
    quote_lines = wrap_lines(article.pull_quote, width=106)

    title_line_h = 26.0
    blurb_line_h = 20.5
    quote_line_h = 20.0

    # Vertical layout flow
    title_y = header_h + 32.0
    title_bottom = title_y + (len(title_lines) - 1) * title_line_h

    blurb_y = title_bottom + 24.0
    blurb_bottom = blurb_y + (len(blurb_lines) - 1) * blurb_line_h

    quote_box_y = blurb_bottom + 16.0
    quote_pad_top = 23.0
    quote_pad_bot = 13.0
    quote_box_h = quote_pad_top + (len(quote_lines) - 1) * quote_line_h + quote_pad_bot

    svg_height = int(round(quote_box_y + quote_box_h + 18.0))
    body_h = int(svg_height - header_h)

    hero_uri = build_hero_data_uri(
        raw_hero_bytes,
        target_w=HERO_W,
        target_h=max(body_h, 150),
        centering=article.hero_centering,
        crop_box=article.hero_crop,
        theme_name=theme_name,
    )

    title_tspans = render_tspans(title_lines, pad_x, title_y, title_line_h)
    blurb_tspans = render_tspans(blurb_lines, pad_x, blurb_y, blurb_line_h)
    quote_text_x = pad_x + 18.0
    quote_text_y = quote_box_y + quote_pad_top
    quote_tspans = render_tspans(quote_lines, quote_text_x, quote_text_y, quote_line_h)

    meta_escaped = escape(article.meta)
    aria_label = escape(f"{article.title} — {article.meta}")

    pill_w = 104.0
    pill_h = 20.0
    pill_x = SVG_WIDTH - pad_x - pill_w
    pill_y = (header_h - pill_h) / 2.0

    hero_layer = ""
    if hero_uri:
        hero_layer = f"""    <!-- Fading Hero Photograph Backdrop -->
    <image x="{HERO_X}" y="{header_h:.1f}" width="{HERO_W}" height="{body_h}" href="{hero_uri}" preserveAspectRatio="xMidYMid slice" opacity="{t['hero_img_op']}"/>
    <rect x="{HERO_X}" y="{header_h:.1f}" width="{HERO_W}" height="{body_h}" fill="url(#{uid}_hero_hfade)"/>
    <rect x="{HERO_X}" y="{header_h:.1f}" width="{HERO_W}" height="{body_h}" fill="url(#{uid}_hero_vfade)"/>"""

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{SVG_WIDTH}" height="{svg_height}" viewBox="0 0 {SVG_WIDTH} {svg_height}" role="img" aria-label="{aria_label}">
  <defs>
    <linearGradient id="{uid}_outer_bg" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="{t['outer_bg_top']}"/>
      <stop offset="55%" stop-color="{t['outer_bg_mid']}"/>
      <stop offset="100%" stop-color="{t['outer_bg_bot']}"/>
    </linearGradient>
    <radialGradient id="{uid}_aurora_em" cx="10%" cy="8%" r="46%">
      <stop offset="0%" stop-color="{t['aurora_emerald']}" stop-opacity="{t['aurora_emerald_op']}"/>
      <stop offset="100%" stop-color="{t['aurora_emerald']}" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="{uid}_aurora_sky" cx="92%" cy="12%" r="40%">
      <stop offset="0%" stop-color="{t['aurora_sky']}" stop-opacity="{t['aurora_sky_op']}"/>
      <stop offset="100%" stop-color="{t['aurora_sky']}" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="{uid}_hero_hfade" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0%" stop-color="{t['fade_base']}" stop-opacity="1"/>
      <stop offset="22%" stop-color="{t['fade_base']}" stop-opacity="{t['scrim_stop_22']}"/>
      <stop offset="50%" stop-color="{t['fade_base']}" stop-opacity="{t['scrim_stop_50']}"/>
      <stop offset="78%" stop-color="{t['fade_base']}" stop-opacity="{t['scrim_stop_78']}"/>
      <stop offset="100%" stop-color="{t['fade_base']}" stop-opacity="{t['scrim_stop_100']}"/>
    </linearGradient>
    <linearGradient id="{uid}_hero_vfade" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="{t['fade_base']}" stop-opacity="{t['vscrim_top']}"/>
      <stop offset="45%" stop-color="{t['fade_base']}" stop-opacity="0"/>
      <stop offset="100%" stop-color="{t['fade_base']}" stop-opacity="{t['vscrim_bot']}"/>
    </linearGradient>
    <linearGradient id="{uid}_header_bg" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="{t['header_top']}"/>
      <stop offset="48%" stop-color="{t['header_upper']}"/>
      <stop offset="52%" stop-color="{t['header_lower']}"/>
      <stop offset="100%" stop-color="{t['header_bot']}"/>
    </linearGradient>
    <radialGradient id="{uid}_orb" cx="35%" cy="30%" r="70%">
      <stop offset="0%" stop-color="#a7f3d0"/>
      <stop offset="50%" stop-color="#10b981"/>
      <stop offset="100%" stop-color="#065f46"/>
    </radialGradient>
    <linearGradient id="{uid}_pill_bg" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="{t['pill_bg_top']}"/>
      <stop offset="100%" stop-color="{t['pill_bg_bot']}"/>
    </linearGradient>
    <linearGradient id="{uid}_quote_bg" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="{t['quote_bg_top']}"/>
      <stop offset="100%" stop-color="{t['quote_bg_bot']}"/>
    </linearGradient>
    <clipPath id="{uid}_win_clip">
      <rect x="0.5" y="0.5" width="{SVG_WIDTH - 1}" height="{svg_height - 1}" rx="10"/>
    </clipPath>
    <clipPath id="{uid}_quote_clip">
      <rect x="{pad_x:.1f}" y="{quote_box_y:.1f}" width="{content_w:.1f}" height="{quote_box_h:.1f}" rx="7"/>
    </clipPath>
  </defs>

  <g clip-path="url(#{uid}_win_clip)">
    <!-- Aero Glass Card Base -->
    <rect x="0.5" y="0.5" width="{SVG_WIDTH - 1}" height="{svg_height - 1}" rx="10" fill="url(#{uid}_outer_bg)"/>
{hero_layer}
    <!-- Subtle Vista Emerald/Sky Aurora -->
    <rect x="0.5" y="0.5" width="{SVG_WIDTH - 1}" height="{svg_height - 1}" fill="url(#{uid}_aurora_em)"/>
    <rect x="0.5" y="0.5" width="{SVG_WIDTH - 1}" height="{svg_height - 1}" fill="url(#{uid}_aurora_sky)"/>

    <!-- Aero Editorial Metadata Strip -->
    <rect x="0.5" y="0.5" width="{SVG_WIDTH - 1}" height="{header_h:.1f}" fill="url(#{uid}_header_bg)"/>
    <line x1="1" y1="{header_h + 0.5:.1f}" x2="{SVG_WIDTH - 1}" y2="{header_h + 0.5:.1f}" stroke="{t['header_border']}" stroke-width="1"/>
    <line x1="8" y1="1.5" x2="{SVG_WIDTH - 8}" y2="1.5" stroke="{t['outer_inner_rim']}" stroke-width="1"/>

    <!-- Glowing Emerald Aero Orb + Metadata -->
    <circle cx="{pad_x + 5.5:.1f}" cy="{header_h / 2.0 + 0.5:.1f}" r="5.5" fill="url(#{uid}_orb)" stroke="rgba(255,255,255,0.6)" stroke-width="0.7"/>
    <circle cx="{pad_x + 5.5:.1f}" cy="{header_h / 2.0 + 0.5:.1f}" r="1.7" fill="#ffffff" fill-opacity="0.9"/>
    <text x="{pad_x + 19.0:.1f}" y="{header_h / 2.0 + 4.3:.1f}" fill="{t['meta_fg']}" font-family="{FONT_MONO}" font-size="11.2" font-weight="600">{meta_escaped}</text>

    <!-- Glossy Aero Read Pill -->
    <rect x="{pill_x:.1f}" y="{pill_y:.1f}" width="{pill_w:.1f}" height="{pill_h:.1f}" rx="10" fill="url(#{uid}_pill_bg)" stroke="{t['pill_border']}" stroke-width="1"/>
    <line x1="{pill_x + 9:.1f}" y1="{pill_y + 1:.1f}" x2="{pill_x + pill_w - 9:.1f}" y2="{pill_y + 1:.1f}" stroke="{t['outer_inner_rim']}" stroke-width="0.8"/>
    <text x="{pill_x + pill_w / 2.0:.1f}" y="{pill_y + 13.7:.1f}" text-anchor="middle" fill="{t['pill_fg']}" font-family="{FONT_MONO}" font-size="10.2" font-weight="700">READ ESSAY ↗</text>

    <!-- Essay Title -->
    <text fill="{t['title_fg']}" font-family="{FONT_SANS}" font-size="19.5" font-weight="700">{title_tspans}</text>

    <!-- Editorial Blurb -->
    <text fill="{t['blurb_fg']}" font-family="{FONT_SANS}" font-size="13.8" font-weight="400">{blurb_tspans}</text>

    <!-- Frosted Inset Pull-Quote Box with Vertical Left Accent Rule -->
    <g clip-path="url(#{uid}_quote_clip)">
      <rect x="{pad_x:.1f}" y="{quote_box_y:.1f}" width="{content_w:.1f}" height="{quote_box_h:.1f}" rx="7" fill="url(#{uid}_quote_bg)" fill-opacity="{t['quote_bg_op']}"/>
      <rect x="{pad_x:.1f}" y="{quote_box_y:.1f}" width="4" height="{quote_box_h:.1f}" fill="{t['quote_accent']}"/>
      <line x1="{pad_x + 5:.1f}" y1="{quote_box_y + 1:.1f}" x2="{pad_x + content_w - 6:.1f}" y2="{quote_box_y + 1:.1f}" stroke="{t['quote_highlight']}" stroke-width="1"/>
    </g>
    <rect x="{pad_x:.1f}" y="{quote_box_y:.1f}" width="{content_w:.1f}" height="{quote_box_h:.1f}" rx="7" fill="none" stroke="{t['quote_border']}" stroke-width="1"/>
    <text fill="{t['quote_fg']}" font-family="{FONT_SANS}" font-size="13.4" font-style="italic">{quote_tspans}</text>
  </g>

  <!-- Crisp 1px Outer Card Border -->
  <rect x="0.5" y="0.5" width="{SVG_WIDTH - 1}" height="{svg_height - 1}" rx="10" fill="none" stroke="{t['outer_border']}" stroke-width="1"/>
</svg>
"""


def main() -> int:
    written: list[str] = []
    for article in ARTICLES:
        raw_hero = load_hero_image_bytes(article.hero_rel_path)
        for theme in ("dark", "light"):
            svg_content = build_article_svg(article, theme, raw_hero)
            filename = f"{article.slug}-{theme}.svg"
            (REPO_ROOT / filename).write_text(svg_content, encoding="utf-8")
            written.append(filename)
    print(f"Generated {len(written)} article SVG cards with hero backdrops: {', '.join(written)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
