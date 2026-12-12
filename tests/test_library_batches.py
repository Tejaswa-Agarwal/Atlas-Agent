import sqlite3
from uuid import uuid4


def test_folder_isolation_copy_replay_and_atomic_rollback(team):
    client, path = team
    confirmed = {"confirm":True}
    member = client.post("/v1/users",json={**confirmed,"name":"Other"}).json()
    auth = {"Authorization":"Bearer "+member["token"]}
    assert client.post("/v1/library-folders",json={**confirmed,"name":"../bad"}).status_code==422
    folder = client.post("/v1/library-folders",json={**confirmed,"name":"Plans"}).raise_for_status().json()["id"]
    assert client.get("/v1/library-folders",headers=auth).json()==[]
    assert client.post("/v1/library",params={"name":"bad.txt","folder_id":folder},content=b"a",headers=auth).status_code==404
    ids = [client.post("/v1/library",params={"name":name},content=name.encode()).json()["id"]
           for name in ("first.md","second.md")]
    batch = {**confirmed,"action":"copy","files":ids,"destination":folder,"request_id":uuid4().hex}
    url = "/v1/library-batch"
    assert client.post(url,json=batch,headers=auth).status_code==404
    with sqlite3.connect(path) as db:
        db.execute("""CREATE TRIGGER interrupt_copy BEFORE INSERT ON library_files
            WHEN EXISTS(SELECT 1 FROM library_files WHERE folder_id IS NOT NULL)
            BEGIN SELECT RAISE(ABORT,'interrupted'); END""")
    assert client.post(url,json=batch).status_code==409
    assert client.get("/v1/library",params={"folder_id":folder}).json()==[]
    with sqlite3.connect(path) as db:
        db.execute("DROP TRIGGER interrupt_copy")
    for _ in range(2):
        assert client.post(url,json=batch).json()=={"processed":2}
    assert client.post(url,json={**batch,"action":"move"}).status_code==409
    copies = client.get("/v1/library",params={"folder_id":folder}).json()
    assert len(copies)==2
    for item in copies:
        assert client.get("/v1/library/"+item["id"]).content==item["name"].encode()
    assert client.request("DELETE","/v1/library-folders/"+folder,json=confirmed).status_code==409
    client.post(url,json={**batch,"action":"move","request_id":uuid4().hex}).raise_for_status()
    assert not client.get("/v1/library?folder_id=").json()
    client.post(url,json={**batch,"files":ids+[item["id"] for item in copies],"action":"delete",
                          "destination":None,"request_id":uuid4().hex}).raise_for_status()
    client.request("DELETE","/v1/library-folders/"+folder,json=confirmed).raise_for_status()


def test_project_revocation_and_mixed_selection(team):
    client, _ = team
    confirmed = {"confirm":True}
    project = client.post("/v1/projects",json={**confirmed,"name":"Shared"}).json()["id"]
    member = client.post("/v1/users",json={**confirmed,"name":"Member"}).json()
    auth = {"Authorization":"Bearer "+member["token"]}
    access = f"/v1/projects/{project}/members/{member['id']}"
    client.put(access,json={**confirmed,"enabled":True}).raise_for_status()
    scope = {"project_id":project}
    folder = client.post("/v1/library-folders",params=scope,json={**confirmed,"name":"Shared"}).json()["id"]
    files = [client.post("/v1/library",params={**args,"name":"file.txt"},content=b"abc").json()["id"]
             for args in (scope,{})]
    data = {**confirmed,"files":files,"destination":folder,"action":"move","request_id":uuid4().hex}
    assert client.post("/v1/library-batch",params=scope,json=data).status_code==404
    assert len(client.get("/v1/library",params={**scope,"folder_id":""}).json())==1
    data["files"]=files[:1]
    client.post("/v1/library-batch",params=scope,json=data,headers=auth).raise_for_status()
    client.put(access,json={**confirmed,"enabled":False}).raise_for_status()
    assert client.post("/v1/library-batch",params=scope,json=data,headers=auth).status_code==404
    assert client.get("/v1/library-folders",params=scope,headers=auth).status_code==404
