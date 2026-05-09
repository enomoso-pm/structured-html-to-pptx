"""
Phase 3 v2: build.py 改訂版
- 表の罫線をXMLで明示追加
- pill run を highlight (赤枠+薄ピンク+赤bold文字) で描画
- 複雑セルの overlay (cell-overlay-text, inline-banner-bg, inline-banner-leftbar, inner-table)
- 空セルは skip (bg のみ表示)
"""
import json, re, sys
from pathlib import Path
from copy import deepcopy
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR, MSO_AUTO_SIZE
from pptx.oxml.ns import qn, nsmap
from lxml import etree
from PIL import Image

PX_TO_EMU = 9525
PX_TO_PT = 0.75

def emu(px):
    return Emu(int(round(px * PX_TO_EMU)))

def hex_rgb(s):
    if not s: return RGBColor(0,0,0)
    h = s.lstrip('#')
    return RGBColor(int(h[0:2],16), int(h[2:4],16), int(h[4:6],16))

# role別 標準 fontSize (HTML の意図値、HTML px。compact 等の差異は無視)
ROLE_FONT_SIZE = {
    'h1': 46,
    'subtitle': 16,
    'category': 12,
    'date': 14,
    'org': 14,
    'item-id': 11,
    'priority': 11,
    'action-title': 22,
    'lead-in': 12,
    'section-label': 10,
    'section-title': 17,
    'block-heading': 13,
    'block-body': 12,
    'li': 12,
    'takeaway-label': 10,
    'takeaway-text': 13,
    'diagram-title': 10,
    'footer-left': 10,
    'footer-right': 10,
}

# ロール別 標準 lineHeightPx (none → font-default)
ROLE_LINE_HEIGHT = {
    'h1': 64,
    'subtitle': 30,
    'action-title': 31,  # 22*1.4
    'lead-in': 19,        # 12*1.6
    'section-title': 26,  # 17*1.5 含む padding/border
    'block-heading': 19,
    'block-body': 22,     # 12*1.85
    'li': 22,
    'takeaway-text': 21,  # 13*1.6
    'diagram-title': 14,
}

# Page-header の正規化 Y 位置 (compact-* に関わらず固定)
HEADER_FIXED = {
    'item-id-y': 28,        # meta-row内のtext baseline寄り
    'priority-y': 22,
    'priority-h': 25,
    'action-title-y': 56,
    # lead-in は action-title の高さに応じて動的
    # page-header 下端は lead-in の下 + 14
}

def map_font(family, default='Noto Sans JP'):
    if not family: return default
    fl = family.lower()
    if 'serif' in fl: return 'Noto Serif JP'
    if 'inter' in fl: return 'Inter'
    return default

def add_rect(slide, el):
    shape = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE,
        emu(el['x']), emu(el['y']), emu(el['w']), emu(el['h']))
    shape.shadow.inherit = False
    if el.get('fill'):
        shape.fill.solid()
        shape.fill.fore_color.rgb = hex_rgb(el['fill'])
    else:
        shape.fill.background()
    if el.get('line'):
        shape.line.color.rgb = hex_rgb(el['line'])
        shape.line.width = Pt(el.get('lineWidth', 0.75))
    else:
        shape.line.fill.background()
    shape.text_frame.text = ''
    return shape

def add_line(slide, el):
    shape = slide.shapes.add_connector(1,
        emu(el['x1']), emu(el['y1']), emu(el['x2']), emu(el['y2']))
    shape.line.color.rgb = hex_rgb(el['color'])
    shape.line.width = Pt(el.get('width', 1) * PX_TO_PT)
    return shape

def add_image(slide, el, slide_idx, diagram_idx, svg_dir):
    png = Path(svg_dir) / f"slide{slide_idx:02d}_d{diagram_idx}.png"
    if not png.exists():
        print(f"  WARN missing image {png}")
        return
    im = Image.open(png)
    aw, ah = im.size
    box_w, box_h = el['w'], el['h']
    scale = min(box_w / aw, box_h / ah)
    new_w = aw * scale
    new_h = ah * scale
    new_x = el['x'] + (box_w - new_w) / 2
    new_y = el['y'] + (box_h - new_h) / 2
    slide.shapes.add_picture(str(png),
        emu(new_x), emu(new_y), emu(new_w), emu(new_h))

# === pill用 highlight 設定 (XML manipulation) ===
def set_run_highlight(run, color_hex):
    """run XML に <a:highlight><a:srgbClr val=".."/></a:highlight> を追加"""
    rPr = run._r.get_or_add_rPr()
    # 既存 highlight を削除
    for h in rPr.findall(qn('a:highlight')):
        rPr.remove(h)
    h = etree.SubElement(rPr, qn('a:highlight'))
    clr = etree.SubElement(h, qn('a:srgbClr'))
    clr.set('val', color_hex.lstrip('#'))

# === text の追加 ===
def add_text_block(slide, el):
    runs = el.get('runs', [])
    if not runs: return None
    role = el.get('role') or ''

    tb = slide.shapes.add_textbox(emu(el['x']), emu(el['y']), emu(el['w']), emu(el['h']))
    tf = tb.text_frame
    tf.margin_left = 0
    tf.margin_right = 0
    tf.margin_top = 0
    tf.margin_bottom = 0
    tf.auto_size = MSO_AUTO_SIZE.NONE

    # vertical_anchor: priority は MIDDLE、その他は TOP
    if role == 'priority':
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    else:
        tf.vertical_anchor = MSO_ANCHOR.TOP

    # フォントサイズ強制 (role 別) - element の fontSize を上書き
    role_fs = ROLE_FONT_SIZE.get(role)
    effective_fs = role_fs if role_fs else el.get('fontSize', 12)

    # lineHeight 強制
    role_lh = ROLE_LINE_HEIGHT.get(role)
    effective_lh = role_lh if role_lh else el.get('lineHeightPx')

    # 単一行テキスト判定 (折り返し対策)
    expected_lh = effective_lh or effective_fs * 1.4
    is_single_line = el['h'] <= expected_lh * 1.6
    tf.word_wrap = not is_single_line

    align = PP_ALIGN.LEFT
    ta = el.get('textAlign','start')
    if ta == 'center' or role == 'priority':
        align = PP_ALIGN.CENTER
    elif ta in ('right','end'):
        align = PP_ALIGN.RIGHT

    line_height_pt = None
    if effective_lh:
        line_height_pt = Pt(effective_lh * PX_TO_PT)

    default_font = map_font(el.get('fontFamily',''))
    default_color = el.get('color') or '#1A2538'
    is_li = (role == 'li')

    p = tf.paragraphs[0]
    p.alignment = align
    if line_height_pt: p.line_spacing = line_height_pt

    li_prefix_added = False
    first = True
    for r in runs:
        text = r['text']
        parts = text.split('\n')
        for pi, part in enumerate(parts):
            if pi > 0:
                p = tf.add_paragraph()
                p.alignment = align
                if line_height_pt: p.line_spacing = line_height_pt
                first = True
                li_prefix_added = False
            normalized = re.sub(r' +', ' ', part)
            if not normalized: continue

            if is_li and first and not li_prefix_added:
                br = p.add_run()
                br.text = '― '
                bf = br.font
                bf.name = default_font
                bf.size = Pt(effective_fs * PX_TO_PT)
                bf.color.rgb = hex_rgb('#2563EB')
                li_prefix_added = True

            run = p.add_run()
            run.text = normalized
            f = run.font

            if r.get('isPill'):
                # pill: red bold + light pink highlight, fontSize は parent と同じに
                run.text = ' ' + normalized + ' '
                f.name = 'Inter'
                # parent のサイズに合わせる (HTML では 9pxだったが、parentに統合された方が見やすい)
                pill_fs = effective_fs * 0.85
                f.size = Pt(pill_fs * PX_TO_PT)
                f.bold = True
                f.color.rgb = hex_rgb('#DC2626')
                set_run_highlight(run, '#FEE2E2')
                ls = r.get('letterSpacingPx', 0)
                if ls:
                    rPr = run._r.get_or_add_rPr()
                    rPr.set('spc', str(int(ls * PX_TO_PT * 100)))
            else:
                f.name = r.get('fontFamily') and map_font(r['fontFamily']) or default_font
                # fontSize: role優先、それ以外は run の fontSize
                if role_fs:
                    # roleが明確: pillでない通常runは role の fs を使う
                    f.size = Pt(effective_fs * PX_TO_PT)
                else:
                    f.size = Pt(r.get('fontSize', effective_fs) * PX_TO_PT)
                f.bold = bool(r.get('bold', False))
                f.italic = bool(r.get('italic', False))
                color = r.get('color') or default_color
                try:
                    f.color.rgb = hex_rgb(color)
                except Exception:
                    f.color.rgb = hex_rgb(default_color)
                ls = r.get('letterSpacingPx') or el.get('letterSpacingPx', 0)
                if ls:
                    rPr = run._r.get_or_add_rPr()
                    rPr.set('spc', str(int(ls * PX_TO_PT * 100)))
            first = False
    return tb

def reorder_tcPr(cell):
    """tcPr の子要素を OOXML スキーマ順に並べ直す。
    Order: lnL, lnR, lnT, lnB, lnTlToBr, lnBlToTr, cell3D, fill, headers
    """
    tc = cell._tc
    tcPr = tc.find(qn('a:tcPr'))
    if tcPr is None: return
    order_keys = ['lnL', 'lnR', 'lnT', 'lnB', 'lnTlToBr', 'lnBlToTr',
                  'cell3D', 'noFill', 'solidFill', 'gradFill', 'blipFill',
                  'pattFill', 'grpFill', 'headers', 'extLst']
    children = list(tcPr)
    # remove all
    for c in children:
        tcPr.remove(c)
    # sort by order
    def key(el):
        tag = etree.QName(el).localname
        try: return order_keys.index(tag)
        except ValueError: return 999
    children.sort(key=key)
    for c in children:
        tcPr.append(c)

# === セル罫線追加 ===
def set_cell_border(cell, border_type, color_hex='#000000', width_pt=0.5):
    """border_type: 'L', 'R', 'T', 'B'"""
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    tag_map = {'L':'lnL', 'R':'lnR', 'T':'lnT', 'B':'lnB'}
    ln_tag = qn(f'a:{tag_map[border_type]}')
    # 既存削除
    for old in tcPr.findall(ln_tag):
        tcPr.remove(old)
    ln = etree.SubElement(tcPr, ln_tag)
    ln.set('w', str(int(width_pt * 12700)))  # EMU per pt = 12700
    ln.set('cap', 'flat')
    ln.set('cmpd', 'sng')
    ln.set('algn', 'ctr')
    fill = etree.SubElement(ln, qn('a:solidFill'))
    clr = etree.SubElement(fill, qn('a:srgbClr'))
    clr.set('val', color_hex.lstrip('#'))
    prstDash = etree.SubElement(ln, qn('a:prstDash'))
    prstDash.set('val', 'solid')
    # ln 順序: solidFill → prstDash → round → headEnd → tailEnd

def clear_cell_border(cell, border_type):
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    tag_map = {'L':'lnL', 'R':'lnR', 'T':'lnT', 'B':'lnB'}
    ln_tag = qn(f'a:{tag_map[border_type]}')
    for old in tcPr.findall(ln_tag):
        tcPr.remove(old)
    # 完全に「無し」にするため noFill を入れる
    ln = etree.SubElement(tcPr, ln_tag)
    ln.set('w', '0')
    etree.SubElement(ln, qn('a:noFill'))

# === Table追加 ===
def add_table_native(slide, el):
    rows = el['rows']
    if not rows: return
    n_rows = len(rows)
    n_cols = max(len(r['cells']) for r in rows)

    col_widths = el.get('colWidths', [])
    if not col_widths or len(col_widths) != n_cols:
        col_widths = [el['w']//n_cols]*n_cols

    tbl_shape = slide.shapes.add_table(n_rows, n_cols,
        emu(el['x']), emu(el['y']), emu(el['w']), emu(el['h']))
    tbl = tbl_shape.table

    for ci, cw in enumerate(col_widths[:n_cols]):
        tbl.columns[ci].width = emu(cw)
    for ri, rdata in enumerate(rows):
        tbl.rows[ri].height = emu(rdata['h'])

    n_header = el.get('nHeaderRows', 1)
    inner_border_color = el.get('innerBorder')  # inner-table の場合に色指定

    occupied = {}
    for ri, rdata in enumerate(rows):
        ci_logical = 0
        for cell_data in rdata['cells']:
            while occupied.get((ri, ci_logical)): ci_logical += 1
            if ci_logical >= n_cols: break
            cell = tbl.cell(ri, ci_logical)
            rs = cell_data.get('rowspan',1)
            cs = cell_data.get('colspan',1)
            if rs > 1 or cs > 1:
                end_row = min(ri+rs-1, n_rows-1)
                end_col = min(ci_logical+cs-1, n_cols-1)
                try: cell.merge(tbl.cell(end_row, end_col))
                except Exception: pass
                for rr in range(ri, ri+rs):
                    for cc in range(ci_logical, ci_logical+cs):
                        occupied[(rr,cc)] = True
            _format_cell(cell, cell_data, ri, ri == n_header - 1, inner_border_color, n_header)
            ci_logical += cs

def _format_cell(cell, data, ri, is_last_header, inner_border_color, n_header):
    # 背景
    bg = data.get('bgColor') or '#FFFFFF'
    cell.fill.solid()
    cell.fill.fore_color.rgb = hex_rgb(bg)

    cell.margin_left = emu(data.get('paddingLeft', 14))
    cell.margin_right = emu(14)
    cell.margin_top = emu(data.get('paddingTop', 8))
    cell.margin_bottom = emu(data.get('paddingTop', 8))
    cell.vertical_anchor = MSO_ANCHOR.TOP

    # === 罫線 ===
    if inner_border_color:
        # inner-table: 全方向に細罫線
        for d in ('L','R','T','B'):
            set_cell_border(cell, d, inner_border_color, 0.5)
    else:
        # outer info-table:
        # - header の bottom: 2px primary blue
        # - body row の bottom: 1px gray
        # - 縦/上罫線は無し (cleanな見た目)
        for d in ('L','R','T'):
            clear_cell_border(cell, d)
        if is_last_header:
            set_cell_border(cell, 'B', '#2563EB', 1.5)
        else:
            set_cell_border(cell, 'B', '#E5E5E5', 0.5)

    # PowerPoint互換: tcPr 内の要素順を OOXML スキーマ順に正規化
    reorder_tcPr(cell)

    # === セル内テキスト ===
    if data.get('hasBlockChildren'):
        # 空にする (overlay として別途レンダリングされる)
        cell.text_frame.clear()
        return
    if not data.get('runs'):
        # テキスト無しの場合は空のまま
        cell.text_frame.clear()
        return

    runs = data['runs']
    is_header = data.get('isHeader')
    is_row_label = 'row-label' in (data.get('classes',[]) or [])

    tf = cell.text_frame
    tf.word_wrap = True
    tf.clear()
    p = tf.paragraphs[0]
    fs = data['fontSize'] * PX_TO_PT

    first = True
    for r in runs:
        text = r['text']
        parts = text.split('\n')
        for pi, part in enumerate(parts):
            if pi > 0:
                p = tf.add_paragraph()
                first = True
            normalized = re.sub(r' +', ' ', part)
            if not normalized: continue
            run = p.add_run()
            run.text = normalized
            f = run.font

            if r.get('isPill'):
                run.text = ' ' + normalized + ' '
                f.name = 'Inter'
                f.size = Pt(r.get('fontSize', data['fontSize']) * PX_TO_PT)
                f.bold = True
                f.color.rgb = hex_rgb('#DC2626')
                set_run_highlight(run, '#FEE2E2')
            else:
                f.name = map_font(r.get('fontFamily',''))
                f.size = Pt(r.get('fontSize', data['fontSize']) * PX_TO_PT)
                # bold: header / row-label / strong
                f.bold = bool(r.get('bold', False)) or is_header or is_row_label
                f.italic = bool(r.get('italic', False))
                color = r.get('color')
                if not color:
                    if is_header: color = '#0F172A'
                    elif is_row_label: color = '#2563EB'
                    else: color = '#1A2538'
                try: f.color.rgb = hex_rgb(color)
                except Exception: f.color.rgb = hex_rgb('#1A2538')
            first = False

def normalize_page_header(elements):
    """compact-* 等の影響を受けた page-header の Y 座標を統一基準に修正する。
    item-id row, priority box, action-title, lead-in, page-header bottom border を
    すべて固定 Y で再配置 (高さは action-title の行数で動的)。
    """
    # item-id, priority, priority-border, action-title, lead-in, page-header-bottom を取得
    item_id_el = None
    priority_el = None
    priority_border = None
    action_title_el = None
    lead_in_el = None
    page_header_line = None
    for el in elements:
        role = el.get('role') or ''
        if role == 'item-id': item_id_el = el
        elif role == 'priority': priority_el = el
        elif role == 'priority-border': priority_border = el
        elif role == 'action-title': action_title_el = el
        elif role == 'lead-in': lead_in_el = el
        elif role == 'page-header-bottom': page_header_line = el

    # === 正規化 ===
    # meta-row 行: priority y=22 h=25, item-id y=28
    if item_id_el:
        item_id_el['y'] = 28
        item_id_el['h'] = 16
    if priority_el:
        # priority box は元の x/w を保持 (テキスト長による幅は維持)
        priority_el['y'] = 22
        priority_el['h'] = 25
    if priority_border:
        priority_border['y'] = 22
        priority_border['h'] = 25

    # action-title y=56 (1行 31, 2行 62, 3行 93 ... の高さは保持)
    at_top = 56
    at_bottom = at_top
    if action_title_el:
        # 元の高さは行数情報 → 保持
        action_title_el['y'] = at_top
        # h はそのまま
        at_bottom = at_top + action_title_el['h']

    # lead-in は action-title の直下 + 小ギャップ (6px)
    li_top = at_bottom + 6
    li_bottom = li_top
    if lead_in_el:
        lead_in_el['y'] = li_top
        li_bottom = li_top + lead_in_el['h']

    # page-header の下端は lead-in の下 + 14 (compact 時は -- 標準位置に上書き)
    header_bottom_y = li_bottom + 14 if lead_in_el else at_bottom + 14
    if page_header_line:
        page_header_line['y1'] = header_bottom_y
        page_header_line['y2'] = header_bottom_y

# === メイン構築 ===
def build_presentation(measurements, svg_dir, target=None):
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    # diagram counter (per slide)
    for sd in measurements:
        if target is not None and sd['idx'] not in target: continue

        slide = prs.slides.add_slide(blank)
        elements = sd['elements']

        # page-header 正規化 (compact-* の影響無視)
        normalize_page_header(elements)

        # 描画順 (奥→手前):
        # 1. 通常 shapes (cover-bg, takeaway-bg, diagram-bg, priority-border)
        # 2. lines
        # 3. outer tables (info-table)
        # 4. inline-banner overlays (banner-bg, banner-leftbar) - 外側tableの上
        # 5. inner tables (内側tableは外側の上に重ねる)
        # 6. images
        # 7. text (overlay も含めて最前面)

        # 1. 通常 shapes
        for el in elements:
            if el['type'] == 'shape' and 'inline-banner' not in (el.get('role') or ''):
                try: add_rect(slide, el)
                except Exception as e:
                    print(f"  S{sd['idx']} shape err: {e}")

        # 2. lines
        for el in elements:
            if el['type'] == 'line':
                try: add_line(slide, el)
                except Exception as e:
                    print(f"  S{sd['idx']} line err: {e}")

        # 3. outer tables
        for el in elements:
            if el['type'] == 'table' and el.get('role') == 'info-table':
                try: add_table_native(slide, el)
                except Exception as e:
                    print(f"  S{sd['idx']} outer table err: {e}")
                    import traceback; traceback.print_exc()

        # 4. inline-banner overlays
        for el in elements:
            if el['type'] == 'shape' and 'inline-banner' in (el.get('role') or ''):
                try: add_rect(slide, el)
                except Exception as e:
                    print(f"  S{sd['idx']} banner shape err: {e}")

        # 5. inner tables
        for el in elements:
            if el['type'] == 'table' and el.get('role') == 'inner-table':
                try: add_table_native(slide, el)
                except Exception as e:
                    print(f"  S{sd['idx']} inner table err: {e}")
                    import traceback; traceback.print_exc()

        # 6. images
        diagram_idx = 0
        for el in elements:
            if el['type'] == 'image':
                diagram_idx += 1
                try: add_image(slide, el, sd['idx'], diagram_idx, svg_dir)
                except Exception as e:
                    print(f"  S{sd['idx']} image err: {e}")

        # 7. text (overlay も最前面)
        for el in elements:
            if el['type'] == 'text':
                try: add_text_block(slide, el)
                except Exception as e:
                    print(f"  S{sd['idx']} text err: {e}")

    return prs


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser(description='Build PPTX from measurements.json')
    ap.add_argument('--measurements', required=True, help='Path to measurements.json')
    ap.add_argument('--svg-dir', required=True, help='Directory with slideXX_dN.png files')
    ap.add_argument('--out', required=True, help='Output .pptx path')
    ap.add_argument('--only', default=None,
                    help='Comma-sep list of slide indices to render (default: all)')
    args = ap.parse_args()

    measurements = json.loads(Path(args.measurements).read_text())
    target = None
    if args.only:
        target = {int(s) for s in args.only.split(',') if s.strip().isdigit()}
    prs = build_presentation(measurements, args.svg_dir, target)
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(out_path))
    print(f'  Saved {out_path} ({len(prs.slides)} slides)')
