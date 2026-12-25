"""Writing an approved CV or letter as a Word or PDF file.

One column, plain headings and real text, because that is what recruiters'
software reads most reliably.
"""

from __future__ import annotations

import io
import re
from pathlib import Path

from docx import Document as WordDocument
from docx.shared import Mm, Pt, RGBColor
from fpdf import FPDF

FONTS = [  # the first complete family that this computer has
    (Path("C:/Windows/Fonts"), "calibri.ttf", "calibrib.ttf"), (Path("C:/Windows/Fonts"), "arial.ttf", "arialbd.ttf"),
    (Path("/System/Library/Fonts/Supplemental"), "Arial.ttf", "Arial Bold.ttf"),
    (Path("/usr/share/fonts/truetype/dejavu"), "DejaVuSans.ttf", "DejaVuSans-Bold.ttf"),
]
ACCENT = (31, 58, 110)


def sections(content: dict) -> list:
    """The CV in reading order, as (heading, entries). A plain string is a paragraph."""
    found = [("", [content["summary"]] if content["summary"] else []), ("Skills", [", ".join(content["skills"])] if content["skills"] else [])]
    found += [(heading, [item for item in content[name] if item["include"]]) for heading, name in
              (("Projects", "projects"), ("Experience", "employment"), ("Education", "education"))]
    found += [("Certifications", [{"title": "", "points": content["certifications"]}] if content["certifications"] else []),
              ("Achievements", [{"title": "", "points": content["achievements"]}] if content["achievements"] else [])]
    return [(heading, entries) for heading, entries in found if entries]


def file_name(kind: str, content: dict, company: str, extension: str) -> str:
    parts = [content["name"], "CV" if kind == "cv" else "Cover letter", company]
    name = " - ".join(part for part in (re.sub(r"[^\w .&-]+", " ", part).strip() for part in parts) if part)
    return f"{re.sub(r' +', ' ', name)[:100]}.{extension}"


def to_word(kind: str, content: dict) -> bytes:
    document = WordDocument()
    section = document.sections[0]
    section.page_width, section.page_height = Mm(210), Mm(297)
    section.left_margin = section.right_margin = Mm(20)
    section.top_margin = section.bottom_margin = Mm(17)
    normal = document.styles["Normal"]
    normal.font.name, normal.font.size = "Calibri", Pt(10.5 if kind == "cv" else 11)
    normal.paragraph_format.space_after = Pt(3 if kind == "cv" else 9)

    def line(text: str, size: float | None = None, bold: bool = False, colour: bool = False, before: float = 0, style: str | None = None):
        paragraph = document.add_paragraph(style=style)
        paragraph.paragraph_format.space_before = Pt(before)
        run = paragraph.add_run(text)
        run.bold = bold
        run.font.size = Pt(size) if size else None
        if colour:
            run.font.color.rgb = RGBColor(*ACCENT)
        return paragraph

    line(content["name"], 18, bold=True, colour=True)
    line("  |  ".join(content["contact"]), 9.5)
    if kind == "letter":
        for text in (content["date"], content["employer"], content["greeting"], *_paragraphs(content["body"]), content["closing"], content["name"]):
            if text:
                line(text)
    else:
        for heading, entries in sections(content):
            if heading:
                title = document.add_heading(level=2)
                title.paragraph_format.space_before, title.paragraph_format.space_after = Pt(9), Pt(3)
                run = title.add_run(heading)
                run.font.name, run.font.size, run.font.color.rgb = "Calibri", Pt(12.5), RGBColor(*ACCENT)
            for entry in entries:
                if isinstance(entry, str):
                    line(entry)
                    continue
                if entry["title"]:
                    paragraph = line(entry["title"], bold=True, before=3)
                    paragraph.paragraph_format.keep_with_next = True
                    extra = " | ".join(part for part in (entry["subtitle"], entry["link"]) if part)
                    if extra:
                        paragraph.add_run(f"  |  {extra}")
                for point in entry["points"]:
                    line(point, style="List Bullet").paragraph_format.space_after = Pt(1)
    output = io.BytesIO()
    document.save(output)
    return output.getvalue()


def to_pdf(kind: str, content: dict) -> bytes:
    pdf = FPDF(format="A4")
    pdf.set_margins(20, 17, 20)
    pdf.set_auto_page_break(True, 17)
    family = _font(pdf)
    pdf.set_title(f"{content['name']} {'CV' if kind == 'cv' else 'cover letter'}")
    pdf.add_page()
    safe = (lambda text: text) if family == "Body" else (lambda text: text.encode("latin-1", "replace").decode("latin-1"))

    def line(text: str, size: float, bold: bool = False, colour: tuple = (30, 30, 30), after: float = 1, indent: float = 0) -> None:
        pdf.set_font(family, "B" if bold else "", size)
        pdf.set_text_color(*colour)
        pdf.set_x(pdf.l_margin + indent)
        pdf.multi_cell(0, size * 0.48, safe(text), align="L", new_x="LMARGIN", new_y="NEXT")
        pdf.ln(after)

    line(content["name"], 18, bold=True, colour=ACCENT)
    line("  |  ".join(content["contact"]), 9.5, colour=(90, 90, 90), after=4)
    if kind == "letter":
        for text in (content["date"], content["employer"], content["greeting"], *_paragraphs(content["body"]), content["closing"], content["name"]):
            if text:
                line(text, 11, after=4)
    else:
        for heading, entries in sections(content):
            if heading:
                pdf.ln(2)
                line(heading, 12.5, bold=True, colour=ACCENT, after=0.5)
                pdf.set_draw_color(190, 200, 220)
                pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())
                pdf.ln(2)
            for entry in entries:
                if isinstance(entry, str):
                    line(entry, 10.5)
                    continue
                if entry["title"]:
                    if pdf.get_y() > pdf.h - 35:
                        pdf.add_page()  # do not leave a title alone at the bottom
                    line(entry["title"], 10.5, bold=True, after=0)
                    extra = "  |  ".join(part for part in (entry["subtitle"], entry["link"]) if part)
                    if extra:
                        line(extra, 9.5, colour=(90, 90, 90), after=0.5)
                for point in entry["points"]:
                    line(f"\u2022 {point}" if family == "Body" else f"- {point}", 10.5, after=0.5, indent=2)
                pdf.ln(1)
    return bytes(pdf.output())


def _paragraphs(text: str) -> list:
    return [re.sub(r"\s*\n\s*", " ", part).strip() for part in re.split(r"\n\s*\n", text) if part.strip()]


def _font(pdf: FPDF) -> str:
    for folder, regular, bold in FONTS:
        if (folder / regular).is_file() and (folder / bold).is_file():
            pdf.add_font("Body", "", str(folder / regular))
            pdf.add_font("Body", "B", str(folder / bold))
            return "Body"
    return "helvetica"  # built in, but it only knows western European letters
