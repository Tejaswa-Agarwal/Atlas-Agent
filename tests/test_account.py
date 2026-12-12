import sqlite3

from app.config import Settings
from app.core.team import digest
from app.database.store import MIGRATIONS
from pydantic import SecretStr

from test_browser_access import BASE, activate, open_client

PASSWORD = "fixture original password"
NEW_PASSWORD = "another fixture password"


def claim(client):
    activate(client,client.app.state.claim_path.read_text(),"claim","owner-login")


def login(client, username, password, *, remember=False):
    response = client.post("/v1/browser/login",json={"login":username,"password":password,"remember":remember})
    if response.is_success:
        client.headers["x-atlas-csrf"] = response.json()["csrf"]
    return response


def test_profile_password_and_device_revocation(tmp_path):
    config = Settings(SecretStr(""),tmp_path/"atlas.sqlite3",(), session_hours=4, remember_days=9)
    with open_client(config) as owner:
        claim(owner)
        invite = owner.post("/v1/browser/invitations",json={"confirm":True,"name":"Member"}).raise_for_status().json()
        with open_client(config) as member, open_client(config) as device:
            member.post("/v1/browser/accept",json={"login":"initial-name","password":PASSWORD,"code":invite["code"]}).raise_for_status()
            login(member,"initial-name",PASSWORD).raise_for_status()
            response=login(device,"initial-name",PASSWORD,remember=True).raise_for_status()
            assert "Max-Age=777600" in response.headers["set-cookie"]
            sessions=member.get("/v1/account/sessions").raise_for_status().json()
            assert len(sessions)==2 and sum(s["current"] for s in sessions)==1
            other=next(s for s in sessions if not s["current"])
            assert owner.request("DELETE","/v1/account/sessions/"+other["id"],json={"confirm":True}).status_code==404
            assert member.request("DELETE","/v1/account/sessions/"+other["id"],headers={"x-atlas-csrf":"bad"},json={"confirm":True}).status_code==403
            member.request("DELETE","/v1/account/sessions/"+other["id"],json={"confirm":True}).raise_for_status()
            assert device.get("/v1/me").status_code==401
            login(device,"initial-name",PASSWORD).raise_for_status()
            assert member.put("/v1/account",json={"name":"Wrong","login":"cannot-rename"}).status_code==403
            member.put("/v1/account",json={"name":"New display","login":"new-login","password":PASSWORD}).raise_for_status()
            assert member.get("/v1/account").json()=={"name":"New display","login":"new-login","role":"member","has_avatar":False}
            assert owner.get("/v1/account").json()["login"]=="owner-login"
            assert member.put("/v1/account/password",json={"current":"wrong","password":NEW_PASSWORD}).status_code==403
            member.put("/v1/account/password",json={"current":PASSWORD,"password":NEW_PASSWORD}).raise_for_status()
            assert member.get("/v1/me").status_code==401 and device.get("/v1/me").status_code==401
            assert login(member,"new-login",PASSWORD).status_code==401
            first=login(member,"new-login",NEW_PASSWORD).raise_for_status()
            assert "Max-Age" not in first.headers["set-cookie"]
            created,=member.get("/v1/account/sessions").json()
            assert created["expires"]-created["issued_at"]==4*3600
            member.request("DELETE","/v1/account/sessions",json={"confirm":True}).raise_for_status()
            assert member.get("/v1/me").status_code==401

    with sqlite3.connect(config.database) as db:
        logs = tuple(db.execute("SELECT action,subject FROM team_audit"))
        assert "account_password" in {action for action,_ in logs}
        assert all(secret not in str(logs) for secret in (PASSWORD,NEW_PASSWORD,"new-login"))


def test_schema_48_keeps_existing_browser_cookie(tmp_path):
    config=Settings(SecretStr("fixture-owner"),tmp_path/"old.sqlite3",())
    raw="fixture opaque existing cookie"
    with sqlite3.connect(config.database) as db:
        for migration in sorted(MIGRATIONS.glob("*.sql"))[:47]:
            db.executescript(migration.read_text())
        db.execute("PRAGMA user_version=47")
        db.execute("INSERT INTO web_sessions VALUES(?,?,strftime('%s','now')+300)",(digest(raw),"owner"))
    with open_client(config) as client:
        client.cookies.set("atlas_session",raw,domain="atlas.test")
        session,=client.get("/v1/account/sessions").raise_for_status().json()
        assert session["current"] and session["issued_at"] is None and len(session["id"])==32
        assert raw not in str(session)


def test_admin_suspension_and_owner_recovery(tmp_path):
    config=Settings(SecretStr(""),tmp_path/"atlas.sqlite3",())
    confirmed={"confirm":True}
    with open_client(config) as owner, open_client(config) as member, open_client(config) as admin:
        claim(owner)
        user=owner.post("/v1/browser/invitations",json={**confirmed,"name":"Recoverable Member","discord_id":"12345"}).raise_for_status().json()
        admin_user=owner.post("/v1/users",json={**confirmed,"name":"Operator","role":"admin"}).raise_for_status().json()
        admin.headers["Authorization"]="Bearer "+admin_user["token"]
        member.post("/v1/browser/accept",json={"login":"recoverable","password":PASSWORD,"code":user["code"]}).raise_for_status()
        login(member,"recoverable",PASSWORD).raise_for_status()
        path="/v1/admin/users/"+user["id"]
        assert owner.post("/v1/admin/users/owner/suspend",json=confirmed).status_code==403
        assert admin.post(path+"/recover",json=confirmed).status_code==403
        assert member.post(path+"/suspend",json=confirmed).status_code==403
        assert admin.post("/v1/admin/users/"+admin_user["id"]+"/revoke-token",json=confirmed).status_code==403
        assert [item["id"] for item in admin.get("/v1/admin/users",params={"q":"recoverable","role":"member","status":"active"}).json()]==[user["id"]]
        expired=owner.post(path+"/recover",json=confirmed).raise_for_status().json()["code"]
        with sqlite3.connect(config.database) as db:
            db.execute("UPDATE account_recovery SET expires=0 WHERE user_id=?",(user["id"],))
        assert member.post("/v1/browser/reset",json={"password":NEW_PASSWORD,"code":expired}).status_code==400
        code=owner.post(path+"/recover",json=confirmed).raise_for_status().json()["code"]
        new=owner.post(path+"/recover",json=confirmed).raise_for_status().json()["code"]
        reset={"password":NEW_PASSWORD}
        assert member.post("/v1/browser/reset",json={**reset,"code":code}).status_code==400
        assert member.post("/v1/browser/reset",headers={"origin":"https://other.example"},json={**reset,"code":new}).status_code==403
        member.post("/v1/browser/reset",json={**reset,"code":new}).raise_for_status()
        assert member.post("/v1/browser/reset",json={**reset,"code":new}).status_code==400
        assert member.get("/v1/me").status_code==401
        login(member,"recoverable",NEW_PASSWORD).raise_for_status()
        admin.post(path+"/suspend",json=confirmed).raise_for_status()
        assert member.get("/v1/me").status_code==401
        assert login(member,"recoverable",NEW_PASSWORD).status_code==401
        assert owner.post(path+"/recover",json=confirmed).status_code==409
        active=owner.get("/v1/admin/users",params={"status":"suspended"}).raise_for_status().json()
        assert [item["id"] for item in active]==[user["id"]]
        assert active[0]["discord_id"] is None
        admin.post(path+"/reactivate",json=confirmed).raise_for_status()
        login(member,"recoverable",NEW_PASSWORD).raise_for_status()
    with sqlite3.connect(config.database) as db:
        audit = str(tuple(db.execute("SELECT action,subject FROM team_audit")))
        assert "account_recovered" in audit and "account_suspend" in audit
        assert code not in audit and new not in audit


def test_bearer_suspension_cannot_restore_retired_token(tmp_path):
    config=Settings(SecretStr("fixture-owner"),tmp_path/"atlas.sqlite3",())
    with open_client(config) as c:
        headers={"Authorization":"Bearer fixture-owner"}
        approved={"confirm":True}
        for action in ("revoke-token","suspend"):
            user=c.post("/v1/users",headers=headers,json={**approved,"name":"Fixture "+action}).raise_for_status().json()
            member={"Authorization":"Bearer "+user["token"]}
            assert c.get("/v1/me",headers=member).status_code==200
            path="/v1/admin/users/"+user["id"]
            c.post(path+"/"+action,headers=headers,json=approved).raise_for_status()
            assert c.get("/v1/me",headers=member).status_code==401
            c.post(path+"/reactivate",headers=headers,json=approved).raise_for_status()
            assert c.get("/v1/me",headers=member).status_code==401
