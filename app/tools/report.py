"""Opt-in, validated report layout for the existing chat artifact renderers."""
from io import BytesIO
import re
from typing import Annotated

from pydantic import Field, FiniteFloat, model_validator

from app.tools.registry import NoArguments

PREFIX = "ATLAS-REPORT/1\n"
HELP = (' Optional PDF/DOCX/XLSX/PPTX reports start with ATLAS-REPORT/1 then newline then JSON '
        '{"title":"Report","sections":[{"title":"Sales","rows":[["Region","Units"],["East",5]]}]}. '
        'PDF and DOCX sections may add text and bullets. XLSX uses one sheet per section and optional total=true '
        '(SUM column B, recalculate externally). PPTX supports notes and text. Set chart=true on XLSX/PPTX '
        'for a two-column labeled numeric bar chart.')

Cell = Annotated[str, Field(max_length=300)] | FiniteFloat
Row = Annotated[list[Cell], Field(min_length=1,max_length=12)]


class Section(NoArguments):
    title: str = Field(min_length=1,max_length=80)
    text: str = Field(default="",max_length=2500)
    bullets: list[Annotated[str,Field(max_length=250)]] = Field(default_factory=list,max_length=16)
    rows: list[Row] = Field(default_factory=list,max_length=100)
    notes: str = Field(default="",max_length=1500)
    chart: bool = False
    total: bool = False

    @model_validator(mode="after")
    def valid(self):
        if self.rows and (len(self.rows)<2 or any(len(row)!=len(self.rows[0]) for row in self.rows)
                          or not all(isinstance(x,str) and x.strip() for x in self.rows[0])
                          or len({x.casefold() for x in self.rows[0]})!=len(self.rows[0])):
            raise ValueError("Include distinct column headers and rectangular data")
        if self.total or self.chart:
            if not self.rows or len(self.rows[0])!=2 or any(not isinstance(r[1],float) for r in self.rows[1:]):
                raise ValueError("Use two columns with numeric measures")
        return self


class Report(NoArguments):
    title: str = Field(min_length=1,max_length=120)
    sections: list[Section] = Field(min_length=1,max_length=12)


def word(report):
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    doc = Document()
    doc.add_heading(report.title,0)
    doc.sections[0].header.paragraphs[0].text = report.title
    footer = doc.sections[0].footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    footer.add_run("Page ")
    page = OxmlElement("w:fldSimple")
    page.set(qn("w:instr"),"PAGE")
    footer._p.append(page)
    for section in report.sections:
        if section.chart or section.total or section.notes:
            raise ValueError
        doc.add_heading(section.title,1)
        if section.text:
            doc.add_paragraph(section.text)
        for bullet in section.bullets:
            doc.add_paragraph(bullet,style="List Bullet")
        if section.rows:
            table = doc.add_table(rows=0,cols=len(section.rows[0]))
            table.style = "Table Grid"
            for index, row in enumerate(section.rows):
                for cell, value in zip(table.add_row().cells,row):
                    cell.paragraphs[0].add_run(str(value)).bold = index==0
    return doc


def workbook(report):
    from openpyxl import Workbook
    from openpyxl.chart import BarChart, Reference
    from openpyxl.worksheet.table import Table, TableStyleInfo
    from openpyxl.utils import get_column_letter

    book = Workbook()
    book.remove(book.active)
    book.properties.title = report.title
    names = set()
    for index,section in enumerate(report.sections,1):
        name = section.title
        if (not section.rows or section.text or section.notes or section.bullets or len(name)>31
                or re.search(r"[\\/*?:\[\]]",name) or name.casefold() in names):
            raise ValueError
        names.add(name.casefold())
        sheet = book.create_sheet(name)
        sheet.freeze_panes = "A2"
        for y,row in enumerate(section.rows,1):
            for x,value in enumerate(row,1):
                cell = sheet.cell(y,x,value)
                if isinstance(value,str):
                    cell.data_type = "s"
                sheet.column_dimensions[get_column_letter(x)].width = 20
        table = Table(displayName=f"Data_{index}",ref=sheet.dimensions)
        table.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2",showRowStripes=True)
        sheet.add_table(table)
        end = len(section.rows)
        if section.total:
            sheet.cell(end+1,1,"Total")
            sheet.cell(end+1,2,f"=SUM(B2:B{end})")
            book.calculation.fullCalcOnLoad = True
        if section.chart:
            chart = BarChart()
            chart.title = section.title
            chart.add_data(Reference(sheet,min_col=2,min_row=1,max_row=end),titles_from_data=True)
            chart.set_categories(Reference(sheet,min_col=1,min_row=2,max_row=end))
            sheet.add_chart(chart,"D2")
    return book


def presentation(report):
    from pptx import Presentation
    from pptx.chart.data import CategoryChartData
    from pptx.enum.chart import XL_CHART_TYPE
    from pptx.util import Inches

    class LabelSafeChart(CategoryChartData):
        # python-pptx otherwise auto-detects formulas and URLs in untrusted labels.
        def __init__(self, rows):
            super().__init__()
            self.rows = rows

        @property
        def xlsx_blob(self):
            from xlsxwriter import Workbook
            stream = BytesIO()
            with Workbook(stream, {"in_memory":True}) as book:
                sheet = book.add_worksheet("Sheet1")
                for index, (label, value) in enumerate(self.rows):
                    sheet.write_string(index,0,str(label))
                    if index:
                        sheet.write_number(index,1,value)
                    else:
                        sheet.write_string(index,1,value)
            return stream.getvalue()

    deck = Presentation()
    deck.core_properties.title = report.title
    for part in report.sections:
        if (part.total or part.bullets or len(part.rows)>10 or len(part.text)>500
                or (part.rows and (part.text or len(part.rows[0])>6))):
            raise ValueError
        slide = deck.slides.add_slide(deck.slide_layouts[5 if part.rows else 1])
        slide.shapes.title.text = part.title
        if part.notes:
            slide.notes_slide.notes_text_frame.text = part.notes
        bounds = tuple(Inches(v) for v in (.6,1.7,8.8,5))
        if part.chart:
            data = LabelSafeChart(part.rows)
            data.categories = [str(r[0]) for r in part.rows[1:]]
            data.add_series(part.rows[0][1],[r[1] for r in part.rows[1:]])
            slide.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED,*bounds,data)
        elif part.rows:
            table = slide.shapes.add_table(len(part.rows),len(part.rows[0]),*bounds).table
            for y,row in enumerate(part.rows):
                for x,value in enumerate(row):
                    table.cell(y,x).text = str(value)
        else:
            slide.placeholders[1].text = part.text
    return deck


def render(ext, content):
    report = Report.model_validate_json(content[len(PREFIX):])
    if any(re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]",s) for s in strings(report.model_dump())):
        raise ValueError
    if ext=="pdf":
        return formatted_pdf(report)
    output = BytesIO()
    {"docx":word,"xlsx":workbook,"pptx":presentation}[ext](report).save(output)
    return output.getvalue()


def strings(value):
    if isinstance(value,str):
        yield value
    if isinstance(value,(dict,list)):
        for item in value.values() if isinstance(value,dict) else value:
            yield from strings(item)


def formatted_pdf(report):
    from xml.sax.saxutils import escape
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from reportlab.platypus.doctemplate import LayoutError

    for value in strings(report.model_dump()):
        value.encode("cp1252")
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer,pagesize=letter,title=report.title,author="Atlas",
                            leftMargin=48,rightMargin=48,topMargin=56,bottomMargin=54)
    styles = getSampleStyleSheet()
    ink = colors.HexColor("#183450")
    styles["Heading2"].textColor = ink
    styles["Title"].textColor = ink

    def page(canvas, document):
        canvas.saveState()
        canvas.setFillColor(ink)
        canvas.setFont("Helvetica",9)
        canvas.drawRightString(564,28,f"Page {document.page}")
        canvas.restoreState()

    story = [Paragraph(escape(report.title),styles["Title"])]
    for part in report.sections:
        if part.chart or part.total or part.notes:
            raise ValueError
        story.append(Paragraph(escape(part.title),styles["Heading2"]))
        for paragraph in part.text.splitlines():
            story.append(Paragraph(escape(paragraph),styles["BodyText"]))
        for bullet in part.bullets:
            story.append(Paragraph(escape(bullet),styles["Bullet"],bulletText="•"))
        if part.rows:
            if len(part.rows[0])>6:
                raise ValueError
            cells = [[Paragraph(escape(str(value)),styles["BodyText"]) for value in row] for row in part.rows]
            table = Table(cells,colWidths=[504/len(cells[0])]*len(cells[0]),repeatRows=1)
            table.setStyle(TableStyle([
                ("BACKGROUND",(0,0),(-1,0),colors.HexColor("#dbe9f4")),
                ("GRID",(0,0),(-1,-1),.4,colors.HexColor("#aabaca")),
                ("VALIGN",(0,0),(-1,-1),"TOP"),
            ]))
            story.extend([Spacer(1,10),table])
    try:
        doc.build(story,onFirstPage=page,onLaterPages=page)
    except LayoutError as exc:
        raise ValueError("Reduce PDF table width or cell length") from exc
    return buffer.getvalue()
