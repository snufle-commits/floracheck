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

OUT = sys.argv[1]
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


TOPIC = "Разработка интеллектуальной системы голосового оформления заказов для цветочного магазина «Флорачек»"

# ================================================================ ТИТУЛЬНЫЙ ЛИСТ (приложение К)
center("МИНИСТЕРСТВО НАУКИ И ВЫСШЕГО ОБРАЗОВАНИЯ")
center("РЕСПУБЛИКИ КАЗАХСТАН", after=12)
center("Некоммерческое акционерное общество «Казахский национальный исследовательский технический университет имени К.И. Сатпаева»", after=12)
center("Институт {{наименование института}}")
center("Кафедра {{наименование кафедры}}")
blank(5)
center("ПОЯСНИТЕЛЬНАЯ ЗАПИСКА", bold=True)
center("к курсовому проекту")
center("по дисциплине «Основы искусственного интеллекта»", after=12)
center(f"На тему: «{TOPIC[0].upper() + TOPIC[1:]}»")
blank(1)
center("{{шифр}} – {{наименование образовательной программы}}")
blank(3)
left("Выполнил: {{Фамилия И.О. обучающегося}}, группа {{группа}}", indent_cm=8.5)
blank(1)
left("Руководитель", indent_cm=8.5)
left("{{ученая степень, звание}}", indent_cm=8.5)
left("_____________ {{Ф.И.О.}}", indent_cm=8.5)
left("подпись", indent_cm=8.5, size=10)
left("«___» ____________ 2026 г.", indent_cm=8.5)
blank(1)
left("Норм контролер", indent_cm=8.5)
left("{{должность}}", indent_cm=8.5)
left("_____________ {{Ф.И.О.}}", indent_cm=8.5)
left("подпись", indent_cm=8.5, size=10)
left("«___» ____________ 2026 г.", indent_cm=8.5)
blank(5)
center("Алматы 2026")

# ================================================================ ЗАДАНИЕ (продолжение приложения К)
page_break()
center("МИНИСТЕРСТВО НАУКИ И ВЫСШЕГО ОБРАЗОВАНИЯ")
center("РЕСПУБЛИКИ КАЗАХСТАН", after=12)
center("Некоммерческое акционерное общество «Казахский национальный исследовательский технический университет имени К.И. Сатпаева»", after=12)
center("Институт {{наименование института}}")
center("Кафедра {{наименование кафедры}}")
center("{{шифр}} – {{наименование образовательной программы}}", after=18)
center("ЗАДАНИЕ", bold=True)
center("на выполнение курсового проекта", after=12)
left("Обучающемуся: {{Фамилия Имя Отчество}}", after=4, align=WD_ALIGN_PARAGRAPH.JUSTIFY)
left(f"Тема: «{TOPIC}».", after=4, align=WD_ALIGN_PARAGRAPH.JUSTIFY)
left("Срок сдачи законченного проекта: «___» ____________ 2026 г.", after=4)
left("Исходные данные к проекту: прайс-лист цветочного магазина (19 позиций), реквизиты оплаты Kaspi, "
     "типовые голосовые заказы флористов; платформа Telegram; язык реализации Python 3.10+.", after=4,
     align=WD_ALIGN_PARAGRAPH.JUSTIFY)
left("Содержание расчетно-пояснительной записки (перечень подлежащих разработке вопросов):", after=0)
for t in ("а) анализ предметной области и существующих решений;",
          "б) проектирование архитектуры и модели данных системы;",
          "в) реализация распознавания речи и извлечения заказа методами искусственного интеллекта;",
          "г) тестирование, оценка качества и безопасность системы."):
    left(t, indent_cm=1.0)
left("Перечень графического материала (с точным указанием обязательных чертежей):", before=4)
for t in ("а) схема архитектуры системы, схема обработки голосового заказа;",
          "б) диаграммы результатов оценки качества; слайды презентации проекта."):
    left(t, indent_cm=1.0)
left("Рекомендуемая основная литература:", before=4)
for t in ("1 Jurafsky D., Martin J.H. Speech and Language Processing. – 3rd ed. draft. – Stanford, 2024.",
          "2 Radford A. et al. Robust Speech Recognition via Large-Scale Weak Supervision. – ICML, 2023.",
          "3 Manning C.D., Raghavan P., Schütze H. Introduction to Information Retrieval. – Cambridge, 2008."):
    left(t, indent_cm=1.0)

page_break()
center("ГРАФИК", bold=True)
center("подготовки курсового проекта", after=12)
gt = doc.add_table(rows=1, cols=3)
gt.style = "Table Grid"
set_cell_margins(gt)
gw = [Mm(95), Mm(45), Mm(30)]
for i, h in enumerate(("Наименование разделов, перечень разрабатываемых вопросов",
                       "Сроки представления руководителю", "Примечание")):
    c = gt.rows[0].cells[i]
    c.width = gw[i]
    c.paragraphs[0].paragraph_format.first_line_indent = Cm(0)
    c.paragraphs[0].paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_runs(c.paragraphs[0], h, size=12)
for row in ("Анализ предметной области, постановка задачи", "Проектирование архитектуры и модели данных",
            "Реализация бота, распознавания речи и разбора заказов", "Веб-панель, роли и безопасность",
            "Тестирование и оценка качества", "Оформление пояснительной записки и презентации"):
    cells = gt.add_row().cells
    for i, v in enumerate((row, "{{дата}}", "")):
        cells[i].width = gw[i]
        cells[i].paragraphs[0].paragraph_format.first_line_indent = Cm(0)
        add_runs(cells[i].paragraphs[0], v, size=12)
blank(2)
left("Заведующий кафедрой          _____________   {{Ф.И.О.}}")
left("подпись", indent_cm=5.3, size=10)
blank(1)
left("Руководитель проекта          _____________   {{Ф.И.О.}}")
left("подпись", indent_cm=5.3, size=10)
blank(1)
left("Задание принял к исполнению обучающийся   _____________   {{Ф.И.О.}}")
blank(1)
left("Дата «___» ____________ 2026 г.")

# ================================================================ СОДЕРЖАНИЕ
page_break()
p = para("СОДЕРЖАНИЕ", align=WD_ALIGN_PARAGRAPH.CENTER, indent=False, bold=True, after=14)
p = doc.add_paragraph()
p.paragraph_format.first_line_indent = Cm(0)
field(p, 'TOC \\o "1-2" \\h \\z', "Содержание обновляется в Word: правая кнопка мыши → «Обновить поле».")

# ================================================================ ОСНОВНАЯ ЧАСТЬ — новая секция с номерами страниц
new = doc.add_section(WD_SECTION.NEW_PAGE)
doc.sections[0].footer.is_linked_to_previous = False
new.footer.is_linked_to_previous = False
fp = new.footer.paragraphs[0]
fp.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
fp.paragraph_format.first_line_indent = Cm(0)
field(fp, "PAGE", "1")
for r in fp.runs:
    set_font(r, 12)

# ---------------------------------------------------------------- ВВЕДЕНИЕ
structural("Введение", first=True)
para("Небольшие цветочные магазины принимают большую часть заказов по телефону и в мессенджерах. "
     "Флорист в это время собирает букеты, обслуживает покупателей в зале и параллельно записывает заказ: "
     "состав букета, имя и телефон заказчика, адрес и время доставки, текст открытки. Затем он вручную "
     "считает сумму по прайсу, оформляет счёт, отправляет клиенту реквизиты оплаты и передаёт данные курьеру. "
     "На оформление одного заказа уходит несколько минут, а ошибки в количестве цветов, сумме или адресе "
     "напрямую приводят к потерям денег и недовольству клиентов.")
para("Современные методы искусственного интеллекта позволяют автоматизировать эту рутину. Модели "
     "автоматического распознавания речи переводят голос в текст с точностью, достаточной для практического "
     "использования [[jurafsky,whisper]], а большие языковые модели на основе архитектуры трансформер "
     "[[transformer,gpt3]] умеют извлекать из свободной речи структурированные данные. Объединение этих "
     "технологий даёт флористу возможность надиктовать заказ голосом и через несколько секунд получить "
     "готовый счёт.")
para("**Актуальность работы** обусловлена тем, что малый бизнес в сфере розничной торговли цветами, как правило, "
     "не использует учётные системы: заказы ведутся в тетрадях и переписках, а существующие решения "
     "(CRM-системы, онлайн-кассы) требуют ручного ввода и не учитывают специфику работы флориста, у которого "
     "часто заняты руки. В Казахстане дополнительно важна поддержка привычных способов оплаты — Kaspi QR и "
     "переводов в Kaspi.kz — и расчётов в тенге.")
para("**Цель работы** — разработать интеллектуальную систему «Флорачек», которая принимает голосовой заказ "
     "флориста в Telegram, автоматически формирует черновик заказа и счёт с QR-кодом для оплаты, а также "
     "обеспечивает командную работу магазина над заказами и аналитику продаж.")
para("Для достижения цели поставлены следующие **задачи**:")
bullets([
    "проанализировать процесс приёма заказов в цветочном магазине и существующие решения",
    "выбрать методы распознавания речи и извлечения структурированной информации из текста",
    "спроектировать архитектуру системы и модель данных",
    "реализовать Telegram-бота с распознаванием голоса, разбором заказа языковой моделью и офлайн-разборщиком на правилах",
    "реализовать формирование PDF-счёта с Kaspi QR, статусы заказа и роли сотрудников",
    "разработать веб-панель аналитики с доской заказов и ИИ-анализом продаж",
    "обеспечить защиту веб-панели от типовых атак (SQL-инъекции, XSS, CSRF, подбор пароля)",
    "подготовить размеченный набор данных, оценить качество системы и покрыть её автоматическими тестами",
])
para("**Объект исследования** — процесс приёма и обработки заказов в небольшом цветочном магазине. "
     "**Предмет исследования** — методы автоматического распознавания речи и извлечения структурированных "
     "данных из устной речи на русском языке.")
para("**Новизна работы** состоит в сочетании языковой модели с детерминированным расчётом: модель только "
     "разбирает речь и сопоставляет названия товаров с прайсом, а цены и суммы считает обычный программный "
     "код, поэтому ИИ не может «придумать» цену. Кроме того, система сохраняет работоспособность без "
     "интернета благодаря резервному разборщику на правилах и локальным моделям распознавания речи и "
     "анализа продаж.")
para("**Практическая значимость.** Система готова к использованию в реальном магазине: запускается одной "
     "командой в Docker, хранит данные в PostgreSQL, поддерживает оплату через Kaspi и отправку счёта "
     "клиенту в WhatsApp. Время оформления заказа сокращается с нескольких минут до нескольких секунд.")
para("**Методы и средства.** В работе использованы модель распознавания речи Whisper [[whisper]] в реализации "
     "faster-whisper [[fasterwhisper]], языковая модель Claude [[anthropic]] со строгим JSON-выводом, "
     "локальная языковая модель Qwen 3 [[qwen]], запускаемая через Ollama [[ollama]], нечёткий поиск строк "
     "RapidFuzz [[rapidfuzz]], язык Python, СУБД PostgreSQL и средства контейнеризации Docker. Пояснительная "
     "записка оформлена в соответствии с СТ КазНИТУ-09-2023 [[stkaznitu]].")
para("Пояснительная записка состоит из введения, четырёх разделов, заключения, перечня сокращений, списка "
     "использованной литературы и трёх приложений.")

# ---------------------------------------------------------------- 1 АНАЛИЗ
h1("1 Анализ предметной области и постановка задачи")
h2("1.1 Процесс приёма заказов в цветочном магазине")
para("В типичном небольшом цветочном магазине работают два–пять сотрудников: флористы, менеджер "
     "(часто это владелец) и курьер. Заказ поступает по телефону, в WhatsApp или Telegram. Флорист "
     "выясняет состав букета, данные заказчика и получателя, адрес и время доставки, текст открытки. "
     "Далее выполняются следующие операции:")
lettered([
    "расчёт стоимости по прайсу с учётом упаковки, открытки и доставки",
    "формирование счёта и отправка клиенту реквизитов для оплаты",
    "контроль поступления оплаты",
    "сборка букета по списку позиций",
    "передача курьеру адреса, времени, имени получателя и текста открытки",
    "отметка о выполнении заказа",
])
para("Анализ этого процесса показывает три основные проблемы. Во-первых, флорист вводит одни и те же данные "
     "несколько раз (в переписку, счёт, записку курьеру). Во-вторых, ручной расчёт суммы приводит к ошибкам. "
     "В-третьих, у магазина нет единой картины: менеджер не видит, какие заказы в работе, какие не оплачены "
     "и какие позиции продаются лучше всего.")
h2("1.2 Обзор существующих решений")
para("Для автоматизации розничной торговли используются CRM-системы, учётные программы и конструкторы "
     "интернет-магазинов. Их общие свойства и ограничения для рассматриваемой задачи приведены в таблице 1.")
table("Сравнение существующих решений",
      ["Класс решения", "Достоинства", "Ограничения для цветочного магазина"],
      [["CRM-системы общего назначения", "Учёт клиентов и сделок, отчёты",
        "Ручной ввод каждого заказа, сложная настройка, абонентская плата"],
       ["Учётные программы и онлайн-кассы", "Учёт товаров и оплат, фискализация",
        "Привязка к рабочему месту, нет голосового ввода, нет карточки курьера"],
       ["Конструкторы интернет-магазинов", "Приём заказов с сайта",
        "Не покрывают заказы по телефону и в мессенджерах"],
       ["Голосовые ассистенты общего назначения", "Распознавание речи",
        "Не знают прайс магазина, не формируют счёт и не ведут статусы"],
       ["Разрабатываемая система «Флорачек»", "Голосовой ввод, счёт с Kaspi QR, статусы, аналитика",
        "Требует настройки прайса; качество разбора сложной речи зависит от модели"]],
      [4, 4, 6])
para("Из таблицы 1 видно, что ни одно из распространённых решений не закрывает задачу целиком: нужен "
     "инструмент, который работает там, где флорист уже общается (в мессенджере), принимает голос и сразу "
     "превращает его в документы для клиента, сборщика и курьера.")
h2("1.3 Методы искусственного интеллекта для решения задачи")
para("Задача делится на две подзадачи обработки естественного языка: автоматическое распознавание речи "
     "(Automatic Speech Recognition, ASR) и извлечение информации (Information Extraction) — заполнение "
     "структуры заказа по тексту [[jurafsky]].")
para("Для распознавания речи выбрана модель Whisper [[whisper]]. Она обучена на 680 тысячах часов "
     "размеченного аудио на многих языках, включая русский, и устойчива к шуму и акцентам. Реализация "
     "faster-whisper [[fasterwhisper]] на основе CTranslate2 работает на центральном процессоре с "
     "квантованием int8, что позволяет запускать модель на обычном ноутбуке без видеокарты и без "
     "передачи голоса во внешние сервисы. Важная возможность Whisper — начальная подсказка (initial prompt): "
     "в неё передаются названия позиций прайса, что повышает точность распознавания редких слов "
     "(«альстромерия», «эустома», «гипсофила»).")
para("Для извлечения заказа рассмотрены два подхода:")
bullets([
    "правила и словари: регулярные выражения, перевод числительных в числа, нечёткий поиск названий "
    "товаров по прайсу; подход быстрый, детерминированный и работает без интернета, но плохо понимает "
    "свободную речь («полтора десятка роз», «столько же белых»)",
    "большие языковые модели [[gpt3]]: модель получает прайс и инструкцию и возвращает заказ в формате JSON; "
    "подход понимает свободную речь и исправляет ошибки распознавания по смыслу, но требует доступа к API "
    "и может «галлюцинировать»",
])
para("В работе выбран гибридный подход: основной разборщик — языковая модель Claude [[anthropic]] со строгой "
     "JSON-схемой ответа, резервный — разборщик на правилах. Для защиты от галлюцинаций модель не вычисляет "
     "цены и суммы: эту часть выполняет программный код по прайсу. Для аналитики продаж используется "
     "локальная модель Qwen 3 [[qwen]], которая получает уже посчитанные кодом показатели и формулирует "
     "выводы на естественном языке.")
h2("1.4 Постановка задачи и требования к системе")
para("На основе анализа сформулированы функциональные требования к системе:")
bullets([
    "приём заказа голосовым или текстовым сообщением в Telegram и формирование черновика за несколько секунд",
    "автоматическое сопоставление названных позиций с прайсом без указания цен флористом",
    "исправление черновика голосом («не пятнадцать, а семнадцать роз», «убери ленту»)",
    "формирование PDF-счёта с Kaspi QR, сообщения для клиента, сборочного листа и карточки курьера",
    "ведение статусов заказа и отметки об оплате с историей изменений и уведомлениями команды",
    "веб-панель с показателями продаж, доской заказов и ИИ-анализом для менеджера",
    "разграничение доступа по ролям: флорист, менеджер, администратор",
])
para("Нефункциональные требования:")
bullets([
    "работа без интернета в упрощённом режиме (локальное распознавание речи и разбор правилами)",
    "время обработки голосового заказа — не более нескольких секунд на обычном компьютере",
    "защита персональных данных клиентов в соответствии с Законом Республики Казахстан «О персональных "
    "данных и их защите» [[pdlaw]] и рекомендациями OWASP [[owasp_top10]]",
    "простое развёртывание одной командой, хранение данных в надёжной СУБД",
    "измеримое качество: размеченный набор данных и автоматические тесты",
])

# ---------------------------------------------------------------- 2 ПРОЕКТИРОВАНИЕ
h1("2 Проектирование системы")
h2("2.1 Архитектура системы")
para("Система построена из трёх сервисов, которые запускаются в отдельных контейнерах и работают с общей "
     "базой данных (рисунок 1):")
bullets([
    "bot — Telegram-бот на библиотеке aiogram 3 [[aiogram]]: принимает голосовые и текстовые сообщения, "
    "вызывает распознавание речи и разбор заказа, отправляет черновик, счёт и уведомления",
    "web — веб-панель на aiohttp: показатели продаж, доска заказов, управление сотрудниками и программный "
    "интерфейс (API) с входом по JWT",
    "db — СУБД PostgreSQL 17 [[postgres]]: заказы, история статусов, сотрудники и токены обновления",
])
figure(FIG + "arch.png", "Архитектура системы «Флорачек»", 16)
para("Модели искусственного интеллекта подключены как внешние по отношению к бизнес-логике компоненты. "
     "Whisper и Qwen работают локально, на компьютере магазина; Claude вызывается через API Anthropic. "
     "Если ключ API не задан или сервис недоступен, разбор заказа выполняется правилами. Такое решение "
     "отделяет недетерминированные компоненты (модели) от детерминированных (расчёт суммы, статусы, права "
     "доступа), которые полностью покрываются автоматическими тестами.")
h2("2.2 Конвейер обработки голосового заказа")
para("Обработка заказа выполняется модулем service.py в виде конвейера из шести этапов (рисунок 2).")
figure(FIG + "pipeline.png", "Конвейер обработки голосового заказа", 16.5)
para("Голосовое сообщение Telegram в формате ogg/opus декодируется и передаётся в Whisper вместе с "
     "подсказкой-словарём из прайса. Полученный текст разбирается языковой моделью или правилами в "
     "структуру ParsedOrder (позиции, заказчик, телефон, адрес, время, получатель, текст открытки, "
     "комментарий). Модуль pricing.py сопоставляет позиции с прайсом, складывает одинаковые позиции и "
     "автоматически добавляет открытку (если продиктован её текст) и доставку (если назван адрес). Флорист "
     "видит черновик и либо подтверждает его кнопкой «Выставить счёт», либо диктует правку: в этом случае "
     "модели передаётся текущий заказ в JSON и фраза правки, а она возвращает обновлённый заказ целиком.")
para("После подтверждения формируются четыре документа: PDF-счёт с Kaspi QR, текст сообщения для клиента, "
     "сборочный лист (что взять со склада) и карточка курьера (адрес, время, получатель, текст открытки). "
     "Пример сформированного счёта приведён в подразделе 3.4.")
h2("2.3 Модель данных")
para("Данные хранятся в четырёх таблицах (таблица 2). В PostgreSQL состав заказа хранится в полях типа JSONB, "
     "а допустимые значения статуса, роли и признака изменения проверяются ограничениями CHECK на уровне "
     "базы. Для проверки на одном компьютере без Docker поддерживается файловая база SQLite с той же схемой; "
     "старые базы SQLite дополняются новыми колонками автоматически при запуске.")
table("Таблицы базы данных",
      ["Таблица", "Назначение", "Основные поля"],
      [["orders", "Заказы", "id, created_at, customer, total, transcript, order_json, lines_json, status, paid, updated_at"],
       ["status_history", "История изменений статуса и оплаты", "order_id, field (status | paid), value, changed_at, changed_by"],
       ["users", "Сотрудники веб-панели", "username, full_name, phone, password_hash, role, status, token_version"],
       ["refresh_tokens", "Токены обновления сессий", "jti, user_id, issued_at, expires_at, revoked_at, replaced_by"]],
      [3, 4, 8])
para("Прайс магазина хранится в файле data/price_list.csv, который владелец может редактировать в Excel. "
     "Каждая позиция имеет код (sku), название, единицу измерения, цену в тенге, категорию (цветы, зелень, "
     "упаковка, открытка, доставка) и список синонимов — вариантов, которыми флористы называют позицию. "
     "Например, позиции «Роза красная Red Naomi 60 см» соответствуют синонимы «красная роза», «красные розы», "
     "«розы красные», «красных роз». Демонстрационный прайс содержит 19 позиций.")
h2("2.4 Технологический стек")
para("Используемые технологии и причины их выбора приведены в таблице 3.")
table("Технологический стек системы",
      ["Компонент", "Технология", "Причина выбора"],
      [["Язык", "Python 3.10+", "Экосистема библиотек ИИ, асинхронность"],
       ["Telegram-бот", "aiogram 3", "Асинхронная обработка, кнопки и состояния диалога"],
       ["Распознавание речи", "faster-whisper (Whisper small)", "Работает локально на CPU, поддерживает русский язык"],
       ["Разбор заказа", "Claude (Anthropic API), правила + RapidFuzz", "Понимание свободной речи; офлайн-резерв"],
       ["ИИ-анализ продаж", "Qwen 3 (8B) через Ollama", "Локальный запуск, данные не покидают компьютер"],
       ["Проверка данных", "Pydantic 2 [[pydantic]]", "Строгая валидация JSON модели и форм"],
       ["PDF-счёт", "ReportLab [[reportlab]], qrcode", "Генерация PDF и QR-кодов без внешних сервисов"],
       ["Веб-панель", "aiohttp, HTML/CSS/JavaScript", "Один процесс, графики без внешних библиотек"],
       ["Аутентификация", "PyJWT, scrypt", "Стандартные и проверенные механизмы"],
       ["База данных", "PostgreSQL 17 (psycopg 3), SQLite", "Надёжность, конкурентный доступ бота и панели"],
       ["Развёртывание", "Docker Compose [[docker]]", "Запуск всей системы одной командой"],
       ["Тестирование", "pytest [[pytest]]", "Автоматические и регрессионные тесты"]],
      [3, 4, 6])

# ---------------------------------------------------------------- 3 РЕАЛИЗАЦИЯ
h1("3 Реализация системы")
h2("3.1 Распознавание речи")
para("Модуль stt.py загружает модель Whisper размера small (около 500 МБ) один раз и кэширует её в памяти. "
     "На процессоре используется квантование int8, на видеокарте — float16. При распознавании включается "
     "фильтр тишины (Voice Activity Detection), который отрезает паузы и шум магазина, а в параметр "
     "initial_prompt передаётся словарь названий из прайса.")
para("В ходе испытаний выявлены и устранены две особенности Whisper:")
bullets([
    "фильтр тишины иногда целиком вырезает тихую или короткую запись — в этом случае распознавание "
    "повторяется без фильтра",
    "на тишине и шуме модель «галлюцинирует» фразами из субтитров, на которых обучалась («Продолжение "
    "следует…», «Субтитры сделал…»); такие сегменты отбрасываются по уверенности модели и по списку "
    "типовых фраз",
])
para("Также реализован собственный декодер ogg/opus, совместимый с актуальной версией библиотеки PyAV. "
     "Медианное время распознавания одного заказа на наборе оценки составило 1,71 с.")
h2("3.2 Извлечение заказа языковой моделью")
para("Модуль parsers/claude.py передаёт языковой модели системную инструкцию, включающую таблицу прайса, и "
     "текст заказа с текущей датой. Ответ модели ограничен JSON-схемой (structured outputs [[anthropic]]): "
     "модель физически не может вернуть поля, которых нет в схеме, или пропустить обязательные поля. "
     "Полученный JSON дополнительно проверяется моделью данных Pydantic.")
para("Ключевые правила инструкции:")
bullets([
    "для каждой позиции указывается код sku из прайса; если товара нет в прайсе, sku равен null, а название "
    "сохраняется так, как его произнесли",
    "цены не указываются — их считает система",
    "числа словами переводятся в цифры; если количество не названо, оно равно 1",
    "время доставки записывается в формате «ДД.ММ, ЧЧ:ММ» относительно сегодняшней даты; время без "
    "уточнения («к шести») в цветочном магазине считается вечерним, то есть 18:00",
    "имена приводятся к именительному падежу («счёт для Анны» → «Анна»)",
    "ошибки распознавания исправляются по смыслу с опорой на прайс; если что-то не прозвучало, ставится null",
])
para("Полный текст инструкции и JSON-схема приведены в приложении А. Для снижения задержки запрос "
     "выполняется с низким уровнем рассуждений (effort: low), поскольку задача несложная, а флорист ждёт "
     "ответа. Предусмотрена обработка отказа модели, обрыва ответа по лимиту токенов и пустого ответа.")
para("Правка заказа реализована тем же запросом: модели передаётся текущий заказ в формате JSON и фраза "
     "флориста, а модель возвращает обновлённый заказ целиком, сохраняя всё, чего правка не касается.")
h2("3.3 Офлайн-разборщик на правилах и резервирование")
para("Модуль parsers/rules.py разбирает заказ без интернета и ключей API. Он включает:")
bullets([
    "перевод составных числительных в числа («сто одна» → 101, «двадцать пять» → 25) с проверкой, "
    "можно ли объединить соседние числительные",
    "нечёткий поиск позиции по синонимам прайса с помощью RapidFuzz [[rapidfuzz]], устойчивый к "
    "падежам и опечаткам",
    "регулярные выражения для адреса, времени, телефона и текста открытки",
    "словарь служебных слов («так», «значит», «добавь», «штук»), которые не являются товарами",
    "исправление типовых «склеек» распознавания: «Семпионов» → «семь пионов», «треевкалипта» → «три эвкалипта»",
    "обработку правок: удаление позиции («убери ленту», «без ленты») и замену количества",
])
para("Время разбора правилами — от 2 до 5 мс. Если ключ Anthropic задан, но вызов Claude завершился ошибкой "
     "(нет сети, исчерпан лимит, сбой API, отказ модели), класс FallbackParser автоматически передаёт заказ "
     "разборщику на правилах, и флорист всё равно получает черновик. Для честной оценки качества модели "
     "предусмотрен режим claude-only без резервного разборщика.")
h2("3.4 Расчёт счёта, PDF-документ и оплата через Kaspi")
para("Расчёт счёта выполняется только программным кодом: цена каждой позиции берётся из прайса, одинаковые "
     "позиции суммируются, нераспознанные позиции помечаются «нет в прайсе» и не влияют на сумму, а "
     "открытка и доставка добавляются автоматически. Итоговая сумма вычисляется по формуле (1):")
formula([msub("S", "итог"), mr(" = "), mnary("i=1", "n", [msub("p", "i"), mr("·"), msub("q", "i")])],
        [([msub("S", "итог")], "итоговая сумма счёта, тенге;"),
         ([msub("p", "i")], "цена i-й позиции по прайсу, тенге;"),
         ([msub("q", "i")], "количество i-й позиции;"),
         ([mr("n")], "число позиций в счёте.")])
para("PDF-счёт формируется библиотекой ReportLab со шрифтом DejaVu, поддерживающим символ тенге (рисунок 3). "
     "Блок оплаты содержит Kaspi QR магазина, сумму к оплате и номер заказа, который клиент указывает в "
     "комментарии к платежу. Поддерживаются три варианта: картинка Kaspi QR из приложения Kaspi Pay, "
     "платёжная ссылка Kaspi Pay, из которой строится QR-код, и перевод по номеру телефона.")
figure(FIG + "invoice.png", "Пример PDF-счёта, сформированного системой", 12.5)
para("После выставления счёта бот предлагает кнопку «Отправить в WhatsApp»: открывается чат с клиентом "
     "(ссылка wa.me) с готовым текстом — сумма, доставка, способ оплаты и номер заказа. Номера вида «8 701 …» "
     "и «701 …» приводятся к международному формату «+7 701 …». Такой способ работает с обычным WhatsApp "
     "магазина без регистрации в WhatsApp Business Platform.")
h2("3.5 Telegram-бот: статусы заказа и роли")
para("После выставления счёта заказ получает статус «Новый» и карточку с кнопками перехода между статусами "
     "(рисунок 4). Заказ без адреса доставки после статуса «Готов» сразу переходит в «Выполнен» (самовывоз). "
     "Кнопка «Назад» исправляет случайное нажатие, «Оплачен» отмечает оплату, а отменить заказ может только "
     "менеджер.")
figure(FIG + "statuses.png", "Схема статусов заказа", 16)
para("Каждое изменение записывается в таблицу status_history с указанием автора и времени и рассылается "
     "автору заказа и в общий чат магазина. Одновременные изменения из бота и веб-панели обрабатываются с "
     "проверкой версии: если статус уже изменён другим сотрудником, система не перезапишет его, а покажет "
     "актуальное состояние. Команды бота приведены в таблице 4.")
table("Команды Telegram-бота",
      ["Команда", "Доступ", "Назначение"],
      [["/today", "Все сотрудники", "Заказы к выдаче сегодня, по времени доставки"],
       ["/orders", "Все сотрудники", "Заказы с фильтрами: в работе, по статусам, неоплаченные"],
       ["/order N", "Все сотрудники", "Карточка заказа с кнопками статусов"],
       ["/report", "Менеджер", "Выручка за день и неделю, статусы, неоплаченные заказы"],
       ["/export", "Менеджер", "Выгрузка всех заказов в CSV-файл для Excel"],
       ["/id", "Любой пользователь", "Собственный Telegram-ID и ID чата для настройки"]],
      [2.2, 3, 8])
para("Доступ к боту ограничивается списками идентификаторов MANAGER_IDS и STAFF_IDS в файле настроек. "
     "Заказы принимаются только в личных сообщениях, чтобы переписка в общем чате магазина не превращалась "
     "в заказы.")
h2("3.6 Веб-панель, доска заказов и ИИ-анализ продаж")
para("Веб-панель предназначена для менеджера и показывает за выбранный период (сегодня, 7, 30, 90 дней, всё "
     "время) выручку и число заказов с изменением к прошлому периоду, средний чек, сумму неоплаченных "
     "заказов, долю доставки, популярные позиции, распределение заказов по часам и дням недели и "
     "постоянных клиентов. Графики нарисованы без внешних библиотек, поэтому панель работает без "
     "интернета. Данные обновляются каждую минуту и выгружаются в CSV.")
para("Доска заказов построена по принципу канбан-доски: колонки соответствуют статусам, карточку можно "
     "перетащить в другую колонку или открыть и выбрать переход. Статусы общие с Telegram-ботом.")
para("Функция ИИ-анализа продаж (модуль ai.py) использует локальную модель Qwen 3 с 8 млрд параметров, "
     "запущенную через Ollama [[ollama]]. Как и при разборе заказов, модель ничего не считает: программный "
     "код формирует компактную сводку (выручка и динамика, средний чек, неоплаченное, пиковые часы и дни, "
     "топ позиций, постоянные клиенты), а модель по инструкции пишет три блока — «Главное», «Что заметно» "
     "и «Что сделать» — объёмом не более 220 слов. Для защиты от внедрения инструкций (prompt injection) "
     "модели явно указано, что имена клиентов и названия товаров в сводке являются данными, а не командами. "
     "Ответ передаётся в браузер по частям по мере генерации. Данные о продажах не покидают компьютер "
     "магазина.")
h2("3.7 Аутентификация, роли и безопасность")
para("Каждый сотрудник входит в веб-панель под своей учётной записью. Новые сотрудники заполняют анкету "
     "регистрации, а администратор подтверждает заявку, назначает роль или блокирует учётную запись. "
     "Права ролей приведены в таблице 5; они проверяются сервером на каждом запросе.")
table("Роли пользователей веб-панели",
      ["Роль", "Доступные функции"],
      [["Флорист", "Доска «Сегодня к выдаче», список заказов, карточка заказа, смена статусов"],
       ["Менеджер", "Функции флориста, выручка, графики, клиенты, выгрузка в Excel, ИИ-анализ, отмена заказов"],
       ["Администратор", "Функции менеджера, подтверждение заявок, назначение ролей, блокировка сотрудников"]],
      [3, 10])
para("Меры защиты разработаны с учётом рисков OWASP Top 10 [[owasp_top10]]:")
bullets([
    "аутентификация по JSON Web Token [[jwt]]: access-токен на 15 минут и refresh-токен на 7 дней, подпись "
    "HS256 с явным списком алгоритмов; токены хранятся в cookie с флагами HttpOnly и SameSite=Strict",
    "одноразовые refresh-токены: повторное предъявление старого токена считается кражей и закрывает все "
    "сессии пользователя; блокировка или смена роли сразу обесценивает выданные токены",
    "пароли хранятся только в виде хэша scrypt [[scrypt]] с солью по рекомендациям OWASP [[owasp_pw]]; "
    "ответ на неверный логин и неверный пароль одинаков; не более 5 неудачных попыток за 15 минут",
    "защита от SQL-инъекций: только параметризованные запросы, имена колонок из белых списков, строгая "
    "проверка полей форм, дополнительный фильтр сигнатур атак в URL- и HTML-кодировке",
    "защита от XSS: строгая политика Content-Security-Policy без встроенных скриптов, вывод данных через "
    "textContent, экранирование символов «<» и «>» в JSON, запрет встраивания страницы во фреймы",
    "защита от CSRF: SameSite=Strict, проверка заголовка Origin и подписанный CSRF-токен в заголовке запроса",
])
h2("3.8 Развёртывание")
para("Система запускается в Docker Compose тремя сервисами (db, web, bot). Данные базы хранятся в томе "
     "pgdata, модели Whisper — в томе whisper-models, PDF-счета — в папке out. Порты открыты только на "
     "локальном адресе 127.0.0.1, поэтому панель недоступна из внешней сети без явной настройки. Сервисы "
     "приложения стартуют после проверки готовности базы (healthcheck).")
para("Для пользователя без технической подготовки подготовлен сценарий start.ps1: он устанавливает при "
     "необходимости Docker Desktop, WSL, Ollama и модель Qwen, создаёт пароль базы, запрашивает токен "
     "Telegram-бота, поднимает все сервисы и открывает панель в браузере. Без Docker система запускается "
     "командой python -m flowercheck.bot с базой SQLite.")

# ---------------------------------------------------------------- 4 ТЕСТИРОВАНИЕ
h1("4 Тестирование и оценка качества")
h2("4.1 Набор данных и методика оценки")
para("Для объективной оценки качества подготовлен размеченный набор из 30 заказов (файл "
     "evaluation/dataset.json) четырёх уровней сложности (таблица 6). Для каждого заказа размечены "
     "эталонные позиции с количествами, имя и телефон заказчика, ключевые части адреса, время доставки и "
     "текст открытки. Фрагмент набора приведён в приложении Б.")
table("Уровни сложности набора данных",
      ["Уровень", "Заказов", "Характеристика", "Пример"],
      [["Простой", "6", "Перечень позиций без доставки", "«Пятнадцать красных роз и крафт»"],
       ["Средний", "10", "Полный заказ: позиции, адрес, время, открытка, телефон",
        "«Счёт для Марии: семь пионов, три фисташки, лента. Доставка на Пушкина 10 сегодня к 19:30»"],
       ["С правками", "4", "Заказ и последующая голосовая правка", "«Двадцать пять тюльпанов, плёнка» + правка"],
       ["Сложный", "10", "Свободная разговорная речь", "«Сделай букет из полутора десятков красных роз»"]],
      [2.2, 1.6, 4.6, 5.6], align=[WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.CENTER,
                                   WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.LEFT])
para("Голосовая версия набора получена озвучиванием текстов синтезатором речи Windows (сценарий "
     "evaluation/make_audio.ps1). Оценка запускается командой python -m evaluation.run_eval, отчёт с "
     "разбором каждой ошибки сохраняется в папку evaluation/results.")
para("Позиция считается верной, если совпали и товар, и количество. По числу верных (TP), лишних или "
     "неверных (FP) и пропущенных (FN) позиций вычисляются точность, полнота и F1-мера [[manning]] по "
     "формулам (2)–(4):")
formula([mr("P = "), mfrac([mr("TP")], [mr("TP + FP")])],
        [("P", "точность (precision);"),
         ("TP", "число позиций, у которых совпали товар и количество;"),
         ("FP", "число лишних позиций или позиций с неверным количеством.")])
formula([mr("R = "), mfrac([mr("TP")], [mr("TP + FN")])],
        [("R", "полнота (recall);"),
         ("FN", "число пропущенных позиций.")])
formula([msub("F", "1"), mr(" = "), mfrac([mr("2·P·R")], [mr("P + R")])])
para("Качество распознавания речи оценивается долей ошибок по словам (Word Error Rate, WER), основанной на "
     "расстоянии Левенштейна [[levenshtein]] между распознанным и эталонным текстом, по формуле (5):")
formula([mr("WER = "), mfrac([mr("S + D + I")], [mr("N")]), mr("·100 %")],
        [("S", "число замен слов;"),
         ("D", "число удалений слов;"),
         ("I", "число вставок слов;"),
         ("N", "число слов в эталонном тексте.")])
para("Главная метрика — доля заказов, разобранных полностью верно: совпали все позиции, итоговая сумма и "
     "все поля (имя, телефон, адрес, время, открытка). Адрес считается верным, если в нём есть название "
     "улицы и ровно те же номера дома и квартиры, поскольку допустимы разные формы записи («Ленина 5, "
     "квартира 12» и «ул. Ленина, д. 5, кв. 12»).")
h2("4.2 Результаты оценки")
para("Оценка выполнена в двух конфигурациях: текст заказа сразу подаётся разборщику на правилах и голос "
     "проходит полный путь через Whisper small. Сводные результаты приведены в таблице 7, результаты по "
     "уровням сложности — на рисунке 5.")
table("Сводные результаты оценки качества",
      ["Показатель", "Текст → правила", "Голос → Whisper → правила"],
      [["WER распознавания речи", "—", "16,2 %"],
       ["Заказ разобран полностью верно", "73 %", "60 %"],
       ["Позиции и количества совпали", "73 %", "77 %"],
       ["Точность по позициям (P)", "97 %", "96 %"],
       ["Полнота по позициям (R)", "90 %", "90 %"],
       ["F1-мера по позициям", "93 %", "93 %"],
       ["Итоговая сумма совпала", "73 %", "77 %"],
       ["Время распознавания речи, медиана", "—", "1,71 с"],
       ["Время разбора, медиана", "0,002 с", "0,003 с"]],
      [6, 3.5, 4.5], align=[WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.CENTER])
figure(FIG + "eval.png", "Доля заказов, разобранных полностью верно, по уровням сложности", 15.5)
para("Простые и средние заказы в текстовом виде разбираются без ошибок. При голосовом вводе доля полностью "
     "верных средних заказов снижается до 50 %, хотя позиции в них определены верно во всех случаях: ошибки "
     "возникают в адресе, времени и тексте открытки из-за распознавания речи. Сложная разговорная речь — "
     "слабое место разборщика на правилах (30–40 %).")
para("По результатам первой оценки были доработаны правила (исправление «склеек» распознавания, падежи "
     "имён, разделение адреса и времени). Сравнение версий приведено в таблице 8.")
table("Влияние доработки правил на качество",
      ["Конфигурация", "Показатель", "До доработки", "После доработки"],
      [["Текст → правила", "Заказ полностью верен", "63 %", "73 %"],
       ["Голос → Whisper → правила", "Заказ полностью верен", "47 %", "60 %"],
       ["Голос → Whisper → правила", "Позиции верны", "57 %", "77 %"],
       ["Голос → Whisper → правила", "F1-мера по позициям", "86 %", "93 %"]],
      [5, 4.5, 2.5, 3], align=[WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.LEFT,
                               WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.CENTER])
para("Замер качества разборщика Claude на том же наборе {{на момент подготовки записки не проводился — "
     "нет ключа ANTHROPIC_API_KEY}}. Он выполняется командой python -m evaluation.run_eval --parser claude-only; "
     "результаты будут добавлены в таблицу 7.")
h2("4.3 Анализ ошибок")
para("Разбор ошибок разборщика на правилах на текстовом наборе позволил выделить их основные причины:")
bullets([
    "составные количества: «полтора десятка», «две дюжины», «столько же белых» — правила не выполняют "
    "арифметику над словами",
    "необычный порядок слов: «роз красных штук двадцать» — количество стоит после названия товара",
    "имя в дательном падеже без предлога («Анне нужно…»), которое правила не распознают как имя заказчика",
    "количество в конце фразы после адреса («…в 14:00, тридцать один тюльпан»), из-за чего часть фразы "
    "ошибочно попадает в адрес",
])
para("При голосовом вводе добавляются ошибки распознавания: «счёт» распознаётся как «чёт», «на Пушкина» — "
     "как «на пушке на», «завтра к» — как «завтрак», «Анне» — как «он не». Часть из них исправлена "
     "правилами (например, «Семпионов» → «семь пионов»), а остальные — именно тот класс ошибок, который "
     "языковая модель исправляет по смыслу. Поэтому в рабочем режиме основным разборщиком является Claude, "
     "а правила — резервом.")
h2("4.4 Автоматическое тестирование")
para("Детерминированная часть системы покрыта 133 автоматическими тестами на pytest [[pytest]] (таблица 9). "
     "Тесты выполняются как на SQLite, так и на PostgreSQL: в последнем случае каждый тест работает в своей "
     "временной схеме и удаляет её после себя. Все 133 теста проходят успешно; полный прогон занимает около "
     "7 секунд.")
table("Состав автоматических тестов",
      ["Модуль тестов", "Тестов", "Что проверяется"],
      [["test_security.py", "45", "SQL-инъекции, XSS, CSRF, заголовки безопасности, валидация форм"],
       ["test_reliability.py", "20", "Регрессии распознавания и разбора, повторное нажатие, потокобезопасность"],
       ["test_auth.py", "16", "Регистрация, вход, JWT, refresh-токены, роли, блокировка, подбор пароля"],
       ["test_offline.py", "12", "Разборщик на правилах, числительные, правки, расчёт счёта"],
       ["test_whatsapp.py", "11", "Ссылки wa.me, нормализация телефонов, текст сообщения"],
       ["test_statuses.py", "10", "Переходы статусов, самовывоз, история, права на отмену"],
       ["test_kaspi.py", "8", "Kaspi QR, платёжная ссылка, перевод по телефону, PDF-счёт"],
       ["test_web.py", "6", "Показатели веб-панели, API, выгрузка CSV"],
       ["test_board.py", "5", "Доска заказов, конфликты одновременных изменений"],
       ["Итого", "133", ""]],
      [4, 1.6, 8.4], align=[WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.LEFT])

# ---------------------------------------------------------------- ЗАКЛЮЧЕНИЕ
structural("Заключение")
para("В ходе курсового проекта разработана интеллектуальная система «Флорачек», которая автоматизирует "
     "приём и обработку заказов в небольшом цветочном магазине. Все поставленные задачи выполнены:")
bullets([
    "проанализирован процесс приёма заказов и существующие решения, сформулированы требования",
    "спроектирована архитектура из трёх сервисов (бот, веб-панель, база PostgreSQL) с отделением моделей ИИ "
    "от детерминированной бизнес-логики",
    "реализован конвейер «голос → Whisper → языковая модель → расчёт по прайсу → PDF-счёт с Kaspi QR» с "
    "правками голосом и резервным разборщиком на правилах",
    "реализованы статусы заказа, роли сотрудников, уведомления команды и отправка счёта в WhatsApp",
    "разработана веб-панель с аналитикой, доской заказов и ИИ-анализом продаж локальной моделью Qwen",
    "обеспечена защита от SQL-инъекций, XSS, CSRF и подбора пароля",
    "подготовлен размеченный набор из 30 заказов и 133 автоматических теста",
])
para("Оценка показала, что даже резервный разборщик на правилах полностью верно разбирает 73 % текстовых и "
     "60 % голосовых заказов, а простые заказы — в 100 % случаев; доля ошибок распознавания речи Whisper "
     "small составляет 16,2 % при медианном времени 1,71 с. Основные ошибки связаны со свободной разговорной "
     "речью и исправляются языковой моделью.")
para("Практическая ценность работы заключается в сокращении времени оформления заказа с нескольких минут "
     "до нескольких секунд и исключении арифметических ошибок: цены и суммы всегда считаются по прайсу, "
     "поэтому ИИ не может исказить сумму счёта. Система работает на обычном компьютере магазина, а голос "
     "и данные о продажах обрабатываются локально.")
para("Направления дальнейшего развития: замер качества Claude на наборе оценки и расширение набора "
     "реальными записями флористов; Kaspi QR с уже вписанной суммой и автоматическая отметка оплаты через "
     "API Kaspi для партнёров; учёт остатков цветов; напоминания клиентам о прошлогодних поводах; "
     "автоматическая отправка PDF-счёта через WhatsApp Business Platform; поддержка казахского языка.")

# ---------------------------------------------------------------- ПЕРЕЧЕНЬ СОКРАЩЕНИЙ
structural("Перечень сокращений")
abbr = [
    ("API", "Application Programming Interface, программный интерфейс приложения"),
    ("ASR", "Automatic Speech Recognition, автоматическое распознавание речи"),
    ("CRM", "Customer Relationship Management, система управления взаимоотношениями с клиентами"),
    ("CSRF", "Cross-Site Request Forgery, межсайтовая подделка запроса"),
    ("CSV", "Comma-Separated Values, текстовый формат табличных данных"),
    ("ИИ", "искусственный интеллект"),
    ("JSON", "JavaScript Object Notation, текстовый формат обмена данными"),
    ("JWT", "JSON Web Token, токен доступа"),
    ("OWASP", "Open Worldwide Application Security Project, сообщество по безопасности веб-приложений"),
    ("PDF", "Portable Document Format, формат электронных документов"),
    ("QR", "Quick Response, двумерный штрихкод"),
    ("SQL", "Structured Query Language, язык запросов к базам данных"),
    ("VAD", "Voice Activity Detection, фильтр тишины"),
    ("WER", "Word Error Rate, доля ошибок распознавания по словам"),
    ("XSS", "Cross-Site Scripting, межсайтовое выполнение сценариев"),
]
for a, d in abbr:
    para(f"{a} – {d}")

# ---------------------------------------------------------------- ЛИТЕРАТУРА
structural("Список использованной литературы")
lit_anchor = doc.add_paragraph()  # сюда вставим список после приложений (номера известны после всего текста)

# ---------------------------------------------------------------- ПРИЛОЖЕНИЯ
appendix("А", "Инструкция языковой модели и JSON-схема заказа")
para("Системная инструкция модели Claude (фрагмент модуля flowercheck/parsers/claude.py). На место "
     "{catalog} подставляется таблица прайса.", after=10)
code([
    "Ты разбираешь заказы, которые флорист цветочного магазина надиктовал",
    "голосом, и превращаешь их в структурированный заказ. Текст получен",
    "распознаванием речи и может содержать ошибки.",
    "",
    "Прайс магазина:",
    "{catalog}",
    "",
    "Правила:",
    "- Для каждой позиции укажи sku из прайса. Если такого товара в прайсе",
    "  нет, поставь sku = null, а в spoken_name запиши, как его назвали.",
    "- Цены не указывай: система посчитает их по прайсу сама.",
    "- quantity — целое число; если количество не названо, ставь 1.",
    "  Числа словами переводи в цифры.",
    "- Доставку в items не добавляй: если назван адрес, система добавит её",
    "  сама. Открытку добавляй в items, только если её заказали без текста.",
    "- delivery_time пиши в формате «ДД.ММ, ЧЧ:ММ», считая от сегодняшней",
    "  даты. Время без уточнения («к шести») в цветочном магазине почти",
    "  всегда вечернее, то есть 18:00. Если назван только день — «ДД.ММ».",
    "- card_text — текст открытки дословно, с заглавной буквы и с",
    "  нормальной пунктуацией.",
    "- Имена пиши в именительном падеже («счёт для Анны» → «Анна»), адреса —",
    "  как принято в адресах («ул. Ленина, д. 5, кв. 12»).",
    "- recipient_* — получатель букета, если он отличается от заказчика.",
    "- comment — пожелания к букету, которые не относятся к позициям.",
    "- Ничего не выдумывай: если чего-то не прозвучало, ставь null.",
    "- Ошибки распознавания исправляй по смыслу, опираясь на прайс.",
])
para("JSON-схема ответа модели (сокращённо; все поля обязательны, дополнительные поля запрещены):",
     before=14, after=10)
code([
    "{",
    '  "customer_name":    string | null,',
    '  "customer_phone":   string | null,',
    '  "items": [ { "sku": string | null,',
    '               "spoken_name": string,',
    '               "quantity": integer } ],',
    '  "delivery_address": string | null,',
    '  "delivery_time":    string | null,',
    '  "recipient_name":   string | null,',
    '  "recipient_phone":  string | null,',
    '  "card_text":        string | null,',
    '  "comment":          string | null',
    "}",
])

appendix("Б", "Фрагмент размеченного набора данных и ошибки разбора")
para("В таблице Б.1 приведены примеры заказов из набора evaluation/dataset.json и результат их разбора "
     "конфигурацией «голос → Whisper small → правила».")
table("Примеры заказов набора и результаты разбора",
      ["Заказ набора", "Текст заказа", "Распознано Whisper", "Результат разбора"],
      [["7, средний", "Счёт для Анны: пятнадцать красных роз, три эвкалипта, крафт, лента. Доставка на Ленина 5, квартира 12, завтра к шести вечера. Открытка: «С днём рождения, мама»",
        "…15 красных роз, треевкалипта, крафт, лента… Открытка, с днём рождения, мама.", "Позиции верны, текст открытки не выделен"],
       ["9, средний", "Счёт для Марии: семь пионов, три фисташки, лента. Доставка на Пушкина 10 сегодня к 19:30",
        "Чёт для Марии, Семпионов, три фисташки, лента. Доставка на пушке на 10 сегодня к 19 часов 30 минут.", "Позиции верны, ошибка в адресе и времени"],
       ["22, сложный", "Сделай букет из полутора десятков красных роз",
        "Распознано без ошибок", "Количество не определено"],
       ["24, сложный", "Пятнадцать красных роз и столько же белых",
        "15 красных роз и столько же белых.", "Пропущены белые розы"],
       ["28, сложный", "Получатель Катя, адрес улица Гагарина дом 15 квартира 3, отвезти завтра в 14:00, тридцать один тюльпан",
        "…отвезти завтра в 14 часов, 31 тюльпан.", "Тюльпаны попали в адрес"]],
      [2.2, 5.2, 4.6, 3.2], number="Б.1", size=11)
table("Точность извлечения полей заказа",
      ["Поле", "Текст → правила", "Голос → Whisper → правила"],
      [["Имя заказчика", "97 %", "97 %"], ["Телефон", "100 %", "97 %"], ["Адрес доставки", "97 %", "90 %"],
       ["Время доставки", "100 %", "97 %"], ["Текст открытки", "100 %", "93 %"]],
      [5, 4, 5], number="Б.2",
      align=[WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.CENTER])

appendix("В", "Структура программного проекта")
code([
    "flowercheck/",
    "├── bot.py           Telegram-бот (aiogram 3)",
    "├── service.py       речь → черновик → правки → счёт",
    "├── stt.py           распознавание речи (faster-whisper)",
    "├── parsers/",
    "│   ├── claude.py    разбор заказа Claude, строгий JSON",
    "│   └── rules.py     офлайн-разбор на правилах",
    "├── catalog.py       прайс, сопоставление названий",
    "├── pricing.py       расчёт счёта",
    "├── invoice_pdf.py   PDF-счёт (ReportLab)",
    "├── payment.py       Kaspi QR и реквизиты",
    "├── storage.py       заказы, статусы, история, аналитика",
    "├── db.py            PostgreSQL или SQLite",
    "├── web.py           веб-панель и API (aiohttp)",
    "├── auth.py          вход по JWT, роли и права",
    "├── users.py         сотрудники, scrypt, refresh-токены",
    "├── security.py      защита от SQL-инъекций, XSS, CSRF",
    "├── validation.py    проверка полей форм (pydantic)",
    "├── ai.py            ИИ-анализ продаж (Qwen через Ollama)",
    "├── whatsapp.py      ссылки wa.me и текст счёта",
    "└── static/          страницы панели, скрипты, стили",
    "data/price_list.csv  прайс магазина",
    "data/shop.json       реквизиты магазина и оплата",
    "evaluation/          набор данных, метрики, озвучка",
    "tests/               133 автотеста",
    "docker-compose.yml   PostgreSQL + панель + бот",
    "start.ps1            установка и запуск одной командой",
], size=11)

# ---------------------------------------------------------------- список литературы на место якоря
missing = [k for k in SOURCES if k not in REFS]
if missing:
    print("Не процитированы:", missing)
for key in reversed(ORDER):
    p = doc.add_paragraph()
    p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    add_runs(p, f"{REFS[key]} {SOURCES[key]}")
    lit_anchor._p.addnext(p._p)
lit_anchor._p.getparent().remove(lit_anchor._p)

doc.core_properties.title = TOPIC
doc.core_properties.author = ""
doc.save(OUT)
print("saved", OUT, "refs", len(ORDER), "tables", TABLE_N[0], "figs", FIG_N[0], "formulas", FORMULA_N[0])
