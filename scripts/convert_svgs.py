"""
Phase 2: convert_svgs.py — extract every <svg> from the HTML and rasterize
to PNG via cairosvg.

Why this isn't trivial:
- BeautifulSoup lowercases SVG attributes (viewBox → viewbox), breaking cairosvg
  parsing. We re-uppercase viewBox and preserveAspectRatio.
- cairosvg uses cairo's text shaping which, when font-family is unset, picks
  the system default font with no CJK glyphs → 豆腐 (tofu) for Japanese.
  We inject font-family="Noto Sans CJK JP" on every <text>/<tspan>.
- Some SVGs use glyphs that Noto Sans CJK JP doesn't have (e.g. ⋮ U+22EE,
  ✕ U+2715). cairosvg shows these as missing-glyph icons. We detect any
  non-CJK character via fontTools cmap inspection and substitute a CJK-friendly
  alternative (⋮→︙, ✕→×). Both are visually equivalent.

CLI:
    python convert_svgs.py --html input.html --out-dir svg_png/
"""
import argparse, re
from pathlib import Path
from bs4 import BeautifulSoup
from fontTools.ttLib import TTCollection, TTFont
import cairosvg

# Glyphs missing from Noto Sans CJK JP that have visually-equivalent CJK alternatives.
# Add new entries here if PNGs show missing-glyph icons after conversion.
CHAR_REPLACEMENTS = {
    '⋮': '︙',   # U+22EE → U+FE19 Vertical Ellipsis
    '✕': '×',   # U+2715 → U+00D7 Multiplication Sign
}

CJK_FONT_PATH = '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc'
CJK_FONT_INDEX = 3  # JP within the TTC

def load_cjk_cmap():
    """Return set of codepoints supported by Noto Sans CJK JP. Empty if font missing."""
    p = Path(CJK_FONT_PATH)
    if not p.exists():
        # Try DejaVu Sans as last resort
        return set()
    try:
        tc = TTCollection(str(p))
        return set(tc.fonts[CJK_FONT_INDEX]['cmap'].getBestCmap().keys())
    except Exception:
        return set()

def detect_unsupported(text, cjk_cmap):
    """Return any non-CJK characters in `text` that aren't in the cmap and not in CHAR_REPLACEMENTS."""
    issues = set()
    for c in text:
        if c.isascii(): continue
        if ord(c) in cjk_cmap: continue
        if c in CHAR_REPLACEMENTS: continue
        issues.add(c)
    return issues

def main():
    ap = argparse.ArgumentParser(description='Extract & rasterize SVGs from HTML')
    ap.add_argument('--html', required=True)
    ap.add_argument('--out-dir', required=True)
    ap.add_argument('--width', type=int, default=1600,
                    help='Output PNG width in px (default 1600 for high-DPI)')
    args = ap.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    cjk_cmap = load_cjk_cmap()
    if not cjk_cmap:
        print('  WARN: Noto Sans CJK JP not found — CJK glyphs may render as tofu')

    html = Path(args.html).read_text()
    soup = BeautifulSoup(html, 'html.parser')
    slides = soup.find_all('div', class_='slide')

    converted = 0
    replaced_total = 0
    unsupported_warnings = set()

    for si, slide in enumerate(slides, 1):
        diagrams = slide.find_all('div', class_='diagram')
        for di, diag in enumerate(diagrams, 1):
            svg = diag.find('svg')
            if svg is None:
                continue

            # 1. Per-glyph substitution + font-family injection on text/tspan
            for t in svg.find_all(['text', 'tspan']):
                t['font-family'] = 'Noto Sans CJK JP'
                for child in t.find_all(string=True):
                    s = str(child)
                    new_s = s
                    for old, new in CHAR_REPLACEMENTS.items():
                        if old in new_s:
                            new_s = new_s.replace(old, new)
                            replaced_total += s.count(old)
                    if new_s != s:
                        child.replace_with(new_s)
                    # Detect any other unsupported glyphs (warn only)
                    issues = detect_unsupported(new_s, cjk_cmap)
                    unsupported_warnings.update(issues)

            svg['font-family'] = 'Noto Sans CJK JP'

            # 2. Re-uppercase camelCase attrs that BeautifulSoup lowercased
            svg_str = str(svg)
            svg_str = re.sub(r'\bviewbox=', 'viewBox=', svg_str)
            svg_str = re.sub(r'\bpreserveaspectratio=', 'preserveAspectRatio=', svg_str)

            # 3. Ensure svg namespace (only if missing)
            if 'xmlns=' not in svg_str[:200]:
                svg_str = svg_str.replace('<svg', '<svg xmlns="http://www.w3.org/2000/svg"', 1)

            out_file = out_dir / f'slide{si:02d}_d{di}.png'
            try:
                cairosvg.svg2png(
                    bytestring=svg_str.encode('utf-8'),
                    write_to=str(out_file),
                    output_width=args.width,
                )
                converted += 1
            except Exception as e:
                print(f'  ERR slide{si} diagram{di}: {e}')

    print(f'  Converted {converted} SVG(s) → PNG')
    if replaced_total:
        print(f'  Replaced {replaced_total} unsupported glyph(s) with CJK alternatives')
    if unsupported_warnings:
        names = ', '.join(f'{c!r} (U+{ord(c):04X})' for c in sorted(unsupported_warnings))
        print(f'  WARN: still-unsupported glyphs detected (may render as ✕ icon): {names}')
        print('  Add entries to CHAR_REPLACEMENTS in convert_svgs.py to fix.')

if __name__ == '__main__':
    main()
