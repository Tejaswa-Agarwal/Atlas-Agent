"""Optional, bounded document writers loaded only for the selected format."""
import csv
from io import BytesIO, StringIO
import textwrap


def pdf(text, *, pages=None):
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen.canvas import Canvas

    output = BytesIO()
    page = Canvas(output, pagesize=letter, pageCompression=0)
    for content in pages or [text]:
        # The standard Courier font has a bounded character repertoire.
        content.encode("cp1252")
        page.setFont("Courier", 10)
        y = 744
        for paragraph in content.splitlines():
            for line in textwrap.wrap(paragraph, width=83) or [""]:
                if y < 48:
                    page.showPage()
                    page.setFont("Courier", 10)
                    y = 744
                page.drawString(54, y, line)
                y -= 14
        page.showPage()
    page.save()
    return output.getvalue()


def spreadsheet(text):
    from openpyxl import Workbook
    from openpyxl.cell import WriteOnlyCell

    try:
        rows = list(csv.reader(StringIO(text, newline=""), strict=True))
    except csv.Error as exc:
        raise ValueError("Invalid CSV spreadsheet input") from exc
    if len(rows) > 1000 or any(len(row) > 64 for row in rows):
        raise ValueError("A generated spreadsheet supports up to 1,000 rows and 64 columns")
    book = Workbook(write_only=True)
    sheet = book.create_sheet("Data")
    for row in rows:
        cells = []
        for value in row:
            cell = WriteOnlyCell(sheet, value=value)
            # Treat all cells as text, including formula-like values and leading zeros.
            cell.data_type = "s"
            cells.append(cell)
        sheet.append(cells)
    output = BytesIO()
    book.save(output)
    return output.getvalue()


def slides(text):
    from pptx import Presentation
    from pptx.util import Pt

    sections = [part.strip().splitlines() for part in text.split("\n\n") if part.strip()]
    if not 1 <= len(sections) <= 20:
        raise ValueError("Provide one to twenty slide sections")
    if any(len(lines[0]) > 80 or len(lines) > 8 or any(len(line) > 100 for line in lines[1:]) for lines in sections):
        raise ValueError("Use a short slide title and no more than seven short body lines per slide")
    deck = Presentation()
    for title, *body in sections:
        slide = deck.slides.add_slide(deck.slide_layouts[1])
        slide.shapes.title.text = title
        frame = slide.placeholders[1].text_frame
        for index, line in enumerate(body):
            paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
            paragraph.text = line.lstrip("- ")
            paragraph.font.size = Pt(21)
    output = BytesIO()
    deck.save(output)
    return output.getvalue()
