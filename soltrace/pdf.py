# -*- coding: utf-8 -*-
"""Small reportlab toolkit for the reports: fonts, styles, tables, page numbers."""
import os
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph, Table, TableStyle

FONT_CANDIDATES = [
    # macOS: PT Sans (Cyrillic). Subfont order: 0 Regular, 1 Italic, 7 Bold.
    ("/System/Library/Fonts/Supplemental/PTSans.ttc", {"R": 0, "I": 1, "B": 7}),
]
FALLBACK_TTF = ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/Library/Fonts/Arial Unicode.ttf"]


def register_fonts():
    for path, idx in FONT_CANDIDATES:
        if os.path.exists(path):
            pdfmetrics.registerFont(TTFont("Body", path, subfontIndex=idx["R"]))
            pdfmetrics.registerFont(TTFont("Body-Bold", path, subfontIndex=idx["B"]))
            pdfmetrics.registerFont(TTFont("Body-Italic", path, subfontIndex=idx["I"]))
            break
    else:
        for path in FALLBACK_TTF:
            if os.path.exists(path):
                for n in ("Body", "Body-Bold", "Body-Italic"):
                    pdfmetrics.registerFont(TTFont(n, path))
                break
        else:
            raise RuntimeError("no Cyrillic TTF font found; edit soltrace/pdf.py FONT_CANDIDATES")
    from reportlab.lib.fonts import addMapping
    addMapping("Body", 0, 0, "Body")
    addMapping("Body", 1, 0, "Body-Bold")
    addMapping("Body", 0, 1, "Body-Italic")
    addMapping("Body", 1, 1, "Body-Bold")


def styles():
    base = dict(fontName="Body", fontSize=10, leading=13.5, textColor=colors.HexColor("#111111"), alignment=TA_LEFT)
    s = {
        "title": ParagraphStyle("title", **dict(base, fontName="Body-Bold", fontSize=17, leading=21, spaceAfter=6)),
        "subtitle": ParagraphStyle("subtitle", **dict(base, fontSize=10.5, leading=14, textColor=colors.HexColor("#444444"), spaceAfter=10)),
        "h1": ParagraphStyle("h1", **dict(base, fontName="Body-Bold", fontSize=13.5, leading=17, spaceBefore=12, spaceAfter=6)),
        "h2": ParagraphStyle("h2", **dict(base, fontName="Body-Bold", fontSize=11, leading=14, spaceBefore=8, spaceAfter=4)),
        "p": ParagraphStyle("p", **dict(base, spaceAfter=6)),
        "small": ParagraphStyle("small", **dict(base, fontSize=8.5, leading=11, textColor=colors.HexColor("#333333"))),
        "cell": ParagraphStyle("cell", **dict(base, fontSize=8.5, leading=10.5)),
        "cellb": ParagraphStyle("cellb", **dict(base, fontName="Body-Bold", fontSize=8.5, leading=10.5)),
        "mono": ParagraphStyle("mono", **dict(base, fontName="Courier", fontSize=7.2, leading=9)),
        "bullet": ParagraphStyle("bullet", **dict(base, leftIndent=12, bulletIndent=2, spaceAfter=3)),
    }
    return s


def P(text, st):
    return Paragraph(text, st)


def esc(s):
    return escape(str(s))


def link(url, text=None):
    return '<link href="%s" color="#1a4f9c">%s</link>' % (escape(url), escape(text or url))


def table(rows, widths, st, header=True, mono_cols=()):
    """rows: list of lists of str (already escaped/markup)."""
    data = []
    for i, r in enumerate(rows):
        line = []
        for j, c in enumerate(r):
            style = st["cellb"] if (header and i == 0) else (st["mono"] if j in mono_cols else st["cell"])
            line.append(Paragraph(c, style))
        data.append(line)
    t = Table(data, colWidths=widths, repeatRows=1 if header else 0)
    cmds = [("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#b5b5b5")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
            ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]
    if header:
        cmds.append(("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eeeeee")))
    t.setStyle(TableStyle(cmds))
    return t


class NumberedCanvas(canvas.Canvas):
    footer_text = ""

    def __init__(self, *a, **k):
        canvas.Canvas.__init__(self, *a, **k)
        self._saved = []

    def showPage(self):
        self._saved.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        n = len(self._saved)
        for state in self._saved:
            self.__dict__.update(state)
            self.setFont("Body", 8)
            self.setFillColor(colors.HexColor("#666666"))
            self.drawString(18 * mm, 10 * mm, self.footer_text)
            self.drawRightString(A4[0] - 18 * mm, 10 * mm, "%d / %d" % (self._pageNumber, n))
            canvas.Canvas.showPage(self)
        canvas.Canvas.save(self)
