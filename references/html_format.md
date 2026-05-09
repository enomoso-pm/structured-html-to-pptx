# Expected HTML Format

The skill assumes the input HTML follows a structured slide-deck template.
This is the structure the converter knows how to render. If the user's HTML
diverges materially, the builder may render unknown blocks as plain text
without their intended styling.

## Top-level structure

```html
<html>
<head>
  <style>... (CSS lives here, mostly ignored — measurements come from rendered Playwright DOM)</style>
</head>
<body>
  <div class="slide"><div class="slide-cover">...</div></div>  <!-- usually one cover -->
  <div class="slide">...</div>                                 <!-- content slides -->
  <div class="slide compact-light">...</div>                   <!-- with optional density modifiers -->
  <div class="slide compact-extreme">...</div>
  ...
</body>
</html>
```

Every slide is a direct `<div class="slide">` child of `<body>`. Slides are
processed in document order; their indices in the PPT match.

## Cover slide

```html
<div class="slide">
  <div class="slide-cover">
    <div class="cover-top">
      <div class="category">DOCUMENT — CATEGORY LABEL</div>
      <h1>Main Title<br>Optional Second Line</h1>
      <div class="subtitle">Subtitle / lead text describing the deck.</div>
    </div>
    <div class="cover-bottom">
      <div class="date">2026.05.09</div>
      <div class="org">Author / Organization</div>
    </div>
  </div>
</div>
```

The left blue stripe is drawn as a synthetic shape — it doesn't have to exist
in HTML.

## Content slide structure

```html
<div class="slide">
  <div class="page-header">
    <div class="meta-row">
      <div class="item-id">NO.01 — section / category</div>
      <div class="priority">【 必須 】</div>      <!-- or 【 高 】 / 【 中 】 etc. -->
    </div>
    <div class="action-title">Single-sentence action statement that summarizes the slide</div>
    <div class="lead-in">Supporting one-liner with additional context.</div>
  </div>

  <div class="page-body">
    <!-- one of these layout shapes -->
  </div>

  <div class="page-footer">
    <div class="left">DOCUMENT / SECTION</div>
    <div class="right">P.1</div>
  </div>
</div>
```

## Page-body variant 1: two-col

```html
<div class="page-body">
  <div class="two-col">
    <div>
      <div class="section-label">01 OVERVIEW</div>
      <div class="section-title">Goals and assumptions</div>
      <div class="content-block">
        <div class="block-heading">Goal</div>
        <div class="block-body">
          High-level statement of what the slide is about.
        </div>
      </div>
      <div class="content-block">
        <div class="block-heading">Assumptions</div>
        <div class="block-body">
          <ul>
            <li>First assumption point</li>
            <li>Second assumption point</li>
          </ul>
        </div>
      </div>
      <div class="takeaway">
        <div class="label">KEY POINT</div>
        <div class="text">The one thing the audience should remember.</div>
      </div>
    </div>

    <div>
      <div class="section-label">02 STRUCTURE</div>
      <div class="section-title">Architecture diagram</div>
      <div class="diagram">
        <div class="diagram-title">FLOW</div>
        <svg class="svg-diagram" viewBox="..."> ... </svg>
      </div>
    </div>
  </div>
</div>
```

## Page-body variant 2: info-table

```html
<div class="page-body">
  <table class="info-table">
    <thead>
      <tr><th>Category</th><th>Item</th></tr>
    </thead>
    <tbody>
      <tr>
        <td class="row-label">01 First category</td>
        <td>1. First item description...</td>
      </tr>
      <tr>
        <td class="row-label" rowspan="2">02 Second category (spanning 2 rows)</td>
        <td>3. Item under second category...</td>
      </tr>
      <tr>
        <td>4. Another item under second category...</td>
      </tr>
      ...
    </tbody>
  </table>
</div>
```

`row-label` cells render in blue bold. `rowspan` and `colspan` attributes are
honored.

### Complex cells (with block children)

A cell can contain block-level children — divs, nested tables, lists. The
builder will render the outer cell empty and overlay the children at their
measured positions:

```html
<td>
  <div>★ Heading text with an inline tag <span class="date-tag-512">5/12 updated</span> followed by more text.</div>
  <table>
    <thead><tr><th>Header A</th><th>Header B</th><th>Header C</th></tr></thead>
    <tbody>
      <tr><td>Row 1 A</td><td>Row 1 B</td><td>Row 1 C</td></tr>
      <tr><td>Row 2 A</td><td>Row 2 B</td><td>Row 2 C</td></tr>
    </tbody>
  </table>
  <div class="new-512-row">
    ★ <span class="date-tag-512">5/12 added</span> Banner-style new-content row with light red background.
  </div>
  <div>★ 【Discussion: open question】 Free-form discussion or note...</div>
  <div>5. ★ Numbered follow-up question one</div>
  <div>6. ★ Numbered follow-up question two</div>
</td>
```

## Inline classes (run-level styling)

Spans with these classes get special run styling regardless of where they appear:

| Class | Effect |
|-------|--------|
| `accent-em` | text color #2563EB (primary blue), font-weight 500 |
| `accent-warn` | text color #D97706 (warning orange) |
| `new-512` | text color #DC2626 (red) — used to mark newly-added content |
| `date-tag-512` | inline pill: #DC2626 text, bold, Inter font, 0.85× parent fontSize, light pink (#FEE2E2) highlight |

Block-level helper classes:

| Class | Effect |
|-------|--------|
| `new-512-row` / `new-512-cell` | background #FEF2F2 (light banner red) |
| `compact-light/medium/heavy/extreme` | (on `.slide` element) reduce padding/margin in HTML; the builder normalizes them away |

The `-512` suffix in class names is a project-specific convention (a date
marker, e.g. "May 12 deadline"). The visual semantics are what matter — rename
freely if you adapt the builder for a different deck.

## Compact density modifiers

A slide with `<div class="slide compact-heavy">` triggers tighter HTML CSS:
reduced page-header padding, smaller takeaway gaps, etc. The Playwright
measurement captures these reduced positions but the builder normalizes the
page-header layout to standard positions for consistency across the deck.

The body content (block-body line-height, info-table padding) is preserved
as measured — this is intentional, since compact mode is used precisely when
the slide needs to fit more content.

## What's allowed but not styled

If the HTML contains classes the builder doesn't recognize (e.g. a custom
`<div class="my-section">`), it'll still try to render the text content but
without specific styling. The text will use whatever CSS-computed style
Playwright measured.

## What breaks the converter

- `<svg>` outside a `<div class="diagram">` — won't be extracted to PNG
- Slides nested inside other elements (must be direct `<body>` children)
- HTML files without `<style>` (no measured computed styles → text loses color/size)
- Iframes, web fonts loaded over network (Playwright may not wait long enough)
