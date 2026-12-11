"""Render a markdown report as a PDF.

The PDF core fonts cannot draw Polish letters, so a Unicode TrueType font is taken from the system.
Emoji are dropped (those fonts have none). If the layout engine rejects something the LLM wrote, the
report is still delivered as plain text.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path

from fpdf import FPDF
from fpdf.fonts import TextStyle
from markdown_it import MarkdownIt

log = logging.getLogger(__name__)

# (directory, regular, bold, italic, bold italic)
_FONT_SETS = [
    ("C:/Windows/Fonts", "arial.ttf", "arialbd.ttf", "ariali.ttf", "arialbi.ttf"),
    (
        "/usr/share/fonts/truetype/dejavu",
        "DejaVuSans.ttf",
        "DejaVuSans-Bold.ttf",
        "DejaVuSans-Oblique.ttf",
        "DejaVuSans-BoldOblique.ttf",
    ),
    ("/System/Library/Fonts/Supplemental", "Arial.ttf", "Arial Bold.ttf", "Arial Italic.ttf", "Arial Bold Italic.ttf"),
]
_EMOJI = re.compile("[\U0001f000-\U0001faff\u2600-\u27bf\u2b00-\u2bff\ufe0f\u200d]")
_CELL = re.compile(r"(<t[dh](?:\s[^>]*)?>)(.*?)(</t[dh]>)", re.S)  # not <thead>
FONT = "Body"
_HEADING_SIZES = {"h1": 15, "h2": 13, "h3": 12, "h4": 11}


def _clean(text: str) -> str:
    text = text.replace("★", "*").replace("`", "")  # code spans would switch to a non-Unicode font
    return _EMOJI.sub("", text)


def _to_html(markdown: str) -> str:
    html = MarkdownIt("commonmark", {"html": False}).enable("table").render(markdown)
    # fpdf2 cannot style text inside a table cell; cells default to justified, so align them left
    html = _CELL.sub(lambda m: m[1] + re.sub(r"<[^>]+>", "", m[2]) + m[3], html)
    html = html.replace("<td>", '<td align="left">').replace("<th>", '<th align="left">')
    return re.sub(r"<(p|ul|ol)>", r'<\1 line-height="1.35">', html)


def _new_document() -> FPDF:
    for directory, *files in _FONT_SETS:
        paths = [Path(directory) / f for f in files]
        if paths[0].exists():
            break
    else:
        raise RuntimeError("No Unicode font found for PDF export (looked for Arial and DejaVu Sans)")
    pdf = FPDF(format="A4")
    for style, path in zip(("", "B", "I", "BI"), paths, strict=True):
        pdf.add_font(FONT, style, path if path.exists() else paths[0])
    pdf.set_auto_page_break(True, margin=18)
    pdf.add_page()
    return pdf


def _heading(pdf: FPDF, title: str, warning: str | None) -> None:
    pdf.set_font(FONT, "B", 15)
    pdf.multi_cell(0, 8, _clean(title), new_x="LMARGIN", new_y="NEXT")
    if warning:
        pdf.set_font(FONT, "I", 10)
        pdf.set_text_color(170, 60, 0)
        pdf.multi_cell(0, 6, _clean(warning), new_x="LMARGIN", new_y="NEXT")
        pdf.set_text_color(0, 0, 0)
    pdf.ln(3)
    pdf.set_font(FONT, "", 11)


def report_to_pdf(content_md: str, title: str, warning: str | None = None) -> bytes:
    content = _clean(content_md)
    pdf = _new_document()
    _heading(pdf, title, warning)
    try:
        styles = {
            tag: TextStyle(
                font_family=FONT, font_style="B", font_size_pt=size, color=(25, 25, 25), t_margin=5, b_margin=2
            )
            for tag, size in _HEADING_SIZES.items()
        }
        pdf.write_html(_to_html(content), font_family=FONT, tag_styles=styles)
    except Exception:
        log.warning("PDF layout failed, falling back to plain text", exc_info=True)
        pdf = _new_document()
        _heading(pdf, title, warning)
        pdf.multi_cell(0, 6, content, new_x="LMARGIN", new_y="NEXT")
    return bytes(pdf.output())
