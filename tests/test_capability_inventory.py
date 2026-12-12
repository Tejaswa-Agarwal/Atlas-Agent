from test_durable_chat_tasks import controller, frame
from test_managed_agents import account
from test_mcp import remote
from test_skills import package


def test_inventory_reports_personal_scope_and_keeps_credentials_private(controller,remote):
    _,start = controller
    endpoint,_ = remote
    with start(lambda _:frame("Ready"),mcp_http_endpoints=(endpoint,)) as client:
        uid, member = account(client,"member")
        path = "/v1/integrations/mcp/catalog"
        client.put(path,json={"transport":"http","target":endpoint,"enabled":True,"confirm":True,
                              "credentials":{"Authorization":"Bearer fixture-remote-only"}}).raise_for_status()
        client.post(path+"/refresh",json={"confirm":True}).raise_for_status()
        client.put(path+"/grants",json={"scope":"personal","subject":uid,"tool":"lookup_cobalt",
                   "enabled":True,"confirm":True}).raise_for_status()
        archive = package(("SKILL.md","---\nname: private-guide\ndescription: A fixture reference.\n---\nContents are not projected."))
        client.post("/v1/skills/import?confirm=true",content=archive).raise_for_status()
        url = "/v1/integrations/capabilities"
        assert client.get(url,headers=member).status_code == 403
        owner = client.get(url).raise_for_status()
        snapshot = client.get(url,params={"user_id":uid}).raise_for_status()
        for response in (owner,snapshot):
            assert "fixture-remote-only" not in response.text
            assert "Contents are not projected." not in response.text
        by_name = {entry["name"]:entry for entry in snapshot.json()["capabilities"]}
        assert by_name["lookup_cobalt"]["restrictions"] == []
        assert by_name["lookup_cobalt"]["approval"] == "automatic"
        assert by_name["lookup_cobalt"]["last"]["outcome"] == "success"
        assert by_name["mutate"]["approval"] == "always ask"
        assert by_name["private-guide"]["status"] == "disabled"
        assert by_name["create_chat_file"]["risk"] == "chat artifact"
        owner_lookup = next(entry for entry in owner.json()["capabilities"] if entry["name"]=="lookup_cobalt")
        assert "no matching user or project grant" in owner_lookup["restrictions"]
