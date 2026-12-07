import json

import httpx


def test_owner_document_library_and_provider_context(team):
    client, _ = team
    url = "/v1/agent-documents"
    doc = url + "/process.md"
    confirm = {"confirm": True}
    custom = {**confirm, "content": "# Process\n\nCheck drafts.", "active": True}
    member = client.post("/v1/users", json={"name": "Admin", "role": "admin", **confirm}).json()
    headers = {"Authorization": "Bearer " + member["token"]}
    required = {"AGENTS.md", "IDENTITY.md", "MEMORY.md", "SOUL.md", "TOOLS.md", "USER.md"}
    response = client.get(url).raise_for_status()
    assert {item["name"] for item in response.json() if item["required"]} == required
    for name in required:
        file = client.get(f"{url}/{name}").raise_for_status().json()
        assert file["content"].startswith(f"# {name}")
        assert client.request("DELETE", f"{url}/{name.lower()}", json={**confirm, "original": file["content"]}).status_code == 409

    assert client.get(url, headers=headers).status_code == 403
    assert client.get(url + "/SOUL.md", headers=headers).status_code == 403
    assert client.put(doc, json=custom, headers=headers).status_code == 403
    assert client.put(url + "/SOUL.md", json=custom).status_code == 409
    assert client.put(url + "/bad.txt", json=custom).status_code == 422
    client.put(doc, json=custom).raise_for_status()
    assert client.get(doc).json()["active"] is True
    assert client.put(url + "/PROCESS.md", json=custom).status_code == 409
    assert client.request("DELETE", doc, json={**confirm, "original": custom["content"]}, headers=headers).status_code == 403

    def upstream(request):
        message = json.loads(request.content)["messages"][0]
        assert message["role"] == "system"
        assert "Check drafts." in message["content"]
        assert "# TOOLS.md" in message["content"]
        return httpx.Response(200, json={"choices": [{"message": {"content": "Ready"}}]})

    provider = client.app.state.router.providers[0]
    provider.client = httpx.AsyncClient(transport=httpx.MockTransport(upstream))
    client.post("/v1/session", json={"prompt": "Review a draft"}, headers=headers).raise_for_status()
    client.request("DELETE", doc, json={**confirm, "original": custom["content"]}).raise_for_status()
    assert client.get(doc).status_code == 404
