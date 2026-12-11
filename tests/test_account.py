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
            assert member.get("/v1/account").json()=={"name":"New display","login":"new-login","role":"member"}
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
