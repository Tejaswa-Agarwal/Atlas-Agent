from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import sqlite3
import threading

import pytest

from test_durable_chat_tasks import begin, controller, frame, observe

PATH = "/v1/integrations/http-tools"
TOOL = PATH + "/dispatch-cobalt"
AUTHORIZATION = "Bearer fixture-route-credential"
GRANT = {"scope": "personal", "subject": "owner", "enabled": True, "confirm": True}


def schema(name):
    return {"type":"object","properties":{name:{"type":"string"}},"required":[name],"additionalProperties":False}


@pytest.fixture
def service():
    calls = []
    received = threading.Event()
    release = threading.Event()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            self.do_POST()

        def do_PATCH(self):
            self.do_POST()

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"]))) if self.command != "GET" else None
            calls.append((self.path, self.headers.get("Authorization"), body))
            received.set()
            if self.path == "/hold":
                release.wait(12)
            if self.path == "/redirect":
                self.send_response(307)
                self.send_header("Location", "/effect")
                self.end_headers()
                return
            output = AUTHORIZATION if self.path == "/reflect" else "confirmed"
            payload = json.dumps({"status": output}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            try:
                self.wfile.write(payload)
            except OSError:
                pass

    with ThreadingHTTPServer(("127.0.0.1",0), Handler) as server:
        thread = threading.Thread(target=server.serve_forever,daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}", calls, received, release
        finally:
            release.set()
            server.shutdown()
            thread.join(5)


def definition(target):
    return {"target":target,"description":"Dispatch a Cobalt notice","timeout_seconds":20,
            "input_schema":schema("message"),"output_schema":schema("status"),"enabled":True,
            "authorization":AUTHORIZATION,"confirm":True}


def provider(results, *, args=None):
    def reply(request):
        body = json.loads(request.content)
        history = body["messages"]
        if history[-1]["role"] == "tool":
            results.append(json.loads(history[-1]["content"])["result"])
            return frame("Cobalt notice reviewed.")
        tool = next((item["function"]["name"] for item in body.get("tools",[]) if
                     item["function"]["name"].startswith("http_dispatch_cobalt_")), None)
        return frame(tool=tool,arguments=args if args is not None else {"message":"approved content"}) if tool else frame("No HTTP tool.")
    return reply


def install(client, target):
    client.put(TOOL,json=definition(target)).raise_for_status()
    client.put(TOOL+"/grants",json=GRANT).raise_for_status()


def review(client, rid, *, auth=None):
    observe(client,rid,lambda task: task["status"] == "waiting_approval",auth=auth)
    proposal = client.get("/v1/write-proposals",headers=auth,params={"request_id":rid}).raise_for_status().json()[0]
    return f"/v1/write-proposals/{proposal['id']}"


def approve(client, proposal, *, auth=None):
    return client.post(proposal+"/decision",headers=auth,json={"approve": True,"confirm":True})


def test_owner_validation_scope_and_explicit_review(controller, service):
    cfg,start = controller
    base,calls,_,_ = service
    target = base+"/effect"
    results = []
    with start(provider(results),custom_http_endpoints=(target,)) as client:
        assert client.put(TOOL,json=definition(base+"/other")).status_code == 422
        invalid = {**definition(target), "input_schema":schema("message")}
        invalid["input_schema"]["properties"]["message"] = {"type":"array"}
        assert client.put(TOOL,json=invalid).status_code == 422
        user = client.post("/v1/users",json={"name":"Fixture","confirm":True}).raise_for_status().json()
        headers = {"Authorization":"Bearer "+user["token"]}
        assert client.put(TOOL,headers=headers,json=definition(target)).status_code == 403
        install(client,target)
        assert AUTHORIZATION not in client.get(TOOL).text
        with sqlite3.connect(cfg.database) as db:
            encrypted = db.execute("SELECT credential FROM custom_http_tools").fetchone()[0]
            assert AUTHORIZATION.encode() not in encrypted
        _, rid = begin(client,"Dispatch Cobalt",tools=True,auth=headers)
        observe(client,rid,lambda task: task["status"] == "succeeded",auth=headers)
        assert not calls

        _, rid = begin(client,"Dispatch Cobalt",tools=True)
        proposal = review(client,rid)
        assert not calls and client.get(proposal,headers=headers).status_code == 404
        assert "approved content" in client.get(proposal).json()["content"]
        assert AUTHORIZATION not in client.get(proposal).text
        approve(client,proposal).raise_for_status()
        approve(client,proposal).raise_for_status()
        observe(client,rid,lambda task: task["status"] == "succeeded")
        assert calls == [("/effect",AUTHORIZATION,{"message":"approved content"})]
        assert "confirmed" in results[-1]
        assert client.get(TOOL).json()["activity"][0]["outcome"] == "success"

        _, rid = begin(client,"Dispatch Cobalt",tools=True)
        proposal = review(client,rid)
        client.put(TOOL+"/grants",json={**GRANT,"enabled":False}).raise_for_status()
        client.put(TOOL+"/grants",json=GRANT).raise_for_status()
        assert approve(client,proposal).status_code == 403
        assert len(calls) == 1


def test_http_restart_and_ambiguous_result_are_not_retried(controller, service):
    _,start = controller
    base,calls,received,release = service
    target = base+"/hold"
    results = []
    with start(provider(results),custom_http_endpoints=(target,)) as client:
        install(client,target)
        _,rid = begin(client,"Dispatch Cobalt",tools=True)
        proposal = review(client,rid)
    with start(provider(results),custom_http_endpoints=(target,)) as client:
        approve(client,proposal).raise_for_status()
        assert received.wait(5)
    release.set()
    with start(provider(results),custom_http_endpoints=(target,)) as client:
        task = observe(client,rid,lambda task: task["status"] == "succeeded")
        assert task["progress"] == "Completed with warnings"
        assert "prior tool outcome is unknown" in results[-1]
        assert len(calls) == 1


@pytest.mark.parametrize("path", ["/redirect","/reflect"])
def test_redirect_and_credential_echo_are_withheld(controller, service, path):
    _,start = controller
    base,calls,_,_ = service
    target = base+path
    results = []
    with start(provider(results),custom_http_endpoints=(target,)) as client:
        install(client,target)
        _,rid = begin(client,"Dispatch Cobalt",tools=True)
        approve(client,review(client,rid)).raise_for_status()
        assert observe(client,rid,lambda task: task["status"] == "succeeded")["progress"] == "Completed with warnings"
        assert len(calls) == 1 and calls[0][0] == path
        assert AUTHORIZATION not in results[-1] and "effect may have occurred" in results[-1]


def test_deployment_methods_get_without_approval_and_patch_with_review(controller,service):
    from test_chat_runs import wait
    _,start = controller
    base,calls,_,_ = service
    target = base+"/effect"
    with start(provider([],args={}),custom_http_methods={target:["GET","PATCH"]}) as client:
        get = {**definition(target),"method":"GET"}
        assert client.put(TOOL,json=get).status_code == 422
        empty = {"type":"object","properties":{},"required":[],"additionalProperties":False}
        assert client.put(TOOL,json={**get,"input_schema":empty}).is_success
        assert client.put(TOOL,json={**get,"method":"DELETE"}).status_code == 422
        client.put(TOOL+"/grants",json=GRANT).raise_for_status()
        start_run = client.post("/v1/runs",json={"use_tools":True,"prompt":"Dispatch Cobalt"}).raise_for_status().json()
        wait(client,f"/v1/runs/{start_run['id']}",lambda record:record["status"]=="completed")
        assert calls == [("/effect",AUTHORIZATION,None)]
        assert client.get("/v1/write-proposals").json() == []
        changed = {**definition(target),"method":"PATCH"}
        changed.pop("authorization")
        client.put(TOOL,json=changed).raise_for_status()
        assert not client.get(TOOL).json()["has_authorization"]

    with start(provider([]),custom_http_methods={target:["PATCH"]}) as client:
        client.put(TOOL+"/grants",json=GRANT).raise_for_status()
        _,rid = begin(client,"Dispatch Cobalt",tools=True)
        proposal = review(client,rid)
        assert "PATCH " + target in client.get(proposal).json()["content"]
        assert len(calls) == 1
        approve(client,proposal).raise_for_status()
        observe(client,rid,lambda task:task["status"]=="succeeded")
        assert calls[-1] == ("/effect",None,{"message":"approved content"})
