"""Пояснительная записка к курсовому проекту «Флорачек» по СТ КазНИТУ-09-2023."""
import re
import sys

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_COLOR_INDEX, WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Mm, Pt

FIG = "fig/"
FONT = "Times New Roman"
INDENT = Cm(1.25)
TEXT_W = Mm(170)  # 210 − 30 − 10

doc = Document()

# ---------------------------------------------------------------- стили
def set_font(obj, size=None, bold=None, italic=None, name=FONT):
    f = obj.font
    f.name = name
    if size:
        f.size = Pt(size)
    if bold is not None:
        f.bold = bold
    if italic is not None:
        f.italic = italic
    rpr = obj.element.get_or_add_rPr() if hasattr(obj, "element") else obj._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    for a in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rfonts.set(qn(a), name)
    for a in ("w:asciiTheme", "w:hAnsiTheme", "w:cstheme", "w:eastAsiaTheme"):
        if rfonts.get(qn(a)) is not None:
            del rfonts.attrib[qn(a)]


st = doc.styles
normal = st["Normal"]
set_font(normal, 14)
pf = normal.paragraph_format
pf.first_line_indent = INDENT
pf.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
pf.space_before = Pt(0)
pf.space_after = Pt(0)
pf.line_spacing = 1.0
pf.widow_control = True

for name, before, after in (("Heading 1", 0, 14), ("Heading 2", 28, 14)):
    h = st[name]
    set_font(h, 14, bold=True)
    h.font.color.rgb = None
    h.font.italic = False
    rpr = h.element.get_or_add_rPr()
    color = rpr.find(qn("w:color"))
    if color is not None:
        rpr.remove(color)
    hp = h.paragraph_format
    hp.first_line_indent = INDENT
    hp.left_indent = Cm(0)
    hp.alignment = WD_ALIGN_PARAGRAPH.LEFT
    hp.space_before = Pt(before)
    hp.space_after = Pt(after)
    hp.line_spacing = 1.0
    hp.keep_with_next = True
    hp.page_break_before = name == "Heading 1"

for name, ind in (("TOC 1", 0), ("TOC 2", 0.5)):
    try:
        t = st[name]
    except KeyError:
        from docx.enum.style import WD_STYLE_TYPE
        t = st.add_style(name, WD_STYLE_TYPE.PARAGRAPH)
    t.base_style = normal
    set_font(t, 14)
    t.paragraph_format.first_line_indent = Cm(0)
    t.paragraph_format.left_indent = Cm(ind)
    t.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    t.paragraph_format.tab_stops.add_tab_stop(TEXT_W, WD_TAB_ALIGNMENT.RIGHT)

sec = doc.sections[0]
sec.page_width, sec.page_height = Mm(210), Mm(297)
sec.top_margin, sec.bottom_margin = Mm(20), Mm(25)
sec.left_margin, sec.right_margin = Mm(30), Mm(10)
sec.footer_distance = Mm(12)

# ---------------------------------------------------------------- ссылки на литературу
REFS = {}
ORDER = []
SOURCES = {
    "stkaznitu": "СТ КазНИТУ-09-2023. Работы учебные. Общие требования к построению, изложению, оформлению и содержанию текстового и графического материала. – Алматы: КазНИТУ им. К.И. Сатпаева, 2023. – 49 с.",
    "jurafsky": "Jurafsky D., Martin J.H. Speech and Language Processing: An Introduction to Natural Language Processing, Computational Linguistics, and Speech Recognition. – 3rd ed. draft. – Stanford University, 2024. – URL: https://web.stanford.edu/~jurafsky/slp3/ (дата обращения: 10.12.2026).",
    "whisper": "Radford A., Kim J.W., Xu T., Brockman G., McLeavey C., Sutskever I. Robust Speech Recognition via Large-Scale Weak Supervision // Proceedings of the 40th International Conference on Machine Learning. – 2023. – P. 28492–28518.",
    "transformer": "Vaswani A., Shazeer N., Parmar N., Uszkoreit J., Jones L., Gomez A.N., Kaiser Ł., Polosukhin I. Attention Is All You Need // Advances in Neural Information Processing Systems 30. – 2017. – P. 5998–6008.",
    "gpt3": "Brown T.B., Mann B., Ryder N. et al. Language Models are Few-Shot Learners // Advances in Neural Information Processing Systems 33. – 2020. – P. 1877–1901.",
    "anthropic": "Anthropic. Claude API Documentation: Structured outputs. – URL: https://docs.anthropic.com (дата обращения: 10.12.2026).",
    "fasterwhisper": "SYSTRAN. faster-whisper: Faster Whisper transcription with CTranslate2. – URL: https://github.com/SYSTRAN/faster-whisper (дата обращения: 10.12.2026).",
    "qwen": "Qwen Team. Qwen3 Technical Report // arXiv preprint arXiv:2505.09388. – 2025.",
    "ollama": "Ollama. Get up and running with large language models locally: документация. – URL: https://github.com/ollama/ollama (дата обращения: 10.12.2026).",
    "rapidfuzz": "Bachmann M. RapidFuzz: Rapid fuzzy string matching in Python. – URL: https://github.com/rapidfuzz/RapidFuzz (дата обращения: 10.12.2026).",
    "levenshtein": "Левенштейн В.И. Двоичные коды с исправлением выпадений, вставок и замещений символов // Доклады Академии наук СССР. – 1965. – Т. 163, № 4. – С. 845–848.",
    "aiogram": "aiogram 3: Modern and fully asynchronous framework for Telegram Bot API. – URL: https://docs.aiogram.dev (дата обращения: 10.12.2026).",
    "postgres": "PostgreSQL 17 Documentation. – The PostgreSQL Global Development Group. – URL: https://www.postgresql.org/docs/17/ (дата обращения: 10.12.2026).",
    "pydantic": "Pydantic Documentation. – URL: https://docs.pydantic.dev (дата обращения: 10.12.2026).",
    "reportlab": "ReportLab PDF Library User Guide. – ReportLab Inc. – URL: https://docs.reportlab.com (дата обращения: 10.12.2026).",
    "jwt": "Jones M., Bradley J., Sakimura N. RFC 7519. JSON Web Token (JWT). – Internet Engineering Task Force, 2015. – URL: https://www.rfc-editor.org/rfc/rfc7519.",
    "scrypt": "Percival C., Josefsson S. RFC 7914. The scrypt Password-Based Key Derivation Function. – Internet Engineering Task Force, 2016. – URL: https://www.rfc-editor.org/rfc/rfc7914.",
    "owasp_pw": "OWASP Cheat Sheet Series. Password Storage Cheat Sheet. – URL: https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html (дата обращения: 10.12.2026).",
    "owasp_top10": "OWASP Top 10:2021. The Ten Most Critical Web Application Security Risks. – URL: https://owasp.org/Top10/ (дата обращения: 10.12.2026).",
    "pdlaw": "Закон Республики Казахстан «О персональных данных и их защите» от 21 мая 2013 года № 94-V.",
    "docker": "Docker Documentation. Docker Compose overview. – URL: https://docs.docker.com/compose/ (дата обращения: 10.12.2026).",
    "manning": "Manning C.D., Raghavan P., Schütze H. Introduction to Information Retrieval. – Cambridge: Cambridge University Press, 2008. – 482 p.",
    "pytest": "pytest Documentation. – URL: https://docs.pytest.org (дата обращения: 10.12.2026).",
}


def cite(match):
    nums = []
    for key in match.group(1).split(","):
        key = key.strip()
        if key not in REFS:
            ORDER.append(key)
            REFS[key] = len(ORDER)
        nums.append(REFS[key])
    return "[" + ", ".join(map(str, nums)) + "]"


def expand(text):
    return re.sub(r"\[\[([^\]]+)\]\]", cite, text)


# ---------------------------------------------------------------- абзацы
def add_runs(p, text, size=None, bold=None, italic=None, highlight=False):
    """**жирный**, {{заглушка}} — подсвеченный текст, который нужно заполнить."""
    text = expand(text)
    parts = re.split(r"(\*\*[^*]+\*\*|\{\{[^}]+\}\})", text)
    for part in parts:
        if not part:
            continue
        b = bold
        hl = highlight
        if part.startswith("**"):
            part, b = part[2:-2], True
        elif part.startswith("{{"):
            part, hl = "[" + part[2:-2] + "]", True
        r = p.add_run(part)
        if size:
            r.font.size = Pt(size)
        if b is not None:
            r.font.bold = b
        if italic is not None:
            r.font.italic = italic
        if hl:
            r.font.highlight_color = WD_COLOR_INDEX.YELLOW
    return p


def para(text="", align=None, indent=True, size=None, bold=None, italic=None, before=None, after=None,
         keep=False, left=None, page_break=False):
    p = doc.add_paragraph()
    add_runs(p, text, size, bold, italic)
    f = p.paragraph_format
    if align is not None:
        f.alignment = align
    if not indent:
        f.first_line_indent = Cm(0)
    if left is not None:
        f.left_indent = left
    if before is not None:
        f.space_before = Pt(before)
    if after is not None:
        f.space_after = Pt(after)
    if keep:
        f.keep_with_next = True
    if page_break:
        f.page_break_before = True
    return p


def bullets(items, last="."):
    for i, it in enumerate(items):
        end = last if i == len(items) - 1 else ";"
        para("– " + it + end)


def lettered(items, last="."):
    letters = "абвгдежиклмнп"
    for i, it in enumerate(items):
        end = last if i == len(items) - 1 else ";"
        para(f"{letters[i]}) " + it + end)


def h1(text):
    return doc.add_heading(text, level=1)


def h2(text):
    return doc.add_heading(text, level=2)


def structural(text, first=False):
    """Заголовок структурного элемента: по центру, прописными, без номера; в содержании — строчными."""
    p = doc.add_heading(text, level=1)
    p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Cm(0)
    if first:
        p.paragraph_format.page_break_before = False
    for r in p.runs:
        r.font.all_caps = True
    return p


def appendix(letter, title):
    p = doc.add_heading(f"Приложение {letter}", level=1)
    p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.space_after = Pt(0)
    para(title, align=WD_ALIGN_PARAGRAPH.CENTER, indent=False, bold=True, after=14)


# ---------------------------------------------------------------- таблицы, рисунки, формулы
TABLE_N = [0]
FIG_N = [0]
FORMULA_N = [0]


def set_cell_margins(table, left=80, right=80):
    tblPr = table._tbl.tblPr
    mar = OxmlElement("w:tblCellMar")
    for side, v in (("left", left), ("right", right), ("top", 20), ("bottom", 20)):
        e = OxmlElement(f"w:{side}")
        e.set(qn("w:w"), str(v))
        e.set(qn("w:type"), "dxa")
        mar.append(e)
    tblPr.append(mar)


def table(caption, header, rows, widths, number=None, size=12, align=None):
    if number is None:
        TABLE_N[0] += 1
        number = str(TABLE_N[0])
    para(f"Таблица {number} – {caption}", align=WD_ALIGN_PARAGRAPH.LEFT, before=14, after=14, keep=True)
    t = doc.add_table(rows=1 + len(rows), cols=len(header))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.LEFT
    t.autofit = False
    set_cell_margins(t)
    total = sum(widths)
    cw = [int(TEXT_W * w / total) for w in widths]
    for row_i, values in enumerate([header] + rows):
        row = t.rows[row_i]
        if row_i == 0:
            trPr = row._tr.get_or_add_trPr()
            h = OxmlElement("w:tblHeader")
            h.set(qn("w:val"), "true")
            trPr.append(h)
        for ci, val in enumerate(values):
            cell = row.cells[ci]
            cell.width = cw[ci]
            cell.paragraphs[0].text = ""
            p = cell.paragraphs[0]
            p.paragraph_format.first_line_indent = Cm(0)
            p.paragraph_format.alignment = (WD_ALIGN_PARAGRAPH.CENTER if row_i == 0 else
                                            (align[ci] if align else WD_ALIGN_PARAGRAPH.LEFT))
            add_runs(p, str(val), size=size)
    for ci, col in enumerate(t.columns):
        col.width = cw[ci]
    # отступ после таблицы — пустая строка
    para("", indent=False)
    return t


def figure(path, caption, width_cm=16.0):
    FIG_N[0] += 1
    p = doc.add_paragraph()
    p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.space_before = Pt(14)
    p.paragraph_format.keep_with_next = True
    p.add_run().add_picture(path, width=Cm(width_cm))
    para(f"Рисунок {FIG_N[0]} – {caption}", align=WD_ALIGN_PARAGRAPH.CENTER, indent=False, before=6, after=14)
    return FIG_N[0]


M = "http://schemas.openxmlformats.org/officeDocument/2006/math"


def m(tag):
    return OxmlElement(f"m:{tag}")


def mr(text, italic=True):
    r = m("r")
    if not italic:
        rpr = m("rPr")
        sty = m("sty")
        sty.set(qn("m:val"), "p")
        rpr.append(sty)
        r.append(rpr)
    wrpr = OxmlElement("w:rPr")
    rf = OxmlElement("w:rFonts")
    rf.set(qn("w:ascii"), "Cambria Math")
    rf.set(qn("w:hAnsi"), "Cambria Math")
    wrpr.append(rf)
    r.append(wrpr)
    t = m("t")
    t.text = text
    t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    r.append(t)
    return r


def mfrac(num, den):
    f = m("f")
    n = m("num")
    d = m("den")
    for x in num:
        n.append(x)
    for x in den:
        d.append(x)
    f.append(n)
    f.append(d)
    return f


def msub(base, sub, italic=True):
    s = m("sSub")
    e = m("e")
    e.append(mr(base, italic))
    b = m("sub")
    b.append(mr(sub, False))
    s.append(e)
    s.append(b)
    return s


def mnary(sub, sup, body, chr_="∑"):
    n = m("nary")
    pr = m("naryPr")
    c = m("chr")
    c.set(qn("m:val"), chr_)
    pr.append(c)
    n.append(pr)
    for tag, val in (("sub", sub), ("sup", sup)):
        e = m(tag)
        e.append(mr(val, False))
        n.append(e)
    e = m("e")
    for x in body:
        e.append(x)
    n.append(e)
    return n


def math_inline(p, elements):
    om = m("oMath")
    for e in elements:
        om.append(e)
    p._p.append(om)


def no_borders(t):
    tblPr = t._tbl.tblPr
    bd = OxmlElement("w:tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        e = OxmlElement(f"w:{side}")
        e.set(qn("w:val"), "nil")
        bd.append(e)
    tblPr.append(bd)


def formula(elements, explain=None):
    """Формула по центру (режим отображения), номер справа в круглых скобках; пояснения — с «где»."""
    FORMULA_N[0] += 1
    para("", indent=False)
    t = doc.add_table(rows=1, cols=3)
    no_borders(t)
    t.autofit = False
    ws = [Mm(20), Mm(130), Mm(20)]
    for i, c in enumerate(t.rows[0].cells):
        c.width = ws[i]
        c.vertical_alignment = 1  # center
        c.paragraphs[0].paragraph_format.first_line_indent = Cm(0)
    for i, col in enumerate(t.columns):
        col.width = ws[i]
    mp = t.rows[0].cells[1].paragraphs[0]
    mp.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    opara = m("oMathPara")
    om = m("oMath")
    for e in elements:
        om.append(e)
    opara.append(om)
    mp._p.append(opara)
    np_ = t.rows[0].cells[2].paragraphs[0]
    np_.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    np_.add_run(f"({FORMULA_N[0]})")
    para("", indent=False)
    if explain:
        first = True
        for sym, text in explain:
            q = para("где " if first else "", indent=True)
            math_inline(q, sym if isinstance(sym, list) else [mr(sym)])
            add_runs(q, " – " + text)
            if not first:
                q.paragraph_format.left_indent = Cm(1.0)
            first = False
        q.paragraph_format.space_after = Pt(14)
    return FORMULA_N[0]


def code(lines, size=10):
    for ln in lines:
        p = doc.add_paragraph()
        p.paragraph_format.first_line_indent = Cm(0)
        p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
        r = p.add_run(ln if ln else " ")
        r.font.name = "Courier New"
        r._element.get_or_add_rPr().find(qn("w:rFonts")).set(qn("w:cs"), "Courier New")
        r.font.size = Pt(size)


def page_break():
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)


def field(paragraph, instr, placeholder=""):
    r1 = paragraph.add_run()
    fc = OxmlElement("w:fldChar")
    fc.set(qn("w:fldCharType"), "begin")
    fc.set(qn("w:dirty"), "true")
    r1._r.append(fc)
    r2 = paragraph.add_run()
    it = OxmlElement("w:instrText")
    it.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    it.text = f" {instr} "
    r2._r.append(it)
    r3 = paragraph.add_run()
    fc = OxmlElement("w:fldChar")
    fc.set(qn("w:fldCharType"), "separate")
    r3._r.append(fc)
    paragraph.add_run(placeholder)
    r4 = paragraph.add_run()
    fc = OxmlElement("w:fldChar")
    fc.set(qn("w:fldCharType"), "end")
    r4._r.append(fc)


def center(text, size=12, bold=None, before=0, after=0, highlight=False):
    p = doc.add_paragraph()
    p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.space_before = Pt(before)
    p.paragraph_format.space_after = Pt(after)
    add_runs(p, text, size=size, bold=bold, highlight=highlight)
    return p


def left(text, size=12, indent_cm=0, before=0, after=0, align=WD_ALIGN_PARAGRAPH.LEFT):
    p = doc.add_paragraph()
    p.paragraph_format.alignment = align
    p.paragraph_format.first_line_indent = Cm(0)
    p.paragraph_format.left_indent = Cm(indent_cm)
    p.paragraph_format.space_before = Pt(before)
    p.paragraph_format.space_after = Pt(after)
    add_runs(p, text, size=size)
    return p


def blank(n=1, size=12):
    for _ in range(n):
        p = doc.add_paragraph()
        p.paragraph_format.first_line_indent = Cm(0)
        r = p.add_run("")
        r.font.size = Pt(size)


