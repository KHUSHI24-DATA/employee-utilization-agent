"""Makes the PDF and Word copies of the guides that the app shows. Run after changing a guide:

uv run --group guides python -m scripts.build_guide_files
"""

import hashlib
import json
import re
from pathlib import Path
from xml.sax.saxutils import escape

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import HRFlowable, Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer

from app.config import PROJECT_ROOT

DOCS, FILES, LOGO = PROJECT_ROOT / "knowledge/docs", PROJECT_ROOT / "knowledge/files", PROJECT_ROOT / "logo.png"
NAVY, MUTED, LINE = "011F47", "586474", "DFE4EA"
AUDIENCE = {"all": "Everyone", "manager": "Resource manager", "lead": "Team lead"}
FOOTER = "Sample guide written for a demo. It is not a real company policy."
LOGO_WIDTH = 1.7  # inches


def read(path: Path) -> tuple[dict[str, str], list[tuple[str, str]]]:
    """The labels at the top of a guide, then its blocks: chapter, section or text."""
    _, front, body = path.read_text(encoding="utf-8").split("---\n", 2)
    labels = {k.strip(): v.strip().strip('"') for k, _, v in (line.partition(":") for line in front.splitlines())}
    blocks = []
    for block in re.split(r"\n\s*\n", body.strip()):
        kind = "section" if block.startswith("### ") else "chapter" if block.startswith("## ") else "text"
        if not block.startswith("# "):  # the title is already in the labels
            blocks.append((kind, " ".join(block.lstrip("# ").split())))
    return labels, blocks


def details(labels: dict[str, str]) -> str:
    return (
        f"Owner: {labels['owner']}  |  Version {labels['version']}  |  Effective {labels['effective']}  |  For: {AUDIENCE[labels['role']]}"
    )


def logo_height() -> float:
    data = LOGO.read_bytes()
    width, height = int.from_bytes(data[16:20]), int.from_bytes(data[20:24])  # from the PNG header
    return LOGO_WIDTH * height / width


def make_pdf(labels: dict[str, str], blocks: list[tuple[str, str]], path: Path) -> None:
    def style(name: str, size: float, lead: float, color: str = "17212E", bold: bool = False, **space: float) -> ParagraphStyle:
        font = "Helvetica-Bold" if bold else "Helvetica"
        return ParagraphStyle(name, fontName=font, fontSize=size, leading=lead, textColor=HexColor(f"#{color}"), **space)

    styles = {
        "title": style("title", 22, 27, NAVY, True, spaceBefore=16, spaceAfter=4),
        "details": style("details", 9.5, 13, MUTED, spaceAfter=8),
        "chapter": style("chapter", 15, 19, NAVY, True, spaceBefore=16, spaceAfter=2),
        "section": style("section", 12, 16, NAVY, True, spaceBefore=11, spaceAfter=3),
        "text": style("text", 11, 16),
    }
    logo = Image(str(LOGO), width=LOGO_WIDTH * inch, height=logo_height() * inch, hAlign="LEFT")
    story = [logo, Paragraph(escape(labels["title"]), styles["title"]), Paragraph(escape(details(labels)), styles["details"]),
             HRFlowable(width="100%", color=HexColor(f"#{LINE}"), thickness=1)]  # fmt: skip
    held = []
    for kind, text in blocks:
        held.append(Paragraph(escape(text), styles[kind]))
        if kind == "text":  # keep a heading with the text under it
            story.append(KeepTogether(held))
            held = []
    story += [Spacer(1, 6), *held]

    def footer(canvas, doc) -> None:
        canvas.saveState()
        canvas.setFont("Helvetica", 9)
        canvas.setFillColor(HexColor(f"#{MUTED}"))
        canvas.drawString(inch, 0.6 * inch, FOOTER)
        canvas.drawRightString(letter[0] - inch, 0.6 * inch, f"Page {doc.page}")
        canvas.restoreState()

    document = SimpleDocTemplate(
        str(path), pagesize=letter, leftMargin=inch, rightMargin=inch, topMargin=0.9 * inch, bottomMargin=inch,
        title=labels["title"], author=labels["owner"], subject=FOOTER, invariant=True,
    )  # fmt: skip
    document.build(story, onFirstPage=footer, onLaterPages=footer)


def make_docx(labels: dict[str, str], blocks: list[tuple[str, str]], path: Path) -> None:
    document = Document()
    page = document.sections[0]
    page.page_width, page.page_height = Inches(8.5), Inches(11)
    page.left_margin = page.right_margin = page.top_margin = page.bottom_margin = Inches(1)
    for name, size, color, before, after in (
        ("Normal", 11, "17212E", 0, 6), ("Title", 22, NAVY, 12, 4), ("Heading 1", 15, NAVY, 16, 4), ("Heading 2", 12, NAVY, 10, 3),
    ):  # fmt: skip
        style = document.styles[name]
        style.font.name, style.font.size, style.font.color.rgb = "Arial", Pt(size), RGBColor.from_string(color)
        style.font.bold = name != "Normal"
        fonts = style.element.get_or_add_rPr().get_or_add_rFonts()
        for theme in ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme"):
            fonts.attrib.pop(qn(f"w:{theme}"), None)  # a theme font would win over Arial
        style.paragraph_format.space_before, style.paragraph_format.space_after = Pt(before), Pt(after)
        style.paragraph_format.keep_with_next = name != "Normal"
        for border in style.element.findall(f".//{qn('w:pBdr')}"):
            border.getparent().remove(border)
    document.core_properties.title, document.core_properties.author = labels["title"], labels["owner"]
    document.add_paragraph().add_run().add_picture(str(LOGO), width=Inches(LOGO_WIDTH))
    document.add_paragraph(labels["title"], style="Title")
    run = document.add_paragraph().add_run(details(labels))
    run.font.size, run.font.color.rgb = Pt(9.5), RGBColor.from_string(MUTED)
    for kind, text in blocks:
        document.add_paragraph(text, style={"chapter": "Heading 1", "section": "Heading 2", "text": "Normal"}[kind])
    footer = page.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.LEFT
    footer.add_run(f"{FOOTER}  Page ")
    for kind, text in (("begin", None), (None, "PAGE"), ("end", None)):
        element = OxmlElement("w:fldChar" if kind else "w:instrText")
        if kind:
            element.set(qn("w:fldCharType"), kind)
        else:
            element.text = text
        footer.add_run()._r.append(element)
    for run in footer.runs:
        run.font.size, run.font.color.rgb = Pt(9), RGBColor.from_string(MUTED)
    document.save(str(path))


def main() -> None:
    FILES.mkdir(exist_ok=True)
    made = {}
    for source in sorted(DOCS.glob("*.md")):
        labels, blocks = read(source)
        make_pdf(labels, blocks, FILES / f"{source.stem}.pdf")
        make_docx(labels, blocks, FILES / f"{source.stem}.docx")
        made[source.stem] = hashlib.sha256(source.read_bytes()).hexdigest()
    (FILES / "made-from.json").write_text(json.dumps(made, indent=2) + "\n")
    print(f"Made PDF and Word copies of {len(made)} guides")


if __name__ == "__main__":
    main()
