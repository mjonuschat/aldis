"""Write the aldis logo and icon files into an output directory: logo-dark.svg,
logo-light.svg, favicon.svg, social-preview.svg, and -- when `rsvg-convert` is
installed -- apple-touch-icon.png and social-preview.png (1280x640), plus
_preview-dark.png/_preview-light.png renders of the logos on their backgrounds,
for checking only.

The wordmark is Geist at weight 600, outlined from the variable font. The dot of
the i is the lit lamp. The dotted rule under the word is "aldis" in Morse code,
and the tile shows the Aldis lamp from the front, with its shutter slats and
rays, above a Morse "A".

The Geist variable font (SIL Open Font License 1.1) is not vendored. On first
run this script downloads the pinned Fontsource build below, verifies its
SHA-256, and caches it under build/.font-cache/ (gitignored, like all output).
Pass --font to use a local geist-latin-wght-normal.woff2 instead.

Usage: python3 scripts/gen-brand.py [--font path/to/geist-latin-wght-normal.woff2] [out_dir]
out_dir defaults to build/brand. Needs `rsvg-convert` for the PNG files and the
`fonttools` and `brotli` Python packages.
"""

import argparse
import hashlib
import math
import re
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

ROOT = Path(__file__).resolve().parent.parent
FONT_URL = (
    "https://cdn.jsdelivr.net/npm/@fontsource-variable/geist@5.3.0"
    "/files/geist-latin-wght-normal.woff2"
)
FONT_SHA256 = "19f9c92546aa300c312235e3125af1b81394d8db9a4bc4a425cd5b641d2d54e1"
FONT_CACHE = ROOT / "build" / ".font-cache" / "geist-latin-wght-normal.woff2"

LAMP = "#FFB400"
INK = "#10201C"
PAPER = "#F2F4EF"

WORD = "aldis"
SIZE = 120
TRACK = 2
BASE = 121  # baseline of the word, in the lockup's 182 px high box
MORSE_Y = BASE + 26
MORSE = {"a": ".-", "l": ".-..", "d": "-..", "i": "..", "s": "..."}

W, H = 1280, 640
BG, MUTED = "#0C0D0F", "#9B9DA1"
LINES = ["MCU firmware updates", "for Klipper and Kalico printers"]
TAGLINE_SIZE, LINE_HEIGHT = 44, 62


def load(font_path, weight):
    font = instantiateVariableFont(TTFont(font_path), {"wght": weight})
    return font, font.getGlyphSet(), font.getBestCmap(), font["hmtx"], font["head"].unitsPerEm


def num(v):
    return f"{v:.1f}".rstrip("0").rstrip(".")


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def ensure_font(explicit):
    """Return the Geist woff2 to outline from, downloading the pinned build once."""
    if explicit is not None:
        if not explicit.is_file():
            sys.exit(f"font not found: {explicit}")
        return explicit
    if FONT_CACHE.is_file() and sha256(FONT_CACHE) == FONT_SHA256:
        return FONT_CACHE
    FONT_CACHE.parent.mkdir(parents=True, exist_ok=True)
    print(f"downloading Geist variable font from {FONT_URL}")
    with urllib.request.urlopen(FONT_URL, timeout=30) as response:
        data = response.read()
    digest = hashlib.sha256(data).hexdigest()
    if digest != FONT_SHA256:
        sys.exit(f"font checksum mismatch: expected {FONT_SHA256}, got {digest}")
    FONT_CACHE.write_bytes(data)
    return FONT_CACHE


def i_dot(gs, cmap):
    """Centre and radius of the dot in Geist's i, in font units, taken from its second contour."""
    rec = DecomposingRecordingPen(gs)
    gs[cmap[ord("i")]].draw(rec)
    contours, cur = [], []
    for op, args in rec.value:
        cur.extend(args)
        if op in ("closePath", "endPath"):
            contours.append(cur)
            cur = []
    dot = max(contours, key=lambda pts: min(p[1] for p in pts))
    xs, ys = [p[0] for p in dot], [p[1] for p in dot]
    return (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, (max(xs) - min(xs)) / 2


def build_word(state, ink, outline):
    _, gs, cmap, hmtx, upm = state
    size_scale = SIZE / upm
    dot_x, dot_y, dot_r = i_dot(gs, cmap)
    cur, parts, dot = 0.0, [], None
    for ch in WORD:
        name = cmap[0x131] if ch == "i" else cmap[ord(ch)]  # dotless i: the lamp is the dot
        adv = hmtx[name][0]
        pen = SVGPathPen(gs, ntos=num)
        gs[name].draw(pen)
        parts.append(
            f'    <path transform="translate({cur:.1f} {BASE}) '
            f'scale({size_scale:.4f} {-size_scale:.4f})" fill="{ink}" d="{pen.getCommands()}"/>'
        )
        if ch == "i":
            dot = (cur + dot_x * size_scale, BASE - dot_y * size_scale, dot_r * size_scale * 1.12)
        cur += adv * size_scale + TRACK
    end = cur - TRACK
    cx, cy, r = dot
    # Geist's own dot size, lifted a little, with four short flash arcs spaced evenly around it,
    # like the tile's rays. The arcs stay clear of the stem below.
    cy -= 1.4
    radius = r * 1.75

    def pt(deg):
        a = math.radians(deg)
        return f"{cx + radius * math.cos(a):.1f} {cy - radius * math.sin(a):.1f}"

    arcs = "".join(
        f'<path d="M{pt(c - 14)} A{radius:.1f} {radius:.1f} 0 0 0 {pt(c + 14)}"/>'
        for c in (45, 135, 225, 315)
    )
    lamp = f"""    <g fill="none" stroke="{LAMP}" stroke-width="3" stroke-linecap="round">{arcs}</g>
    <circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="{LAMP}" stroke="{outline}" stroke-width="3.5"/>"""
    return parts, lamp, end


def morse_rule(ink, width, y):
    """'aldis' in Morse code, spread over `width`. Dots are 1 unit, dashes 3, gaps 1 and 3."""
    slots = []
    for li, ch in enumerate(WORD):
        if li:
            slots.append(("gap", 3))
        for ei, sym in enumerate(MORSE[ch]):
            if ei:
                slots.append(("gap", 1))
            slots.append(("dot", 1) if sym == "." else ("dash", 3))
    units = sum(n for _, n in slots)
    u = width / units
    r = 2.5
    x, out = 0.0, []
    for kind, n in slots:
        if kind == "dot":
            out.append(f'<circle cx="{x + u / 2:.1f}" cy="{y}" r="{r}" stroke="none"/>')
        elif kind == "dash":
            out.append(f'<line x1="{x + r:.1f}" y1="{y}" x2="{x + n * u - r:.1f}" y2="{y}"/>')
        x += n * u
    return (
        f'    <g fill="{ink}" stroke="{ink}" stroke-width="{2 * r}" '
        f'stroke-linecap="round" opacity="0.4">\n      ' + "\n      ".join(out) + "\n    </g>"
    )


def mark(outline, outline_width):
    """The lamp tile, in a 160 x 160 box centred on the origin."""
    cy, r = -14, 32
    slats = []
    for dy in (-14, 0, 14):
        half = (r**2 - dy**2) ** 0.5
        slats.append(
            f'<line x1="{-half:.1f}" y1="{cy + dy}" x2="{half:.1f}" y2="{cy + dy}" '
            f'stroke="{INK}" stroke-width="8"/>'
        )
    rays = []
    for side in (-1, 1):
        for ang in (-28, 0, 28):
            a = math.radians(ang)
            r0, r1 = 50, 62
            x0, y0 = side * r0 * math.cos(a), cy + r0 * math.sin(a)
            x1, y1 = side * r1 * math.cos(a), cy + r1 * math.sin(a)
            rays.append(f'<line x1="{x0:.1f}" y1="{y0:.1f}" x2="{x1:.1f}" y2="{y1:.1f}"/>')
    rays = f'<g stroke="{INK}" stroke-width="6" stroke-linecap="round">{"".join(rays)}</g>'
    return f"""  <g transform="scale(0.909091) translate(91 100)">
    <rect x="-80" y="-80" width="160" height="160" rx="38" fill="{LAMP}" stroke="{outline}" stroke-width="{outline_width}"/>
    <circle cx="0" cy="{cy}" r="{r}" fill="{PAPER}" stroke="{INK}" stroke-width="8"/>
    {"".join(slats)}
    {rays}
    <circle cx="-19" cy="52" r="3.5" fill="{INK}"/>
    <line x1="-5.5" y1="52" x2="18.5" y2="52" stroke="{INK}" stroke-width="7" stroke-linecap="round"/>
  </g>"""


def lockup(state, ink, outline, outline_width):
    parts, lamp, end = build_word(state, ink, outline)
    width = round(202 + end + 18)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} 182" width="{width}" height="182" role="img" aria-label="aldis">
{mark(outline, outline_width)}
  <g transform="translate(202 0)">
{morse_rule(ink, end, MORSE_Y)}
{chr(10).join(parts)}
{lamp}
  </g>
</svg>
"""


def favicon():
    # The icon is a square tile with the lamp above the Morse A. At 24 px and below the Morse is
    # a smudge, so a media query on the image size drops it and centres a larger lamp (browsers
    # that ignore it keep the Morse).
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="64" height="64">
  <style>
    @media (max-width: 24px) {{
      .morse {{ display: none; }}
      .lamp {{ transform-origin: 32px 26px; transform: translateY(6px) scale(1.12); }}
    }}
  </style>
  <rect width="64" height="64" rx="15" fill="{LAMP}"/>
  <g class="lamp">
    <circle cx="32" cy="26" r="14" fill="{PAPER}" stroke="{INK}" stroke-width="3.5"/>
    <line x1="21.5" y1="20.5" x2="42.5" y2="20.5" stroke="{INK}" stroke-width="3"/>
    <line x1="18.5" y1="26" x2="45.5" y2="26" stroke="{INK}" stroke-width="3"/>
    <line x1="21.5" y1="31.5" x2="42.5" y2="31.5" stroke="{INK}" stroke-width="3"/>
  </g>
  <g class="morse">
    <circle cx="25" cy="48" r="2" fill="{INK}"/>
    <line x1="31" y1="48" x2="40" y2="48" stroke="{INK}" stroke-width="4" stroke-linecap="round"/>
  </g>
</svg>
"""


def apple_touch():
    # iOS rounds the corners itself and fills transparency with black, so the icon is an opaque
    # full-bleed square.
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 180 180" width="180" height="180">
  <rect width="180" height="180" fill="{LAMP}"/>
  <circle cx="90" cy="74" r="40" fill="{PAPER}" stroke="{INK}" stroke-width="10"/>
  <line x1="60" y1="58" x2="120" y2="58" stroke="{INK}" stroke-width="9"/>
  <line x1="52" y1="74" x2="128" y2="74" stroke="{INK}" stroke-width="9"/>
  <line x1="60" y1="90" x2="120" y2="90" stroke="{INK}" stroke-width="9"/>
  <circle cx="68" cy="141" r="5" fill="{INK}"/>
  <line x1="86" y1="141" x2="116" y2="141" stroke="{INK}" stroke-width="10" stroke-linecap="round"/>
</svg>
"""


def outline_text(state, text, y):
    _, gs, cmap, hmtx, upm = state
    ts = TAGLINE_SIZE / upm
    advances = [hmtx[cmap[ord(c)]][0] * ts for c in text]
    x = (W - sum(advances)) / 2
    parts = []
    for c, adv in zip(text, advances, strict=True):
        pen = SVGPathPen(gs, ntos=num)
        gs[cmap[ord(c)]].draw(pen)
        d = pen.getCommands()
        if d:
            parts.append(
                f'<path transform="translate({x:.1f} {y}) scale({ts:.5f} {-ts:.5f})" d="{d}"/>'
            )
        x += adv
    return "".join(parts)


def social_preview(state400, dark):
    logo_w, logo_h = map(float, re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', dark).groups())
    inner = dark[dark.index(">") + 1 : dark.rindex("</svg>")]
    k = 270 / logo_h
    lx, ly = (W - logo_w * k) / 2, 105
    base1 = ly + logo_h * k + 85
    taglines = outline_text(state400, LINES[0], round(base1)) + outline_text(
        state400, LINES[1], round(base1 + LINE_HEIGHT)
    )
    return (
        f"""<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">
  <rect width="{W}" height="{H}" fill="{BG}"/>
  <g transform="translate({lx:.1f} {ly}) scale({k:.4f})">{inner}</g>
  <g fill="{MUTED}">{taglines}</g>
</svg>
""",
        logo_w,
        logo_h,
    )


def main():
    parser = argparse.ArgumentParser(description="Generate the aldis brand assets.")
    parser.add_argument(
        "--font",
        type=Path,
        help="local geist-latin-wght-normal.woff2 (default: download the pinned Fontsource build)",
    )
    parser.add_argument(
        "out_dir",
        nargs="?",
        type=Path,
        default=ROOT / "build" / "brand",
        help="output directory (default: build/brand)",
    )
    args = parser.parse_args()
    out = args.out_dir
    out.mkdir(parents=True, exist_ok=True)
    font = ensure_font(args.font)

    state600 = load(font, 600)
    dark = lockup(state600, PAPER, PAPER, 8)
    light = lockup(state600, INK, INK, 6)
    (out / "logo-dark.svg").write_text(dark)
    (out / "logo-light.svg").write_text(light)
    (out / "favicon.svg").write_text(favicon())

    social, logo_w, logo_h = social_preview(load(font, 400), dark)
    (out / "social-preview.svg").write_text(social)

    if shutil.which("rsvg-convert"):
        subprocess.run(
            ["rsvg-convert", "-w", str(W), "-h", str(H), "-o", str(out / "social-preview.png")],
            input=social.encode(),
            check=True,
        )
        subprocess.run(
            ["rsvg-convert", "-w", "180", "-h", "180", "-o", str(out / "apple-touch-icon.png")],
            input=apple_touch().encode(),
            check=True,
        )
        for name, bg, svg in (("dark", BG, dark), ("light", "#FFFFFF", light)):
            subprocess.run(
                ["rsvg-convert", "-z", "2", "-b", bg, "-o", str(out / f"_preview-{name}.png")],
                input=svg.encode(),
                check=True,
            )
    else:
        print("rsvg-convert not found: PNG files were not written")
    print("ok", logo_w, logo_h, "->", out)


if __name__ == "__main__":
    main()
