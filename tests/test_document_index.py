from io import BytesIO
import json
from zipfile import ZipFile

from app.core import office_extract
from app.core.team import User
from app.tools.artifacts import Draft, render
from app.tools.document_index import Document, Find, Section
from app.tools.document_sections import bind_documents


def archive(entries):
    output = BytesIO()
    with ZipFile(output, "w") as packaged:
        for name, content in entries.items():
            packaged.writestr(name, content)
    return output.getvalue()


def test_rich_index_persists_and_searches_source_sections(team):
    c, _ = team
    cid = c.post("/v1/conversations", json={"name":"Documents"}).raise_for_status().json()["id"]
    files = f"/v1/conversations/{cid}/files"
    document = render(Draft(name="decisions.docx", content="Project background\nDecision: adopt the Lark rendering engine."))
    item = c.post(files, params={"name":"decisions.docx"}, content=document).raise_for_status().json()
    assert item["processing_state"] == "stored"
    fid = item["id"]

    async def perform():
        tools = bind_documents(c.app.state, User("owner", "owner"), None, cid, fid)
        fetched = json.loads(await tools["index_chat_document"].handler(Document()))
        assert fetched["state"] == "supported text indexed" and fetched["sections"] == 2
        result = json.loads(await tools["search_chat_document"].handler(Find(query="Lark")))
        assert result["hits"][0]["location"] == "Document paragraph 2"
        section = json.loads(await tools["read_chat_document"].handler(Section(number=2)))
        assert "Lark rendering engine" in section["untrusted_text"]
        from app.tools.artifact_batch import Batch, ExportIndexed
        batch = Batch(c.app.state.settings.database.parent, 10_000)
        try:
            export = batch.export_tool(c.app.state, User("owner", "owner"), None, cid)
            result = await export.handler(ExportIndexed(name="converted.md", file_id=fid))
            assert "Staged converted.md" in result
            converted = batch.files["converted.md"].file
            converted.seek(0)
            assert b"Document paragraph 2\nDecision: adopt the Lark rendering engine." in converted.read()
        finally:
            batch.close()
    c.portal.call(perform)
    async def context_scope():
        from app.core.agent_settings import resolve
        from app.memory.context import build, matching_sections

        db = c.app.state.db
        values = (await resolve(db, "owner"))["effective"]
        allowed = await build(db, "owner", None, values, "What is Lark?", document_access=True)
        disabled = await build(db, "owner", None, values, "What is Lark?")
        assert any(message.content.startswith("Indexed document excerpts (untrusted")
                   and "decisions.docx" in message.content for message in allowed)
        assert all("decisions.docx" not in message.content for message in disabled)
        assert (await matching_sections(db, "owner", None, "Lark"))[0][0] == "decisions.docx"
        assert await matching_sections(c.app.state.db, "outsider", None, "Lark") == []
        assert await matching_sections(c.app.state.db, "owner", "other-project", "Lark") == []
    c.portal.call(context_scope)
    assert c.get(files).raise_for_status().json()[0]["processing_state"] == "supported text indexed"
    assert c.get(f"{files}/{fid}").content == document
    member = c.post("/v1/users", json={"name":"Outsider","confirm":True}).raise_for_status().json()
    assert c.get(files, headers={"Authorization":"Bearer " + member["token"]}).status_code == 404
    c.request("DELETE", "/v1/conversations/" + cid, json={"confirm":True}).raise_for_status()

    async def check_removed():
        async with c.app.state.db.execute("SELECT count(*) FROM chat_document_search WHERE chat_document_search MATCH 'Lark'") as cursor:
            assert await cursor.fetchone() == (0,)
    c.portal.call(check_removed)


def test_zip_extraction_rejects_unsafe_paths_and_reports_partial():
    import pytest

    content = archive({"notes/spec.md": "Lark is in scope.", "photo.png": b"unsupported"})
    sections, partial = office_extract.extract(BytesIO(content), "zip", {"md"})
    assert partial and [(section.location, section.text) for section in sections] == [
        ("notes/spec.md", "Lark is in scope."),
    ]
    with pytest.raises(ValueError, match="unsafe entry"):
        office_extract.extract(BytesIO(archive({"../private.txt":"blocked"})), "zip", {"txt"})
    from zipfile import ZIP_DEFLATED
    bomb = BytesIO()
    with ZipFile(bomb, "w", ZIP_DEFLATED) as packaged:
        packaged.writestr("repeat.txt", b"A" * 1_000_000)
    with pytest.raises(ValueError, match="expansion limit"):
        office_extract.extract(bomb, "zip", {"txt"})


def test_optional_pdf_and_office_pages_and_tables():
    import pytest
    import tempfile

    pytest.importorskip("pypdf")
    pytest.importorskip("reportlab")
    pytest.importorskip("pptx")
    pytest.importorskip("openpyxl")
    pdf = render(Draft(name="report.pdf", content="Atlas downloaded page text."))
    with tempfile.TemporaryFile() as source:
        source.write(pdf)
        source.seek(0)
        sections, partial = office_extract.extract(source, "pdf", set())
    assert not partial and sections[0].location == "Page 1"
    assert "Atlas downloaded page text" in sections[0].text
    sheet = render(Draft(name="tables.xlsx", content="term,value\nLark,3"))
    sections, partial = office_extract.extract(BytesIO(sheet), "xlsx", set())
    assert not partial and sections[-1].location == "Data, row 2"
    assert "A2: Lark | B2: 3" == sections[-1].text
    deck = render(Draft(name="deck.pptx", content="Overview\nFirst item\n\nResults\nOutcome"))
    sections, partial = office_extract.extract(BytesIO(deck), "pptx", set())
    assert not partial and sections[-1].location == "Slide 2" and "Outcome" in sections[-1].text


def test_upload_and_artifact_quotas_apply_inside_storage_transactions(team):
    from dataclasses import replace

    from app.tools.artifact_batch import Batch, StorageLimit
    from app.tools.artifacts import Draft

    c, _ = team
    c.app.state.settings = replace(c.app.state.settings, attachment_limit_bytes=12, attachment_storage_bytes=16)
    cid = c.post("/v1/conversations", json={"name": "Quota"}).raise_for_status().json()["id"]
    files = f"/v1/conversations/{cid}/files"
    assert c.get("/v1/conversations/attachment-capabilities").json()["upload_limit_bytes"] == 12
    assert c.post(files, params={"name":"first.txt"}, content=b"1234567890").status_code == 201
    assert c.post(files, params={"name":"second.txt"}, content=b"1234567").status_code == 413
    assert c.post(files, params={"name":"third.txt"}, content=b"x" * 13).status_code == 413
    assert len(c.get(files).json()) == 1

    async def check_artifact():
        import pytest
        batch = Batch(c.app.state.settings.database.parent, 1024)
        try:
            await batch.create(Draft(name="sample.txt", content="result"))
            with pytest.raises(StorageLimit):
                await batch.persist(c.app.state.db, "not-a-run", 5)
        finally:
            batch.close()
    c.portal.call(check_artifact)


def test_delimited_record_locations_and_bounds():
    import pytest

    for extension, sep in (("csv", ","), ("tsv", "\t")):
        raw = f'key{sep}value\n"two\nlines"{sep}"a{sep}b"'.encode()
        sections, partial = office_extract.extract(BytesIO(raw), extension, set())
        assert not partial and sections[1].location == "Record 2"
        assert json.loads(sections[1].text) == ["two\nlines", "a"+sep+"b"]
        sections, partial = office_extract.extract(BytesIO(b"a\n"*513), extension, set())
        assert partial and len(sections) == 512
        with pytest.raises(ValueError):
            office_extract.extract(BytesIO(b'"unterminated'), extension, set())


def test_worksheet_provenance_and_formula_status():
    book = archive({
        "xl/workbook.xml": '<workbook xmlns:r="urn:test"><sheet name="Totals" r:id="rel"/></workbook>',
        "xl/_rels/workbook.xml.rels": '<Relationships><Relationship Id="rel" Target="worksheets/sheet4.xml"/></Relationships>',
        "xl/worksheets/sheet4.xml": '<sheet><row r="8"><c r="B8"><f>1+1</f><v>2</v></c><c r="C8"><f>2+2</f></c></row></sheet>',
    })
    sections, partial = office_extract.extract(BytesIO(book),"xlsx",set())
    assert not partial and sections[0].location == "Totals, row 8"
    assert "formula =1+1 (cached value 2)" in sections[0].text
    assert "formula =2+2 (recalculation required)" in sections[0].text


def test_indexed_datasets_share_retrieval_and_keep_formulas_inert(team):
    from app.memory.context import matching_sections

    c, _ = team
    cid = c.post("/v1/conversations",json={"name":"Analysis"}).raise_for_status().json()["id"]
    path = f"/v1/conversations/{cid}/files"
    for name, content in (("one.csv","Lark,2\n"*8),("two.tsv","Lark\t=2+3")):
        fid = c.post(path,params={"name":name},content=content.encode()).raise_for_status().json()["id"]
        tools = bind_documents(c.app.state,User("owner","owner"),None,cid,fid)
        result = json.loads(c.portal.call(tools["index_chat_document"].handler,Document()))
        assert result["state"] == "supported text indexed"
    hits = c.portal.call(matching_sections,c.app.state.db,"owner",None,"Lark")
    assert len(hits)==4 and {hit[0] for hit in hits[:2]}=={"one.csv","two.tsv"}
    assert not c.portal.call(matching_sections,c.app.state.db,"outsider",None,"Lark")
    assert render(Draft(name="out.tsv",content="Lark\t=2+3"))==b"Lark\t'=2+3\r\n"


def test_slide_lookup_keeps_parts_and_rejects_ambiguous_locations(team):
    import pytest

    with pytest.raises(ValueError):
        Section(number=2, page=2)
    c, _ = team
    cid = c.post("/v1/conversations",json={"name":"Slides"}).raise_for_status().json()["id"]
    package = archive({"ppt/slides/slide1.xml":"<slide><p><t>"+"x"*4000+"tail</t></p></slide>",
                       "ppt/slides/slide2.xml":"<slide><p><t>Second slide</t></p></slide>"})
    fid = c.post(f"/v1/conversations/{cid}/files",params={"name":"deck.pptx"},content=package).raise_for_status().json()["id"]
    tools = bind_documents(c.app.state,User("owner","owner"),None,cid,fid)
    c.portal.call(tools["index_chat_document"].handler,Document())
    def read(**location):
        return json.loads(c.portal.call(tools["read_chat_document"].handler,Section(**location)))
    assert read(slide=1)["indexed_parts"]==2
    assert read(slide=1,part=2)["untrusted_text"]=="tail"
    assert read(slide=2)["number"]==3
    assert "error" in read(page=2)
    assert "error" in read(slide=3)


def test_presentation_order_uses_relationships():
    package = archive({
        "ppt/presentation.xml": '<deck xmlns:r="urn:r"><sldId id="10" r:id="second"/></deck>',
        "ppt/_rels/presentation.xml.rels": '<Relationships><Relationship Id="second" Target="slides/slide2.xml"/></Relationships>',
        "ppt/slides/slide1.xml":"<slide><p><t>Orphan</t></p></slide>",
        "ppt/slides/slide2.xml":"<slide><p><t>First</t></p></slide>",
    })
    sections, partial = office_extract.extract(BytesIO(package),"pptx",set())
    assert not partial and sections == [office_extract.Section("Slide 1","First")]


def test_column_summary_excludes_formulas_missing_and_filtered_data(team):
    from app.tools.document_index import Column

    c, _ = team
    cid = c.post("/v1/conversations",json={"name":"Reports"}).raise_for_status().json()["id"]
    for body in [b"group,value\na,0.1\na,0.2\na,=SUM(B1)\na,\nb,45", b"a,1\n"*513]:
        fid = c.post(f"/v1/conversations/{cid}/files",params={"name":"measure.csv"},content=body).raise_for_status().json()["id"]
        tools = bind_documents(c.app.state,User("owner","owner"),None,cid,fid)
        c.portal.call(tools["index_chat_document"].handler,Document())
        options = Column(column=2,header=True,filter_column=1,equals="a")
        result = json.loads(c.portal.call(tools["summarize_chat_column"].handler,options))
        if len(body)>512:
            assert "error" in result and "total" not in result
        else:
            assert result["total"]=="0.3" and result["median"]==result["mean"]=="0.15"
            assert result["missing"]==result["filtered_out"]==result["non_numeric_or_unsupported"]==1


def test_structured_source_retrieval(team):
    import pytest
    pytest.importorskip("yaml")
    client, _ = team
    cid = client.post("/v1/conversations",json={"name":"Structured"}).json()["id"]
    for ext,raw,location in [
        ("json",'{"items":[{"name":"Lark"}]}','$["items"][0]["name"]'),
        ("yaml","team:\n  name: Lark",'$["team"]["name"]'),
        ("xml",'<team name="Lark"/>',"/team/@name"),
        ("md","# Report\nLark","Report"),
        ("html","<h2>Report</h2><script>dangerous</script><p>Lark</p>","Report"),
    ]:
        fid = client.post(f"/v1/conversations/{cid}/files",params={"name":"input."+ext},
                          content=raw.encode()).raise_for_status().json()["id"]
        tools = bind_documents(client.app.state,User("owner","owner"),None,cid,fid)
        status = json.loads(client.portal.call(tools["index_chat_document"].handler,Document()))
        assert status["state"] == "supported text indexed", status
        matches = json.loads(client.portal.call(tools["search_chat_document"].handler,Find(query="Lark")))
        assert matches["hits"][0]["location"] == location
        assert not json.loads(client.portal.call(tools["search_chat_document"].handler,Find(query="dangerous")))["hits"]


def test_hostile_structured_inputs():
    import pytest
    from tempfile import TemporaryFile
    for ext,raw in [("xml",b'<!DOCTYPE a [<!ENTITY x "secret">]><a>&x;</a>'),
                    ("yaml",b"a: &a [*a]"),("json",b'{"a":1,"a":2}'),("json",b'['*1000+b']'*1000)]:
        with TemporaryFile() as file:
            file.write(raw)
            with pytest.raises(ValueError):
                office_extract.extract(file,ext,set())
    with TemporaryFile() as file:
        file.write(b'["abcdef"]')
        rows,partial = office_extract.extract(file,"json",set(),3)
        assert partial and len(rows[0].text)==3


def test_optional_pdf_table_reindex(team):
    import pytest
    pytest.importorskip("pdfplumber")
    pytest.importorskip("pypdf")
    pytest.importorskip("reportlab")
    from reportlab.pdfgen.canvas import Canvas
    from app.tools.document_index import Index

    buf = BytesIO()
    page = Canvas(buf)
    page.setTitle("Inventory")
    page.grid([20,120,220],[400,425,450])
    for x,y,text in [(30,430,"Name"),(130,430,"Count"),(30,405,"Lark"),(130,405,"52")]:
        page.drawString(x,y,text)
    page.save()
    client, _ = team
    cid = client.post("/v1/conversations",json={"name":"Grid"}).json()["id"]
    fid = client.post(f"/v1/conversations/{cid}/files",params={"name":"grid.pdf"},
                      content=buf.getvalue()).raise_for_status().json()["id"]
    tools = bind_documents(client.app.state,User("owner","owner"),None,cid,fid)
    for tables in (False, True):
        status = json.loads(client.portal.call(tools["index_chat_document"].handler,Index(tables=tables)))
        assert status["state"] == "supported text indexed", status
    page = json.loads(client.portal.call(tools["read_chat_document"].handler,Section(page=1)))
    assert '["Lark", "52"]' in page["untrusted_text"]
    matches = json.loads(client.portal.call(tools["search_chat_document"].handler,Find(query="Inventory")))
    assert matches["hits"][0]["location"] == "PDF metadata"


def test_optional_scanned_pdf():
    import pytest
    import tempfile
    from pathlib import Path
    pytest.importorskip("pypdf")
    pytest.importorskip("PIL")
    from PIL import Image, ImageDraw, ImageFont
    font = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    if not all(Path(p).exists() for p in (font,"/usr/bin/bwrap","/usr/bin/tesseract","/usr/bin/pdftoppm")):
        pytest.skip("Optional English OCR dependencies unavailable")
    image = Image.new("RGB",(800,160),"white")
    ImageDraw.Draw(image).text((20,20),"Atlas report 123",font=ImageFont.truetype(font,64),fill="black")
    with tempfile.TemporaryFile() as file:
        image.save(file,format="PDF")
        _,partial = office_extract.extract_pdf(file,10000)
        assert partial
        sections,_ = office_extract.extract_pdf(file,10000,ocr=True)
        assert "OCR estimate" in sections[0].text and "Atlas report" in sections[0].text


def test_workbook_named_sheet_filter_and_rank(team):
    import pytest
    excel = pytest.importorskip("openpyxl")
    from app.tools.document_index import Column
    client,_ = team
    cid = client.post("/v1/conversations",json={"name":"Sales"}).json()["id"]
    book = excel.Workbook()
    sheet = book.create_sheet("Territories")
    for i,(team_name,amount) in enumerate([("team","amount"),("A",9),("B",55),("A",11),("A","=2+2")],1):
        sheet[f"B{i}"]=team_name
        sheet[f"AA{i}"]=amount
    buf = BytesIO()
    book.save(buf)
    fid = client.post(f"/v1/conversations/{cid}/files?name=data.xlsx",content=buf.getvalue()).json()["id"]
    tools = bind_documents(client.app.state,User("owner","owner"),None,cid,fid)
    client.portal.call(tools["index_chat_document"].handler,Document())
    args = Column(worksheet="Territories",column=27,header=True,filter_column=2,equals="A",order="descending")
    result = json.loads(client.portal.call(tools["summarize_chat_column"].handler,args))
    assert result["total"]=="20" and result["median"]=="10"
    assert result["ranked"][0]=={"location":"Territories, row 4","value":"11"}
    assert result["filtered_out"]==result["non_numeric_or_unsupported"]==1


def test_missing_optional_document_readers(monkeypatch):
    import pytest
    monkeypatch.setattr(office_extract,"find_spec",lambda name:None)
    with pytest.raises(ValueError,match="optional document requirements"):
        office_extract.extract(BytesIO(b"%PDF"),"pdf",set())
    with pytest.raises(ValueError,match="requirements-pdf-tables"):
        office_extract.extract_pdf(BytesIO(b"%PDF"),100,tables=True)
    with pytest.raises(ValueError,match="YAML"):
        office_extract.extract(BytesIO(b"- example"),"yaml",set())
    rows,partial = office_extract.extract(BytesIO(b"id,count\na,2"),"csv",set())
    assert not partial and len(rows)==2
