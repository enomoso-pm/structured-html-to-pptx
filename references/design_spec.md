# Design Specification

## Core philosophy

**Position by measurement, not by calculation.** Browsers and PowerPoint render fonts with subtly different metrics (line leading, ascender/descender, CJK font fallback). Any layout computed from CSS pixel values drifts a few pixels in one or the other. The only reliable way to make the PPT match the HTML is to **measure the rendered HTML in a real browser** and reuse those measurements verbatim.

The pipeline is therefore three phases, each with one job:

| Phase | Tool | Input | Output |
|-------|------|-------|--------|
| 1 | Playwright (Chromium) | HTML | measurements.json (every element's bbox + computed style + structured runs) |
| 2 | cairosvg | HTML's `<svg>` elements | per-diagram PNG files |
| 3 | python-pptx | measurements.json + PNGs | .pptx |

## Coordinate system

| Item | Value |
|------|-------|
| Slide size | 1280 × 720 px = 13.333" × 7.5" |
| px → EMU | 1 px = 9525 EMU |
| px → pt | 1 px = 0.75 pt (96 DPI screen → 72 DPI pt) |
| Render viewport in Phase 1 | 1320 × 800 (slight margin) |

## Color palette

These come straight from the source HTML CSS. Don't invent variants.

| Use | Hex | Where |
|-----|-----|-------|
| Primary blue | `#2563EB` | item-id, priority border, accent-em, section-label/title border, block-heading, takeaway left border, diagram-title, info-table header bottom border, footer right, "―" bullet |
| Dark text | `#0F172A` | h1, action-title, section-title, takeaway text, info-table th |
| Body text | `#1A2538` | block-body, info-table td default |
| Muted | `#555555` | subtitle, lead-in, cover-bottom |
| Faded | `#999999` | footer left |
| Border light | `#D0D0D0` | page-header bottom, footer top, diagram outer border, inner-table all-side border |
| Warm gray | `#F5F5F4` | cover-bottom bg, info-table th bg |
| Light blue | `#EFF6FF` | takeaway bg |
| Diagram bg | `#FAFAFA` | diagram inside bg |
| Warning | `#D97706` | accent-warn |
| Red | `#DC2626` | new-512 text, date-tag border, date-tag color |
| Light red | `#FEE2E2` | date-tag bg (the inline pill highlight!) |
| Banner red | `#FEF2F2` | new-512-row, new-512-cell |
| Table inner border | `#E5E5E5` | info-table td bottom |

## Fonts

| Token | Family | Used for |
|-------|--------|----------|
| FONT_SERIF | Noto Serif JP | h1, action-title, section-title |
| FONT_JP | Noto Sans JP | default Japanese body, subtitle, lead-in, block-heading, block-body, li, takeaway-text, info-table cells |
| FONT_INTER | Inter | category, item-id, priority, section-label, takeaway-label, diagram-title, footer, date-tag, cover-bottom date/org |

## Role-based fontSize (px → pt = ×0.75)

These override any per-element fontSize in HTML. The `compact-light/medium/heavy/extreme` modifier classes can leave the underlying fontSize alone in CSS but the build still forces these values for visual uniformity.

| Role | px | pt |
|------|-----|-----|
| h1 | 46 | 34.5 |
| subtitle | 16 | 12 |
| category | 12 | 9 |
| date / org (cover bottom) | 14 | 10.5 |
| item-id / priority | 11 | 8.25 |
| action-title | 22 | 16.5 |
| lead-in | 12 | 9 |
| section-label | 10 | 7.5 |
| section-title | 17 | 12.75 |
| block-heading | 13 | 9.75 |
| block-body / li | 12 | 9 |
| takeaway-label | 10 | 7.5 |
| takeaway-text | 13 | 9.75 |
| diagram-title | 10 | 7.5 |
| footer (left/right) | 10 | 7.5 |

Cell-overlay text inside table cells does NOT use a forced size — it preserves the HTML's measured value because tables include intentionally-smaller content like inner-table cells (10px).

## Role-based lineHeight (px)

Applied as `paragraph.line_spacing = Pt(value × 0.75)`.

| Role | line height (px) |
|------|------------------|
| h1 | 64 |
| subtitle | 30 |
| action-title | 31 (= 22 × 1.4) |
| lead-in | 19 (= 12 × 1.6) |
| section-title | 26 |
| block-heading | 19 |
| block-body / li | 22 (= 12 × 1.85) |
| takeaway-text | 21 (= 13 × 1.6) |
| diagram-title | 14 |

## Page-header normalization

Regardless of `compact-*` classes or other CSS overrides, the page-header always uses these Y-positions in the PPT:

| Element | y | h |
|---------|---|---|
| item-id text | 28 | 16 |
| priority box (border + text) | 22 | 25 |
| action-title | 56 | (varies by line count: 31 for 1 line, 62 for 2, 93 for 3) |
| lead-in | action-title bottom + 6 | (varies) |
| page-header bottom border | lead-in bottom + 14 | — |

Priority text uses `vertical_anchor=MIDDLE` so the【高】/【必須】sits centered in its bordered box.

## Element rendering rules

### Cover slide

| Element | Rendering |
|---------|-----------|
| Left blue stripe | Rectangle x=0 y=0 w=8 h=720 fill=#2563EB |
| Cover-bottom bg | Rectangle full width × measured h fill=#F5F5F4 with 1px #D0D0D0 line at top |
| Category label | Inter 12px bold #2563EB, letter-spacing 0.3em |
| H1 | Noto Serif JP 46px 600 #0F172A, line-height 1.4 |
| Subtitle | Noto Sans JP 16px #555 line-height 1.9 |
| Date | Inter 14px 500 #555 letter-spacing 0.08em |
| Org (right-aligned) | Inter 14px 500 #555 letter-spacing 0.05em |

### Page-header

1. Bottom border line (1px #D0D0D0) at normalized y
2. Item-id textbox at x=40, normalized y, fs Inter 8.25pt bold #2563EB
3. Priority border rectangle at measured x/w, normalized y=22 h=25, no fill, 0.75pt #2563EB stroke
4. Priority text textbox at same bbox, vertical_anchor=MIDDLE, align=center, Inter 8.25pt 500 #2563EB
5. Action-title textbox at x=40, y=56, w=1198, h=measured, Noto Serif JP 16.5pt bold #0F172A line_spacing 1.4
6. Lead-in textbox below action-title, Noto Sans JP 9pt #555 line_spacing 1.6

### Two-col body

Columns: left x=41 w=579, right x=660 w=579, gap 40.

Each block within column rendered at its measured y per its role.

### Section label / title

| Sub-element | Rendering |
|-------------|-----------|
| section-label | Inter 7.5pt bold #2563EB letter-spacing 0.25em |
| section-title | Noto Serif JP 12.75pt bold #0F172A |
| title bottom border | 1.5pt #2563EB line at title's measured bottom |

### Content-block

`block-heading` (Noto Sans JP 9.75pt bold #2563EB, 0.02em letter-spacing) above either:
- `block-body` paragraph, OR
- `<ul>` of `<li>` items, each with "― " prefix in #2563EB.

### Takeaway

Composite of 4 things drawn in z-order:
1. Background rectangle, fill #EFF6FF (no border)
2. Left border rectangle, x=0..4 within takeaway, fill #2563EB
3. Label textbox, vertical_anchor=MIDDLE, Inter 7.5pt bold #2563EB letter-spacing 0.2em
4. Text textbox, vertical_anchor=MIDDLE, Noto Sans JP 9.75pt 500 #0F172A line_spacing 1.6

### Diagram

1. Outer rectangle, fill #FAFAFA with 0.5pt #D0D0D0 border
2. diagram-title textbox at top-left padding (x=container_x+20, y=container_y+18), Inter 7.5pt bold #2563EB
3. SVG-as-PNG image, centered within container minus title height

### Info-table (native PPT table)

Built via `slide.shapes.add_table()`. For each cell:

1. Set fill (header bg #F5F5F4, body bg white unless cell has bg class like new-512-cell #FEF2F2)
2. Set padding via cell.margin_*
3. Set text_frame contents with runs (or leave empty if cell has block children)
4. Set borders (clear L/R/T, set B):
   - Header row's bottom: 1.5pt #2563EB
   - Body row's bottom: 0.5pt #E5E5E5
5. **Reorder tcPr children to OOXML schema order** (lines before fill — see troubleshooting.md item 1)

### Inner-table (table inside an outer table cell)

Captured separately as type=`table`, role=`inner-table`. Rendered after outer-table in z-order so it sits on top of the outer cell's empty background. Has all-side borders 0.5pt #D0D0D0.

### Inline pills (date-tag-512)

NOT rendered as separate floating shapes. Captured as inline runs with `isPill=true`, then rendered inline with:
- Text: `' ' + pillText + ' '` (padding-equivalent spaces for visual breathing)
- Color: #DC2626
- Bold: true
- Font: Inter
- Font size: 0.85 × parent fontSize
- Highlight (XML): `<a:highlight><a:srgbClr val="FEE2E2"/></a:highlight>`

### Cell with block children (complex cell)

Cells in info-table that contain `<div>`, `<table>`, `<ul>`, `<ol>`, `<p>`, `<pre>` children: 

1. Cell text is left empty (no runs rendered in cell)
2. Each block child becomes a separate slide-element (text or shape or table) with its measured bbox
3. Drawn in z-order AFTER the outer table so they appear on top

This handles cells with mixed content like heading text + nested table + banner div + numbered list, all in one outer cell.

## Drawing z-order

Within a slide, elements are drawn in this order (later items appear on top):

1. Plain background shapes (cover-bg, takeaway-bg, diagram-bg, priority-border, takeaway-leftbar)
2. Lines (page-header bottom, footer top, section-title bottom)
3. Outer info-tables
4. Inline-banner shapes (banner-bg, banner-leftbar) — these overlay outer table cells
5. Inner-tables — overlay outer table cells
6. Images (SVG-as-PNG)
7. Text (all textboxes, including cell-overlay-text)

This ordering matters: get it wrong and the inner-table will be hidden behind the outer table's white cell fill.
