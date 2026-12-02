import json

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.config import DEFAULTS, ProviderConfig, Settings, parse_custom_routes
from app.main import create_app


@pytest.mark.parametrize("url", [
    "http://remote.example/v1", "https://user@remote.example/v1",
    "https://remote.example/v1?query=1", "https://remote.example/v1/../api",
    "https://openrouter.ai./api/v1", "https://remote.example:99999/v1",
])
def test_custom_approval_rejects_ambiguous_or_bundled_endpoints(url):
    with pytest.raises(ValueError, match="Invalid ATLAS_CUSTOM_FREE_ROUTES"):
        parse_custom_routes(json.dumps({"custom-lab": {"base_url": url, "model": "sandbox"}}))


def test_custom_provider_lifecycle_and_credential_binding(tmp_path):
    bundled_key, custom_key = "bundled-fixture", "custom-fixture"
    bundled = ProviderConfig("openrouter", *DEFAULTS["openrouter"], SecretStr(bundled_key))
    db = tmp_path / "atlas.sqlite3"
    route = ("https://gateway.test/v1", "sandbox")
    name = "custom-lab"
    config_path = "/v1/provider-setup/" + name
    headers = {"Authorization": "Bearer fixture-owner"}
    attempts = []

    def transport(request):
        assert request.url.host == "gateway.test"
        assert request.headers["authorization"] == "Bearer " + custom_key
        attempts.append(request.url.path)
        if request.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": "sandbox"}, {"id": "paid"}]})
        assert json.loads(request.content)["model"] == "sandbox"
        return httpx.Response(302, headers={"Location": "https://elsewhere.invalid"})

    def start(approval):
        cfg = Settings(SecretStr("fixture-owner"), db, (bundled,), custom_free_routes=approval)
        return TestClient(create_app(cfg, httpx.MockTransport(transport)), headers=headers)

    payload = {"base_url": route[0], "model": route[1], "enabled": True, "confirm": True}
    with start({name: route}) as c:
        assert c.put(config_path, json=payload).status_code == 422
        assert c.put(config_path, json={**payload, "key": bundled_key}).status_code == 422
        assert c.put(config_path, json={**payload, "key": "fixture-owner"}).status_code == 422
        assert c.put(config_path, json={**payload, "key": custom_key, "model": "paid"}).status_code == 422
        assert c.put(config_path, json={**payload, "key": custom_key, "base_url": "https://elsewhere.invalid"}).status_code == 422
        member = c.post("/v1/users", json={"name": "Member", "confirm": True}).raise_for_status().json()
        member_auth = {"Authorization": "Bearer " + member["token"]}
        assert c.put(config_path, headers=member_auth, json={**payload, "key": custom_key}).status_code == 403
        c.put(config_path, json={**payload, "key": custom_key}).raise_for_status()
        assert custom_key not in c.get("/v1/provider-setup").text
        assert c.get(config_path + "/models").json() == {"models": ["sandbox"]}
        assert c.post(config_path + "/test").status_code == 502
        assert attempts == ["/v1/models", "/v1/chat/completions"]
        assert c.put("/v1/provider-setup/openrouter", json={
            **payload, "base_url": bundled.base_url, "model": bundled.model, "key": custom_key
        }).status_code == 422
    with start({name: route}) as c:
        assert any(item["name"] == name for item in c.get("/v1/admin/overview").json()["providers"])
    with start({name: ("https://changed.test/v1", route[1])}) as c:
        assert c.post(config_path + "/test").status_code == 422
        assert all(item["name"] != name for item in c.get("/v1/admin/overview").json()["providers"])
        assert c.put(config_path, json={**payload, "base_url": "https://changed.test/v1"}).status_code == 422
    with start({}) as c:
        assert c.post(config_path + "/test").status_code == 404
    with start({name: route}) as c:
        c.request("DELETE", config_path, json={"confirm": True}).raise_for_status()
        assert not next(item for item in c.get("/v1/provider-setup").json() if item["name"] == name)["has_key"]
        assert c.post(config_path + "/test").status_code == 422
