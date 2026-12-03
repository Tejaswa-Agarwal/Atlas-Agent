import asyncio
from io import BytesIO
import json
from zipfile import ZipFile

import httpx

from app.tools.artifact_batch import Append, Batch, Bundle
from app.tools.document_sections import Read, Search, bind_documents
from test_chat_runs import chunk, provider, wait


def test_attachment_tools_read_past_excerpt_and_preserve_scope(team):
    c, _ = team
    cid = c.post("/v1/conversations", json={"name": "Document"}).raise_for_status().json()["id"]
    other = c.post("/v1/conversations", json={"name": "Other document"}).raise_for_status().json()["id"]
    data = b"a" * 1_200_000 + b"\nFind NORTH STAR in the appendix."
    file = c.post(f"/v1/conversations/{cid}/files", params={"name": "notes.py"}, content=data).raise_for_status().json()
    unrelated = c.post(f"/v1/conversations/{other}/files", params={"name": "private.txt"}, content=b"Hidden").raise_for_status().json()
    member = c.post("/v1/users", json={"name": "Other user", "confirm": True}).raise_for_status().json()
    assert c.get(f"/v1/conversations/{cid}/files/{file['id']}",
                 headers={"Authorization": "Bearer " + member["token"]}).status_code == 404

    def upstream(request):
        payload = json.loads(request.content)
        messages = payload["messages"]
        tools = {tool["function"]["name"] for tool in payload["tools"]}
        assert "search_chat_attachment" in tools and "read_chat_attachment" in tools
        if messages[-1]["role"] == "tool":
            report = json.loads(json.loads(messages[-1]["content"])["result"])
            if "untrusted_text" in report:
                assert "NORTH STAR" in report["untrusted_text"]
                return httpx.Response(200, content=chunk("Found it in the appendix.", "stop"))
            assert report["hits"][0]["byte"] > 1_000_000
            function = {"name": "read_chat_attachment", "arguments": json.dumps({"offset": report["hits"][0]["byte"]})}
        else:
            assert "Only the first 64 KiB" in messages[-1]["content"]
            assert "NORTH STAR" not in messages[-1]["content"]
            function = {"name": "search_chat_attachment", "arguments": '{"query":"north star"}'}
        call = {"index": 0, "id": function["name"], "function": function}
        frame = {"choices": [{"delta": {"tool_calls": [call]}, "finish_reason": "tool_calls"}]}
        return httpx.Response(200, content=f"data: {json.dumps(frame)}\n\n")

    c.app.state.router.providers = [asyncio.run(provider("fixture", upstream))]
    rid = c.post("/v1/runs", json={"conversation_id": cid, "prompt": "Find the appendix marker",
                                  "file_id": file["id"], "use_tools": True}).raise_for_status().json()["id"]
    wait(c, f"/v1/runs/{rid}", lambda result: result["status"] == "completed")
    assert c.get("/v1/session", params={"conversation_id": cid}).json()[0]["reply"] == "Found it in the appendix."

    async def check():
        from app.core.team import User
        tools = bind_documents(c.app.state, User("owner", "owner"), None, cid, file["id"])
        result = await tools["read_chat_attachment"].handler(Read(file_id=unrelated["id"]))
        assert "No readable text attachment" in result and "Hidden" not in result
        authorized = await tools["read_chat_attachment"].handler(Read(conversation_id=other, file_id=unrelated["id"]))
        assert json.loads(authorized)["untrusted_text"] == "Hidden"
        report = await tools["search_chat_attachment"].handler(Search(query="missing", offset=len(data)))
        assert json.loads(report)["next_byte"] is None
    c.portal.call(check)


def test_large_incremental_artifact_persists_only_completed_files_and_zips(team):
    c, _ = team
    cid = c.post("/v1/conversations", json={"name": "Generated"}).raise_for_status().json()["id"]
    calls = []
    sections = ["x" * 7600 for _ in range(9)]
    for index, part in enumerate(sections):
        args = {"name": "report.md", "offset": index * len(part), "content": part, "complete": index == 8}
        calls.append({"index": index, "id": f"p{index}", "function": {
            "name": "append_chat_file", "arguments": json.dumps(args),
        }})

    def upstream(request):
        payload = json.loads(request.content)
        if payload["messages"][-1]["role"] == "tool":
            assert "complete at 68400 bytes" in payload["messages"][-1]["content"]
            return httpx.Response(200, content=chunk("The report is ready.", "stop"))
        frame = {"choices": [{"delta": {"tool_calls": calls}, "finish_reason": "tool_calls"}]}
        return httpx.Response(200, content=f"data: {json.dumps(frame)}\n\n")

    c.app.state.router.providers = [asyncio.run(provider("fixture", upstream))]
    rid = c.post("/v1/runs", json={"conversation_id": cid, "prompt": "Generate report", "use_tools": True}).raise_for_status().json()["id"]
    wait(c, f"/v1/runs/{rid}", lambda result: result["status"] == "completed")
    turn, = c.get("/v1/session", params={"conversation_id": cid, "include_ids": True}).json()
    item, = turn["artifacts"]
    response = c.get(f"/v1/runs/{rid}/artifacts/{item['id']}").raise_for_status()
    assert response.content == "".join(sections).encode()

    async def zip_check():
        batch = Batch(c.app.state.settings.database.parent, 500_000)
        try:
            await batch.append(Append(name="notes.md", offset=0, content="Final", complete=True))
            await batch.append(Append(name="unfinished.txt", offset=0, content="Draft"))
            assert "completed" in await batch.bundle(Bundle(name="bad.zip", files=["unfinished.txt"]))
            assert "Staged" in await batch.bundle(Bundle(name="good.zip", files=["notes.md"]))
            archive = batch.files["good.zip"].file
            archive.seek(0)
            with ZipFile(BytesIO(archive.read())) as zip_file:
                assert zip_file.namelist() == ["notes.md"] and zip_file.read("notes.md") == b"Final"
        finally:
            batch.close()
    c.portal.call(zip_check)


def test_optional_rich_formats_are_valid_and_spreadsheet_formulas_are_inert():
    import pytest
    from app.tools.artifacts import Draft, render

    openpyxl = pytest.importorskip("openpyxl")
    pptx = pytest.importorskip("pptx")
    pytest.importorskip("reportlab")
    pdf = render(Draft(name="report.pdf", content="Results from Atlas"))
    assert pdf.startswith(b"%PDF") and b"Results from Atlas" in pdf
    spreadsheet = render(Draft(name="report.xlsx", content='item,value\nscript,"=1+1"\ncount,001'))
    sheet = openpyxl.load_workbook(BytesIO(spreadsheet), read_only=True).active
    assert sheet["B2"].data_type == "s" and sheet["B2"].value == "=1+1"
    assert sheet["B3"].value == "001"
    deck = pptx.Presentation(BytesIO(render(Draft(name="report.pptx", content="Summary\nFirst result\n\nNext\nFollow up"))))
    assert [slide.shapes.title.text for slide in deck.slides] == ["Summary", "Next"]


def test_optional_large_vision_preserves_original_and_sends_derivative(team):
    import base64
    import pytest

    Image = pytest.importorskip("PIL.Image")
    c, _ = team
    source = BytesIO()
    with Image.new("RGB", (900, 900), "blue") as original:
        original.save(source, format="PNG", compress_level=0)
    content = source.getvalue()
    assert len(content) > 1_048_576
    cid = c.post("/v1/conversations", json={"name": "Image"}).raise_for_status().json()["id"]
    files = f"/v1/conversations/{cid}/files"
    item = c.post(files, params={"name": "original.png"}, content=content).raise_for_status().json()

    def upstream(request):
        parts = json.loads(request.content)["messages"][-1]["content"]
        prefix, _, payload = parts[1]["image_url"]["url"].partition(",")
        assert prefix == "data:image/jpeg;base64"
        derivative = base64.b64decode(payload)
        assert len(derivative) <= 1_048_576
        with Image.open(BytesIO(derivative)) as image:
            assert image.format == "JPEG" and image.size == (900, 900)
        return httpx.Response(200, content=chunk("Blue image", "stop"))

    c.app.state.router.providers = [asyncio.run(provider("vision", upstream))]
    run = c.post("/v1/runs", json={"conversation_id": cid, "file_id": item["id"],
                                  "prompt":"What color?"}).raise_for_status().json()["id"]
    wait(c, f"/v1/runs/{run}", lambda result: result["status"] == "completed")
    assert c.get(f"{files}/{item['id']}").content == content


def test_copy_fifty_mb_attachment_to_download_without_model_materializing_it(team):
    import hashlib

    c, _ = team
    cid = c.post("/v1/conversations", json={"name": "Large export"}).raise_for_status().json()["id"]
    endpoint = f"/v1/conversations/{cid}/files"
    size = 50_000_000
    block = b"data\n" * 12000

    def content():
        for _ in range(size // len(block)):
            yield block
        yield block[:size % len(block)]

    original = c.post(endpoint, params={"name": "original.txt"}, content=content()).raise_for_status().json()

    def upstream(request):
        payload = json.loads(request.content)
        assert sum(len(message.get("content") or "") for message in payload["messages"]) < 10_000
        if payload["messages"][-1]["role"] == "tool":
            assert "50000000 bytes staged" in payload["messages"][-1]["content"]
            return httpx.Response(200, content=chunk("Large export ready.", "stop"))
        arguments = {"file_id": original["id"], "name": "copy.txt"}
        call = {"index": 0, "id": "copy", "function": {"name": "copy_chat_text", "arguments": json.dumps(arguments)}}
        frame = {"choices": [{"delta": {"tool_calls": [call]}, "finish_reason": "tool_calls"}]}
        return httpx.Response(200, content=f"data: {json.dumps(frame)}\n\n")

    c.app.state.router.providers = [asyncio.run(provider("fixture", upstream))]
    run = c.post("/v1/runs", json={"conversation_id": cid, "prompt": "Export a copy", "use_tools": True}).raise_for_status().json()["id"]
    wait(c, f"/v1/runs/{run}", lambda result: result["status"] == "completed")
    artifact, = c.get("/v1/session", params={"conversation_id": cid, "include_ids": True}).json()[0]["artifacts"]
    expected = hashlib.sha256()
    for part in content():
        expected.update(part)
    downloaded = hashlib.sha256()
    with c.stream("GET", f"/v1/runs/{run}/artifacts/{artifact['id']}") as response:
        response.raise_for_status()
        assert response.headers["Content-Length"] == str(size)
        for part in response.iter_bytes():
            downloaded.update(part)
    assert downloaded.digest() == expected.digest()
