"""
Phase 1: measure.py — Playwright extracts every slide element's bbox + style.

Output JSON schema (per slide):
    {
        "idx": int,                  # 1-based slide number
        "kind": "cover" | "two-col" | "table" | "one-col",
        "elements": [
            {"type": "shape", "role": "...", "x":..., "y":..., "w":..., "h":...,
             "fill": "#hex", "line": "#hex"|null, "lineWidth": float},
            {"type": "line", "role": "...", "x1":, "y1":, "x2":, "y2":,
             "color":, "width":},
            {"type": "image", "role": "diagram-svg", "x":, "y":, "w":, "h":},
            {"type": "table", "role": "info-table"|"inner-table",
             "x":, "y":, "w":, "h":, "rows": [{"h":, "cells":[...]}],
             "colWidths": [...], "nHeaderRows": int},
            {"type": "text", "role": "...", "x":, "y":, "w":, "h":,
             "fontSize":, "fontFamily":, "fontWeight":, "color":,
             "lineHeightPx":, "letterSpacingPx":, "textAlign":,
             "runs": [{"text", "bold", "italic", "color", "fontSize",
                       "fontFamily", "letterSpacingPx",
                       "isPill"?, "pillBg"?, "pillBorder"?}]},
        ]
    }

Pills (date-tag-512) are captured as inline runs WITH `isPill=true` —
NOT as separate items. The builder renders them with red bold + pink
highlight inline, keeping them in text flow.

CLI:
    python measure.py --html input.html --out measurements.json
"""
import argparse, json
from pathlib import Path
from playwright.sync_api import sync_playwright

EXTRACT_JS = r"""
() => {
  const slides = Array.from(document.querySelectorAll('.slide'));
  const result = [];

  function rectInSlide(el, sr) {
    const r = el.getBoundingClientRect();
    return {x: Math.round(r.left - sr.left), y: Math.round(r.top - sr.top), w: Math.round(r.width), h: Math.round(r.height)};
  }
  function rgbToHex(rgb) {
    if (!rgb) return null;
    const m = rgb.match(/rgba?\((\d+)\s*,\s*(\d+)\s*,\s*(\d+)(?:\s*,\s*([\d.]+))?\)/);
    if (!m) return null;
    if (m[4] !== undefined && parseFloat(m[4]) === 0) return null;
    const h = (n) => parseInt(n).toString(16).padStart(2,'0').toUpperCase();
    return '#' + h(m[1]) + h(m[2]) + h(m[3]);
  }
  function lhPx(cs) {
    const lh = cs.lineHeight;
    if (!lh || lh === 'normal') return null;
    const v = parseFloat(lh);
    return isNaN(v) ? null : v;
  }
  function lsPx(cs) {
    const ls = cs.letterSpacing;
    if (!ls || ls === 'normal') return 0;
    const v = parseFloat(ls);
    return isNaN(v) ? 0 : v;
  }

  // === Inline runs抽出 ===
  // pillもinline runとして含める (skipしない)
  function extractRuns(el) {
    const runs = [];
    const baseCs = window.getComputedStyle(el);
    const baseCtx = {
      bold: parseInt(baseCs.fontWeight) >= 600,
      italic: baseCs.fontStyle === 'italic',
      color: rgbToHex(baseCs.color),
      fontSize: parseFloat(baseCs.fontSize),
      fontFamily: baseCs.fontFamily,
      letterSpacingPx: lsPx(baseCs),
      isPill: false,
      pillBg: null,
      pillBorder: null,
    };

    function walk(node, ctx) {
      if (node.nodeType === Node.TEXT_NODE) {
        const t = node.nodeValue.replace(/\s+/g, ' ');
        if (t) runs.push({...ctx, text: t});
        return;
      }
      if (node.nodeType !== Node.ELEMENT_NODE) return;
      const tag = node.tagName.toLowerCase();
      if (tag === 'br') { runs.push({...ctx, text: '\n'}); return; }
      if (tag === 'svg') return;
      const classes = Array.from(node.classList || []);
      const cs = window.getComputedStyle(node);
      const local = {
        bold: ctx.bold || ['STRONG','B'].includes(node.tagName) || (parseInt(cs.fontWeight) >= 600),
        italic: ctx.italic || ['I','EM'].includes(node.tagName) || cs.fontStyle === 'italic',
        color: rgbToHex(cs.color) || ctx.color,
        fontSize: parseFloat(cs.fontSize) || ctx.fontSize,
        fontFamily: cs.fontFamily || ctx.fontFamily,
        letterSpacingPx: lsPx(cs) || ctx.letterSpacingPx,
        isPill: ctx.isPill,
        pillBg: ctx.pillBg,
        pillBorder: ctx.pillBorder,
      };
      // pillタグはマーキング (色・bg・border)
      if (classes.includes('date-tag-512')) {
        local.isPill = true;
        local.pillBg = rgbToHex(cs.backgroundColor) || '#FEE2E2';
        local.pillBorder = rgbToHex(cs.borderTopColor) || '#DC2626';
        local.bold = true;
        local.color = '#DC2626';
        // pillはspan単体だが内部のテキストノード/spanを通常通り走査
        for (const child of node.childNodes) walk(child, local);
        return;
      }
      // accent-em / accent-warn 等
      if (classes.includes('accent-em')) local.color = '#2563EB';
      if (classes.includes('accent-warn')) local.color = '#D97706';
      if (classes.includes('new-512')) local.color = '#DC2626';

      for (const child of node.childNodes) walk(child, local);
    }
    for (const child of el.childNodes) walk(child, baseCtx);

    // 先頭末尾の空白run除去
    while (runs.length && !runs[0].text.trim() && runs[0].text !== '\n') runs.shift();
    while (runs.length && !runs[runs.length-1].text.trim() && runs[runs.length-1].text !== '\n') runs.pop();
    return runs;
  }

  function captureText(captured, el, sr, opts) {
    const cs = window.getComputedStyle(el);
    const r = rectInSlide(el, sr);
    captured.push({
      type: 'text',
      role: opts && opts.role,
      cls: Array.from(el.classList || []).join(' '),
      tag: el.tagName,
      x: r.x, y: r.y, w: r.w, h: r.h,
      fontSize: parseFloat(cs.fontSize),
      fontFamily: cs.fontFamily,
      fontWeight: cs.fontWeight,
      color: rgbToHex(cs.color),
      lineHeightPx: lhPx(cs),
      letterSpacingPx: lsPx(cs),
      textAlign: cs.textAlign,
      runs: extractRuns(el),
    });
  }

  // === 1スライド ===
  function captureSlide(slide, idx) {
    const sr = slide.getBoundingClientRect();
    const captured = [];

    // ===== COVER =====
    const cover = slide.querySelector('.slide-cover');
    if (cover) {
      // 左8px青ライン
      captured.push({type:'shape', role:'cover-left-stripe', x:0, y:0, w:8, h:720, fill:'#2563EB'});
      // cover-bottom 背景
      const cb = slide.querySelector('.cover-bottom');
      if (cb) {
        const r = rectInSlide(cb, sr);
        captured.push({type:'shape', role:'cover-bottom-bg', x:0, y:r.y, w:1280, h:r.h, fill:'#F5F5F4'});
        captured.push({type:'line', role:'cover-bottom-top-border', x1:0, y1:r.y, x2:1280, y2:r.y, color:'#D0D0D0', width:1});
      }
      const cat = slide.querySelector('.slide-cover .category');
      if (cat) captureText(captured, cat, sr, {role:'category'});
      const h1 = slide.querySelector('.slide-cover h1');
      if (h1) captureText(captured, h1, sr, {role:'h1'});
      const sub = slide.querySelector('.slide-cover .subtitle');
      if (sub) captureText(captured, sub, sr, {role:'subtitle'});
      const date = slide.querySelector('.slide-cover .date');
      if (date) captureText(captured, date, sr, {role:'date'});
      const org = slide.querySelector('.slide-cover .org');
      if (org) captureText(captured, org, sr, {role:'org'});
      return {idx, kind:'cover', elements: captured};
    }

    // ===== Page header =====
    const ph = slide.querySelector('.page-header');
    if (ph) {
      const phr = rectInSlide(ph, sr);
      captured.push({type:'line', role:'page-header-bottom', x1:0, y1:phr.y+phr.h-1, x2:1280, y2:phr.y+phr.h-1, color:'#D0D0D0', width:1});
      const itemId = ph.querySelector('.item-id');
      if (itemId) captureText(captured, itemId, sr, {role:'item-id'});
      const priority = ph.querySelector('.priority');
      if (priority) {
        const r = rectInSlide(priority, sr);
        captured.push({type:'shape', role:'priority-border', x:r.x, y:r.y, w:r.w, h:r.h, fill:null, line:'#2563EB', lineWidth:0.75});
        captureText(captured, priority, sr, {role:'priority'});
      }
      const action = ph.querySelector('.action-title');
      if (action) captureText(captured, action, sr, {role:'action-title'});
      const lead = ph.querySelector('.lead-in');
      if (lead) captureText(captured, lead, sr, {role:'lead-in'});
    }

    // ===== Page footer =====
    const pf = slide.querySelector('.page-footer');
    if (pf) {
      const pfr = rectInSlide(pf, sr);
      captured.push({type:'line', role:'page-footer-top', x1:0, y1:pfr.y, x2:1280, y2:pfr.y, color:'#D0D0D0', width:1});
      const left = pf.querySelector('.left');
      const right = pf.querySelector('.right');
      if (left) captureText(captured, left, sr, {role:'footer-left'});
      if (right) captureText(captured, right, sr, {role:'footer-right'});
    }

    // ===== Page body =====
    const pb = slide.querySelector('.page-body');
    if (!pb) return {idx, kind:'unknown', elements: captured};

    function captureBlocksInColumn(col) {
      for (const child of col.children) {
        const cls = child.className || '';
        if (cls.includes('section-label')) {
          captureText(captured, child, sr, {role:'section-label'});
        } else if (cls.includes('section-title')) {
          captureText(captured, child, sr, {role:'section-title'});
          const r = rectInSlide(child, sr);
          captured.push({type:'line', role:'section-title-border', x1:r.x, y1:r.y+r.h-1, x2:r.x+r.w, y2:r.y+r.h-1, color:'#2563EB', width:1.5});
        } else if (cls.includes('content-block')) {
          const heading = child.querySelector(':scope > .block-heading');
          const body = child.querySelector(':scope > .block-body');
          if (heading) captureText(captured, heading, sr, {role:'block-heading'});
          if (body) {
            const ul = body.querySelector(':scope > ul');
            if (ul) {
              for (const li of ul.querySelectorAll(':scope > li')) {
                captureText(captured, li, sr, {role:'li'});
              }
            } else {
              captureText(captured, body, sr, {role:'block-body'});
            }
          }
        } else if (cls.includes('takeaway')) {
          const r = rectInSlide(child, sr);
          captured.push({type:'shape', role:'takeaway-bg', x:r.x, y:r.y, w:r.w, h:r.h, fill:'#EFF6FF'});
          captured.push({type:'shape', role:'takeaway-left-border', x:r.x, y:r.y, w:4, h:r.h, fill:'#2563EB'});
          const label = child.querySelector(':scope > .label');
          const text = child.querySelector(':scope > .text');
          if (label) captureText(captured, label, sr, {role:'takeaway-label'});
          if (text) captureText(captured, text, sr, {role:'takeaway-text'});
        } else if (cls.includes('diagram')) {
          const r = rectInSlide(child, sr);
          captured.push({type:'shape', role:'diagram-bg', x:r.x, y:r.y, w:r.w, h:r.h, fill:'#FAFAFA', line:'#D0D0D0', lineWidth:0.5});
          const title = child.querySelector(':scope > .diagram-title');
          if (title) captureText(captured, title, sr, {role:'diagram-title'});
          const svg = child.querySelector(':scope > svg.svg-diagram');
          if (svg) {
            const sr2 = rectInSlide(svg, sr);
            captured.push({type:'image', role:'diagram-svg', x:sr2.x, y:sr2.y, w:sr2.w, h:sr2.h});
          }
        } else if (cls.includes('block-heading')) {
          captureText(captured, child, sr, {role:'block-heading'});
        } else if (cls.includes('block-body')) {
          const ul = child.querySelector(':scope > ul');
          if (ul) {
            for (const li of ul.querySelectorAll(':scope > li')) {
              captureText(captured, li, sr, {role:'li'});
            }
          } else {
            captureText(captured, child, sr, {role:'block-body'});
          }
        }
      }
    }

    // ===== Table =====
    const infoTable = pb.querySelector(':scope > .info-table, :scope > div > .info-table');
    if (infoTable) {
      const tableR = rectInSlide(infoTable, sr);

      // **重要**: 直下の thead/tbody > tr のみ抽出 (nested table を除外)
      const tr_th = infoTable.querySelectorAll(':scope > thead > tr');
      const tr_td = infoTable.querySelectorAll(':scope > tbody > tr');

      // 複雑セル(block 子要素を持つ)の処理:
      // - cell.runs を空にする
      // - block children を slide elements に overlay として追加
      function captureCellRich(c) {
        const r = rectInSlide(c, sr);
        const cs = window.getComputedStyle(c);
        const blockTags = ['DIV','TABLE','UL','OL','P','PRE'];
        const blockChildren = Array.from(c.children).filter(ch => blockTags.includes(ch.tagName));
        const hasBlockChildren = blockChildren.length > 0;

        let runs = [];
        let textForCell = '';
        if (!hasBlockChildren) {
          // セル直下にtext/inline span/pillだけ → runs抽出
          runs = extractRuns(c);
          textForCell = c.textContent.trim().replace(/\s+/g,' ');
        } else {
          // 複雑セル → overlay 用に block children を別途 capture
          for (const bc of blockChildren) {
            captureBlockOverlay(bc);
          }
        }

        return {
          text: textForCell,
          x: r.x, y: r.y, w: r.w, h: r.h,
          rowspan: parseInt(c.getAttribute('rowspan')||'1'),
          colspan: parseInt(c.getAttribute('colspan')||'1'),
          classes: Array.from(c.classList||[]),
          bgColor: rgbToHex(cs.backgroundColor),
          isHeader: (c.tagName === 'TH'),
          fontSize: parseFloat(cs.fontSize),
          color: rgbToHex(cs.color),
          paddingTop: parseFloat(cs.paddingTop) || 8,
          paddingLeft: parseFloat(cs.paddingLeft) || 14,
          runs: runs,
          hasBlockChildren: hasBlockChildren,
        };
      }

      // セル内の block 要素を overlay として slide elements に追加
      function captureBlockOverlay(elem) {
        const r = rectInSlide(elem, sr);
        const cs = window.getComputedStyle(elem);
        const tag = elem.tagName.toLowerCase();
        const classes = Array.from(elem.classList || []);

        if (tag === 'table') {
          // 内部テーブルを別 table item として
          const innerHeaderRows = [];
          const innerBodyRows = [];
          elem.querySelectorAll(':scope > thead > tr').forEach(tr => {
            const row = {h: Math.round(tr.getBoundingClientRect().height), cells: [], isHeader: true};
            tr.querySelectorAll(':scope > th, :scope > td').forEach(c => {
              const rr = rectInSlide(c, sr);
              const ccs = window.getComputedStyle(c);
              row.cells.push({
                text: c.textContent.trim().replace(/\s+/g,' '),
                runs: extractRuns(c),
                x: rr.x, y: rr.y, w: rr.w, h: rr.h,
                rowspan: parseInt(c.getAttribute('rowspan')||'1'),
                colspan: parseInt(c.getAttribute('colspan')||'1'),
                classes: Array.from(c.classList||[]),
                bgColor: rgbToHex(ccs.backgroundColor),
                isHeader: true,
                fontSize: parseFloat(ccs.fontSize),
                color: rgbToHex(ccs.color),
                paddingTop: parseFloat(ccs.paddingTop) || 4,
                paddingLeft: parseFloat(ccs.paddingLeft) || 6,
                hasBlockChildren: false,
              });
            });
            innerHeaderRows.push(row);
          });
          elem.querySelectorAll(':scope > tbody > tr').forEach(tr => {
            const row = {h: Math.round(tr.getBoundingClientRect().height), cells: [], isHeader: false};
            tr.querySelectorAll(':scope > td, :scope > th').forEach(c => {
              const rr = rectInSlide(c, sr);
              const ccs = window.getComputedStyle(c);
              row.cells.push({
                text: c.textContent.trim().replace(/\s+/g,' '),
                runs: extractRuns(c),
                x: rr.x, y: rr.y, w: rr.w, h: rr.h,
                rowspan: parseInt(c.getAttribute('rowspan')||'1'),
                colspan: parseInt(c.getAttribute('colspan')||'1'),
                classes: Array.from(c.classList||[]),
                bgColor: rgbToHex(ccs.backgroundColor),
                isHeader: false,
                fontSize: parseFloat(ccs.fontSize),
                color: rgbToHex(ccs.color),
                paddingTop: parseFloat(ccs.paddingTop) || 4,
                paddingLeft: parseFloat(ccs.paddingLeft) || 6,
                hasBlockChildren: false,
              });
            });
            innerBodyRows.push(row);
          });
          // colWidths
          const firstRow = innerHeaderRows[0] || innerBodyRows[0];
          let cw = [];
          if (firstRow) firstRow.cells.forEach(c => cw.push(Math.round(c.w / (c.colspan||1))));
          captured.push({
            type: 'table', role: 'inner-table',
            x: r.x, y: r.y, w: r.w, h: r.h,
            rows: [...innerHeaderRows, ...innerBodyRows],
            colWidths: cw,
            nHeaderRows: innerHeaderRows.length,
            innerBorder: '#D0D0D0',
          });
          return;
        }

        if (tag === 'ul' || tag === 'ol') {
          // 各 li を text として個別に追加
          for (const li of elem.querySelectorAll(':scope > li')) {
            captureBlockOverlay(li);
          }
          return;
        }

        // div / li / p などの単純 block: textとして追加
        // 背景色・border-left も検出して shape で追加 (banner系)
        const bg = rgbToHex(cs.backgroundColor);
        const borderLeftColor = rgbToHex(cs.borderLeftColor);
        const borderLeftWidth = parseFloat(cs.borderLeftWidth) || 0;
        if (bg && bg !== '#FFFFFF') {
          captured.push({type:'shape', role:'inline-banner-bg', x:r.x, y:r.y, w:r.w, h:r.h, fill:bg});
        }
        if (borderLeftWidth > 0 && borderLeftColor) {
          captured.push({type:'shape', role:'inline-banner-leftbar', x:r.x, y:r.y, w:Math.max(2,Math.round(borderLeftWidth)), h:r.h, fill:borderLeftColor});
        }

        // 内部に block 子要素があれば再帰
        const innerBlocks = Array.from(elem.children).filter(ch => ['DIV','TABLE','UL','OL','P'].includes(ch.tagName));
        if (innerBlocks.length > 0) {
          for (const ib of innerBlocks) captureBlockOverlay(ib);
          return;
        }

        // テキストleafとして追加
        captured.push({
          type: 'text',
          role: 'cell-overlay-text',
          cls: classes.join(' '),
          tag: elem.tagName,
          x: r.x, y: r.y, w: r.w, h: r.h,
          fontSize: parseFloat(cs.fontSize),
          fontFamily: cs.fontFamily,
          fontWeight: cs.fontWeight,
          color: rgbToHex(cs.color),
          lineHeightPx: lhPx(cs),
          letterSpacingPx: lsPx(cs),
          textAlign: cs.textAlign,
          runs: extractRuns(elem),
          paddingLeft: parseFloat(cs.paddingLeft) || 0,
          paddingTop: parseFloat(cs.paddingTop) || 0,
        });
      }

      const headerRows = [];
      const bodyRows = [];
      tr_th.forEach(tr => {
        const row = {h: Math.round(tr.getBoundingClientRect().height), cells: [], isHeader: true};
        tr.querySelectorAll(':scope > th, :scope > td').forEach(c => {
          row.cells.push(captureCellRich(c));
        });
        headerRows.push(row);
      });
      tr_td.forEach(tr => {
        const row = {h: Math.round(tr.getBoundingClientRect().height), cells: [], isHeader: false};
        tr.querySelectorAll(':scope > td, :scope > th').forEach(c => {
          row.cells.push(captureCellRich(c));
        });
        bodyRows.push(row);
      });

      // 列幅
      let colWidths = [];
      const firstRow = headerRows[0] || bodyRows[0];
      if (firstRow) {
        firstRow.cells.forEach(c => {
          const cs2 = c.colspan || 1;
          for (let k = 0; k < cs2; k++) colWidths.push(Math.round(c.w / cs2));
        });
      }

      const rows = [];
      headerRows.forEach(r => rows.push({h: r.h, cells: r.cells, isHeader: true}));
      bodyRows.forEach(r => rows.push({h: r.h, cells: r.cells, isHeader: false}));

      captured.push({
        type: 'table',
        role: 'info-table',
        x: tableR.x, y: tableR.y, w: tableR.w, h: tableR.h,
        rows: rows,
        colWidths: colWidths,
        nHeaderRows: headerRows.length,
      });
    } else {
      // two-col / 1-col
      const tc = pb.querySelector(':scope > .two-col');
      if (tc) {
        for (const col of tc.children) {
          captureBlocksInColumn(col);
        }
      } else {
        captureBlocksInColumn(pb);
      }
    }

    return {idx, kind: infoTable ? 'table' : (pb.querySelector(':scope > .two-col') ? 'two-col' : 'one-col'), elements: captured};
  }

  for (let i = 0; i < slides.length; i++) {
    result.push(captureSlide(slides[i], i + 1));
  }
  return result;
}
"""

def main():
    ap = argparse.ArgumentParser(description='Measure HTML slides into JSON')
    ap.add_argument('--html', required=True, help='Input HTML path')
    ap.add_argument('--out', required=True, help='Output measurements.json path')
    args = ap.parse_args()
    html_path = Path(args.html).absolute()
    out_path = Path(args.out).absolute()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport={'width': 1320, 'height': 800}, device_scale_factor=2)
        page = ctx.new_page()
        page.goto(f'file://{html_path}')
        page.wait_for_load_state('networkidle')
        page.wait_for_timeout(800)
        data = page.evaluate(EXTRACT_JS)
        browser.close()

    print(f'  Total slides: {len(data)}')
    by_kind = {}
    for d in data:
        by_kind[d['kind']] = by_kind.get(d['kind'], 0) + 1
    print(f'  By kind: {by_kind}')
    pill_count = 0
    for d in data:
        for el in d['elements']:
            if el.get('type') == 'text':
                for r in el.get('runs', []):
                    if r.get('isPill'): pill_count += 1
    print(f'  Inline pill runs: {pill_count}')

    out_path.write_text(json.dumps(data, ensure_ascii=False, indent=2))
    print(f'  Wrote {out_path} ({out_path.stat().st_size} bytes)')

if __name__ == '__main__':
    main()
