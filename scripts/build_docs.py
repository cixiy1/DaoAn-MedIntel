"""按比赛模板重写两份提交文档（附件2 / 附件3）。

模板的封面、页框、字体与图位都保留，只替换正文与附图：
  1. 页框表格按章节重建；
  2. 页框之后的「附图 / 附录」整段重写，图片换成与当前实现一致的版本。

用法：python scripts/build_docs.py [a2|a3|all]
"""
from __future__ import annotations

import importlib
import os
import shutil
import sys

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, "docs")
FIGS = os.path.join(DOCS, "assets", "docx_figs")

from docx_kit import fill_frame  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# 页框内宽 8199 twips，单元格左右各留 100 twips 边距 → 可用约 14.11cm。
# 图片按 14.0cm 排，留一点余量，避免顶出页框边线。
FIG_WIDTH = Cm(14.0)


def _body_par(doc, text: str, *, size: float = 10.5, indent: int = 2, align=WD_ALIGN_PARAGRAPH.JUSTIFY,
              before: int = 0, after: int = 0, bold: bool = False, font: str = "宋体", color: str | None = None):
    from docx_kit import _add_runs, _fmt_par

    par = doc.add_paragraph()
    _fmt_par(par, size=size, first_line_chars=indent, line=int(size * 20 * 1.62), before=before, after=after, align=align)
    _add_runs(par, text, size=size, font=font, bold=bold, color=color)
    return par


def _section_title(doc, text: str):
    from docx_kit import _add_runs, _fmt_par

    par = doc.add_paragraph()
    _fmt_par(par, size=13, first_line_chars=0, line=360, before=240, after=140, align=WD_ALIGN_PARAGRAPH.LEFT)
    _add_runs(par, text, size=13, font="楷体", bold=True)


def _page_break_before_table(doc) -> None:
    """封面单独一页：页框表格前需要一个分页段。

    模板本身可能已经带了一个（段前分页），这时不能再插第二个——两个连续的分页段
    会在封面后多出一张空白页。所以先看表格前一个元素是不是已经带分页。
    """
    tbl = doc.tables[0]._tbl
    prev = tbl.getprevious()
    if prev is not None and prev.tag == qn("w:p"):
        pPr = prev.find(qn("w:pPr"))
        if pPr is not None and pPr.find(qn("w:pageBreakBefore")) is not None:
            return
    par = doc.add_paragraph()
    # 用段落属性而不是插入分页符：分页符在部分渲染器里会被忽略
    par.paragraph_format.page_break_before = True
    par.paragraph_format.space_before = Pt(0)
    par.paragraph_format.space_after = Pt(0)
    run = par.add_run()
    run.font.size = Pt(1)
    tbl.addprevious(par._p)


def _clear_after_table(doc) -> None:
    body = doc.element.body
    tbl = doc.tables[0]._tbl
    started = False
    for child in list(body):
        if child is tbl:
            started = True
            continue
        if started and child.tag != qn("w:sectPr"):
            body.remove(child)


def _add_figure(doc, name: str, caption: str) -> None:
    path = os.path.join(FIGS, name)
    par = doc.add_paragraph()
    par.alignment = WD_ALIGN_PARAGRAPH.CENTER
    par.paragraph_format.space_before = Pt(6)
    par.paragraph_format.space_after = Pt(2)
    # 图片单独成行时不能被页边切断：段中不分页，且与图注同页。
    par.paragraph_format.keep_together = True
    par.paragraph_format.keep_with_next = True
    par.add_run().add_picture(path, width=FIG_WIDTH)
    cap = _body_par(doc, caption, size=9, indent=0, align=WD_ALIGN_PARAGRAPH.CENTER,
                    before=2, after=180, color="3F4F45")
    cap.paragraph_format.keep_together = True


def prune_media(path: str) -> None:
    """删掉模板里没用上的旧图：python-docx 只增不删，留着白占体积。"""
    import zipfile

    from lxml import etree

    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        doc = z.read("word/document.xml")
        rels_name = "word/_rels/document.xml.rels"
        rels = z.read(rels_name)
        payload = {n: z.read(n) for n in names}

    root_doc = etree.fromstring(doc)
    used = set()
    for el in root_doc.iter():
        for k, v in el.attrib.items():
            if k.endswith("}embed") or k.endswith("}id") or k.endswith("}link"):
                used.add(v)

    root = etree.fromstring(rels)
    drop = []
    for rel in list(root):
        target = rel.get("Target", "")
        if target.startswith("media/") and rel.get("Id") not in used:
            drop.append("word/" + target)
            root.remove(rel)
    if not drop:
        return

    new_rels = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for n in names:
            if n in drop:
                continue
            z.writestr(n, new_rels if n == rels_name else payload[n])
    print(f"  清理未引用图片 {len(drop)} 个")


def build(src: str, out: str, content_module: str, figures: list[tuple[str, str]], appendix: list[str]) -> None:
    mod = importlib.import_module(content_module)
    doc = Document(src)
    fill_frame(doc, mod.BLOCKS)
    _page_break_before_table(doc)
    _clear_after_table(doc)

    _section_title(doc, "附图")
    for name, caption in figures:
        _add_figure(doc, name, caption)

    _section_title(doc, "附录")
    for text in appendix:
        if text.startswith("# "):
            _body_par(doc, text[2:], size=10.5, indent=0, bold=True, before=120, after=40,
                      align=WD_ALIGN_PARAGRAPH.LEFT)
        else:
            _body_par(doc, text)

    doc.save(out)
    prune_media(out)
    print(f"{os.path.basename(out)}  {os.path.getsize(out) // 1024}KB  "
          f"段落 {len(doc.paragraphs)}  表格 {len(doc.tables)}")


A2_FIGS = [
    ("fig1_architecture.png", "图 1　总体架构与安全分层：三层防护横贯同一请求链路，安全动作先于业务逻辑执行。"),
    ("fig2_security_loop.png", "图 2　安全验证闭环：每条防护措施都配一条可重放的攻击用例与对应的审计证据。"),
]

A2_APPENDIX = [
    "# 一、复现方式",
    "安全用例：在项目根目录执行 python scripts/security_demo.py，默认跑完 10 条用例并打印响应与审计记录；"
    "加 --json 参数可导出结构化结果，便于归档或比对。",
    "功能回归：python scripts/selftest.py，覆盖 29 项，全部通过时退出码为 0。",
    "# 二、材料清单",
    "安全测试记录：见正文表 6-1、表 6-2，原始输出保存在 data/ 目录（运行后生成）。",
    "官方代码安全检查报告：决赛前提交源码后生成，随本说明书的补充材料一同归档。",
    "# 三、口径说明",
    "正文所列状态码、响应文案、审计字段均取自代码实际输出；未实测的指标（拒识率、误拒率、"
    "渗透测试结论）标注为待办，不做估算，也不写成已完成。",
]


def main() -> int:
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    if which in ("a2", "all"):
        build(
            os.path.join(DOCS, "_template", "a2.docx"),
            os.path.join(DOCS, "附件2-安全架构专项设计说明书.docx"),
            "content_a2",
            A2_FIGS,
            A2_APPENDIX,
        )
    if which in ("a3", "all"):
        from build_docs_a3 import A3_APPENDIX, A3_FIGS

        build(
            os.path.join(DOCS, "_template", "a3.docx"),
            os.path.join(DOCS, "附件3-项目作品说明文档.docx"),
            "content_a3",
            A3_FIGS,
            A3_APPENDIX,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
