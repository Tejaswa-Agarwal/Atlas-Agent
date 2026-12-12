import sqlite3
import time
from uuid import uuid4


def wait(client, jid):
    for _ in range(100):
        job = client.get("/v1/jobs/"+jid).raise_for_status().json()
        if job["status"] not in ("running", "queued"):
            return job
        time.sleep(.1)
    raise AssertionError(job)


def test_durable_archive_and_copy(team):
    client, path = team
    fid = client.post("/v1/library?name=a.txt", content=b"hello").json()["id"]
    for action in ("zip", "extract", "copy"):
        data = dict(action=action, confirm=True, files=[fid], request_id=uuid4().hex)
        if action == "zip":
            data["name"] = "docs.zip"
        jid = client.post("/v1/library-jobs", json=data).raise_for_status().json()["id"]
        job = wait(client, jid)
        assert job["status"] == "succeeded", job
        assert client.post("/v1/library-jobs", json=data).json()["id"] == jid
        if action == "zip":
            fid = client.get("/v1/library?q=docs.zip").json()[0]["id"]
    files = client.get("/v1/library").json()
    assert sorted(item["name"] for item in files) == ["a.txt", "a.txt", "docs.zip", "docs.zip"]
    with sqlite3.connect(path) as db:
        assert db.execute("SELECT count(*) FROM library_operations").fetchone() == (3,)


def pause_after_staging(monkeypatch):
    import asyncio
    import threading
    from app.tools import library_zip

    staged = threading.Event()
    release = threading.Event()
    pack = library_zip.pack

    async def blocked(*args, **kwargs):
        await pack(*args, **kwargs)
        staged.set()
        while not release.is_set():
            await asyncio.sleep(.02)

    monkeypatch.setattr(library_zip, "pack", blocked)
    return staged, release


def submit(client, **kwargs):
    fid = client.post("/v1/library", params={"name": "a.txt", **kwargs.get("params", {})},
                      content=b"hello", headers=kwargs.get("headers")).raise_for_status().json()["id"]
    data = dict(action="zip", confirm=True, files=[fid], name="done.zip", request_id=uuid4().hex)
    return client.post("/v1/library-jobs", json=data, **kwargs).raise_for_status().json()["id"]


def test_cancel_after_staging(team, monkeypatch):
    client, _ = team
    staged, release = pause_after_staging(monkeypatch)
    jid = submit(client)
    assert staged.wait(5)
    client.post("/v1/jobs/"+jid+"/cancel").raise_for_status()
    release.set()
    assert wait(client, jid)["status"] == "cancelled"
    assert not client.get("/v1/library?q=done.zip").json()


def test_project_revoke_before_publish(team, monkeypatch):
    client, _ = team
    staged, release = pause_after_staging(monkeypatch)
    member = client.post("/v1/users", json={"name":"Other", "confirm":True}).json()
    project = client.post("/v1/projects", json={"name":"Shared", "confirm":True}).json()["id"]
    path = f"/v1/projects/{project}/members/{member['id']}"
    client.put(path,json={"confirm":True,"enabled":True}).raise_for_status()
    auth = {"Authorization":"Bearer "+member["token"]}
    jid = submit(client, params={"project_id":project}, headers=auth)
    assert staged.wait(5)
    assert client.get("/v1/jobs/"+jid).status_code == 404
    client.put(path,json={"confirm":True,"enabled":False}).raise_for_status()
    release.set()
    assert client.get("/v1/jobs/"+jid,headers=auth).status_code == 404
    for _ in range(40):
        if client.app.state.jobs.task.done():
            break
        time.sleep(.05)
    assert client.app.state.jobs.task.done()
    assert not client.get("/v1/library",params={"project_id":project,"q":"done.zip"}).json()


def test_restart_after_staging(tmp_path, monkeypatch):
    import secrets
    from fastapi.testclient import TestClient
    from pydantic import SecretStr
    from app.config import Settings
    from app.main import create_app

    owner = secrets.token_urlsafe()
    settings = Settings(SecretStr(owner), tmp_path/"files.db", ())
    headers = {"Authorization":"Bearer "+owner}
    with monkeypatch.context() as patch:
        staged, _ = pause_after_staging(patch)
        with TestClient(create_app(settings), headers=headers) as client:
            jid = submit(client)
            assert staged.wait(5)
            assert not client.get("/v1/library?q=done.zip").json()
    with TestClient(create_app(settings), headers=headers) as client:
        job = wait(client, jid)
        assert job["status"] == "succeeded" and job["attempts"] == 2
        assert len(client.get("/v1/library?q=done.zip").json()) == 1


def test_pdf_page_assembly(team):
    from io import BytesIO
    import pytest
    pdf = pytest.importorskip("pypdf")
    client, _ = team
    ids = []
    for name, widths in [("first.pdf",[150,250,350]), ("second.pdf",[450])]:
        document = pdf.PdfWriter()
        for width in widths:
            document.add_blank_page(width=width,height=500)
        body = BytesIO()
        document.write(body)
        ids.append(client.post("/v1/library",params={"name":name},content=body.getvalue()).raise_for_status().json()["id"])
    for ranges, success in [(["3,1-2",""],True),(["4",""],False),(["0",""],False),(["1-999999",""],False)]:
        data = dict(action="pdf",confirm=True,files=ids,request_id=uuid4().hex,name="combined.pdf",pages=ranges)
        jid = client.post("/v1/library-jobs",json=data).raise_for_status().json()["id"]
        job = wait(client,jid)
        assert job["status"] == ("succeeded" if success else "failed"), job
    output, = client.get("/v1/library?q=combined.pdf").json()
    reader = pdf.PdfReader(BytesIO(client.get("/v1/library/"+output["id"]).content))
    assert [page.mediabox.width for page in reader.pages] == [350,150,250,450]


def edited(client, document, ext, target="Original", value="Changed", sheet=""):
    from io import BytesIO
    source = BytesIO()
    document.save(source)
    fid = client.post("/v1/library?name=source."+ext,content=source.getvalue()).raise_for_status().json()["id"]
    data = dict(action="edit",confirm=True,files=[fid],request_id=uuid4().hex,name="edited."+ext,
                target=target,value=value,sheet=sheet)
    jid = client.post("/v1/library-jobs",json=data).raise_for_status().json()["id"]
    job = wait(client,jid)
    assert job["status"] == "succeeded", job
    assert client.get("/v1/library/"+fid).content == source.getvalue()
    output, = client.get("/v1/library?q=edited.").json()
    return BytesIO(client.get("/v1/library/"+output["id"]).content)


def test_edit_word(team):
    import pytest
    docx = pytest.importorskip("docx")
    document = docx.Document()
    document.add_heading("Original",level=1)
    document.sections[0].header.paragraphs[0].text = "Original report"
    document.add_table(1,1).cell(0,0).text = "Original"
    result = docx.Document(edited(team[0],document,"docx"))
    assert result.paragraphs[0].style.name == "Heading 1"
    assert result.paragraphs[0].text == "Changed"
    assert result.sections[0].header.paragraphs[0].text == "Changed report"
    assert result.tables[0].cell(0,0).text == "Changed"


def test_edit_workbook(team):
    import pytest
    excel = pytest.importorskip("openpyxl")
    from openpyxl.chart import BarChart, Reference
    book = excel.Workbook()
    sheet = book.active
    sheet["A1"] = "Original"
    sheet["A1"].font = excel.styles.Font(bold=True)
    sheet["B1"] = 12
    chart = BarChart()
    chart.add_data(Reference(sheet,min_col=2,min_row=1,max_row=1))
    sheet.add_chart(chart,"D1")
    book.create_sheet("Second")["C2"] = "=Sheet!B1"
    result = excel.load_workbook(edited(team[0],book,"xlsx","A1","=1+1","Sheet"))
    assert result.active["A1"].value == "=1+1" and result.active["A1"].data_type == "s"
    assert result.active["A1"].font.bold and len(result.active._charts)==1
    assert result["Second"]["C2"].value == "=Sheet!B1"


def test_edit_presentation(team):
    import pytest
    pptx = pytest.importorskip("pptx")
    deck = pptx.Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[0])
    slide.shapes.title.text = "Original"
    slide.notes_slide.notes_text_frame.text = "Original notes"
    result = pptx.Presentation(edited(team[0],deck,"pptx"))
    assert result.slides[0].shapes.title.text == "Changed"
    assert result.slides[0].notes_slide.notes_text_frame.text == "Changed notes"
    assert result.slides[0].slide_layout.name == slide.slide_layout.name


def test_preview_scope_and_revocation(team,monkeypatch):
    from app.core import office_extract
    from app.tools.artifacts import word_document

    client,path = team
    person = client.post("/v1/users",json={"name":"Viewer","confirm":True}).json()
    headers = {"Authorization":"Bearer "+person["token"]}
    project = client.post("/v1/projects",json={"name":"Reports","confirm":True}).json()["id"]
    client.put(f"/v1/projects/{project}/members/{person['id']}",
               json={"confirm":True,"enabled":True}).raise_for_status()

    def upload(**scope):
        fid = client.post("/v1/library",params={"name":"report.docx",**scope},
                          content=word_document("Confidential")).raise_for_status().json()["id"]
        return "/v1/library/"+fid+"/preview"

    private = upload()
    assert client.get(private,headers=headers).status_code == 404
    response = client.get(private)
    assert response.headers["cache-control"] == "no-store"
    assert "Confidential" in response.json()["text"]
    shared = upload(project_id=project)
    assert client.get(shared,headers=headers).status_code == 200
    original = office_extract.extract

    def revoke(*args):
        with sqlite3.connect(path) as db:
            db.execute("DELETE FROM project_members WHERE project_id=? AND user_id=?",(project,person["id"]))
        return original(*args)

    monkeypatch.setattr(office_extract,"extract",revoke)
    denied = client.get(shared,headers=headers)
    assert denied.status_code == 404 and "Confidential" not in denied.text


def test_rendering_disabled_and_external_links(team):
    from app.tools.artifacts import word_document
    from app.workers.office_render import preflight
    from io import BytesIO
    from zipfile import ZipFile
    from fastapi import HTTPException
    import pytest

    client,_ = team
    raw = word_document("No rendering service")
    fid = client.post("/v1/library?name=example.docx",content=raw).json()["id"]
    data = dict(action="convert",confirm=True,files=[fid],name="copy.pdf",request_id=uuid4().hex)
    jid = client.post("/v1/library-jobs",json=data).json()["id"]
    assert "ATLAS_OFFICE_ROOT" in wait(client,jid)["error"]
    altered = BytesIO(raw)
    with ZipFile(altered,"a") as archive:
        archive.writestr("word/_rels/document.xml.rels",'<Relationships><Relationship TargetMode="External"/></Relationships>')
    with pytest.raises(HTTPException):
        preflight(altered,"docx")


def test_optional_render_worker(team):
    from dataclasses import replace
    from io import BytesIO
    import os
    import pytest
    from app.tools.rich_output import slides

    root = os.getenv("ATLAS_TEST_OFFICE_ROOT")
    if not root:
        pytest.skip("Set ATLAS_TEST_OFFICE_ROOT to qualify the optional rendering worker")
    pdf = pytest.importorskip("pypdf")
    image = pytest.importorskip("PIL.Image")
    pytest.importorskip("pptx")
    client,_ = team
    state = client.app.state
    state.settings = replace(state.settings,office_root=root)
    content = slides("Overview\nFirst slide\n\nConclusion\nLast slide")
    fid = client.post("/v1/library?name=deck.pptx",content=content).json()["id"]
    for action,name in [("convert","deck.pdf"),("slide","preview.png")]:
        data = dict(action=action,confirm=True,files=[fid],name=name,slide=2,request_id=uuid4().hex)
        jid = client.post("/v1/library-jobs",json=data).json()["id"]
        job = wait(client,jid)
        assert job["status"]=="succeeded",(action,job["error"])
        result, = client.get("/v1/library?q="+name).json()
        raw = BytesIO(client.get("/v1/library/"+result["id"]).content)
        if action=="convert":
            document = pdf.PdfReader(raw)
            assert len(document.pages)==2 and "Conclusion" in document.pages[1].extract_text()
        else:
            png = image.open(raw)
            assert png.format=="PNG" and max(png.size)==1400
            png.verify()


def test_recheck_quota_after_staging(team,monkeypatch):
    from dataclasses import replace
    client,path = team
    state = client.app.state
    state.settings = replace(state.settings,attachment_storage_bytes=200)
    staged,release = pause_after_staging(monkeypatch)
    jid = submit(client)
    assert staged.wait(5)
    client.post("/v1/library?name=concurrent.txt",content=b"x"*180).raise_for_status()
    release.set()
    job = wait(client,jid)
    assert job["status"]=="failed" and "quota" in job["error"]
    with sqlite3.connect(path) as db:
        assert not db.execute("SELECT * FROM library_operations").fetchall()
        assert db.execute("SELECT sum(size) FROM library_files").fetchone()==(185,)


def test_append_picture_to_private_documents(team):
    from io import BytesIO
    import pytest
    from app.tools.artifacts import word_document
    from app.tools.rich_output import slides
    image = pytest.importorskip("PIL.Image")
    docx = pytest.importorskip("docx")
    pptx = pytest.importorskip("pptx")
    client,_ = team
    photo = BytesIO()
    image.new("RGB",(100,60),"blue").save(photo,format="PNG")
    def upload(name,content):
        return client.post("/v1/library",params={"name":name},content=content).raise_for_status().json()["id"]
    pic = upload("view.png",photo.getvalue())
    for ext,source in [("docx",word_document("Report")),("pptx",slides("Deck\nOverview"))]:
        fid = upload("source."+ext,source)
        data = dict(action="illustrate",confirm=True,files=[pic,fid],name="new."+ext,request_id=uuid4().hex)
        jid = client.post("/v1/library-jobs",json=data).raise_for_status().json()["id"]
        job = wait(client,jid)
        assert job["status"]=="succeeded", job["error"]
        result, = client.get("/v1/library?q=new."+ext).json()
        raw = BytesIO(client.get("/v1/library/"+result["id"]).content)
        if ext=="docx":
            assert len(docx.Document(raw).inline_shapes)==1
        else:
            assert pptx.Presentation(raw).slides[1].shapes[-1].image.size==(100,60)


def test_resume_active_selection_and_retry_once(team,monkeypatch):
    client,_ = team
    staged,release = pause_after_staging(monkeypatch)
    jid = submit(client)
    assert staged.wait(5)
    member = client.post("/v1/users",json={"name":"Elsewhere","confirm":True}).json()
    auth = {"Authorization":"Bearer "+member["token"]}
    retry = f"/v1/library-jobs/{jid}/retry"
    assert client.get("/v1/library-jobs").json()["id"]==jid
    assert client.get("/v1/library-jobs",headers=auth).json()["id"] is None
    client.post("/v1/jobs/"+jid+"/cancel").raise_for_status()
    release.set()
    assert client.post(retry,json={"confirm":True},headers=auth).status_code==404
    client.post(retry,json={"confirm":True}).raise_for_status()
    assert wait(client,jid)["status"]=="succeeded"
    assert client.post(retry,json={"confirm":True}).status_code==409
    assert len(client.get("/v1/library?q=done.zip").json())==1


def test_resize_preserves_original_and_strips_metadata(team):
    from io import BytesIO
    import pytest
    image = pytest.importorskip("PIL.Image")
    from PIL.PngImagePlugin import PngInfo
    client,_ = team
    meta = PngInfo()
    meta.add_text("Author","Fixture")
    source = BytesIO()
    image.new("RGBA",(200,100),(0,0,0,0)).save(source,format="PNG",pnginfo=meta)
    fid = client.post("/v1/library?name=original.png",content=source.getvalue()).json()["id"]
    data = dict(action="resize",confirm=True,files=[fid],name="copy.jpg",edge=80,request_id=uuid4().hex)
    jid = client.post("/v1/library-jobs",json=data).raise_for_status().json()["id"]
    assert wait(client,jid)["status"]=="succeeded"
    result, = client.get("/v1/library?q=copy.jpg").json()
    preview = client.get("/v1/library/"+result["id"]+"/preview")
    assert preview.headers["content-type"]=="image/jpeg" and preview.headers["cache-control"]=="no-store"
    picture = image.open(BytesIO(preview.content))
    assert picture.size==(80,40) and picture.getpixel((0,0))==(255,255,255)
    assert "Author" not in picture.info
    assert client.get("/v1/library/"+fid).content==source.getvalue()


def test_interrupt_copy_and_conversion_inside_publication(tmp_path, monkeypatch):
    import asyncio
    import secrets
    import threading
    import pytest
    from fastapi.testclient import TestClient
    from pydantic import SecretStr
    from app.config import Settings
    from app.main import create_app
    from app.tools import library_zip, rich_output
    from app.api import library

    pytest.importorskip("openpyxl")
    pytest.importorskip("reportlab")
    owner = secrets.token_urlsafe()
    headers = {"Authorization":"Bearer "+owner}
    for action, module, function in (("copy",library,"apply_files"), ("convert",library_zip,"save")):
        settings = Settings(SecretStr(owner),tmp_path/(action+".db"),())
        inserted = threading.Event()
        original = getattr(module,function)

        async def stop_before_receipt(*args, **kwargs):
            await original(*args,**kwargs)
            inserted.set()
            await asyncio.Event().wait()

        with monkeypatch.context() as patch:
            patch.setattr(module,function,stop_before_receipt)
            with TestClient(create_app(settings), headers=headers) as client:
                book = rich_output.spreadsheet("Team,Count\nAtlas,5")
                fid = client.post("/v1/library?name=sheet.xlsx",content=book).json()["id"]
                data = dict(action=action,confirm=True,files=[fid],request_id=uuid4().hex)
                if action=="convert":
                    data["name"] = "sheet.pdf"
                jid = client.post("/v1/library-jobs",json=data).raise_for_status().json()["id"]
                assert inserted.wait(6)
                assert len(client.get("/v1/library").json())==1
        with sqlite3.connect(settings.database) as db:
            assert db.execute("SELECT count(*) FROM library_files").fetchone()==(1,)
            assert db.execute("SELECT count(*) FROM library_operations").fetchone()==(0,)
        with TestClient(create_app(settings), headers=headers) as client:
            assert wait(client,jid)["status"]=="succeeded"
        with TestClient(create_app(settings), headers=headers) as client:
            assert client.post("/v1/library-jobs",json=data).json()["id"]==jid
            assert wait(client,jid)["attempts"]==2
            assert len(client.get("/v1/library").json())==2
