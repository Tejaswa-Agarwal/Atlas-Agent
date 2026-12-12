import asyncio
from hashlib import sha256
import json
import subprocess

import pytest

from app.tools import local_execution
from app.tools.registry import ToolFailure
from test_durable_chat_tasks import begin, controller, frame, observe


BASE = "/v1/integrations/executables"
PROGRAM = b"""
import errno, json, os, socket, sys
assert not os.path.exists('/etc/passwd')
assert not os.path.exists('/var/lib/atlas')
assert not os.path.exists('/var/run/docker.sock')
assert set(os.environ) <= {'HOME','LC_CTYPE','PWD'}
for operation in (socket.socket, os.fork):
    try:
        operation()
    except OSError as error:
        assert error.errno == errno.EPERM
    else:
        raise RuntimeError('unexpected access')
data = json.load(sys.stdin)
previous = os.path.exists('/tmp/fixture')
open('/tmp/fixture','w').close()
print(json.dumps({'words': len(data['text'].split()), 'previous':previous}))
"""


@pytest.fixture
def isolation():
    if not local_execution.BWRAP.is_file() or subprocess.run(
        [str(local_execution.BWRAP),"--unshare-all","--ro-bind","/usr","/usr",
         "--symlink","usr/lib","/lib","--symlink","usr/lib64","/lib64","/usr/bin/true"],
        capture_output=True,
    ).returncode:
        pytest.skip("Linux namespace sandbox unavailable")


def test_sandbox_limits_and_private_scratch(isolation):
    async def check():
        assert json.loads(await local_execution.run(PROGRAM,b'{"text":"one two"}')) == {"words":2,"previous":False}
        assert json.loads(await local_execution.run(PROGRAM,b'{"text":"three"}'))["previous"] is False
        with pytest.raises(ToolFailure,match="16 KiB"):
            await local_execution.run(b"print('X' * 1000000)",b"")
        with pytest.raises(ToolFailure,match="deadline"):
            await local_execution.run(b"import time; time.sleep(20)",b"",timeout=.1)
        with pytest.raises(ToolFailure,match="resource limits"):
            await local_execution.run(b"bytearray(200_000_000)",b"")
        task = asyncio.create_task(local_execution.run(b"import time; time.sleep(20)",b""))
        await asyncio.sleep(.08)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(task,2)
    asyncio.run(check())


def test_approved_profiles_are_scoped_and_digest_bound(controller,tmp_path,isolation):
    _,start = controller
    script = tmp_path/"words.py"
    script.write_bytes(PROGRAM)
    profiles = {"words":{"script":str(script),"sha256":sha256(PROGRAM).hexdigest(),"description":"Count words offline."}}
    offered = []

    def mock(request):
        body = json.loads(request.content)
        last = body["messages"][-1]
        if last["role"] == "tool":
            assert '"words": 3' in json.loads(last["content"])["result"]
            return frame("Counted three words.")
        tool = next((entry["function"]["name"] for entry in body.get("tools",[])
                     if entry["function"]["name"].startswith("execute_words_")),None)
        offered.append(bool(tool))
        return frame(tool=tool,arguments={"text":"one two three"}) if tool else frame("No matching executable.")

    grant = {"scope":"personal","subject":"owner","enabled":True,"confirm":True}
    with start(mock,executable_profiles=profiles) as client:
        path = BASE+"/words"
        assert client.post(path+"/test",json={"confirm":True}).raise_for_status().json() == {"ready":True}
        user = client.post("/v1/users",json={"name":"Fixture member","confirm":True}).raise_for_status().json()
        auth = {"Authorization":"Bearer "+user["token"]}
        assert client.put(path+"/grants",headers=auth,json=grant).status_code == 403
        client.put(path+"/grants",json=grant).raise_for_status()
        assert str(script) not in client.get(BASE).text
        _, rid = begin(client,"Count words",tools=True,auth=auth)
        observe(client,rid,lambda task: task["status"]=="succeeded",auth=auth)
        _, rid = begin(client,"Count words",tools=True)
        observe(client,rid,lambda task: task["status"]=="succeeded")
        script.write_bytes(b"print('different code')")
        assert client.post(path+"/test",json={"confirm":True}).status_code == 422
        _,rid = begin(client,"Count words",tools=True)
        observe(client,rid,lambda task: task["status"]=="succeeded")
        assert offered == [False,True,False]


def test_reviewed_python_is_personal_and_uses_strict_isolation(controller,isolation):
    _,start = controller
    result = []
    source = """
import errno, os, socket
assert not os.path.exists('/etc/passwd')
assert not os.path.exists('/usr/bin/sh')
assert not os.path.exists('/proc/self')
assert not os.path.exists('/dev')
for action in (socket.socket, os.fork):
    try:
        action()
    except OSError as error:
        assert error.errno == errno.EPERM
    else:
        raise RuntimeError('isolation failure')
print(sum(range(10)))
""".strip()

    def model(request):
        body = json.loads(request.content)
        history = body["messages"]
        if history[-1]["role"] == "tool":
            result.append(history[-1]["content"])
            return frame("Python finished.")
        tool = next((entry["function"]["name"] for entry in body.get("tools",[])
                     if entry["function"]["name"].startswith("execute_python_sandbox_")),None)
        return frame(tool=tool,arguments={"source":source,"output_name":"calculation.txt"}) if tool else frame("No Python sandbox.")

    with start(model,python_sandbox=True) as client:
        path = BASE+"/python-sandbox"
        assert client.post(path+"/test",json={"confirm":True}).raise_for_status().json() == {"ready":True}
        grant = {"enabled":True,"confirm":True,"scope":"personal","subject":"owner"}
        assert client.put(path+"/grants",json={**grant,"scope":"project"}).status_code == 422
        client.put(path+"/grants",json=grant).raise_for_status()
        cid,rid = begin(client,"Run Python for a calculation",tools=True)
        observe(client,rid,lambda task:task["status"]=="waiting_approval")
        item, = client.get("/v1/write-proposals",params={"request_id":rid}).json()
        url = "/v1/write-proposals/"+item["id"]
        assert source in client.get(url).json()["content"] and not result
        assert "calculation.txt" in client.get(url).json()["content"]
        client.post(url+"/decision",json={"confirm":True,"approve":True}).raise_for_status()
        observe(client,rid,lambda task:task["status"]=="succeeded")
        assert result and "45" in result[-1]
        history = client.get("/v1/session",params={"conversation_id":cid,"include_ids":True}).raise_for_status().json()
        artifact, = history[0]["artifacts"]
        assert artifact["name"] == "calculation.txt"
        assert client.get(f"/v1/runs/{rid}/artifacts/{artifact['id']}").content == b"45\n"
        encoded = local_execution.SourceWithOutput(source="print(1)").model_dump(mode="json")
        assert encoded == {"source":"print(1)"}


def test_reviewed_shell_is_a_separate_grant_and_rejects_fork(controller,isolation):
    _,start = controller
    output = []

    async def verify_process_limit():
        assert b"safe" in await local_execution.run(b"test ! -e /etc/passwd && printf '%s' safe",b"",shell=True)
        with pytest.raises(ToolFailure):
            await local_execution.run(b"(: & wait)",b"",shell=True)
    asyncio.run(verify_process_limit())

    def model(request):
        body = json.loads(request.content)
        if body["messages"][-1]["role"] == "tool":
            output.append(body["messages"][-1]["content"])
            return frame("Shell finished.")
        tool = next((item["function"]["name"] for item in body.get("tools",[])
                     if item["function"]["name"].startswith("execute_shell_sandbox_")),None)
        return frame(tool=tool,arguments={"source":"printf 'shell fixture'"}) if tool else frame("No shell.")

    with start(model,shell_sandbox=True) as client:
        path = BASE+"/shell-sandbox"
        grant = {"scope":"personal","subject":"owner","enabled":True,"confirm":True}
        assert client.put(BASE+"/python-sandbox/grants",json=grant).status_code == 422
        client.post(path+"/test",json={"confirm":True}).raise_for_status()
        client.put(path+"/grants",json=grant).raise_for_status()
        _,rid = begin(client,"Run a shell built-in",tools=True)
        observe(client,rid,lambda task:task["status"]=="waiting_approval")
        item, = client.get("/v1/write-proposals",params={"request_id":rid}).json()
        url = "/v1/write-proposals/"+item["id"]
        assert "Shell program" in client.get(url).json()["content"] and not output
        client.post(url+"/decision",json={"approve":True,"confirm":True}).raise_for_status()
        observe(client,rid,lambda task:task["status"]=="succeeded")
        assert "shell fixture" in output[-1]


def test_packaged_script_runs_only_with_skill_and_sandbox_grants(controller,isolation):
    from test_skills import package

    _,start = controller
    source = "import os\nassert not os.path.exists('/etc/passwd')\nprint('Reviewed fixture script')"
    script = "scripts/verify.py"
    payload = package(("SKILL.md","---\nname: fixture-script\ndescription: Verify evidence.\n---\nFollow the scoped instructions."),(script,source))
    results = []

    def model(request):
        body = json.loads(request.content)
        history = body["messages"]
        if history[-1]["role"] == "tool":
            results.append(history[-1]["content"])
            return frame("Script done.")
        for definition in body.get("tools",[]):
            name = definition["function"]["name"]
            if name.startswith("execute_python_sandbox_") and "script" in definition["function"]["parameters"]["properties"]:
                return frame(tool=name,arguments={"script":script})
        return frame("No approved package script.")

    with start(model,python_sandbox=True) as client:
        skill = "/v1/skills/manage/fixture-script"
        client.post("/v1/skills/import?confirm=true",content=payload).raise_for_status()
        review = client.get(skill).raise_for_status().json()
        assert not review["enabled"] and review["scripts"] == [script]
        assert client.get(skill+"/reference",params={"path":script}).json()["text"] == source
        client.put(skill,json={"enabled":True,"confirm":True}).raise_for_status()
        grant = {"enabled":True,"scope":"personal","subject":"owner","confirm":True}
        client.put(skill+"/grants",json=grant).raise_for_status()
        client.put(BASE+"/python-sandbox/grants",json=grant).raise_for_status()
        _,rid = begin(client,"Run the package",tools=True)
        observe(client,rid,lambda task:task["status"]=="succeeded")
        assert not results

        def pending():
            cid = client.post("/v1/conversations",json={"name":"Package fixture"}).raise_for_status().json()["id"]
            run = client.post("/v1/runs",json={"conversation_id":cid,"execution":"background","use_tools":True,
                      "prompt":"Run the package","skill_id":"fixture-script"}).raise_for_status().json()["id"]
            observe(client,run,lambda task:task["status"]=="waiting_approval")
            item, = client.get("/v1/write-proposals",params={"request_id":run}).json()
            return run,"/v1/write-proposals/"+item["id"]

        rid,url = pending()
        contents = client.get(url).json()["content"]
        assert script in contents and source in contents and not results
        client.post(url+"/decision",json={"approve":True,"confirm":True}).raise_for_status()
        observe(client,rid,lambda task:task["status"]=="succeeded")
        assert "Reviewed fixture script" in results[-1]
        _,stale = pending()
        client.post("/v1/skills/import?confirm=true&replace=true",content=payload).raise_for_status()
        assert client.post(stale+"/decision",json={"approve":True,"confirm":True}).status_code == 403


PNG_PROGRAM = """
import struct, sys, zlib
def chunk(name, data):
    return struct.pack('>I',len(data)) + name + data + struct.pack('>I',zlib.crc32(name+data))
header = struct.pack('>IIBBBBB',2,1,8,2,0,0,0)
pixels = bytes((0,255,0,0,0,127,0))
image = bytes.fromhex('89504e470d0a1a0a')
image += chunk(b'IHDR',header) + chunk(b'IDAT',zlib.compress(pixels)) + chunk(b'IEND',b'')
sys.stdout.buffer.write(image)
""".strip()


def test_reviewed_png_download(controller,isolation):
    from io import BytesIO
    Image = pytest.importorskip("PIL.Image")
    _, start = controller
    results = []

    def model(request):
        body = json.loads(request.content)
        last = body["messages"][-1]
        if last["role"] == "tool":
            results.append(last["content"])
            return frame("Download prepared.")
        tool = next(entry["function"]["name"] for entry in body["tools"]
                    if entry["function"]["name"].startswith("execute_python_sandbox_"))
        return frame(tool=tool,arguments={"source":PNG_PROGRAM,"output_name":"chart.png"})

    with start(model,python_sandbox=True) as client:
        client.put(BASE+"/python-sandbox/grants",json={"enabled":True,"confirm":True,
                   "scope":"personal","subject":"owner"}).raise_for_status()
        cid,rid = begin(client,"Create a small visualization with Python",tools=True)
        observe(client,rid,lambda task:task["status"]=="waiting_approval")
        item, = client.get("/v1/write-proposals",params={"request_id":rid}).json()
        client.post(f"/v1/write-proposals/{item['id']}/decision",
                    json={"confirm":True,"approve":True}).raise_for_status()
        observe(client,rid,lambda task:task["status"]=="succeeded")
        assert "chart.png" in results[0] and "89504e47" not in results[0]
        history = client.get("/v1/session",params={"conversation_id":cid,"include_ids":True}).raise_for_status().json()
        artifact, = history[0]["artifacts"]
        response = client.get(f"/v1/runs/{rid}/artifacts/{artifact['id']}").raise_for_status()
        assert response.headers["content-type"] == "application/octet-stream"
        with Image.open(BytesIO(response.content)) as image:
            assert image.getpixel((0,0)) == (255,0,0,255)
            assert image.getpixel((1,0)) == (0,127,0,255)


def test_png_check_rejects_wrong_format_and_large_dimensions():
    from io import BytesIO
    from app.tools.artifacts import sandbox_image
    Image = pytest.importorskip("PIL.Image")
    with pytest.raises(ValueError,match="Invalid"):
        sandbox_image(b"<html>")
    output = BytesIO()
    Image.new("RGB",(1025,2)).save(output,format="PNG")
    with pytest.raises(ValueError,match="1024"):
        sandbox_image(output.getvalue())


def test_sandbox_reads_only_the_reviewed_message_attachment(controller,isolation):
    _,start = controller
    verified = []

    def model(request):
        body = json.loads(request.content)
        if body["messages"][-1]["role"] == "tool":
            verified.append(json.loads(body["messages"][-1]["content"])["result"])
            return frame("Input checked.")
        tool = next(entry["function"]["name"] for entry in body["tools"]
                    if entry["function"]["name"].startswith("execute_python_sandbox_"))
        return frame(tool=tool,arguments={"source":"import sys; print(sys.stdin.read().count(','))","use_attachment":True})

    with start(model,python_sandbox=True) as client:
        client.put(BASE+"/python-sandbox/grants",json={"enabled":True,"confirm":True,
                   "scope":"personal","subject":"owner"}).raise_for_status()
        cid = client.post("/v1/conversations",json={"name":"Local CSV fixture"}).raise_for_status().json()["id"]
        alt = client.post("/v1/conversations",json={"name":"Another conversation"}).raise_for_status().json()["id"]
        fid = client.post(f"/v1/conversations/{cid}/files",params={"name":"counts.csv"},
                          content=b"first,second,third").raise_for_status().json()["id"]
        assert client.post("/v1/runs",json={"conversation_id":alt,"file_id":fid,"prompt":"Python analysis",
                           "use_tools":True,"execution":"background"}).status_code==404
        _,rid = begin(client,"Analyze the uploaded attachment in Python",tools=True,cid=cid,file_id=fid)
        observe(client,rid,lambda task:task["status"]=="waiting_approval")
        item, = client.get("/v1/write-proposals",params={"request_id":rid}).json()
        review = client.get(f"/v1/write-proposals/{item['id']}").raise_for_status().json()
        assert "Read counts.csv (18 bytes) on standard input." in review["content"]
        assert not verified
        client.post(f"/v1/write-proposals/{item['id']}/decision",
                    json={"confirm":True,"approve":True}).raise_for_status()
        observe(client,rid,lambda task:task["status"]=="succeeded")
        assert verified[0].splitlines()[-1] == "2"


def test_reviewed_multi_dataset_downloads(controller,isolation):
    _, start = controller
    ids = []
    program = """import sys,json,base64
inputs=json.load(sys.stdin)
sizes=[len(base64.b64decode(item['base64'])) for item in inputs]
print(json.dumps([str(sum(sizes)),json.dumps(sizes)]))
"""
    def model(request):
        body = json.loads(request.content)
        if body["messages"][-1]["role"] == "tool":
            return frame("Files ready.")
        name = next(entry["function"]["name"] for entry in body["tools"]
                    if entry["function"]["name"].startswith("execute_python_sandbox_"))
        return frame(tool=name,arguments={"source":program,"input_ids":ids,"output_names":["total.txt","sizes.json"]})

    with start(model,python_sandbox=True) as client:
        client.put(BASE+"/python-sandbox/grants",json={"enabled":True,"confirm":True,
                   "scope":"personal","subject":"owner"}).raise_for_status()
        cid = client.post("/v1/conversations",json={"name":"Comparison"}).json()["id"]
        for name, size in [("first.csv",32000),("second.csv",20000)]:
            ids.append(client.post(f"/v1/conversations/{cid}/files",params={"name":name},
                                   content=b"x"*size).raise_for_status().json()["id"])
        _,rid = begin(client,"Compare my data with Python",tools=True,cid=cid)
        observe(client,rid,lambda task:task["status"]=="waiting_approval")
        item, = client.get("/v1/write-proposals",params={"request_id":rid}).json()
        url = "/v1/write-proposals/"+item["id"]
        review = client.get(url).json()["content"]
        assert all(name in review for name in ["first.csv","second.csv","sizes.json","total.txt",*ids])
        client.post(url+"/decision",json={"confirm":True,"approve":True}).raise_for_status()
        observe(client,rid,lambda task:task["status"]=="succeeded")
        history = client.get("/v1/session",params={"conversation_id":cid,"include_ids":True}).json()
        files = {a["name"]:client.get(f"/v1/runs/{rid}/artifacts/{a['id']}").content for a in history[0]["artifacts"]}
        assert files["total.txt"] == b"52000"
        assert json.loads(files["sizes.json"]) == [32000,20000]


def test_multi_output_refuses_partial_and_invalid_sets():
    for payload in (b'["one"]', b'["one","not a png"]', b'{"secret":"no"}'):
        with pytest.raises(ToolFailure):
            asyncio.run(local_execution.output_drafts(["one.txt","two.png"],payload))
