from io import BytesIO
from zipfile import ZipFile

from pydantic import SecretStr
import pytest

from app.config import Settings
from test_account import PASSWORD, claim, login
from test_browser_access import open_client


def member_account(owner,guest,login_name):
    invite=owner.post("/v1/browser/invitations",json={"name":login_name,"confirm":True}).raise_for_status().json()
    guest.post("/v1/browser/accept",json={"login":login_name,"code":invite["code"],"password":PASSWORD}).raise_for_status()
    login(guest,login_name,PASSWORD).raise_for_status()
    return invite["id"]


def test_private_export_excludes_credentials_and_other_users(tmp_path):
    configuration=Settings(SecretStr(""),tmp_path/"atlas.sqlite3",())
    with open_client(configuration) as owner, open_client(configuration) as user:
        claim(owner)
        member_account(owner,user,"archive-member")
        for client,title in [(user,"Private member conversation"),(owner,"Private owner content")]:
            cid=client.post("/v1/conversations",json={"name":title}).raise_for_status().json()["id"]
            client.post(f"/v1/conversations/{cid}/files",params={"name":"example.txt"},content=title.encode()).raise_for_status()
            client.put("/v1/workspace/private.md",json={"content":title,"confirm":True}).raise_for_status()
        archive=user.get("/v1/account/export").raise_for_status()
        assert archive.headers["cache-control"]=="no-store"
        with ZipFile(BytesIO(archive.content)) as files:
            contents=b" ".join(files.read(name) for name in files.namelist())
            assert contents.count(b"Private member conversation")>=3
            assert b"Private owner content" not in contents and PASSWORD.encode() not in contents
            assert len([name for name in files.namelist() if name.startswith("attachments/")])==1


def test_avatar_is_sanitized_scoped_and_removable(tmp_path):
    Image=pytest.importorskip("PIL.Image")
    configuration=Settings(SecretStr(""),tmp_path/"atlas.sqlite3",())
    with open_client(configuration) as owner, open_client(configuration) as user:
        claim(owner)
        member_account(owner,user,"photo-member")
        assert user.put("/v1/account/avatar",content=b"<svg/>").status_code==422
        pic=BytesIO()
        Image.new("RGB",(512,512),"green").save(pic,format="PNG")
        assert user.put("/v1/account/avatar",content=pic.getvalue(),headers={"x-atlas-csrf":"wrong"}).status_code==403
        user.put("/v1/account/avatar",content=pic.getvalue()).raise_for_status()
        original=user.get("/v1/account/avatar").raise_for_status()
        assert original.headers["content-type"]=="image/png"
        assert Image.open(BytesIO(original.content)).size==(256,256)
        assert owner.get("/v1/account/avatar").status_code==404
        user.request("DELETE","/v1/account/avatar",json={"confirm":True}).raise_for_status()
        assert user.get("/v1/account/avatar").status_code==404


def test_deletion_revokes_access_preserves_shared_data_and_retries_files(tmp_path,monkeypatch):
    import sqlite3
    from app.core import account_data
    configuration=Settings(SecretStr(""),tmp_path/"atlas.sqlite3",())
    real_erase=account_data.erase_workspace
    def interrupted(*args):
        raise OSError("fixture interruption")
    monkeypatch.setattr(account_data,"erase_workspace",interrupted)

    with open_client(configuration) as owner, open_client(configuration) as user:
        claim(owner)
        uid=member_account(owner,user,"delete-member")
        project=owner.post("/v1/projects",json={"name":"Shared project","confirm":True}).raise_for_status().json()["id"]
        owner.put(f"/v1/projects/{project}/members/{uid}",json={"enabled":True,"confirm":True}).raise_for_status()
        shared=user.post("/v1/conversations",json={"project_id":project,"name":"Shared conversation"}).raise_for_status().json()["id"]
        private=user.post("/v1/conversations",json={"name":"Private conversation"}).raise_for_status().json()["id"]
        user.put("/v1/workspace/delete-me.md",json={"content":"private","confirm":True}).raise_for_status()
        user.post(f"/v1/conversations/{private}/files",params={"name":"delete-me.md"},content=b"private").raise_for_status()
        user.post(f"/v1/conversations/{shared}/files",params={"name":"keep-me.md","project_id":project},
                  content=b"shared project file").raise_for_status()
        assert owner.request("DELETE","/v1/account",json={"password":PASSWORD,"confirm":True}).status_code==403
        assert user.request("DELETE","/v1/account",json={"password":"wrong","confirm":True}).status_code==403
        user.request("DELETE","/v1/account",json={"password":PASSWORD,"confirm":True}).raise_for_status()
        assert user.get("/v1/me").status_code==401 and login(user,"delete-member",PASSWORD).status_code==401
        assert owner.post(f"/v1/admin/users/{uid}/reactivate",json={"confirm":True}).status_code==404
        assert owner.get(f"/v1/conversations/{shared}",params={"project_id":project}).status_code==200
        assert owner.get(f"/v1/conversations/{shared}/files",params={"project_id":project}).json()[0]["name"]=="keep-me.md"
        with sqlite3.connect(configuration.database) as db:
            assert db.execute("SELECT 1 FROM conversations WHERE id=?",(private,)).fetchone() is None
            assert db.execute("SELECT completed_at FROM account_deletions WHERE user_id=?",(uid,)).fetchone()==(None,)
        assert list(tmp_path.rglob("delete-me.md"))

    monkeypatch.setattr(account_data,"erase_workspace",real_erase)
    with open_client(configuration):
        with sqlite3.connect(configuration.database) as db:
            assert db.execute("SELECT completed_at FROM account_deletions WHERE user_id=?",(uid,)).fetchone()[0]
            assert not db.execute("PRAGMA foreign_key_check").fetchall()
        assert not list(tmp_path.rglob("delete-me.md"))


def test_library_upload_quota_export_and_account_removal(tmp_path):
    config = Settings(SecretStr(""),tmp_path/"library.db",(),attachment_storage_bytes=300000)
    with open_client(config) as owner, open_client(config) as member:
        claim(owner)
        member_account(owner,member,"library-member")
        path = "/v1/library"
        for name in ("../bad.txt","link.exe","invalid.pdf"):
            assert member.post(path,params={"name":name},content=b"invalid").status_code==422
        assert member.post(path,params={"name":"a.txt"},content=b"private",headers={"x-atlas-csrf":"wrong"}).status_code==403
        content = b"x"*299999
        item = member.post(path,params={"name":"large.txt"},content=content).raise_for_status().json()
        link = path+"/"+item["id"]
        assert member.get(link).content==content
        assert owner.get(link).status_code==404 and owner.get(path).json()==[]
        assert member.post(path,params={"name":"another.txt"},content=b"ab").status_code==413
        cid = member.post("/v1/conversations",json={"name":"Library"}).json()["id"]
        assert member.post(f"/v1/conversations/{cid}/files",params={"name":"other.txt"},content=b"ab").status_code==413
        with ZipFile(BytesIO(member.get("/v1/account/export").raise_for_status().content)) as archive:
            assert archive.read("library/"+item["id"])==content
        member.request("DELETE","/v1/account",json={"password":PASSWORD,"confirm":True}).raise_for_status()
        owner.post(path,params={"name":"replacement.txt"},content=content).raise_for_status()


def test_library_pages_and_rename_are_scoped(tmp_path):
    import sqlite3

    config = Settings(SecretStr(""),tmp_path/"library.db",())
    with open_client(config) as owner, open_client(config) as member:
        claim(owner)
        uid = member_account(owner,member,"library-reader")
        with sqlite3.connect(config.database) as db:
            db.executemany("INSERT INTO library_files(id,author,name,size) VALUES(?,?,?,0)",
                           [(str(i),uid,f"report-{i:02}.txt") for i in range(55)])
        first = member.get("/v1/library?sort=name").json()
        second = member.get("/v1/library?sort=name&offset=50").json()
        assert len(first)==51 and len(second)==5 and first[-1]==second[0]
        assert owner.get("/v1/library?sort=name").json()==[]
        target = "/v1/library/54"
        edit = {"name":"final.txt","original":"report-54.txt","confirm":True}
        assert owner.put(target,json=edit).status_code==409
        for bad in ("../outside.txt","payload.html","payload.exe"):
            assert member.put(target,json={**edit,"name":bad}).status_code==422
        member.put(target,json=edit).raise_for_status()
        assert member.put(target,json=edit).status_code==409
        assert [f["id"] for f in member.get("/v1/library?q=FINAL").json()]==["54"]
