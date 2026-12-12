from io import BytesIO
import json
from zipfile import ZipFile

import pytest

from app.tools.artifacts import Draft, render
from app.tools.report import PREFIX


def report(ext, *sections):
    data = {"title":"Quarterly review","sections":list(sections)}
    return BytesIO(render(Draft(name="results."+ext,content=PREFIX+json.dumps(data))))


def test_word_report():
    docx = pytest.importorskip("docx")
    source = report("docx",{"title":"Sales","text":"Growth","bullets":["First"],
                            "rows":[["Team","Score"],["Atlas",3]]})
    result = docx.Document(source)
    assert result.sections[0].header.paragraphs[0].text == "Quarterly review"
    assert result.tables[0].cell(1,0).text == "Atlas"
    assert result.paragraphs[-1].style.name=="List Bullet"
    with ZipFile(source) as package:
        assert b'PAGE' in package.read("word/footer1.xml")


def test_excel_report():
    excel = pytest.importorskip("openpyxl")
    source = report("xlsx",{"title":"Data","chart":True,"total":True,"rows":[["Team","Score"],["=1+1",3]]},
                    {"title":"Expenses","rows":[["Item","Cost"],["Travel",4]]})
    book = excel.load_workbook(source)
    assert book.sheetnames==["Data","Expenses"]
    assert book.active["A2"].data_type=="s"
    assert book.active["B3"].value=="=SUM(B2:B2)"
    assert len(book.active._charts)==1 and len(book.active.tables)==1
    assert excel.load_workbook(source,data_only=True).active["B3"].value is None


def test_slides_report():
    pptx = pytest.importorskip("pptx")
    rows = [["Team","Score"],["Atlas",3]]
    deck = pptx.Presentation(report("pptx",{"title":"Stats","notes":"Present this","rows":rows,"chart":True},
                                    {"title":"Source","rows":rows}))
    assert deck.slides[0].notes_slide.notes_text_frame.text=="Present this"
    assert deck.slides[0].shapes[1].has_chart
    assert deck.slides[1].shapes[1].table.cell(1,0).text=="Atlas"


def test_invalid_report_data():
    for rows in ([["a","a"],[1,2]], [["a","b"],[1]], [["a","b"],["x","=1+2"]]):
        with pytest.raises(ValueError):
            report("xlsx",{"title":"Bad","rows":rows,"total":True})


def test_chart_embedded_workbook_labels_remain_text():
    pytest.importorskip("pptx")
    excel = pytest.importorskip("openpyxl")
    source = report("pptx",{"title":"Counts","chart":True,
                            "rows":[["Team","=SUM(1,1)"],["=2+3",5],["https://example.org",4]]})
    with ZipFile(source) as deck:
        workbook, = [n for n in deck.namelist() if n.endswith(".xlsx")]
        sheet = excel.load_workbook(BytesIO(deck.read(workbook))).active
        assert sheet["B1"].data_type==sheet["A2"].data_type=="s"
        assert sheet["A2"].value=="=2+3" and sheet["A3"].hyperlink is None
        assert sheet["B3"].value==4


def test_paginated_pdf_report_does_not_render_input_as_markup():
    pytest.importorskip("reportlab")
    pdf = pytest.importorskip("pypdf")
    source = report("pdf",{"title":"Results","text":'<img src="file:///missing"/>',
                           "bullets":["First"],"rows":[["Group","Count"]]+[[str(i),i] for i in range(80)]})
    document = pdf.PdfReader(source)
    assert len(document.pages)>1 and document.metadata.title=="Quarterly review"
    assert '<img src="file:///missing"/>' in document.pages[0].extract_text()
    for i,page in enumerate(document.pages,1):
        assert f"Page {i}" in page.extract_text() and "Count" in page.extract_text()


def test_static_document_downloads():
    pytest.importorskip("yaml")
    for ext, text in [("yaml","items: [Lark]"),("xml","<name>Lark</name>"),
                      ("html","<h1>Lark</h1><p>&lt;script&gt;</p>")]:
        assert b"Lark" in render(Draft(name="copy."+ext,content=text))
    for ext, text in [("yaml","items: &a [*a]"),("yaml","a: 2\na: 3"),("xml",'<?xml-stylesheet href="x"?><a/>'),
                      ("html",'<p onclick="alert(1)">Bad</p>'),("html","<script>example</script>")]:
        with pytest.raises(ValueError):
            render(Draft(name="copy."+ext,content=text))
