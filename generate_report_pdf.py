
from pathlib import Path
import re

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    PageBreak,
)

report_path = Path("report/project_report.md")
pdf_path = Path("report/project_report.pdf")

styles = getSampleStyleSheet()

styles.add(ParagraphStyle(
    name="ReportTitle",
    parent=styles["Title"],
    fontSize=22,
    leading=28,
    alignment=TA_CENTER,
    spaceAfter=20,
))

styles.add(ParagraphStyle(
    name="SectionHeading",
    parent=styles["Heading1"],
    fontSize=15,
    leading=19,
    spaceBefore=14,
    spaceAfter=8,
))

styles.add(ParagraphStyle(
    name="SubHeading",
    parent=styles["Heading2"],
    fontSize=12,
    leading=15,
    spaceBefore=10,
    spaceAfter=6,
))

styles.add(ParagraphStyle(
    name="BodyTextCustom",
    parent=styles["BodyText"],
    fontSize=9.5,
    leading=14,
    spaceAfter=7,
))

def clean_text(text):
    text = text.strip()
    text = re.sub(r"\*\*(.*?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"`(.*?)`", r"<font name='Courier'>\1</font>", text)
    return text

def add_page_number(canvas, document):
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.drawString(40, 25, "Natural-Language Data Analytics Assistant")
    canvas.drawRightString(A4[0] - 40, 25, f"Page {document.page}")
    canvas.restoreState()

if not report_path.exists():
    raise FileNotFoundError("project_report.md was not found in the report folder.")

lines = report_path.read_text(encoding="utf-8").splitlines()
story = []
paragraph_lines = []
i = 0

def flush_paragraph():
    if paragraph_lines:
        text = " ".join(paragraph_lines)
        story.append(Paragraph(clean_text(text), styles["BodyTextCustom"]))
        paragraph_lines.clear()

while i < len(lines):
    line = lines[i].strip()

    if not line:
        flush_paragraph()
        i += 1
        continue

    if line.startswith("|"):
        flush_paragraph()
        table_lines = []

        while i < len(lines) and lines[i].strip().startswith("|"):
            table_lines.append(lines[i].strip())
            i += 1

        rows = []
        for table_line in table_lines:
            cells = [cell.strip() for cell in table_line.strip("|").split("|")]
            if all(re.fullmatch(r":?-{3,}:?", cell) for cell in cells):
                continue
            rows.append([Paragraph(clean_text(cell), styles["BodyTextCustom"])
                         for cell in cells])

        if rows:
            col_count = max(len(row) for row in rows)
            for row in rows:
                row.extend([""] * (col_count - len(row)))

            table = Table(rows, repeatRows=1, hAlign="LEFT")
            table.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.black),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]))
            story.append(table)
            story.append(Spacer(1, 10))
        continue

    if line.startswith("# "):
        flush_paragraph()
        story.append(Paragraph(clean_text(line[2:]), styles["ReportTitle"]))
    elif line.startswith("## "):
        flush_paragraph()
        story.append(Paragraph(clean_text(line[3:]), styles["SectionHeading"]))
    elif line.startswith("### "):
        flush_paragraph()
        story.append(Paragraph(clean_text(line[4:]), styles["SubHeading"]))
    elif line.startswith("- "):
        flush_paragraph()
        story.append(Paragraph(
            "&#8226; " + clean_text(line[2:]),
            styles["BodyTextCustom"]
        ))
    else:
        paragraph_lines.append(line)

    i += 1

flush_paragraph()

document = SimpleDocTemplate(
    str(pdf_path),
    pagesize=A4,
    rightMargin=45,
    leftMargin=45,
    topMargin=50,
    bottomMargin=45,
)

document.build(
    story,
    onFirstPage=add_page_number,
    onLaterPages=add_page_number,
)

print("PDF created successfully:", pdf_path.resolve())
