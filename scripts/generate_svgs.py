"""Generate dual-theme (dark & light) SVGs for MarioFengW's GitHub profile README.

Zero third-party dependencies (Python stdlib only) so it runs natively inside
GitHub Actions without installing packages.

Outputs:
  assets/banner-{dark,light}.svg   — Pixelta hero + pure FBM ASCII nebula field
  assets/stack-{dark,light}.svg    — Terminal tech stack matrix by layer
  assets/activity-{dark,light}.svg — Live GitHub telemetry, 52-week ASCII field,
                                     day-of-week rhythm, and optional Guadalajara sky

Usage:
  python scripts/generate_svgs.py --input path/to/gh_stats.json
  GITHUB_TOKEN=... python scripts/generate_svgs.py --login MarioFengW --activity-only
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT / "assets"
PIXELTA_PATH = Path(__file__).resolve().parent / "pixelta_paths.json"

MONO_STACK = "'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"

# Unified Portfolio (global.css) + Vault (DESIGN.md) palettes
THEMES: dict[str, dict[str, str]] = {
    "dark": {
        "void": "#07080a",
        "bg": "#0b0d10",
        "raised": "#11151a",
        "chip_bg": "#141920",
        "line": "#242a32",
        "line_strong": "#39414c",
        "ink": "#e9e6df",
        "dim": "#a3a9b2",
        "faint": "#80868f",
        "accent": "#8fa9d3",
        "core": "#e0ad62",
        "moss": "#7fae9a",
        "ok": "#7fc493",
        "violet": "#a58fc9",
        "neb_dust": "#8470c4",
        "neb_blue": "#8fa9d3",
        "neb_rose": "#dc92c4",
        "neb_core": "#f4e6c8",
        # Contribution heatmap cells
        "cell0_bg": "#11151a",
        "cell0_fg": "#39414c",
        "cell1_bg": "#1a2433",
        "cell1_fg": "#8fa9d3",
        "cell2_bg": "#1a2d28",
        "cell2_fg": "#7fae9a",
        "cell3_bg": "#332615",
        "cell3_fg": "#e0ad62",
        "cell4_bg": "#523a1a",
        "cell4_fg": "#f4e6c8",
    },
    "light": {
        "void": "#e9e6dd",
        "bg": "#f4f2ec",
        "raised": "#ebe8df",
        "chip_bg": "#ece9e0",
        "line": "#d6d1c4",
        "line_strong": "#b5b0a3",
        "ink": "#15171a",
        "dim": "#4a5059",
        "faint": "#5f656e",
        "accent": "#2f5389",
        "core": "#8a4f06",
        "moss": "#3d6b57",
        "ok": "#2b7445",
        "violet": "#5e4a8a",
        "neb_dust": "#5c48a0",
        "neb_blue": "#2f5389",
        "neb_rose": "#a03a7a",
        "neb_core": "#7a4300",
        # Contribution heatmap cells
        "cell0_bg": "#ebe8df",
        "cell0_fg": "#b5b0a3",
        "cell1_bg": "#d7e0ed",
        "cell1_fg": "#2f5389",
        "cell2_bg": "#cfe0d7",
        "cell2_fg": "#3d6b57",
        "cell3_bg": "#e8d3b5",
        "cell3_fg": "#8a4f06",
        "cell4_bg": "#c99654",
        "cell4_fg": "#15171a",
    },
}

# Curated verified toolchain (no invented tools; matches Portfolio Website + Resume)
STACK_LAYERS: list[tuple[str, str, list[str]]] = [
    ("LANGUAGES", "accent", ["Python", "TypeScript", "JavaScript", "Java", "C++", "SQL", "Bash", "MATLAB"]),
    ("ML & DATA", "core", ["scikit-learn", "NumPy", "Pandas", "Mask R-CNN", "RAG"]),
    ("WEB & MOBILE", "moss", ["React", "Next.js", "React Native", "Vue.js", "Spring Boot", "Node.js", "Flask"]),
    ("CLOUD & DEVOPS", "violet", ["Docker", "Kubernetes", "OCI DevOps", "GitHub Actions", "Jenkins", "GitLab", "Linux"]),
    ("DATABASES", "dim", ["PostgreSQL", "Supabase", "Oracle Autonomous DB", "MariaDB"]),
]

# Shipped architectures (exact ASCII wire diagrams from Portfolio Website content.js)
ARCHITECTURES: list[dict] = [
    {
        "num": "01",
        "title": "FORGETASK",
        "tag": "RAG / OCI",
        "color": "core",
        "stack": ["React", "Spring Boot", "OCI", "Docker", "Kubernetes"],
        "lines": [
            [("[ react ]", "node"), (" --> ", "wire w1"), ("[ java api ]", "node_hi"), (" --> ", "wire w2"), ("[ rag reports ]", "node")],
            [("                   |", "wire w2")],
            [("            ", "wire"), ("[ oci + ci/cd ]", "node_sub")],
        ],
    },
    {
        "num": "02",
        "title": "IN & OUT",
        "tag": "LOGISTICS",
        "color": "moss",
        "stack": ["React Native", "TypeScript", "Supabase"],
        "lines": [
            [("donors  ", "node_sub"), ("--\\", "wire w1")],
            [("drivers ", "node_sub"), ("---> ", "wire w1"), ("[ live state ]", "node_hi"), (" --> ", "wire w2"), ("vehicle match", "node")],
            [("admins  ", "node_sub"), ("--/", "wire w1")],
        ],
    },
    {
        "num": "03",
        "title": "CONNECT THE SCHOOLS",
        "tag": "3,000+ SCHOOLS",
        "color": "accent",
        "stack": ["React", "Node.js", "PostgreSQL"],
        "lines": [
            [("schools ", "node"), ("<--> ", "wire w1"), ("[ needs matching ]", "node_hi"), (" <--> ", "wire w2"), ("partners", "node")],
            [("  3,000+", "metric"), ("         similarity", "wire")],
        ],
    },
    {
        "num": "04",
        "title": "HACK2DAWN",
        "tag": "CTF PLATFORM",
        "color": "violet",
        "stack": ["Next.js", "React", "TailwindCSS", "TypeScript"],
        "lines": [
            [("web    ", "node_sub"), ("--\\", "wire w1")],
            [("rev    ", "node_sub"), ("---> ", "wire w1"), ("exploit", "node"), (" --> ", "wire w2"), ("{ flag }", "metric")],
            [("crypto ", "node_sub"), ("--/", "wire w1")],
        ],
    },
]


# ---------------------------------------------------------------------------
# Procedural ASCII Nebula helpers (exact port of portfolio/src/lib/nebula.js)
# ---------------------------------------------------------------------------

def clamp01(v: float) -> float:
    return 0.0 if v < 0.0 else (1.0 if v > 1.0 else v)


def smoothstep(e0: float, e1: float, x: float) -> float:
    t = clamp01((x - e0) / (e1 - e0))
    return t * t * (3.0 - 2.0 * t)


def _build_lattice() -> list[float]:
    size = 256 * 256
    table = [0.0] * size
    seed = 1337
    for i in range(size):
        seed = (seed * 1664525 + 1013904223) & 0xFFFFFFFF
        table[i] = seed / 4294967296.0
    return table


LATTICE = _build_lattice()
BAYER4 = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5]
NEB_RAMP = " .,:;-=+*#%@"
STAR_GLYPHS = ".+*"


def bayer(c: int, r: int) -> float:
    return (BAYER4[((r & 3) << 2) | (c & 3)] + 0.5) / 16.0 - 0.5


def _lattice(x: int, y: int) -> float:
    return LATTICE[(x & 255) + ((y & 255) << 8)]


def value_noise(x: float, y: float) -> float:
    xi = math.floor(x)
    yi = math.floor(y)
    xf = x - xi
    yf = y - yi
    u = xf * xf * (3.0 - 2.0 * xf)
    v = yf * yf * (3.0 - 2.0 * yf)
    a = _lattice(xi, yi)
    b = _lattice(xi + 1, yi)
    c = _lattice(xi, yi + 1)
    d = _lattice(xi + 1, yi + 1)
    return a + (b - a) * u + (c - a) * v + (a - b - c + d) * u * v


def fbm(x: float, y: float, octaves: int = 4) -> float:
    total = 0.0
    amp = 0.5
    freq = 1.0
    norm = 0.0
    for _ in range(octaves):
        total += amp * value_noise(x * freq, y * freq)
        norm += amp
        amp *= 0.5
        freq *= 2.03
    return total / norm


def _render_nebula_field(t: dict[str, str], is_light: bool) -> tuple[str, str]:
    """Render the portfolio's domain-warped FBM ASCII nebula across the right field."""
    cols = 128
    rows = 18
    cell_w = 6.65
    cell_h = 13.0
    x0 = 14.4
    y0 = 42.0

    # Two sculpted filament cores on the right half so the nebula reads as a rich
    # diagonal cosmic cloud (dense on the right, dissolving cleanly into the left clearing)
    core_a = (96.0, 6.2, 20.0, 5.4)   # upper-right bright core
    core_b = (83.0, 12.6, 17.0, 4.8)  # lower-mid secondary filament
    core_c = (113.0, 13.2, 16.0, 4.6) # far-right tail

    def nebula_envelope(c: float, r: float) -> float:
        ea = math.exp(-(((c - core_a[0]) / core_a[2]) ** 2 + ((r - core_a[1]) / core_a[3]) ** 2))
        eb = math.exp(-(((c - core_b[0]) / core_b[2]) ** 2 + ((r - core_b[1]) / core_b[3]) ** 2)) * 0.85
        ec = math.exp(-(((c - core_c[0]) / core_c[2]) ** 2 + ((r - core_c[1]) / core_c[3]) ** 2)) * 0.72
        return min(1.35, max(ea, eb, ec) + 0.30 * (ea * eb + ea * ec))

    def clearing_keep(c: int, r: int) -> float:
        # Organic curved boundary clearing the left side behind Pixelta headline & copy
        curve = -3.0 * math.sin((r / max(1, rows - 1)) * math.pi)
        return smoothstep(58.0 + curve, 76.0 + curve, float(c))

    grid_ch: list[list[str]] = [[" "] * cols for _ in range(rows)]
    grid_sw: list[list[str]] = [[""] * cols for _ in range(rows)]
    grid_anim: list[list[str]] = [[""] * cols for _ in range(rows)]

    # Phase offset chosen for a dramatic swirling filament formation
    t_phase = 14.6

    for r in range(rows):
        for c in range(cols):
            keep = clearing_keep(c, r)
            dither = bayer(c, r)
            if keep < 0.06:
                continue
            if keep < 0.98 and (keep + dither * 0.44) < 0.50:
                continue

            u = c / 22.0 + t_phase * 0.018 + 2.4
            v = (r * 2.0) / 22.0 + 0.8
            qx = fbm(u + 1.7, v + 9.2 + t_phase * 0.03, 2)
            qy = fbm(u + 8.3 - t_phase * 0.025, v + 2.8, 2)
            raw = fbm(u + 3.2 * qx, v + 3.2 * qy, 4)

            base_density = smoothstep(0.38, 0.78, raw)
            env = nebula_envelope(float(c), float(r))
            # Sculpt density just like nebula.js sculpt()
            density = base_density * (0.28 + 1.12 * env) + 0.36 * max(0.0, env - 0.62)
            density *= keep

            hue = fbm(u * 0.52 + 20.0, v * 0.52 + 0.4, 2)
            star_seed = _lattice(c * 7 + 3, r * 13 + 5)

            ch = " "
            sw = ""
            anim = ""

            if density < 0.11 and star_seed > 0.968:
                s_idx = min(2, int(((star_seed - 0.968) / 0.032) * 3))
                ch = STAR_GLYPHS[s_idx]
                sw = "neb_core" if s_idx == 2 else "neb_blue"
                if s_idx == 2:
                    anim = "twk1" if (c + r) % 2 == 0 else "twk2"
            elif density >= 0.08:
                # Bayer dither gently feathers contour transitions between glyph steps
                d_step = clamp01(density + dither * 0.08)
                idx = min(len(NEB_RAMP) - 1, max(1, int(round(d_step * (len(NEB_RAMP) - 1)))))
                ch = NEB_RAMP[idx]
                if density > 0.82:
                    sw = "neb_core"
                    if density > 0.94 and (c * 3 + r) % 7 == 0:
                        anim = "corepulse"
                elif density < 0.34:
                    sw = "neb_dust"
                else:
                    sw = "neb_rose" if hue > 0.48 else "neb_blue"

            if ch != " " and sw:
                grid_ch[r][c] = ch
                grid_sw[r][c] = sw
                grid_anim[r][c] = anim

    swatches = {
        "neb_dust": (t["neb_dust"], 0.44 if is_light else 0.50),
        "neb_blue": (t["neb_blue"], 0.68 if is_light else 0.80),
        "neb_rose": (t["neb_rose"], 0.60 if is_light else 0.76),
        "neb_core": (t["neb_core"], 0.94 if is_light else 0.96),
    }
    css_lines = [f"  .{k} {{ fill: {col}; fill-opacity: {op:.2f}; }}" for k, (col, op) in swatches.items()]

    svg_lines: list[str] = []
    # Soft internal nebula glow behind dense cores (no hard edges)
    cx_a = x0 + core_a[0] * cell_w
    cy_a = y0 + core_a[1] * cell_h
    cx_b = x0 + core_b[0] * cell_w
    cy_b = y0 + core_b[1] * cell_h
    svg_lines.append(f'  <ellipse cx="{cx_a:.1f}" cy="{cy_a:.1f}" rx="155" ry="72" fill="url(#nebGlowWarm)" class="halo"/>')
    svg_lines.append(f'  <ellipse cx="{cx_b:.1f}" cy="{cy_b:.1f}" rx="140" ry="64" fill="url(#nebGlowCool)"/>')

    for r in range(rows):
        py = y0 + r * cell_h
        c = 0
        while c < cols:
            if grid_ch[r][c] == " ":
                c += 1
                continue
            sw = grid_sw[r][c]
            an = grid_anim[r][c]
            start = c
            chars = []
            while c < cols and grid_ch[r][c] != " " and grid_sw[r][c] == sw and grid_anim[r][c] == an:
                chars.append(grid_ch[r][c])
                c += 1
            px = x0 + start * cell_w
            cls = f"g {sw}" + (f" {an}" if an else "")
            svg_lines.append(
                f'  <text x="{px:.1f}" y="{py:.1f}" class="{cls}" xml:space="preserve">{escape("".join(chars))}</text>'
            )

    return "\n".join(css_lines), "\n".join(svg_lines)


def render_banner_svg(theme_name: str, pixelta: dict) -> str:
    t = THEMES[theme_name]
    is_light = theme_name == "light"
    swatch_css, scene_svg = _render_nebula_field(t, is_light)
    hero_d = pixelta["hero_name"]["d"]

    warm_op = "0.10" if is_light else "0.18"
    cool_op = "0.08" if is_light else "0.14"
    scanline_op = "0" if is_light else "0.022"

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="880" height="272" viewBox="0 0 880 272" role="img" aria-label="Mario Feng Wu — AI/ML, full-stack, cloud">
  <title>Mario Feng Wu</title>
  <defs>
    <clipPath id="frameClip">
      <rect x="0.5" y="0.5" width="879" height="271" rx="4"/>
    </clipPath>
    <radialGradient id="nebGlowWarm" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="{t['core']}" stop-opacity="{warm_op}"/>
      <stop offset="55%" stop-color="{t['neb_rose']}" stop-opacity="0.05"/>
      <stop offset="100%" stop-color="{t['bg']}" stop-opacity="0"/>
    </radialGradient>
    <radialGradient id="nebGlowCool" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="{t['neb_blue']}" stop-opacity="{cool_op}"/>
      <stop offset="60%" stop-color="{t['neb_dust']}" stop-opacity="0.04"/>
      <stop offset="100%" stop-color="{t['bg']}" stop-opacity="0"/>
    </radialGradient>
    <pattern id="scanlines" width="4" height="3" patternUnits="userSpaceOnUse">
      <rect width="4" height="1" fill="#ffffff" fill-opacity="{scanline_op}"/>
    </pattern>
  </defs>
  <style>
    .g {{ font-family: {MONO_STACK}; font-size: 11px; font-weight: 500; }}
    .chrome {{ font-family: {MONO_STACK}; font-size: 10.5px; letter-spacing: 0.06em; }}
    .prompt {{ font-family: {MONO_STACK}; font-size: 12px; }}
    .role {{ font-family: {MONO_STACK}; font-size: 11.5px; font-weight: 600; letter-spacing: 0.10em; }}
    .copy {{ font-family: {MONO_STACK}; font-size: 12.5px; }}
    .status {{ font-family: {MONO_STACK}; font-size: 10.5px; }}
{swatch_css}
    .caret {{ animation: blink 1.15s steps(1) infinite; }}
    .twk1 {{ animation: twk 4.2s ease-in-out infinite; }}
    .twk2 {{ animation: twk 5.8s ease-in-out 1.4s infinite; }}
    .corepulse {{ animation: cp 3.8s ease-in-out infinite; }}
    .halo {{ animation: hp 5.2s ease-in-out infinite; }}
    @keyframes blink {{ 0%, 49% {{ opacity: 1; }} 50%, 100% {{ opacity: 0; }} }}
    @keyframes twk {{ 0%, 100% {{ opacity: 0.95; }} 50% {{ opacity: 0.30; }} }}
    @keyframes cp {{ 0%, 100% {{ opacity: 0.96; }} 50% {{ opacity: 0.65; }} }}
    @keyframes hp {{ 0%, 100% {{ opacity: 1; }} 50% {{ opacity: 0.72; }} }}
    @media (prefers-reduced-motion: reduce) {{
      .caret, .twk1, .twk2, .corepulse, .halo {{ animation: none; }}
    }}
  </style>

  <g clip-path="url(#frameClip)">
    <rect width="880" height="272" fill="{t['bg']}"/>

    <!-- Top quiet chrome bar -->
    <rect width="880" height="30" fill="{t['void']}"/>
    <line x1="0" y1="30.5" x2="880" y2="30.5" stroke="{t['line']}" stroke-width="1"/>
    <text x="20" y="19" class="chrome">
      <tspan fill="{t['accent']}">$</tspan><tspan fill="{t['ink']}"> mario@github</tspan><tspan fill="{t['dim']}"> ~</tspan>
    </text>
    <text x="860" y="19" text-anchor="end" class="chrome" fill="{t['faint']}">GUADALAJARA, MX  //  NEBULA FIELD</text>

    <!-- Pure Portfolio ASCII Nebula -->
    <g aria-hidden="true">
{scene_svg}
    </g>

    <!-- Left clearing: concise GitHub-native hero (no CV repetition) -->
    <g>
      <text x="34" y="64" class="prompt">
        <tspan fill="{t['accent']}">$</tspan><tspan fill="{t['dim']}"> whoami</tspan>
      </text>
      <rect x="97" y="54" width="6.5" height="12" fill="{t['core']}" class="caret"/>

      <!-- Exact Pixelta display vector paths -->
      <path d="{hero_d}" transform="translate(34, 126)" fill="{t['ink']}"/>

      <text x="34" y="154" class="role" fill="{t['accent']}">AI/ML  ·  FULL-STACK  ·  CLOUD &amp; DEVOPS</text>

      <text x="34" y="186" class="copy" fill="{t['ink']}">Training models and shipping the full-stack,</text>
      <text x="34" y="205" class="copy" fill="{t['ink']}">cloud-deployed systems around them.</text>

      <!-- Active status dot -->
      <rect x="31" y="232" width="13" height="13" rx="2" fill="{t['ok']}" fill-opacity="0.16"/>
      <rect x="34" y="235" width="7" height="7" rx="1" fill="{t['ok']}"/>
      <text x="50" y="242" class="status" fill="{t['faint']}">open to internships &amp; research collaborations</text>
    </g>

    <rect width="880" height="272" fill="url(#scanlines)" pointer-events="none"/>
  </g>

  <rect x="0.5" y="0.5" width="879" height="271" rx="4" fill="none" stroke="{t['line']}" stroke-width="1"/>
</svg>
"""


# ---------------------------------------------------------------------------
# Tech Stack SVG generator (dual-theme quiet terminal chips)
# ---------------------------------------------------------------------------

def render_stack_svg(theme_name: str) -> str:
    t = THEMES[theme_name]
    row_h = 40
    top_h = 30
    total_h = top_h + len(STACK_LAYERS) * row_h + 6

    rows_svg: list[str] = []
    for idx, (label, color_key, items) in enumerate(STACK_LAYERS):
        ry = top_h + idx * row_h
        dot_col = t[color_key]
        if idx > 0:
            rows_svg.append(f'  <line x1="0.5" y1="{ry + 0.5}" x2="879.5" y2="{ry + 0.5}" stroke="{t["line"]}" stroke-width="1"/>')

        # Category dot + uppercase micro-label
        rows_svg.append(f'  <rect x="22" y="{ry + 17}" width="5" height="5" rx="1" fill="{dot_col}"/>')
        rows_svg.append(f'  <text x="35" y="{ry + 23.5}" class="cat" fill="{t["dim"]}">{escape(label)}</text>')

        # Clean monospace chips with hairline borders
        cx = 166.0
        for item in items:
            # 11px JetBrains Mono ≈ 6.6px per char + 18px horizontal padding
            w = round(len(item) * 6.65 + 18.0, 1)
            rows_svg.append(
                f'  <rect x="{cx:.1f}" y="{ry + 9}" width="{w:.1f}" height="22" rx="3" '
                f'fill="{t["chip_bg"]}" stroke="{t["line"]}" stroke-width="1"/>'
            )
            rows_svg.append(
                f'  <text x="{cx + w * 0.5:.1f}" y="{ry + 23.5}" text-anchor="middle" '
                f'class="chip" fill="{t["ink"]}">{escape(item)}</text>'
            )
            cx += w + 8.0

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="880" height="{total_h}" viewBox="0 0 880 {total_h}" role="img" aria-label="Tech stack by layer">
  <title>Tech Stack</title>
  <style>
    .chrome {{ font-family: {MONO_STACK}; font-size: 10.5px; letter-spacing: 0.06em; }}
    .cat {{ font-family: {MONO_STACK}; font-size: 10px; font-weight: 600; letter-spacing: 0.08em; }}
    .chip {{ font-family: {MONO_STACK}; font-size: 11px; }}
  </style>

  <rect x="0.5" y="0.5" width="879" height="{total_h - 1}" rx="4" fill="{t['bg']}" stroke="{t['line']}" stroke-width="1"/>

  <!-- Top chrome bar -->
  <path d="M4.5 0.5 H875.5 A4 4 0 0 1 879.5 4.5 V30.5 H0.5 V4.5 A4 4 0 0 1 4.5 0.5 Z" fill="{t['void']}"/>
  <line x1="0.5" y1="30.5" x2="879.5" y2="30.5" stroke="{t['line']}" stroke-width="1"/>
  <text x="20" y="19" class="chrome">
    <tspan fill="{t['accent']}">//</tspan><tspan fill="{t['ink']}"> STACK</tspan>
  </text>
  <text x="860" y="19" text-anchor="end" class="chrome" fill="{t['faint']}">TOOLCHAIN  ·  BY LAYER</text>

  <!-- Subtle column separator between category and chips -->
  <line x1="150.5" y1="31" x2="150.5" y2="{total_h - 1}" stroke="{t['line']}" stroke-width="1"/>

{chr(10).join(rows_svg)}
</svg>
"""


# ---------------------------------------------------------------------------
# Architectures 2x2 SVG generator (ASCII wire diagrams + animated light packets)
# ---------------------------------------------------------------------------

def render_architectures_svg(theme_name: str) -> str:
    t = THEMES[theme_name]
    top_h = 30
    cell_w = 440
    cell_h = 166
    total_h = top_h + cell_h * 2

    quad_svg: list[str] = []

    for idx, arch in enumerate(ARCHITECTURES):
        col = idx % 2
        row = idx // 2
        ox = col * cell_w
        oy = top_h + row * cell_h
        accent_col = t[arch["color"]]

        # Header row: index + title on left, subtle dot + domain tag on right
        quad_svg.append(f'  <!-- {arch["num"]} {arch["title"]} -->')
        quad_svg.append(f'  <g transform="translate({ox}, {oy})">')
        quad_svg.append(f'    <text x="20" y="27" class="idx" fill="{t["faint"]}">{arch["num"]}</text>')
        quad_svg.append(f'    <text x="42" y="27" class="ptitle" fill="{t["ink"]}">{escape(arch["title"])}</text>')
        quad_svg.append(f'    <rect x="415" y="19.5" width="5" height="5" rx="1" fill="{accent_col}"/>')
        quad_svg.append(f'    <text x="408" y="26.5" text-anchor="end" class="ptag" fill="{accent_col}">{escape(arch["tag"])}</text>')

        # Recessed ASCII diagram well
        well_x, well_y, well_w, well_h = 20, 40, 400, 76
        quad_svg.append(
            f'    <rect x="{well_x}" y="{well_y}" width="{well_w}" height="{well_h}" rx="3" '
            f'fill="{t["raised"]}" stroke="{t["line"]}" stroke-width="1"/>'
        )

        # Render syntax-colored ASCII lines centered vertically in the well
        n_lines = len(arch["lines"])
        line_h = 17.0
        start_y = well_y + (well_h - (n_lines - 1) * line_h) * 0.5 + 3.5
        for li, segments in enumerate(arch["lines"]):
            ly = start_y + li * line_h
            spans = []
            for text, cls in segments:
                # Stagger wire pulse slightly per card so all 4 don't blink in lockstep
                c_out = f"{cls} q{idx}" if "w1" in cls or "w2" in cls else cls
                spans.append(f'<tspan class="{c_out}">{escape(text)}</tspan>')
            quad_svg.append(
                f'    <text x="{well_x + 16}" y="{ly:.1f}" class="diag" xml:space="preserve">{"".join(spans)}</text>'
            )

        # Bottom stack chips
        cx = 20.0
        chip_y = 128.0
        for item in arch["stack"]:
            w = round(len(item) * 6.2 + 14.0, 1)
            quad_svg.append(
                f'    <rect x="{cx:.1f}" y="{chip_y:.1f}" width="{w:.1f}" height="20" rx="3" '
                f'fill="{t["chip_bg"]}" stroke="{t["line"]}" stroke-width="1"/>'
            )
            quad_svg.append(
                f'    <text x="{cx + w * 0.5:.1f}" y="{chip_y + 13.5:.1f}" text-anchor="middle" '
                f'class="chip" fill="{t["dim"]}">{escape(item)}</text>'
            )
            cx += w + 6.5

        quad_svg.append("  </g>")

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="880" height="{total_h}" viewBox="0 0 880 {total_h}" role="img" aria-label="Selected system architectures: ForgeTask, In and Out, Connect the Schools, Hack2Dawn">
  <title>Selected Architectures</title>
  <style>
    .chrome {{ font-family: {MONO_STACK}; font-size: 10.5px; letter-spacing: 0.06em; }}
    .idx {{ font-family: {MONO_STACK}; font-size: 10px; font-weight: 600; }}
    .ptitle {{ font-family: {MONO_STACK}; font-size: 11.5px; font-weight: 700; letter-spacing: 0.06em; }}
    .ptag {{ font-family: {MONO_STACK}; font-size: 9.5px; font-weight: 600; letter-spacing: 0.08em; }}
    .diag {{ font-family: {MONO_STACK}; font-size: 11px; }}
    .node {{ fill: {t['ink']}; font-weight: 500; }}
    .node_hi {{ fill: {t['accent']}; font-weight: 600; }}
    .node_sub {{ fill: {t['dim']}; }}
    .wire {{ fill: {t['faint']}; }}
    .metric {{ fill: {t['core']}; font-weight: 600; }}
    .chip {{ font-family: {MONO_STACK}; font-size: 10px; }}
    .w1.q0 {{ animation: wirePulse 4.4s ease-in-out 0.0s infinite; }}
    .w2.q0 {{ animation: wirePulse 4.4s ease-in-out 0.9s infinite; }}
    .w1.q1 {{ animation: wirePulse 4.8s ease-in-out 0.6s infinite; }}
    .w2.q1 {{ animation: wirePulse 4.8s ease-in-out 1.5s infinite; }}
    .w1.q2 {{ animation: wirePulse 5.2s ease-in-out 1.2s infinite; }}
    .w2.q2 {{ animation: wirePulse 5.2s ease-in-out 2.1s infinite; }}
    .w1.q3 {{ animation: wirePulse 4.6s ease-in-out 0.4s infinite; }}
    .w2.q3 {{ animation: wirePulse 4.6s ease-in-out 1.3s infinite; }}
    @keyframes wirePulse {{
      0%, 100% {{ fill: {t['faint']}; }}
      22% {{ fill: {t['neb_rose']}; }}
      34% {{ fill: {t['neb_core']}; }}
      48% {{ fill: {t['neb_rose']}; }}
      66% {{ fill: {t['faint']}; }}
    }}
    @media (prefers-reduced-motion: reduce) {{
      .w1, .w2 {{ animation: none; fill: {t['faint']}; }}
    }}
  </style>

  <!-- Frame -->
  <rect x="0.5" y="0.5" width="879" height="{total_h - 1}" rx="4" fill="{t['bg']}" stroke="{t['line']}" stroke-width="1"/>

  <!-- Top chrome bar -->
  <path d="M4.5 0.5 H875.5 A4 4 0 0 1 879.5 4.5 V30.5 H0.5 V4.5 A4 4 0 0 1 4.5 0.5 Z" fill="{t['void']}"/>
  <line x1="0.5" y1="30.5" x2="879.5" y2="30.5" stroke="{t['line']}" stroke-width="1"/>
  <text x="20" y="19" class="chrome">
    <tspan fill="{t['violet']}">//</tspan><tspan fill="{t['ink']}"> ARCHITECTURES</tspan>
  </text>
  <text x="860" y="19" text-anchor="end" class="chrome" fill="{t['faint']}">4 SHIPPED SYSTEMS  ·  DATAFLOW TOPOLOGIES</text>

  <!-- 2x2 internal hairlines -->
  <line x1="440.5" y1="31" x2="440.5" y2="{total_h - 1}" stroke="{t['line']}" stroke-width="1"/>
  <line x1="0.5" y1="{top_h + cell_h + 0.5}" x2="879.5" y2="{top_h + cell_h + 0.5}" stroke="{t['line']}" stroke-width="1"/>

{chr(10).join(quad_svg)}
</svg>
"""


# ---------------------------------------------------------------------------
# Bespoke dual-theme Visitors pill SVG (reads live komarev.com count)
# ---------------------------------------------------------------------------

def fetch_komarev_count(login: str, fallback: int | None = None) -> int:
    """Fetch current profile view count from komarev.com, falling back safely."""
    url = f"https://komarev.com/ghpvc/?username={login}&style=flat-square"
    req = urllib.request.Request(url, headers={"User-Agent": "MarioFengW-Profile-SVG-Generator"})
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            svg = resp.read().decode("utf-8", errors="replace")
        # komarev SVG contains <text ...>907</text> (repeated twice for shadow/fg)
        nums = re.findall(r">(\d[\d,]*)</text>", svg)
        if nums:
            # Subtract 1 for this script's own fetch so daily runs don't inflate views
            val = int(nums[-1].replace(",", ""))
            return max(1, val - 1)
    except Exception:
        pass
    if fallback is not None:
        return fallback
    # Try reading existing rendered count from assets/visitors-dark.svg
    existing = ASSETS_DIR / "visitors-dark.svg"
    if existing.exists():
        m = re.search(r'class="vnum"[^>]*>([\d,]+)</text>', existing.read_text(encoding="utf-8"))
        if m:
            return int(m.group(1).replace(",", ""))
    return 0


def render_visitors_svg(theme_name: str, count: int) -> str:
    t = THEMES[theme_name]
    count_str = f"{count:,}" if count > 0 else "—"
    left_w = 104
    right_w = max(56, len(count_str) * 8 + 26)
    total_w = left_w + right_w
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{total_w}" height="28" viewBox="0 0 {total_w} 28" role="img" aria-label="Profile visitors: {escape(count_str)}">
  <title>Profile visitors: {escape(count_str)}</title>
  <style>
    .vlbl {{ font-family: {MONO_STACK}; font-size: 10px; font-weight: 600; letter-spacing: 0.08em; }}
    .vnum {{ font-family: {MONO_STACK}; font-size: 11.5px; font-weight: 700; font-variant-numeric: tabular-nums; }}
  </style>
  <rect x="0.5" y="0.5" width="{total_w - 1}" height="27" rx="3" fill="{t['bg']}" stroke="{t['line']}" stroke-width="1"/>
  <path d="M3.5 0.5 H{left_w}.5 V27.5 H3.5 A3 3 0 0 1 0.5 24.5 V3.5 A3 3 0 0 1 3.5 0.5 Z" fill="{t['void']}"/>
  <line x1="{left_w}.5" y1="0.5" x2="{left_w}.5" y2="27.5" stroke="{t['line']}" stroke-width="1"/>
  <text x="14" y="17.5" class="vlbl"><tspan fill="{t['accent']}">//</tspan><tspan fill="{t['faint']}"> VISITORS</tspan></text>
  <text x="{left_w + right_w * 0.5:.1f}" y="18" text-anchor="middle" class="vnum" fill="{t['core']}">{escape(count_str)}</text>
</svg>
"""


# ---------------------------------------------------------------------------
# GitHub GraphQL stats + Open-Meteo Guadalajara sky + Enhanced Telemetry SVG
# ---------------------------------------------------------------------------

GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    login
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      totalCount
    }
    contributionsCollection {
      totalCommitContributions
      totalPullRequestContributions
      totalIssueContributions
      restrictedContributionsCount
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            contributionCount
            date
            weekday
          }
        }
      }
    }
  }
}
""".strip()

WMO_CONDITIONS = {
    0: "clear",
    1: "mostly clear",
    2: "partly cloudy",
    3: "overcast",
    45: "mist",
    48: "fog",
    51: "drizzle",
    53: "drizzle",
    55: "drizzle",
    61: "light rain",
    63: "rain",
    65: "heavy rain",
    80: "showers",
    81: "showers",
    82: "heavy showers",
    95: "storm",
}


def fetch_guadalajara_weather() -> str | None:
    """Fetch live Guadalajara sky condition from Open-Meteo (same endpoint as portfolio & vault)."""
    url = (
        "https://api.open-meteo.com/v1/forecast"
        "?latitude=20.6597&longitude=-103.3496"
        "&current=temperature_2m,weather_code&timezone=America%2FMexico_City"
    )
    req = urllib.request.Request(url, headers={"User-Agent": "MarioFengW-Profile-SVG-Generator"})
    try:
        with urllib.request.urlopen(req, timeout=6) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        cur = data.get("current") or {}
        temp = cur.get("temperature_2m")
        code = int(cur.get("weather_code", -1))
        if temp is None:
            return None
        cond = WMO_CONDITIONS.get(code, "cloudy" if code > 0 else "clear")
        return f"GDL {round(float(temp))}°C {cond}"
    except Exception:
        return None


def fetch_github_stats(login: str, token: str) -> dict:
    payload = json.dumps({"query": GRAPHQL_QUERY, "variables": {"login": login}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "MarioFengW-Profile-SVG-Generator",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"GitHub GraphQL HTTP {exc.code}: {body}") from exc
    if "errors" in data:
        raise RuntimeError(f"GitHub GraphQL errors: {data['errors']}")
    return data


def summarize_stats(raw: dict, weather_label: str | None = None) -> dict:
    user = raw["data"]["user"]
    cc = user["contributionsCollection"]
    cal = cc["contributionCalendar"]
    weeks = cal["weeks"]
    if len(weeks) > 52:
        weeks = weeks[-52:]

    all_days = [d for w in weeks for d in w["contributionDays"]]
    active_days = sum(1 for d in all_days if d["contributionCount"] > 0)

    # Day-of-week totals (0=Sun..6=Sat) & monthly totals
    dow_totals = [0] * 7
    month_totals: dict[str, int] = {}
    for d in all_days:
        cnt = int(d["contributionCount"])
        dow_totals[int(d["weekday"])] += cnt
        ym = d["date"][:7]
        month_totals[ym] = month_totals.get(ym, 0) + cnt

    peak_ym, peak_month_cnt = max(month_totals.items(), key=lambda kv: kv[1]) if month_totals else ("-", 0)

    longest = 0
    cur = 0
    for d in all_days:
        if d["contributionCount"] > 0:
            cur += 1
            if cur > longest:
                longest = cur
        else:
            cur = 0

    current_streak = 0
    idx = len(all_days) - 1
    if idx >= 0 and all_days[idx]["contributionCount"] == 0:
        idx -= 1
    while idx >= 0 and all_days[idx]["contributionCount"] > 0:
        current_streak += 1
        idx -= 1

    non_zero = sorted(d["contributionCount"] for d in all_days if d["contributionCount"] > 0)
    if non_zero:
        q1 = non_zero[int(len(non_zero) * 0.35)]
        q2 = non_zero[int(len(non_zero) * 0.70)]
        q3 = non_zero[int(len(non_zero) * 0.90)]
        thresholds = (max(1, q1), max(2, q2), max(4, q3))
    else:
        thresholds = (1, 3, 6)

    return {
        "login": user["login"],
        "public_repos": user["repositories"]["totalCount"],
        "total_contributions": cal["totalContributions"],
        "commits": cc["totalCommitContributions"] + cc.get("restrictedContributionsCount", 0),
        "prs": cc["totalPullRequestContributions"],
        "issues": cc["totalIssueContributions"],
        "restricted": cc.get("restrictedContributionsCount", 0),
        "active_days": active_days,
        "current_streak": current_streak,
        "longest_streak": longest,
        "dow_totals": dow_totals,
        "peak_month": peak_ym,
        "peak_month_cnt": peak_month_cnt,
        "thresholds": thresholds,
        "weeks": weeks,
        "weather": weather_label,
        "synced_date": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"),
    }


def _level_for(count: int, thresholds: tuple[int, int, int]) -> int:
    if count <= 0:
        return 0
    t1, t2, t3 = thresholds
    if count <= t1:
        return 1
    if count <= t2:
        return 2
    if count <= t3:
        return 3
    return 4


def render_activity_svg(theme_name: str, stats: dict) -> str:
    t = THEMES[theme_name]
    weeks = stats["weeks"]
    thresholds = stats["thresholds"]

    level_glyphs = [".", ":", "+", "#", "@"]
    level_bg = [t["cell0_bg"], t["cell1_bg"], t["cell2_bg"], t["cell3_bg"], t["cell4_bg"]]
    level_fg = [t["cell0_fg"], t["cell1_fg"], t["cell2_fg"], t["cell3_fg"], t["cell4_fg"]]

    grid_x = 46.0
    grid_y = 128.0
    pitch_x = 15.6
    pitch_y = 15.2
    cell_w = 13.0
    cell_h = 12.8

    month_names = ["", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    month_svg: list[str] = []
    last_month = -1
    last_label_col = -4
    for wi, week in enumerate(weeks):
        if not week["contributionDays"]:
            continue
        first_date = week["contributionDays"][0]["date"]
        m = int(first_date[5:7])
        if m != last_month and (wi - last_label_col) >= 3:
            mx = grid_x + wi * pitch_x
            month_svg.append(f'    <text x="{mx:.1f}" y="119" class="axis" fill="{t["faint"]}">{month_names[m]}</text>')
            last_month = m
            last_label_col = wi
        elif m != last_month:
            last_month = m

    cell_rects: list[str] = []
    cell_glyphs: list[str] = []
    for wi, week in enumerate(weeks):
        cx = grid_x + wi * pitch_x
        for day in week["contributionDays"]:
            wd = int(day["weekday"])
            cy = grid_y + wd * pitch_y
            lvl = _level_for(int(day["contributionCount"]), thresholds)
            cell_rects.append(
                f'    <rect x="{cx:.1f}" y="{cy:.1f}" width="{cell_w}" height="{cell_h}" rx="1.5" class="b{lvl}"/>'
            )
            tx = cx + cell_w * 0.5
            ty = cy + (8.4 if lvl == 0 else 9.8)
            cell_glyphs.append(
                f'    <text x="{tx:.1f}" y="{ty:.1f}" text-anchor="middle" class="cg f{lvl}">{level_glyphs[lvl]}</text>'
            )

    # Legend cells on the heatmap footer row
    legend_svg: list[str] = []
    lx0 = 720.0
    legend_svg.append(f'    <text x="{lx0 - 8:.1f}" y="251" text-anchor="end" class="foot" fill="{t["faint"]}">less</text>')
    for lvl in range(5):
        lx = lx0 + lvl * 18.0
        legend_svg.append(f'    <rect x="{lx:.1f}" y="240.5" width="13" height="12.8" rx="1.5" class="b{lvl}"/>')
        ly = 248.9 if lvl == 0 else 250.3
        legend_svg.append(
            f'    <text x="{lx + 6.5:.1f}" y="{ly:.1f}" text-anchor="middle" class="cg f{lvl}">{level_glyphs[lvl]}</text>'
        )
    legend_svg.append(f'    <text x="{lx0 + 5 * 18.0 + 4:.1f}" y="251" class="foot" fill="{t["faint"]}">more</text>')

    if stats["current_streak"] > 0:
        footer_left = (
            f'<tspan fill="{t["faint"]}">streak: </tspan>'
            f'<tspan fill="{t["ink"]}">{stats["current_streak"]}d</tspan>'
            f'<tspan fill="{t["faint"]}"> current  ·  </tspan>'
            f'<tspan fill="{t["core"]}">{stats["longest_streak"]}d</tspan>'
            f'<tspan fill="{t["faint"]}"> longest  ·  </tspan>'
            f'<tspan fill="{t["dim"]}">{stats["active_days"]} active days</tspan>'
        )
    else:
        footer_left = (
            f'<tspan fill="{t["faint"]}">longest streak: </tspan>'
            f'<tspan fill="{t["core"]}">{stats["longest_streak"]}d</tspan>'
            f'<tspan fill="{t["faint"]}">  ·  </tspan>'
            f'<tspan fill="{t["dim"]}">{stats["active_days"]} active days</tspan>'
            f'<tspan fill="{t["faint"]}">  ·  </tspan>'
            f'<tspan fill="{t["dim"]}">{stats["issues"]} issues</tspan>'
        )

    # Bottom rhythm strip: Day-of-week shipping cadence (Mon..Sun ASCII bars)
    dow_order = [(1, "MON"), (2, "TUE"), (3, "WED"), (4, "THU"), (5, "FRI"), (6, "SAT"), (0, "SUN")]
    dow_totals = stats["dow_totals"]
    dow_sum = max(1, sum(dow_totals))
    dow_max = max(1, max(dow_totals))
    peak_dow_idx = dow_totals.index(dow_max)
    peak_dow_name = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"][peak_dow_idx]

    rhythm_svg: list[str] = []
    bar_width = 7  # 7-char ASCII bar per day
    col_step = 119.5
    rx0 = 24.0
    for i, (wd, lbl) in enumerate(dow_order):
        rx = rx0 + i * col_step
        cnt = dow_totals[wd]
        pct = round((cnt / dow_sum) * 100)
        filled = max(1, round((cnt / dow_max) * bar_width)) if cnt > 0 else 0
        bar_on = "#" * filled
        bar_off = "." * (bar_width - filled)
        is_peak = wd == peak_dow_idx
        bar_col = t["core"] if is_peak else t["accent"]
        lbl_col = t["ink"] if is_peak else t["faint"]
        rhythm_svg.append(
            f'    <text x="{rx:.1f}" y="294" class="rhythm">'
            f'<tspan fill="{lbl_col}">{lbl}</tspan>'
            f'<tspan fill="{t["line_strong"]}"> [</tspan>'
            f'<tspan fill="{bar_col}">{bar_on}</tspan>'
            f'<tspan fill="{t["line_strong"]}">{bar_off}]</tspan>'
            f'<tspan fill="{t["dim"]}"> {pct:2d}%</tspan>'
            f'</text>'
        )

    # Format peak month nicely (e.g. 2026-05 -> May 2026)
    pm = stats["peak_month"]
    if len(pm) == 7 and pm[4] == "-":
        pm_label = f"{month_names[int(pm[5:7])]} {pm[:4]}"
    else:
        pm_label = pm

    chrome_right = f"52 WEEKS  ·  SYNCED {stats['synced_date']}"
    if stats.get("weather"):
        chrome_right = f"{stats['weather'].upper()}  ·  {chrome_right}"

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="880" height="314" viewBox="0 0 880 314" role="img" aria-label="GitHub activity telemetry for {escape(stats['login'])}">
  <title>GitHub Activity Telemetry — {escape(stats['login'])}</title>
  <style>
    .chrome {{ font-family: {MONO_STACK}; font-size: 10.5px; letter-spacing: 0.06em; }}
    .klabel {{ font-family: {MONO_STACK}; font-size: 9.5px; letter-spacing: 0.08em; }}
    .kval {{ font-family: {MONO_STACK}; font-size: 23px; font-weight: 700; font-variant-numeric: tabular-nums; }}
    .axis {{ font-family: {MONO_STACK}; font-size: 9.5px; }}
    .cg {{ font-family: {MONO_STACK}; font-size: 10px; font-weight: 600; }}
    .foot {{ font-family: {MONO_STACK}; font-size: 10.5px; font-variant-numeric: tabular-nums; }}
    .rhythm {{ font-family: {MONO_STACK}; font-size: 9.8px; font-variant-numeric: tabular-nums; }}
    .b0 {{ fill: {level_bg[0]}; }} .f0 {{ fill: {level_fg[0]}; }}
    .b1 {{ fill: {level_bg[1]}; }} .f1 {{ fill: {level_fg[1]}; }}
    .b2 {{ fill: {level_bg[2]}; }} .f2 {{ fill: {level_fg[2]}; }}
    .b3 {{ fill: {level_bg[3]}; }} .f3 {{ fill: {level_fg[3]}; }}
    .b4 {{ fill: {level_bg[4]}; }} .f4 {{ fill: {level_fg[4]}; }}
  </style>

  <!-- Frame -->
  <rect x="0.5" y="0.5" width="879" height="313" rx="4" fill="{t['bg']}" stroke="{t['line']}" stroke-width="1"/>

  <!-- Top chrome bar -->
  <path d="M4.5 0.5 H875.5 A4 4 0 0 1 879.5 4.5 V30.5 H0.5 V4.5 A4 4 0 0 1 4.5 0.5 Z" fill="{t['void']}"/>
  <line x1="0.5" y1="30.5" x2="879.5" y2="30.5" stroke="{t['line']}" stroke-width="1"/>
  <text x="20" y="19" class="chrome">
    <tspan fill="{t['core']}">//</tspan><tspan fill="{t['ink']}"> TELEMETRY</tspan>
  </text>
  <text x="860" y="19" text-anchor="end" class="chrome" fill="{t['faint']}">{escape(chrome_right)}</text>

  <!-- 4-column metric strip -->
  <g>
    <line x1="220.5" y1="31" x2="220.5" y2="96" stroke="{t['line']}" stroke-width="1"/>
    <line x1="440.5" y1="31" x2="440.5" y2="96" stroke="{t['line']}" stroke-width="1"/>
    <line x1="660.5" y1="31" x2="660.5" y2="96" stroke="{t['line']}" stroke-width="1"/>
    <line x1="0.5" y1="96.5" x2="879.5" y2="96.5" stroke="{t['line']}" stroke-width="1"/>

    <text x="24" y="52" class="klabel" fill="{t['faint']}">CONTRIBUTIONS (12M)</text>
    <text x="24" y="81" class="kval" fill="{t['core']}">{stats['total_contributions']:,}</text>

    <text x="244" y="52" class="klabel" fill="{t['faint']}">COMMITS</text>
    <text x="244" y="81" class="kval" fill="{t['ink']}">{stats['commits']:,}</text>

    <text x="464" y="52" class="klabel" fill="{t['faint']}">PULL REQUESTS</text>
    <text x="464" y="81" class="kval" fill="{t['accent']}">{stats['prs']:,}</text>

    <text x="684" y="52" class="klabel" fill="{t['faint']}">PUBLIC REPOS</text>
    <text x="684" y="81" class="kval" fill="{t['moss']}">{stats['public_repos']:,}</text>
  </g>

  <!-- Month axis -->
  <g>
{chr(10).join(month_svg)}
  </g>

  <!-- Weekday axis -->
  <g class="axis" fill="{t['faint']}">
    <text x="24" y="{grid_y + 1 * pitch_y + 9.5:.1f}">M</text>
    <text x="24" y="{grid_y + 3 * pitch_y + 9.5:.1f}">W</text>
    <text x="24" y="{grid_y + 5 * pitch_y + 9.5:.1f}">F</text>
  </g>

  <!-- 52-week ASCII contribution grid -->
  <g>
{chr(10).join(cell_rects)}
  </g>
  <g>
{chr(10).join(cell_glyphs)}
  </g>

  <!-- Streak + legend row -->
  <text x="24" y="251" class="foot">
    {footer_left}
  </text>
  <g>
{chr(10).join(legend_svg)}
  </g>

  <!-- Weekly shipping cadence strip -->
  <line x1="0.5" y1="264.5" x2="879.5" y2="264.5" stroke="{t['line']}" stroke-width="1"/>
  <text x="24" y="279" class="klabel" fill="{t['faint']}">WEEKLY CADENCE</text>
  <text x="856" y="279" text-anchor="end" class="klabel" fill="{t['faint']}">PEAK DAY: <tspan fill="{t['core']}">{peak_dow_name.upper()}</tspan>  ·  PEAK MONTH: <tspan fill="{t['dim']}">{escape(pm_label.upper())} ({stats['peak_month_cnt']})</tspan></text>
  <g>
{chr(10).join(rhythm_svg)}
  </g>
</svg>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate dual-theme SVGs for MarioFengW GitHub profile.")
    parser.add_argument("--login", default="MarioFengW", help="GitHub username")
    parser.add_argument("--input", type=Path, default=None, help="Read GraphQL JSON from local file instead of API")
    parser.add_argument("--activity-only", action="store_true", help="Only regenerate activity-*.svg")
    parser.add_argument("--no-weather", action="store_true", help="Skip Open-Meteo Guadalajara weather fetch")
    parser.add_argument("--visitors", type=int, default=None, help="Override visitor count instead of fetching komarev.com")
    args = parser.parse_args()

    ASSETS_DIR.mkdir(parents=True, exist_ok=True)

    if not args.activity_only:
        pixelta = json.loads(PIXELTA_PATH.read_text(encoding="utf-8"))
        for theme in ("dark", "light"):
            b_out = ASSETS_DIR / f"banner-{theme}.svg"
            b_out.write_text(render_banner_svg(theme, pixelta), encoding="utf-8")
            print(f"Wrote {b_out.relative_to(ROOT)} ({b_out.stat().st_size:,} bytes)")

            s_out = ASSETS_DIR / f"stack-{theme}.svg"
            s_out.write_text(render_stack_svg(theme), encoding="utf-8")
            print(f"Wrote {s_out.relative_to(ROOT)} ({s_out.stat().st_size:,} bytes)")

            ar_out = ASSETS_DIR / f"architectures-{theme}.svg"
            ar_out.write_text(render_architectures_svg(theme), encoding="utf-8")
            print(f"Wrote {ar_out.relative_to(ROOT)} ({ar_out.stat().st_size:,} bytes)")

    if args.input:
        raw = json.loads(args.input.read_text(encoding="utf-8-sig"))
    else:
        token = os.environ.get("METRICS_TOKEN") or os.environ.get("GITHUB_TOKEN")
        if not token:
            print("Error: set GITHUB_TOKEN or METRICS_TOKEN, or pass --input <file.json>", file=sys.stderr)
            sys.exit(1)
        raw = fetch_github_stats(args.login, token)

    weather = None if args.no_weather else fetch_guadalajara_weather()
    stats = summarize_stats(raw, weather_label=weather)
    visitor_count = args.visitors if args.visitors is not None else fetch_komarev_count(args.login)
    for theme in ("dark", "light"):
        a_out = ASSETS_DIR / f"activity-{theme}.svg"
        a_out.write_text(render_activity_svg(theme, stats), encoding="utf-8")
        print(f"Wrote {a_out.relative_to(ROOT)} ({a_out.stat().st_size:,} bytes)")

        v_out = ASSETS_DIR / f"visitors-{theme}.svg"
        v_out.write_text(render_visitors_svg(theme, visitor_count), encoding="utf-8")
        print(f"Wrote {v_out.relative_to(ROOT)} ({v_out.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
