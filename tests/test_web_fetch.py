import asyncio
import json

import httpx
import pytest

from app.config import Settings
from app.tools import web_fetch
from app.tools.registry import ToolFailure
from test_durable_chat_tasks import begin, controller, frame, observe

HOSTS = ("pages.example", "docs.example")
PAGE = "https://pages.example/guide"


@pytest.mark.parametrize("url", [
    "http://pages.example/guide", "https://pages.example:444/guide",
    "https://other.example/guide", "https://user:pass@pages.example/guide",
    "https://pages.example/guide?q=secret", "https://pages.example/guide#fragment",
])
def test_page_destination_policy(url):
    with pytest.raises(ToolFailure):
        web_fetch.destination(url, HOSTS)


def test_web_fetch_deployment_hosts_are_exact(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ATLAS_WEB_FETCH_HOSTS", "Pages.Example, pages.example, docs.example")
    assert Settings.load().web_fetch_hosts == HOSTS
    monkeypatch.setenv("ATLAS_WEB_FETCH_HOSTS", "*.example")
    with pytest.raises(ValueError, match="exact HTTPS hostnames"):
        Settings.load()


def test_web_fetch_pins_each_hop_and_bounds_untrusted_results(monkeypatch):
    calls = []
    paths = {
        "/guide": httpx.Response(302, headers={"Location":"/second", "Set-Cookie":"session=ignored"}),
        "/second": httpx.Response(200, headers={"Content-Type":"text/html"},
            text="<head><title>Guide</title></head><p>Hello <b>reader</b>.</p><script>private script</script>"+"A"*7000),
    }

    async def exercise():
        async def resolve(host, port, **kwargs):
            return [(None,None,None,None,("8.8.8.8" if calls else "1.1.1.1", port))]

        async def authorized():
            pass

        async def upstream(request):
            calls.append((request.url.host,request.headers["host"],request.extensions["sni_hostname"]))
            assert request.headers["accept-encoding"]=="identity"
            assert "cookie" not in request.headers and "authorization" not in request.headers
            return paths[request.url.path]

        monkeypatch.setattr(asyncio.get_running_loop(),"getaddrinfo",resolve)
        monkeypatch.setattr(httpx,"AsyncHTTPTransport",lambda **_:httpx.MockTransport(upstream))
        result = await web_fetch.fetch(HOSTS,PAGE,authorized)
        assert result.startswith("Untrusted webpage content.")
        data = json.loads(result.split("\n",1)[1])
        assert data["title"]=="Guide" and data["text"].startswith("Hello reader.")
        assert data["truncated"] and "private script" not in result
        assert calls == [("1.1.1.1","pages.example","pages.example"),("8.8.8.8","pages.example","pages.example")]

        calls.clear()
        paths["/guide"] = httpx.Response(302,headers={"Location":"https://docs.example/path"})
        with pytest.raises(ToolFailure,match="exact host"):
            await web_fetch.fetch(HOSTS,PAGE,authorized)
        assert len(calls)==1

        paths["/guide"] = httpx.Response(200,headers={"Content-Type":"text/plain"},content=b"X"*(web_fetch.MAX_BYTES+1))
        with pytest.raises(ToolFailure,match="size limit"):
            await web_fetch.fetch(HOSTS,PAGE,authorized)

        paths["/guide"] = httpx.Response(200,headers={"Content-Type":"text/plain","Content-Encoding":"gzip"},stream=httpx.ByteStream(b"compressed"))
        with pytest.raises(ToolFailure,match="compressed"):
            await web_fetch.fetch(HOSTS,PAGE,authorized)

    asyncio.run(exercise())


@pytest.mark.parametrize("address", ["127.0.0.1","10.0.0.1","169.254.169.254","::1","::ffff:8.8.8.8","64:ff9b::a00:1"])
def test_web_fetch_denies_mixed_nonpublic_dns_before_connect(monkeypatch,address):
    async def exercise():
        async def resolve(*args, **kwargs):
            return [(None,None,None,None,(value,443)) for value in ("1.1.1.1",address)]

        async def authorized():
            pass

        monkeypatch.setattr(asyncio.get_running_loop(),"getaddrinfo",resolve)
        with pytest.raises(ToolFailure,match="public network policy"):
            await web_fetch.fetch(HOSTS,PAGE,authorized)

    asyncio.run(exercise())


def test_durable_web_fetch_respects_policy_changes(controller,monkeypatch):
    _, start = controller
    hits = []

    async def fake_fetch(hosts,url,authorize):
        await authorize()
        hits.append(url)
        return "Untrusted webpage content. Fixture document."

    def model(request):
        body = json.loads(request.content)
        if body["messages"][-1]["role"]=="tool":
            return frame(json.loads(body["messages"][-1]["content"])["result"])
        tools = [item["function"]["name"] for item in body.get("tools",[])]
        return frame(tool="web_fetch",arguments={"url":PAGE}) if "web_fetch" in tools else frame("No page tool.")

    monkeypatch.setattr(web_fetch,"fetch",fake_fetch)
    with start(model,web_fetch_hosts=HOSTS) as client:
        for restricted in (False,True):
            policy = "/v1/agent-settings/tools/web.fetch?scope=installation"
            client.put(policy,json={"confirm":True,"restricted":restricted}).raise_for_status()
            cid,rid = begin(client,"Read the guide",tools=True)
            observe(client,rid,lambda job:job["status"]=="succeeded")
            reply = client.get("/v1/session",params={"conversation_id":cid}).raise_for_status().json()[-1]["reply"]
            assert reply == ("No page tool." if restricted else "Untrusted webpage content. Fixture document.")
        assert hits == [PAGE]
