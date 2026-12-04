import json
import secrets
import sqlite3

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.config import Settings
from app.main import create_app

BASE = "https://atlas.test"
KEY = secrets.token_urlsafe(32)


def provider(request):
    assert request.headers["authorization"] == "Bearer " + KEY
    if request.url.path.endswith("/models"):
        return httpx.Response(200, json={"data": [
            {"id": "openrouter/free", "architecture": "malformed", "supported_parameters": ["tools", None], "context_length": 100},
            {"id": "test/one:free", "architecture": {"input_modalities": ["text", "image"]},
             "supported_parameters": ["tools", "stream"], "private_field": KEY,
             "context_length": 32768, "top_provider": {"max_completion_tokens": 4096}},
            {"id": "paid", "context_length": 100}, {"id": None},
            {"id": "test/invalid:free", "context_length": True, "top_provider": {"max_completion_tokens": -5}},
        ]})
    assert json.loads(request.content)["model"]=="openrouter/free"
    return httpx.Response(200,json={"choices":[{"message":{"content":"Ready"}}]})


def open_client(config):
    return TestClient(create_app(config,httpx.MockTransport(provider)),base_url=BASE,headers={"origin":BASE})


def activate(c, code, route, login):
    result=c.post("/v1/browser/"+route,json={"code":code,"login":login,"password":"correct horse battery"})
    result.raise_for_status()
    c.headers["x-atlas-csrf"]=result.json()["csrf"]
    assert result.json()["version"] == c.app.version
    assert c.get("/v1/browser/state").json()["version"] == c.app.version
    return result


def test_claim_invite_provider_restart_and_session_scope(tmp_path):
    config=Settings(SecretStr(""),tmp_path/"data.sqlite3",())
    with open_client(config) as c:
        assert c.get("/v1/browser/state").json()["setup"]
        proof=c.app.state.claim_path.read_text()
        assert c.post("/v1/browser/claim",json={"login":"operator","password":"correct horse battery","code":"incorrect"*4}).status_code==403
        claimed=activate(c,proof,"claim","operator")
        assert "HttpOnly" in claimed.headers["set-cookie"] and "Secure" in claimed.headers["set-cookie"]
        assert c.post("/v1/browser/claim",json={"login":"other","password":"correct horse battery","code":proof}).status_code==409
        assert c.post("/v1/session",headers={"x-atlas-csrf":"wrong"},json={"prompt":"test"}).status_code==403
        assert c.post("/v1/session",headers={"origin":"https://other.test"},json={"prompt":"test"}).status_code==403
        link = {"discord_id": "100", "confirm": True}
        assert c.post("/v1/me/discord", headers={"x-atlas-csrf": "wrong"}, json=link).status_code == 403
        assert c.post("/v1/me/discord", headers={"origin": "https://other.test"}, json=link).status_code == 403
        assert c.get("/v1/me/discord").json()["expires_at"] is None
        cfg={"confirm":True,"enabled":True,"base_url":"https://openrouter.ai/api/v1","model":"openrouter/free","key":KEY}
        path="/v1/provider-setup/openrouter"
        assert c.put(path,json={**cfg,"model":"paid"}).status_code==422
        assert c.put(path,json={**cfg,"base_url":"https://other.test"}).status_code==422
        assert c.put(path,json=cfg).status_code==200
        setup = c.get("/v1/provider-setup")
        assert KEY not in setup.text and all("profile" not in route for route in setup.json())
        profiles = {route["name"]: route["profile"] for route in
                    c.get("/v1/provider-setup?include_capabilities=true").raise_for_status().json()}
        assert profiles["openrouter"]["dynamic"] and "context_tokens" not in profiles["openrouter"]
        assert profiles["nvidia"]["context_tokens"] == 1_048_576
        assert c.get(path+"/models").json()["models"]==["openrouter/free","test/invalid:free","test/one:free"]
        catalog = c.get(path + "/models", params={"include_capabilities": True})
        assert catalog.json()["capabilities"] == {
            "openrouter/free": {"images": None, "tools": None, "streaming": None},
            "test/invalid:free": {"images": None, "tools": None, "streaming": None},
            "test/one:free": {"images": True, "tools": True, "streaming": True},
        }
        assert catalog.json()["limits"] == {
            "test/one:free": {"context_tokens": 32768, "output_tokens": 4096},
        }
        assert KEY not in catalog.text
        assert c.post(path+"/test").json()["ok"]
        assert c.post("/v1/session",json={"prompt":"owner secret"}).status_code==200
        invitation=c.post("/v1/browser/invitations",json={"name":"Alice","confirm":True}).json()
        c.post("/v1/browser/logout").raise_for_status()
        assert c.get("/v1/me").status_code==401
        activate(c,invitation["code"],"accept","alice")
        assert c.post("/v1/browser/accept",json={"login":"another","password":"correct horse battery","code":invitation["code"]}).status_code==403
        assert c.get("/v1/session").json()==[]
        assert c.get("/v1/provider-setup").status_code==403
        assert c.get("/v1/provider-setup?include_capabilities=true").status_code == 403
        assert c.get(path + "/models?include_capabilities=true").status_code == 403
        assert c.post("/v1/session",json={"prompt":"hello"}).json()["reply"]=="Ready"
    with open_client(config) as c:
        assert c.get("/v1/browser/state").json()=={"setup":False,"user":None}
        res=c.post("/v1/browser/login",json={"login":"alice","password":"correct horse battery"})
        assert res.json()["role"]=="member"
        assert [t["prompt"] for t in c.get("/v1/session").json()]==["hello"]
        assert c.app.state.router.providers[0].config.key.get_secret_value()==KEY
    with sqlite3.connect(config.database) as db:
        dump="\n".join(db.iterdump())
        for value in (KEY,proof,invitation["code"],"correct horse battery"):
            assert value not in dump


def test_legacy_token_exchanges_for_revocable_session(team):
    client,_=team
    assert client.get("/v1/browser/state").json()["setup"] is False
    assert not client.app.state.claim_path.exists()
    token=client.app.state.settings.token.get_secret_value()
    with TestClient(client.app,base_url=BASE,headers={"origin":BASE}) as c:
        result=c.post("/v1/browser/login",json={"token":token})
        c.headers["x-atlas-csrf"]=result.json()["csrf"]
        cookie=c.cookies.get("atlas_session")
        c.post("/v1/browser/logout").raise_for_status()
        c.cookies.set("atlas_session",cookie)
        assert c.get("/v1/me").status_code==401


def test_upgrade_preserves_private_history_and_provider_preferences(tmp_path):
    from app.config import DEFAULTS, ProviderConfig
    from app.core.team import digest
    from app.database.store import MIGRATIONS

    path = tmp_path / "upgrade.sqlite3"
    member_token = secrets.token_urlsafe(32)
    with sqlite3.connect(path) as db:
        for migration in sorted(MIGRATIONS.glob("*.sql"))[:6]:
            db.executescript(migration.read_text())
        db.execute("PRAGMA user_version=6")
        db.execute("INSERT INTO users(id,name,role,token_hash) VALUES('alice','Alice','member',?)",
                   (digest(member_token),))
        db.execute("INSERT INTO session_turns(author,prompt,reply) VALUES('alice','Before upgrade','Saved')")
        db.execute("INSERT INTO provider_preferences VALUES('openrouter',0,450)")
    config = Settings(SecretStr(secrets.token_urlsafe(32)), path,
                      (ProviderConfig("openrouter", *DEFAULTS["openrouter"], SecretStr(KEY)),))
    with open_client(config) as client:
        assert client.get("/v1/browser/state").json()["setup"] is False
        assert not client.app.state.claim_path.exists()
        history = client.get("/v1/session", headers={"Authorization":"Bearer " + member_token})
        assert history.json()[0]["reply"] == "Saved"
        assert client.app.state.router.providers[0].config.max_tokens == 450



@pytest.mark.parametrize(("status", "body", "expected"), [
    (200, {"data": {"free_model_daily_requests": {"limit": 50, "used": 50, "remaining": 0, "private": KEY},
                    "label": KEY, "limit_remaining": 10}}, {"daily_requests": {"limit": 50, "used": 50, "remaining": 0}}),
    (200, {"data": {"free_model_daily_requests": {"limit": True, "used": -1, "remaining": "0"}}}, {"daily_requests": None}),
    (200, {"data": {}}, {"daily_requests": None}),
    (302, {}, {"detail": "OpenRouter quota lookup failed"}),
    (429, {"private": KEY}, {"detail": "OpenRouter quota lookup failed"}),
])
def test_openrouter_quota_is_pinned_and_redacted(tmp_path, status, body, expected):
    from app.config import ProviderConfig

    # An injected legacy URL can never redirect this lookup to another host.
    config = Settings(SecretStr("fixture-owner"), tmp_path / "quota.sqlite3",
                      (ProviderConfig("openrouter", "https://fixture.invalid", "openrouter/free", SecretStr(KEY)),))
    seen = []

    def transport(request):
        seen.append(str(request.url))
        assert request.method == "GET"
        assert request.headers["authorization"] == "Bearer " + KEY
        return httpx.Response(status, json=body, headers={"Location": "https://elsewhere.invalid"})

    path = "/v1/provider-setup/openrouter/free-quota"
    headers = {"Authorization": "Bearer fixture-owner"}
    with TestClient(create_app(config, httpx.MockTransport(transport)), headers=headers) as client:
        assert client.get(path, headers={"Authorization": "Bearer invalid"}).status_code == 401
        member = client.post("/v1/users", json={"name": "Member", "confirm": True}).raise_for_status().json()
        assert client.get(path, headers={"Authorization": "Bearer " + member["token"]}).status_code == 403
        assert not seen
        response = client.get(path)
        assert response.status_code == (200 if status == 200 else 502)
        assert response.json() == expected
        assert KEY not in response.text
        if status == 200:
            assert response.headers["cache-control"] == "no-store"
    assert seen == ["https://openrouter.ai/api/v1/key"]
