"""
structured-html-to-pptx: end-to-end pipeline.

Usage:
    python pipeline.py input.html [-o output.pptx] [--keep-intermediate]

Phases:
    1. measure.py     — Playwright extracts every element's bbox + style + runs
    2. convert_svgs   — SVG → PNG via cairosvg with CJK glyph fallback
    3. build.py       — measurements.json → .pptx via python-pptx

Intermediate artifacts go to ./_pptx_build/ next to the input HTML
(measurements.json, svg_png/*.png). Pass --keep-intermediate to retain them
for debugging; otherwise they're cleaned up after a successful run.
"""
import argparse, sys, subprocess, shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent

REQUIRED_PACKAGES = [
    ('playwright', 'playwright'),
    ('pptx', 'python-pptx'),
    ('cairosvg', 'cairosvg'),
    ('bs4', 'beautifulsoup4'),
    ('PIL', 'pillow'),
    ('lxml', 'lxml'),
    ('fontTools', 'fonttools'),
]

def check_deps():
    """Verify every Python dependency is importable. Print install hints if not."""
    missing = []
    for mod, pkg in REQUIRED_PACKAGES:
        try:
            __import__(mod)
        except ImportError:
            missing.append(pkg)
    if missing:
        print('Missing dependencies. Install with:')
        print(f'  pip install --break-system-packages {" ".join(missing)}')
        if 'playwright' in missing:
            print('  python -m playwright install chromium')
        return False
    # playwright browser
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            try:
                p.chromium.launch().close()
            except Exception:
                print('Playwright Chromium not installed. Run:')
                print('  python -m playwright install chromium')
                return False
    except Exception as e:
        print(f'Playwright check failed: {e}')
        return False
    return True

def run_phase(name, cmd):
    print(f'\n>>> {name}')
    r = subprocess.run(cmd, capture_output=False)
    if r.returncode != 0:
        print(f'!!! {name} failed (exit {r.returncode})')
        sys.exit(r.returncode)

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('html', help='Input HTML file')
    ap.add_argument('-o', '--output', default=None, help='Output .pptx path (default: <input>.pptx)')
    ap.add_argument('--keep-intermediate', action='store_true', help='Keep _pptx_build/ after run')
    ap.add_argument('--skip-deps-check', action='store_true', help='Skip dependency check')
    args = ap.parse_args()

    html_path = Path(args.html).resolve()
    if not html_path.exists():
        print(f'Input HTML not found: {html_path}')
        sys.exit(1)

    out_path = Path(args.output).resolve() if args.output else html_path.with_suffix('.pptx')

    if not args.skip_deps_check:
        if not check_deps():
            sys.exit(2)

    # build dir next to input HTML
    build_dir = html_path.parent / '_pptx_build'
    build_dir.mkdir(parents=True, exist_ok=True)
    measurements = build_dir / 'measurements.json'
    svg_dir = build_dir / 'svg_png'
    svg_dir.mkdir(parents=True, exist_ok=True)

    # Phase 1: measure
    run_phase('Phase 1: measure (Playwright)', [
        sys.executable, str(HERE / 'measure.py'),
        '--html', str(html_path),
        '--out', str(measurements),
    ])

    # Phase 2: SVG → PNG
    run_phase('Phase 2: convert SVGs', [
        sys.executable, str(HERE / 'convert_svgs.py'),
        '--html', str(html_path),
        '--out-dir', str(svg_dir),
    ])

    # Phase 3: build pptx
    run_phase('Phase 3: build PPTX', [
        sys.executable, str(HERE / 'build.py'),
        '--measurements', str(measurements),
        '--svg-dir', str(svg_dir),
        '--out', str(out_path),
    ])

    print(f'\n✓ Output: {out_path}')

    if not args.keep_intermediate:
        shutil.rmtree(build_dir, ignore_errors=True)
        print(f'  (cleaned up {build_dir})')
    else:
        print(f'  Intermediate: {build_dir}')

if __name__ == '__main__':
    main()
