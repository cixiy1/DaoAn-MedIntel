"""按比赛模板填充 docx 的小工具集。

模板正文是一个单列表格充当页框，因此内容要按「行」组织：每章一行，
行内放段落与嵌套表格。这里只做三件事：改行、塞段落、塞表格。
"""
from __future__ import annotations

import copy
import re

from docx.enum.table import WD_ALIGN_VERTICAL
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor, Twips

FRAME_WIDTH = 8199  # 模板页框内宽（twips），表格宽度按此分配


# ---------------------------------------------------------------------------
# 文本
# ---------------------------------------------------------------------------
def _add_runs(par, text: str, *, size: float, font: str, bold: bool = False, color: str | None = None) -> None:
    """支持 **加粗** 行内标记。"""
    for i, chunk in enumerate(re.split(r"\*\*(.+?)\*\*", text)):
        if not chunk:
            continue
        run = par.add_run(chunk)
        run.font.size = Pt(size)
        run.font.name = font
        run.font.bold = bold or (i % 2 == 1)
        rPr = run._element.get_or_add_rPr()
        rFonts = rPr.find(qn("w:rFonts"))
        if rFonts is None:
            rFonts = OxmlElement("w:rFonts")
            rPr.insert(0, rFonts)
        rFonts.set(qn("w:eastAsia"), font)
        rFonts.set(qn("w:ascii"), font)
        rFonts.set(qn("w:hAnsi"), font)
        rFonts.set(qn("w:hint"), "eastAsia")
        if color:
            run.font.color.rgb = RGBColor.from_string(color)


def _fmt_par(
    par,
    *,
    size: float,
    first_line_chars: int = 0,
    line: int = 340,
    before: int = 0,
    after: int = 0,
    align=WD_ALIGN_PARAGRAPH.JUSTIFY,
) -> None:
    pPr = par._p.get_or_add_pPr()

    spacing = pPr.find(qn("w:spacing"))
    if spacing is None:
        spacing = OxmlElement("w:spacing")
        pPr.append(spacing)
    spacing.set(qn("w:line"), str(line))
    spacing.set(qn("w:lineRule"), "exact")
    spacing.set(qn("w:before"), str(before))
    spacing.set(qn("w:after"), str(after))

    ind = pPr.find(qn("w:ind"))
    if first_line_chars:
        if ind is None:
            ind = OxmlElement("w:ind")
            pPr.append(ind)
        ind.set(qn("w:firstLineChars"), str(first_line_chars * 100))
        ind.set(qn("w:firstLine"), str(int(size * 20 * first_line_chars)))
    elif ind is not None:
        pPr.remove(ind)

    par.alignment = align


def clear_cell(cell) -> None:
    tc = cell._tc
    for child in list(tc):
        if child.tag in (qn("w:p"), qn("w:tbl")):
            tc.remove(child)


def add_par(
    cell,
    text: str,
    *,
    size: float = 10.5,
    font: str = "宋体",
    bold: bool = False,
    indent: int = 2,
    line: int = 340,
    before: int = 0,
    after: int = 0,
    align=WD_ALIGN_PARAGRAPH.JUSTIFY,
    color: str | None = None,
):
    par = cell.add_paragraph()
    par.paragraph_format.space_before = Pt(0)
    par.paragraph_format.space_after = Pt(0)
    _fmt_par(par, size=size, first_line_chars=indent, line=line, before=before, after=after, align=align)
    _add_runs(par, text, size=size, font=font, bold=bold, color=color)
    return par


def add_sub_title(cell, text: str):
    return add_par(
        cell, text, size=10.5, bold=True, indent=0,
        before=140, after=60, align=WD_ALIGN_PARAGRAPH.LEFT,
    )


def add_caption(cell, text: str):
    """表格标题：小五号、左对齐、深灰，放在表格上方，并跟表格同页。"""
    par = add_par(
        cell, text, size=9, indent=0, before=140, after=60,
        align=WD_ALIGN_PARAGRAPH.LEFT, color="3F4F45",
    )
    par.paragraph_format.keep_with_next = True
    return par


# ---------------------------------------------------------------------------
# 表格
# ---------------------------------------------------------------------------
def _ensure_tblw(tbl, width: int) -> None:
    tblPr = tbl._tbl.tblPr
    tblW = tblPr.find(qn("w:tblW"))
    if tblW is None:
        tblW = OxmlElement("w:tblW")
        tblPr.insert_element_before(
            tblW, "w:jc", "w:tblCellSpacing", "w:tblInd", "w:tblBorders", "w:shd",
            "w:tblLayout", "w:tblCellMar", "w:tblLook",
        )
    tblW.set(qn("w:type"), "dxa")
    tblW.set(qn("w:w"), str(width))


def _shade(cell, fill: str) -> None:
    """底色必须插在 tcBorders 之后、vAlign 之前，顺序错了 Word 会报文档损坏。"""
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    tcPr.insert_element_before(
        shd, "w:noWrap", "w:tcMar", "w:textDirection", "w:tcFitText", "w:vAlign", "w:hideMark",
    )


def _borders(tbl, color: str = "595959", sz: int = 4) -> None:
    """显式给边框：模板里的 Table Grid 样式不带线，只靠样式名会渲染成无线表。"""
    tblPr = tbl._tbl.tblPr
    old = tblPr.find(qn("w:tblBorders"))
    if old is not None:
        tblPr.remove(old)
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), str(sz))
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), color)
        borders.append(el)
    tblPr.insert_element_before(borders, "w:shd", "w:tblLayout", "w:tblCellMar", "w:tblLook",
                                "w:tblCaption", "w:tblDescription", "w:tblPrChange")


def _cell_margins(tbl, left: int = 100, right: int = 100, top: int = 20, bottom: int = 20) -> None:
    tblPr = tbl._tbl.tblPr
    mar = OxmlElement("w:tblCellMar")
    for edge, val in (("top", top), ("left", left), ("bottom", bottom), ("right", right)):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:w"), str(val))
        el.set(qn("w:type"), "dxa")
        mar.append(el)
    tblPr.insert_element_before(mar, "w:tblLook", "w:tblCaption", "w:tblDescription", "w:tblPrChange")


def _row_props(row, *, header: bool = False) -> None:
    """行不跨页；表头行跨页重复。"""
    trPr = row._tr.get_or_add_trPr()
    cant = OxmlElement("w:cantSplit")
    trPr.insert_element_before(cant, "w:trHeight", "w:tblHeader", "w:tblCellSpacing", "w:jc", "w:hidden")
    if header:
        hdr = OxmlElement("w:tblHeader")
        trPr.insert_element_before(hdr, "w:tblCellSpacing", "w:jc", "w:hidden")


def add_table(
    doc,
    cell,
    headers: list[str],
    rows: list[list[str]],
    ratios: list[float],
    *,
    font_pt: float = 9,
    center_cols: tuple[int, ...] = (0,),
):
    """在单元格里放一张嵌套表格；宽度按 ratios 分配页框内宽。"""
    total = sum(ratios)
    widths = [max(760, int(FRAME_WIDTH * r / total)) for r in ratios]
    scale = FRAME_WIDTH / sum(widths)
    widths = [int(w * scale) for w in widths]
    widths[-1] = FRAME_WIDTH - sum(widths[:-1])
    tbl = cell.add_table(rows=len(rows) + 1, cols=len(headers))
    tbl.style = doc.styles["Table Grid"]
    tbl.autofit = False
    _ensure_tblw(tbl, FRAME_WIDTH)
    for idx, w in enumerate(widths):
        tbl.columns[idx].width = Twips(w)

    _borders(tbl)
    _cell_margins(tbl)
    for r_idx, values in enumerate([headers] + rows):
        row = tbl.rows[r_idx]
        for c_idx, value in enumerate(values):
            c = row.cells[c_idx]
            c.width = Twips(widths[c_idx])
            c.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            par = c.paragraphs[0]
            par.paragraph_format.space_before = Pt(1)
            par.paragraph_format.space_after = Pt(1)
            _fmt_par(
                par, size=font_pt, first_line_chars=0, line=int(font_pt * 20 * 1.4),
                before=20, after=20,
                align=WD_ALIGN_PARAGRAPH.CENTER if c_idx in center_cols else WD_ALIGN_PARAGRAPH.LEFT,
            )
            bold = r_idx == 0
            _add_runs(par, str(value), size=font_pt, font="宋体", bold=bold)
            if r_idx == 0:
                _shade(c, "E9F0EB")
        _row_props(row, header=(r_idx == 0))

    # 去掉 add_table 留下的空段：两个 17pt 的空行会让表格后面出现大片空白。
    # 只清「最后一张表之后」的段落——按第一张表判断会把后面新加的正文一起删掉。
    tc = cell._tc
    last_tbl = tc.findall(qn("w:tbl"))[-1]
    seen = False
    for child in list(tc):
        if child is last_tbl:
            seen = True
            continue
        if seen and child.tag == qn("w:p"):
            tc.remove(child)

    tail = cell.add_paragraph()
    tail.paragraph_format.space_before = Pt(0)
    tail.paragraph_format.space_after = Pt(0)
    _fmt_par(tail, size=6, line=120)
    return tbl


# ---------------------------------------------------------------------------
# 组装
# ---------------------------------------------------------------------------
def fill_frame(doc, blocks: list[tuple], *, body_size: float = 10.5) -> None:
    """按 blocks 重写页框表格。

    blocks 元素：
        ("h", 标题)                    新的一章（独立一行）
        ("p", 正文)                    段落，首行缩进 2 字符
        ("sub", 小标题)                加粗、不缩进
        ("t", 标题, 表头, 数据, 比例)  表格（自带标题）
        ("note", 文字)                 小五号说明
    """
    tbl = doc.tables[0]
    trs = tbl._tbl.findall(qn("w:tr"))
    head_tpl = copy.deepcopy(trs[0])
    body_tpl = copy.deepcopy(trs[1])
    for tr in trs:
        tbl._tbl.remove(tr)

    section = None
    for block in blocks:
        if block[0] == "h":
            tbl._tbl.append(copy.deepcopy(head_tpl))
            cell = tbl.rows[-1].cells[0]
            clear_cell(cell)
            par = cell.add_paragraph()
            _fmt_par(par, size=12, line=320, before=80, after=80, align=WD_ALIGN_PARAGRAPH.CENTER)
            _add_runs(par, block[1], size=12, font="楷体", bold=True)
            section = None
            continue

        if section is None:
            tbl._tbl.append(copy.deepcopy(body_tpl))
            section = tbl.rows[-1].cells[0]
            clear_cell(section)

        if block[0] == "p":
            add_par(section, block[1], size=body_size)
        elif block[0] == "sub":
            add_sub_title(section, block[1])
        elif block[0] == "note":
            add_par(section, block[1], size=9, indent=0, color="4A5B50")
        elif block[0] == "t":
            _, caption, headers, rows, ratios = block
            add_caption(section, caption)
            add_table(doc, section, headers, rows, ratios)
