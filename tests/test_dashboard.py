import json
import sqlite3
import time

from fastapi.testclient import TestClient

from app.main import create_app


def create_user(client, role):
    return client.post("/v1/users",json={"name":role,"role":role,"confirm":True}).json()


def auth(user):
    return {"Authorization":"Bearer "+user["token"]}


def test_dashboard_shell_selection(team, tmp_path, monkeypatch):
    from app.api import redesign
    client, _ = team
    monkeypatch.setattr(redesign, "DIST", tmp_path)
    assert client.get("/dashboard/").status_code == 503
    assert client.get("/dashboard/next/").status_code == 503
    (tmp_path / "index.html").write_text("atlas")
    assert client.get("/dashboard/").text == "atlas"
    assert client.get("/dashboard/next/").text == "atlas"
    assert client.get("/dashboard/legacy/", follow_redirects=False).headers["location"] == "/dashboard/"
    assert client.get("/dashboard/console.js").status_code == 404
    (tmp_path / "licenses").mkdir()
    (tmp_path / "licenses" / "clawui.txt").write_text("MIT License")
    assert client.get("/dashboard/next/licenses/clawui.txt").text == "MIT License"


def test_dashboard_access_and_assets(team):
    c,_ = team
    assert c.get("/").url.path=="/dashboard/"
    assert "frame-ancestors 'none'" in c.get("/dashboard/").headers["content-security-policy"]
    assert c.get("/dashboard/other").status_code==404
    path="/v1/admin/overview"
    assert c.get(path,headers={"Authorization":"Bearer invalid"}).status_code==401
    for role in ("member","viewer"):
        h=auth(create_user(c,role))
        for section in ("overview","users","jobs","requests","projects","provider-limits"):
            assert c.get("/v1/admin/"+section,headers=h).status_code==403
        assert c.put("/v1/admin/routing",headers=h,json={"confirm":True,"providers":[{"name":"fake","max_tokens":10}]}).status_code==403
    admin = auth(create_user(c,"admin"))
    assert c.get(path,headers=admin).headers["cache-control"]=="no-store"
    owner_project=c.post("/v1/projects",json={"confirm":True,"name":"Owner project"}).json()["id"]
    assert c.get("/v1/admin/projects",headers=admin).json()==[]
    assert c.get(f"/v1/admin/projects/{owner_project}/members",headers=admin).json()==[]
    assert c.get("/v1/team/audit",headers=admin).status_code==403


def test_metrics_and_private_job_projection(team):
    c,path = team
    c.post("/v1/chat",json={"messages":[{"role":"user","content":"personal secret"}]}).raise_for_status()
    c.post("/v1/jobs",json={"prompt":"private job", "run_at":int(time.time())+3600}).raise_for_status()
    with sqlite3.connect(path) as db:
        db.execute("INSERT INTO chat_requests(id,outcome,duration_ms,created_at) VALUES('old','success',2,'2001-01-01')")
    response=c.get("/v1/admin/overview").json()
    assert len(response["activity"])==7 and sum(d["requests"] for d in response["activity"])==1
    assert response["active_jobs"]==1
    for section in ("overview","users","requests","jobs"):
        raw=c.get("/v1/admin/"+section).text
        assert "personal secret" not in raw and "private job" not in raw
        assert "token_hash" not in raw and "checkpoint" not in raw
    assert c.get("/v1/admin/requests").json()[0]["outcome"]=="success"


def test_routing_validation_and_restart(team):
    c,_=team
    config=c.app.state.settings
    entry={"name":"fake","max_tokens":777}
    for data in ({"providers":[entry]}, {"confirm":True,"providers":[entry,entry]},
                 {"confirm":True,"providers":[{**entry,"model":"paid"}]},
                 {"confirm":True,"providers":[{**entry,"name":"unknown"}]}):
        assert c.put("/v1/admin/routing",json=data).status_code==422
    c.put("/v1/admin/routing",json={"confirm":True,"providers":[entry]}).raise_for_status()
    assert c.app.state.router.providers[0].config.max_tokens==777
    assert c.get("/v1/team/audit").json()[0]["action"]=="configure_routing"
    with TestClient(create_app(config)) as restarted:
        assert restarted.app.state.router.providers[0].config.max_tokens==777
        assert restarted.app.state.router.providers[0].model==config.providers[0].model


def test_routing_policy_controls_requests_and_persists(team):
    from dataclasses import replace
    import httpx
    from app.config import ProviderConfig

    original, _ = team
    config = original.app.state.settings
    fallback = ProviderConfig("backup", "https://backup.test", "free", config.providers[0].key)
    config = replace(config, providers=(*config.providers, fallback))
    attempts = []

    def transport(request):
        attempts.append((request.url.host, request.extensions["timeout"]["read"]))
        if request.url.host == "local.test":
            return httpx.Response(503)
        return httpx.Response(200, json={"choices":[{"message":{"content":"fallback reply"}}]})

    headers = original.headers
    policy = {"timeout_seconds":9,"retries":0,"cooldown_seconds":14}
    routes = [{"name":"fake","max_tokens":500},{"name":"backup","max_tokens":300}]
    with TestClient(create_app(config,httpx.MockTransport(transport)),headers=headers) as client:
        client.put("/v1/admin/routing",json={"confirm":True,"providers":routes,"policy":policy}).raise_for_status()
        result = client.post("/v1/chat",json={"messages":[{"role":"user","content":"reply"}]})
        assert result.json()["provider"] == "backup"
        assert attempts == [("local.test",9),("backup.test",9)]
        overview = client.get("/v1/admin/overview").json()
        assert overview["providers"][0]["cooldown_seconds"] == 14
    with TestClient(create_app(config),headers=headers) as restarted:
        assert restarted.get("/v1/admin/overview").json()["routing_policy"] == policy



def test_provider_limits_expose_fallback_observation_without_private_data(team):
    from dataclasses import replace
    import httpx
    from app.config import ProviderConfig

    original, _ = team
    config = original.app.state.settings
    fallback = ProviderConfig("fallback", "https://fallback.test", "free", config.providers[0].key)
    config = replace(config, providers=(*config.providers, fallback))

    def transport(request):
        if request.url.host == "local.test":
            return httpx.Response(429, headers={"Retry-After": "45", "X-Private": "provider-private"},
                                  json={"error": "provider-private"})
        return httpx.Response(200, json={"choices": [{"message": {"content": "Ready"}}]})

    path = "/v1/admin/provider-limits"
    with TestClient(create_app(config, httpx.MockTransport(transport)), headers=original.headers) as c:
        assert all(item["observed_at"] is None for item in c.get(path).json())
        response = c.post("/v1/chat", json={"messages": [{"role": "user", "content": "private prompt"}]})
        assert response.raise_for_status().json()["provider"] == "fallback"
        limits = c.get(path).raise_for_status()
        assert limits.headers["cache-control"] == "no-store"
        primary, backup = limits.json()
        assert primary["name"] == "fake" and primary["limited_model"] == "test"
        assert 43 <= primary["retry_after_seconds"] <= primary["cooldown_seconds"] <= 45
        assert abs(primary["observed_at"] - time.time()) < 5
        assert backup["observed_at"] is None
        assert "provider-private" not in limits.text and "private prompt" not in limits.text
        c.app.state.router.reset_provider("fake")
        primary = c.get(path).json()[0]
        assert primary["observed_at"] is None and primary["cooldown_seconds"] == 0
