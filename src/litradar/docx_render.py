"""正式 Word 排版：把 proposal.md 直接渲染成可提交的开题报告。

四套规范（与产品里可选的 A/B/C/D 一一对应）：

- ``a`` GB/T 7713.2—2022 学术论文式：五号宋体、三线表、篇名小二黑体。
- ``b`` 学位论文式：小四宋体、左侧装订边 3 cm、封面 + 页眉页码。
- ``c`` 开题报告式：小四宋体、中文“一、（一）”层级、基本信息表、全框线表格。
- ``d`` 国际 Research Proposal 式：Times New Roman 12 pt、英文页眉。

只做“内容 → 版式”，不改写正文事实。
"""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path

CN_NUM = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}

SPECS: dict[str, dict] = {
    "a": {
        "label": "GB/T 7713.2 学术论文式",
        "margins": (2.5, 2.5, 2.5, 2.5),
        "body": ("宋体", 10.5), "line": 1.5, "indent": 2,
        "title": ("黑体", 18), "meta": ("宋体", 9),
        "h1": ("黑体", 12), "h2": ("黑体", 10.5), "h3": ("黑体", 10.5),
        "h1_align": "left", "cover": False, "table": "three",
        "caption": 9, "ref": 9, "header": False,
    },
    "b": {
        "label": "学位论文式",
        "margins": (2.5, 2.5, 3.0, 2.5),
        "body": ("宋体", 12), "line": 1.5, "indent": 2,
        "title": ("黑体", 20), "meta": ("楷体", 12),
        "h1": ("黑体", 16), "h2": ("黑体", 14), "h3": ("黑体", 12),
        "h1_align": "center", "cover": True, "table": "three",
        "caption": 10.5, "ref": 10.5, "header": True,
    },
    "c": {
        "label": "开题报告式",
        "margins": (2.5, 2.5, 2.5, 2.5),
        "body": ("宋体", 12), "line": 1.5, "indent": 2,
        "title": ("黑体", 20), "meta": ("宋体", 12),
        "h1": ("黑体", 14), "h2": ("黑体", 12), "h3": ("黑体", 12),
        "h1_align": "left", "cover": True, "table": "grid",
        "caption": 10.5, "ref": 10.5, "header": False,
    },
    "d": {
        "label": "国际 Research Proposal 式",
        "margins": (2.54, 2.54, 2.54, 2.54),
        "body": ("Times New Roman", 12), "line": 1.5, "indent": 0,
        "title": ("Times New Roman", 16), "meta": ("Times New Roman", 10),
        "h1": ("Times New Roman", 13), "h2": ("Times New Roman", 12), "h3": ("Times New Roman", 12),
        "h1_align": "left", "cover": False, "table": "three",
        "caption": 10, "ref": 10.5, "header": True,
    },
}

STYLE_CHOICES = [(key, spec["label"]) for key, spec in SPECS.items()]


# ---------------------------------------------------------------- 基础构件
def _set_run(run, cn: str, size: float, bold: bool = False, italic: bool = False):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt

    run.font.name = "Times New Roman" if cn.startswith("Times") else cn
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    rpr = run._element.get_or_add_rPr()
    fonts = rpr.find(qn("w:rFonts"))
    if fonts is None:
        fonts = OxmlElement("w:rFonts")
        rpr.append(fonts)
    fonts.set(qn("w:eastAsia"), "宋体" if cn.startswith("Times") else cn)
    fonts.set(qn("w:ascii"), "Times New Roman" if cn.startswith("Times") else cn)
    fonts.set(qn("w:hAnsi"), "Times New Roman" if cn.startswith("Times") else cn)


def _para(doc, text: str, cn: str, size: float, *, align=None, indent: float = 0,
          before: float = 0, after: float = 0, line: float = 1.5,
          bold: bool = False, italic: bool = False, keep_next: bool = False):
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Pt

    p = doc.add_paragraph()
    p.alignment = align if align is not None else WD_ALIGN_PARAGRAPH.JUSTIFY
    fmt = p.paragraph_format
    fmt.space_before = Pt(before)
    fmt.space_after = Pt(after)
    fmt.line_spacing = line
    fmt.first_line_indent = Pt(size * indent)
    fmt.keep_with_next = keep_next
    if text:
        _set_run(p.add_run(text), cn, size, bold, italic)
    return p


def _heading(doc, text: str, level: int, cn: str, size: float, *, align=None,
             before: float = 12, after: float = 6):
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Pt

    p = doc.add_heading(level=level)
    p.alignment = align if align is not None else WD_ALIGN_PARAGRAPH.LEFT
    fmt = p.paragraph_format
    fmt.space_before = Pt(before)
    fmt.space_after = Pt(after)
    fmt.first_line_indent = Pt(0)
    fmt.keep_with_next = True
    fmt.line_spacing = 1.5
    _set_run(p.add_run(text), cn, size, True)
    return p


def _borders(table, top=8, bottom=8, header=4, inner=None, color="000000"):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    el = OxmlElement("w:tblBorders")
    for edge, size in (("top", top), ("left", inner), ("bottom", bottom),
                       ("right", inner), ("insideH", inner), ("insideV", inner)):
        node = OxmlElement(f"w:{edge}")
        if size:
            node.set(qn("w:val"), "single")
            node.set(qn("w:sz"), str(size))
            node.set(qn("w:color"), color)
        else:
            node.set(qn("w:val"), "none")
            node.set(qn("w:sz"), "0")
        el.append(node)
    table._tbl.tblPr.append(el)


def _cell(cell, text: str, cn: str, size: float, *, bold=False, align=None):
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Pt

    p = cell.paragraphs[0]
    p.alignment = align if align is not None else WD_ALIGN_PARAGRAPH.LEFT
    fmt = p.paragraph_format
    fmt.first_line_indent = Pt(0)
    fmt.space_before = Pt(2)
    fmt.space_after = Pt(2)
    fmt.line_spacing = 1.0
    _set_run(p.add_run(text), cn, size, bold)


def _table(doc, rows: list[list[str]], spec: dict, *, width_cm: float = 16.0):
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Cm

    if not rows:
        return None
    cols = max(len(r) for r in rows)
    table = doc.add_table(rows=1, cols=cols)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    grid = spec["table"] == "grid"
    _borders(table, top=8, bottom=8, header=4, inner=(4 if grid else None))
    head = table.rows[0]
    head._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
    col_w = width_cm / cols
    for index in range(cols):
        cell = head.cells[index]
        cell.width = Cm(col_w)
        _cell(cell, rows[0][index] if index < len(rows[0]) else "",
              "宋体", spec["caption"], bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)
        tcpr = cell._tc.get_or_add_tcPr()
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear")
        shd.set(qn("w:fill"), "F2F2F2" if grid else "D9D9D9")
        tcpr.append(shd)
    for row in rows[1:]:
        tr = table.add_row()
        tr._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
        for index in range(cols):
            cell = tr.cells[index]
            cell.width = Cm(col_w)
            text = row[index] if index < len(row) else ""
            align = WD_ALIGN_PARAGRAPH.CENTER if index == 0 else WD_ALIGN_PARAGRAPH.LEFT
            _cell(cell, text, "宋体", spec["caption"], align=align)
    return table


def _page_field(paragraph, size: float = 9):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    run = paragraph.add_run()
    _set_run(run, "宋体", size)
    field = OxmlElement("w:fldSimple")
    field.set(qn("w:instr"), " PAGE ")
    paragraph._p.append(field)


def _bottom_border(paragraph):
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    ppr = paragraph._p.get_or_add_pPr()
    bdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "4")
    bottom.set(qn("w:space"), "1")
    bottom.set(qn("w:color"), "000000")
    bdr.append(bottom)
    ppr.append(bdr)


def _setup(doc, spec: dict, title: str):
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor

    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    top, bottom, left, right = spec["margins"]
    section.top_margin = Cm(top)
    section.bottom_margin = Cm(bottom)
    section.left_margin = Cm(left)
    section.right_margin = Cm(right)

    normal = doc.styles["Normal"]
    cn, size = spec["body"]
    normal.font.name = "Times New Roman" if cn.startswith("Times") else cn
    normal.font.size = Pt(size)
    rpr = normal.element.get_or_add_rPr()
    fonts = rpr.find(qn("w:rFonts"))
    if fonts is None:
        fonts = OxmlElement("w:rFonts")
        rpr.append(fonts)
    fonts.set(qn("w:eastAsia"), "宋体" if cn.startswith("Times") else cn)
    normal.paragraph_format.line_spacing = spec["line"]
    normal.paragraph_format.space_before = Pt(0)
    normal.paragraph_format.space_after = Pt(0)
    normal.paragraph_format.first_line_indent = Pt(size * spec["indent"])

    for name in ("Heading 1", "Heading 2", "Heading 3"):
        style = doc.styles[name]
        style.font.name = "Times New Roman"
        style.font.bold = True
        style.font.color.rgb = RGBColor(0, 0, 0)
        hr = style.element.get_or_add_rPr()
        hf = hr.find(qn("w:rFonts"))
        if hf is None:
            hf = OxmlElement("w:rFonts")
            hr.append(hf)
        hf.set(qn("w:eastAsia"), "黑体" if not spec["body"][0].startswith("Times") else "宋体")

    if spec["header"]:
        head = section.header.paragraphs[0]
        head.alignment = WD_ALIGN_PARAGRAPH.CENTER
        head.paragraph_format.first_line_indent = Pt(0)
        _set_run(head.add_run(title[:60]), "宋体", 9)
        _bottom_border(head)
    foot = section.footer.paragraphs[0]
    foot.alignment = WD_ALIGN_PARAGRAPH.CENTER
    foot.paragraph_format.first_line_indent = Pt(0)
    _page_field(foot)


# ---------------------------------------------------------------- Markdown 解析
LIST_RE = re.compile(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$")
IMG_RE = re.compile(r"^!\[(.*?)\]\((.*?)\)\s*$")


def _clean(text: str) -> str:
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = text.replace("**", "").replace("`", "")
    return text.strip()


def _renumber(text: str) -> str:
    match = re.match(r"^([一二三四五六七八九十]+)、\s*(.*)$", text)
    if match:
        return f"{CN_NUM.get(match.group(1), 1)}  {match.group(2)}"
    return text


def _cn_ordinal(number: int) -> str:
    names = ["一", "二", "三", "四", "五", "六", "七", "八", "九", "十"]
    return names[number - 1] if 1 <= number <= 10 else str(number)


def _cn_subsection(text: str) -> str:
    """C 式：``1.2 研究现状`` → ``（二）研究现状``。"""
    match = re.match(r"^\d+\.(\d+)\s+(.*)$", text)
    if match:
        return f"（{_cn_ordinal(int(match.group(1)))}）{match.group(2)}"
    return text


def _split(md: str) -> tuple[str, list[str], list[str]]:
    title = ""
    head: list[str] = []
    body: list[str] = []
    in_body = False
    for raw in md.splitlines():
        line = raw.rstrip()
        if line.strip() == "---" and not in_body:
            in_body = True
            continue
        if not in_body:
            if line.startswith("# ") and not title:
                title = _clean(line[2:])
                continue
            if line.strip():
                head.append(_clean(line))
            continue
        body.append(line)
    return title, head, body


def _meta_pairs(head: list[str]) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    for line in head:
        for part in re.split(r"\s{2,}|　　", line):
            part = part.strip()
            if not part:
                continue
            if "：" in part:
                key, value = part.split("：", 1)
                pairs.append((key.strip(), value.strip()))
            elif ":" in part and not part.startswith("http"):
                key, value = part.split(":", 1)
                pairs.append((key.strip(), value.strip()))
    return pairs


def _cover(doc, spec: dict, title: str, head: list[str], *, school: str, college: str,
           major: str, author: str, student_id: str, subtitle: str):
    from docx.enum.text import WD_ALIGN_PARAGRAPH

    school = school or "兰州大学"
    _para(doc, "", "宋体", 12, line=1.0, after=0)
    _para(doc, school, "黑体", 26, align=WD_ALIGN_PARAGRAPH.CENTER, after=30, line=1.2)
    _para(doc, subtitle or "本科毕业论文（设计）开题报告", "黑体", 22, bold=True,
          align=WD_ALIGN_PARAGRAPH.CENTER, after=36, line=1.3)
    _para(doc, title, "黑体", spec["title"][1], bold=True, align=WD_ALIGN_PARAGRAPH.CENTER,
          after=40, line=1.4)
    info = [("学　　院", college or "（待填）"), ("专　　业", major or "（待填）"),
            ("申 请 人", author or "（待填）"), ("学　　号", student_id or "（待填）")]
    for key, value in info:
        _para(doc, f"{key}：{value}", "楷体", 14, align=WD_ALIGN_PARAGRAPH.CENTER,
              after=10, line=1.5)
    _para(doc, date.today().strftime("%Y 年 %m 月"), "楷体", 14,
          align=WD_ALIGN_PARAGRAPH.CENTER, before=30, after=0, line=1.5)
    doc.add_page_break()


def _emit_body(doc, spec: dict, body: list[str], *, base_dir: Path | None,
               table_width: float, style_key: str):
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Cm

    cn, size = spec["body"]
    index = 0
    rows: list[list[str]] = []

    def flush():
        nonlocal rows
        if rows:
            _table(doc, rows, spec, width_cm=table_width)
            _para(doc, "", cn, size, line=1.0, after=0)
            rows = []

    while index < len(body):
        line = body[index].rstrip()
        stripped = line.strip()
        if not stripped:
            flush()
            index += 1
            continue
        if stripped.startswith("```"):
            flush()
            index += 1
            continue
        if stripped.startswith("|"):
            cells = [c.strip() for c in stripped.strip("|").split("|")]
            if all(re.fullmatch(r"[-: ]*", c or "") for c in cells):
                index += 1
                continue
            rows.append([_clean(c) for c in cells])
            index += 1
            continue
        flush()
        if stripped.startswith("#### "):
            _heading(doc, _clean(stripped[5:]), 3, spec["h3"][0], spec["h3"][1], before=9, after=4)
            index += 1
            continue
        if stripped.startswith("### "):
            text = _clean(stripped[4:])
            if style_key == "c":
                text = _cn_subsection(text)
            _heading(doc, text, 2, spec["h2"][0], spec["h2"][1], before=10, after=5)
            index += 1
            continue
        if stripped.startswith("## "):
            text = _clean(stripped[3:])
            if style_key == "a":
                text = _renumber(text)
            align = WD_ALIGN_PARAGRAPH.CENTER if spec["h1_align"] == "center" else WD_ALIGN_PARAGRAPH.LEFT
            _heading(doc, text, 1, spec["h1"][0], spec["h1"][1], align=align,
                     before=14 if style_key != "b" else 18, after=8)
            index += 1
            continue
        if stripped.startswith(">"):
            _para(doc, _clean(stripped.lstrip("> ")), "楷体", size, indent=0, after=4)
            index += 1
            continue
        image = IMG_RE.match(stripped)
        if image and base_dir is not None:
            alt, src = image.group(1), image.group(2)
            path = (base_dir / src).resolve()
            if path.exists():
                doc.add_picture(str(path), width=Cm(min(14.0, table_width)))
                doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
                if alt:
                    _para(doc, alt, "宋体", spec["caption"], align=WD_ALIGN_PARAGRAPH.CENTER,
                          indent=0, before=4, after=6, line=1.0)
                index += 1
                continue
        item = LIST_RE.match(line)
        if item:
            marker = item.group(2)
            text = _clean(item.group(3))
            if re.match(r"\d", marker):
                text = f"{marker.rstrip('.)')}. {text}"
                _para(doc, text, cn, size, indent=0, after=2)
            else:
                paragraph = doc.add_paragraph(style="List Bullet")
                paragraph.paragraph_format.line_spacing = spec["line"]
                paragraph.paragraph_format.first_line_indent = Cm(0)
                _set_run(paragraph.add_run(text), cn, size)
            index += 1
            continue
        _para(doc, _clean(stripped), cn, size, indent=spec["indent"])
        index += 1
    flush()


def render(md_text: str, out_path: Path, *, style: str = "c", title: str = "",
           author: str = "", student_id: str = "", school: str = "", college: str = "",
           major: str = "", subtitle: str = "", base_dir: Path | None = None) -> Path:
    """把 Markdown 渲染成正式 docx，返回写入路径。"""
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH

    key = (style or "c").lower()
    spec = SPECS.get(key, SPECS["c"])
    md_title, head, body = _split(md_text)
    doc_title = title or md_title or "开题报告"

    doc = Document()
    doc.core_properties.title = doc_title
    doc.core_properties.author = author or ""
    _setup(doc, spec, doc_title)

    usable = 21.0 - spec["margins"][2] - spec["margins"][3]

    if spec["cover"]:
        _cover(doc, spec, doc_title, head, school=school, college=college,
               major=major, author=author, student_id=student_id, subtitle=subtitle)
    else:
        cn, size = spec["title"]
        if key == "d":
            _para(doc, "Research Proposal", "Times New Roman", 10, italic=True,
                  align=WD_ALIGN_PARAGRAPH.RIGHT, indent=0, after=6, line=1.0)
        _para(doc, doc_title, cn, size, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER,
              indent=0, after=10, line=1.3)
        if head:
            for line in head:
                _para(doc, line, spec["meta"][0], spec["meta"][1], indent=0,
                      align=WD_ALIGN_PARAGRAPH.CENTER, after=2, line=1.2)
            _para(doc, "", cn, spec["body"][1], indent=0, after=0, line=1.0)

    _emit_body(doc, spec, body, base_dir=base_dir, table_width=usable - 0.4, style_key=key)
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(out_path)
    return out_path
