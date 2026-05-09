# Troubleshooting — diagnostic table

When the .pptx doesn't render correctly in PowerPoint, find the symptom below.
Every issue listed here was a real bug encountered during development; each fix
is non-obvious and will probably regress if you "simplify" the code without
understanding why.

## 1. Tables show no cell borders in PowerPoint (but borders are visible in LibreOffice)

**Symptom:** PPT opens fine, table data is there, but the row separators and the
thick blue underline beneath the header row are completely absent. LibreOffice
shows them just fine. PowerPoint shows nothing.

**Cause:** OOXML schema violation in `<a:tcPr>` (table cell properties). The
official schema requires children in this order:

```
lnL → lnR → lnT → lnB → lnTlToBr → lnBlToTr → cell3D → fill → headers
```

If you call `cell.fill.solid()` in python-pptx, it appends `<a:solidFill>` to
`tcPr`. If you THEN add borders via `set_cell_border()`, the line elements get
appended AFTER `solidFill` — schema violation. PowerPoint silently ignores the
borders. LibreOffice tolerates the disorder.

**Fix:** After every cell modification, call `reorder_tcPr(cell)` to reorder
the children into schema order. Look at `build.py::reorder_tcPr()`.

**Verification:** unzip the .pptx, open `ppt/slides/slideN.xml`, find an
`<a:tcPr>`, list its children. Order should be `lnL, lnR, lnT, lnB, ..., solidFill`.

## 2. SVG diagrams show ✕-in-square (missing-glyph icon)

**Symptom:** A diagram has a small box with an X through it where some symbol
or text used to be.

**Cause:** A character not in Noto Sans CJK JP. Common offenders:
- `⋮` (U+22EE Vertical Ellipsis) — sometimes used as a "more of the same structure" indicator
- `✕` (U+2715 Heavy Multiplication X) — sometimes used as an error indicator

cairosvg uses the system Noto Sans CJK JP for Japanese text and falls back to
the missing-glyph icon for unmapped codepoints. The font-family stack
(`"Noto Sans CJK JP", "DejaVu Sans"`) does NOT work — cairosvg picks one font
and stays there.

**Fix:** Pre-substitute the offending character with a CJK-friendly equivalent:
- `⋮ → ︙` (U+FE19 Presentation Form for Vertical Vertical Ellipsis) — visually identical
- `✕ → ×` (U+00D7 Multiplication Sign) — visually identical

The substitution table is in `convert_svgs.py::CHAR_REPLACEMENTS`. Add new
entries as new characters are discovered.

**Detection:** `convert_svgs.py` uses fontTools to read the CJK cmap and warns
about any non-CJK characters that aren't in the replacement table:

```
WARN: still-unsupported glyphs detected (may render as ✕ icon): '⊕' (U+2295)
Add entries to CHAR_REPLACEMENTS in convert_svgs.py to fix.
```

## 3. 5/12 (date-tag-512) pills appear at wrong positions, disconnected from text

**Symptom:** Pills like "5/12 確定" are visible as styled labels, but they're
floating a few characters away from where they should be in the surrounding
text. Especially bad inside table cells.

**Cause:** Earlier versions tried to render pills as separate rounded-rectangle
shapes positioned at their measured HTML bbox. This works for plain HTML but
breaks the moment the surrounding text wraps differently in PPT than in the
browser (which it almost always does). The pill stays at HTML coords; the text
flows to PPT coords; they no longer align.

**Fix:** Capture pills as **inline runs** in the parent text element with
`isPill=true`. The builder renders them as text runs with red bold + Inter font
+ light pink highlight via `<a:highlight val="FEE2E2"/>` XML. The pill is now
part of the text flow, so it can never disconnect.

Visual: instead of a sharp rounded-rectangle pill, you get red bold text on a
light-pink background with surrounding spaces. Looks similar enough; the user
explicitly approved this trade-off.

**Implementation:** see `measure.py::extractRuns()` and `build.py::add_text_block()`
where `r.get('isPill')` is checked.

## 4. Header layout shifts on certain slides (priority box at y=15 instead of y=22)

**Symptom:** Most slides have the【高】/【必須】box at the same Y, but a few
slides (those with `compact-heavy` or `compact-extreme` modifier classes) have
the box positioned higher, breaking visual alignment.

**Cause:** Some HTML decks use `compact-light/medium/heavy/extreme` modifier
classes to reduce padding on dense slides. Specifically `.compact-heavy
.page-header` sets `padding: 16px 40px 10px;` (down from 22px). This
compresses the priority box's measured Y-position.

**Fix:** In the builder's `normalize_page_header(elements)` function, override
the measured y for: item-id, priority, priority-border, action-title, lead-in,
page-header-bottom. Force them to the standard positions regardless of what
Playwright measured.

## 5. Table contents seem to render in two unrelated chunks vertically separated

**Symptom:** A table cell with complex content (text + 5/12 pill + nested table
+ list) shows the text near the top and the rest scattered down with empty
space in between. Things don't line up with the cell rows.

**Cause:** Outer table renders the cell with all the text contents stuffed in
(via innerHTML extraction), but the inner table is positioned by absolute
coordinates and ends up in a different position. Z-order issue too: outer
table's white cell fill draws over the inner table.

**Fix:** Detect cells with block children (`<div>`, `<table>`, `<ul>`, etc.)
during measurement. For these "complex cells":

1. Mark the outer cell with `hasBlockChildren=true`. The builder will leave
   it empty (no text in cell.text_frame).
2. For each block child, capture it as a separate slide-element at its
   measured bbox: text overlay, banner shape, or nested table.
3. In z-order, draw outer-table FIRST, then banner shapes, then inner-tables,
   then text overlays. Inner content sits on top of empty outer cell.

See `measure.py::captureBlockOverlay()` and the build's drawing-order phases 3-7.

## 6. Inline pills inside table cells: cell text shows as plain text without highlight

**Symptom:** In info-table cells, a "5/12 更新" inline pill renders as just
plain text (no red bold, no highlight). Outside tables it works fine.

**Cause:** When extracting cell content into native PPT table cell.text_frame,
the run-rendering code path is different from the standalone textbox path. If
the table cell formatter doesn't propagate `isPill` and apply
`set_run_highlight()`, the run loses its styling.

**Fix:** `_format_cell()` in `build.py` has its own pill handling matching
`add_text_block()`. Both paths must always check `r.get('isPill')` and apply
highlight. If you refactor the run-rendering, keep both call sites in sync.

## 7. Text appears slightly higher or lower than expected (~3-5px off)

**Symptom:** A textbox text starts a couple pixels above or below where the
HTML had it.

**Cause:** PPT textboxes have default insets:
```
lIns=91440, rIns=91440, tIns=45720, bIns=45720  (in EMU, ≈ 0.05-0.1")
```

If you set `tf.margin_top = 0` etc. in python-pptx, it sets these to 0.
Forgetting this leaves text floating below the box top.

**Fix:** Always set all four margins to 0 immediately after creating any
textbox:

```python
tf.margin_left = 0
tf.margin_right = 0
tf.margin_top = 0
tf.margin_bottom = 0
tf.auto_size = MSO_AUTO_SIZE.NONE
tf.vertical_anchor = MSO_ANCHOR.TOP  # MIDDLE for priority, takeaway label/text
```

## 8. Spurious blank line at top of textbox pushes all content down

**Symptom:** The first paragraph of a textbox starts ~30px below where it
should. Subsequent paragraphs are correctly spaced relative to each other.

**Cause:** HTML inline whitespace (newlines + indentation in source) appears
as a leading text run with content like `'\n   '` after BeautifulSoup parses
the file. CSS `white-space: normal` collapses this to a single space at render
time, but the JS extractor in `measure.py` was naive and emitted it as a
literal newline → empty paragraph.

**Fix:** In `extractRuns()` JS, normalize runs:

```javascript
const t = node.nodeValue.replace(/\s+/g, ' ');
```

Also strip leading/trailing whitespace-only runs after extraction:

```javascript
while (runs.length && !runs[0].text.trim() && runs[0].text !== '\n') runs.shift();
while (runs.length && !runs[runs.length-1].text.trim() && runs[runs.length-1].text !== '\n') runs.pop();
```

## 9. Inner-table inside outer-table cell completely invisible

**Symptom:** A nested table (e.g. a 4-row × 3-col matrix inside an outer-table
cell) doesn't show up at all. Just empty space where it should be.

**Cause:** Z-order. Outer table is drawn AFTER inner-table because of the
order they're pushed to the elements array during measurement (block children
get captured before the outer table is finalized). When outer table renders,
its white cell fill covers the inner table.

**Fix:** Explicit z-order phases in the builder. Outer info-table first, then
banner overlays, then inner-tables. See `build.py::build_presentation()` for
the 7 numbered drawing phases.

## 10. Letter-spacing differs from HTML

**Symptom:** Section labels like "01 OVERVIEW" or "★ BACKGROUND" are
letter-spaced in HTML but appear cramped in PPT.

**Cause:** PPT uses `<a:rPr spc="...">` for letter-spacing where the value is
in 1/100 of a point, NOT em or px. Forgetting to convert leads to no spacing.

**Fix:**
```python
ls_px = run.get('letterSpacingPx', 0)
if ls_px:
    rPr = run._r.get_or_add_rPr()
    rPr.set('spc', str(int(ls_px * 0.75 * 100)))  # px → pt → spc-units
```

Where 0.75 is the px→pt conversion and 100 is the spc-unit-per-pt scale factor.

## 11. Compact-mode font-size differences propagate to PPT despite normalization

**Symptom:** A specific element (e.g. one li somewhere in the deck) renders at
a slightly smaller size than its peers.

**Cause:** Some specific selector in the source CSS overrides the standard
fontSize. The Playwright measurement faithfully captures the smaller size; the
build uses the measured value, propagating the inconsistency.

**Fix:** In the builder, force role-based fontSize using the `ROLE_FONT_SIZE`
table. Don't trust per-element measured fontSize for elements with a clear
role (action-title, lead-in, li, etc.). Cell-overlay text inside tables is
exempt — it preserves the measured value because tables intentionally use
smaller sizes for inner content.

## Quick diagnostic flow

```
PPT looks wrong → check which symptom matches above → apply fix
                ↓
   doesn't match? → unzip the .pptx, look at ppt/slides/slideN.xml
                  → compare to reference good slide
                  → find the structural difference
                  → that's your bug
```

When in doubt, dump XML:
```bash
unzip -p output.pptx ppt/slides/slideN.xml | xmllint --format - | less
```
