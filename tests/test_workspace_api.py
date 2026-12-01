def test_workspace_permissions_and_conflicts(team):
    c, _ = team
    member = c.post("/v1/users",json={"name":"Member","confirm":True}).json()
    auth = {"Authorization":"Bearer "+member["token"]}
    path = "/v1/workspace/example.txt"
    content = "   indented\n"
    payload = {"confirm":True,"content":content}
    c.put(path,json=payload).raise_for_status()
    assert c.get(path).json()["content"] == content
    assert c.get(path,headers=auth).status_code == 404
    assert c.get("/v1/workspace",headers=auth).json() == []
    assert c.put(path,json={**payload,"content":"stale","original":"wrong"}).status_code == 409
    assert c.get(path,params={"download":True}).content == content.encode()
    assert c.put("/v1/workspace/code.py",json=payload).status_code == 422
    assert c.put(path,json={**payload,"content":"🌱"*5000}).status_code == 413
    pid = c.post("/v1/projects",json={"name":"Shared","confirm":True}).json()["id"]
    member_path = f"/v1/projects/{pid}/members/{member['id']}"
    params = {"project_id":pid}
    c.put(path,params=params,json=payload).raise_for_status()
    assert c.get(path,params=params,headers=auth).status_code == 404
    c.put(member_path,json={"enabled":True,"confirm":True}).raise_for_status()
    assert c.get(path,params=params,headers=auth).json()["content"] == content
    c.put(path,params=params,headers=auth,json={**payload,"original":content,"content":"modified"}).raise_for_status()
    assert c.request("DELETE",path,params=params,json={"confirm":True,"original":content}).status_code == 409
    c.put(member_path,json={"enabled":False,"confirm":True}).raise_for_status()
    assert c.put(path,params=params,headers=auth,json=payload).status_code == 404
    c.request("DELETE",path,params=params,json={"confirm":True,"original":"modified"}).raise_for_status()
    assert c.get(path,params=params).status_code == 404
