import sqlite3

from pydantic import SecretStr

from app.config import Settings
from test_account import PASSWORD, claim, login
from test_account_privacy import member_account
from test_browser_access import open_client

PATH = "/v1/account/ownership"
OWNER = {"password":"correct horse battery","login":"successor","confirm":True}
ACCEPT = {"password":PASSWORD,"confirm":True}


def test_transfer_requires_both_accounts_and_revokes_access(tmp_path):
    config = Settings(SecretStr(""),tmp_path/"atlas.sqlite3",())
    with open_client(config) as owner, open_client(config) as recipient, open_client(config) as other:
        claim(owner)
        uid = member_account(owner,recipient,"successor")
        member_account(owner,other,"third-party")
        agent = owner.post("/v1/agents/manage",json={"name":"Private assistant","confirm":True}).raise_for_status().json()["id"]
        private = owner.post("/v1/conversations",json={"name":"private"}).raise_for_status().json()["id"]
        assert other.post(PATH,json=OWNER).status_code==403
        assert owner.post(PATH,json={**OWNER,"password":"incorrect"}).status_code==403
        assert owner.post(PATH,json=OWNER,headers={"x-atlas-csrf":"invalid"}).status_code==403
        owner.post(PATH,json=OWNER).raise_for_status()
        assert other.get(PATH).json()=={"pending":False}
        assert other.post(PATH+"/accept",json=ACCEPT).status_code==404
        assert recipient.post(PATH+"/accept",json={**ACCEPT,"password":"invalid"}).status_code==403
        recovery = owner.post(f"/v1/admin/users/{uid}/recover",json={"confirm":True}).raise_for_status().json()
        recipient.post(PATH+"/accept",json=ACCEPT).raise_for_status()
        assert recipient.get("/v1/me").status_code==owner.get("/v1/me").status_code==401
        assert other.get("/v1/me").status_code==200
        assert other.post("/v1/browser/reset",json={"code":recovery["code"],"password":PASSWORD}).status_code==400
    with open_client(config) as former, open_client(config) as new:
        assert login(former,"owner-login",OWNER["password"]).json()["role"]=="member"
        assert login(new,"successor",PASSWORD).json()["role"]=="owner"
        assert former.get("/v1/team/audit").status_code==403
        assert new.get("/v1/team/audit").status_code==200
        assert agent not in former.get("/v1/agents").raise_for_status().text
        assert agent in new.get("/v1/agents").raise_for_status().text
        assert new.put(f"/v1/users/{uid}/role",json={"role":"member","confirm":True}).status_code==404
        assert private not in new.get("/v1/conversations").text
        assert private in former.get("/v1/conversations").text
        assert new.post(PATH+"/accept",json=ACCEPT).status_code==403
        for action in ["delete","suspend","recover"]:
            assert new.post(f"/v1/admin/users/{uid}/{action}",json={"confirm":True}).status_code==403
        with sqlite3.connect(config.database) as db:
            assert db.execute("SELECT id FROM users WHERE role='owner'").fetchall()==[(uid,)]
            assert db.execute("PRAGMA foreign_key_check").fetchall()==[]


def test_expiry_decline_and_owner_logout_invalidate_offer(tmp_path):
    config = Settings(SecretStr(""),tmp_path/"atlas.sqlite3",())
    with open_client(config) as owner, open_client(config) as recipient:
        claim(owner)
        member_account(owner,recipient,"successor")
        owner.post(PATH,json=OWNER).raise_for_status()
        with sqlite3.connect(config.database) as db:
            db.execute("UPDATE ownership_offer SET expires=1")
        assert recipient.post(PATH+"/accept",json=ACCEPT).status_code==404
        for actor in (recipient,owner):
            owner.post(PATH,json=OWNER).raise_for_status()
            actor.request("DELETE",PATH,json={"confirm":True}).raise_for_status()
            assert recipient.post(PATH+"/accept",json=ACCEPT).status_code==404
        owner.post(PATH,json=OWNER).raise_for_status()
        owner.post("/v1/browser/logout").raise_for_status()
        assert recipient.post(PATH+"/accept",json=ACCEPT).status_code==404


def test_transfer_checks_factors_and_blocks_inherited_work(tmp_path):
    from base64 import b32decode
    from time import time
    from app.core.account_factor import code

    def enroll(client,password):
        path = "/v1/account/factor"
        setup = client.post(path+"/setup",json={"password":password}).raise_for_status().json()
        proof = code(b32decode(setup["secret"]),int(time())//30)
        result = client.post(path+"/enable",json={"password":password,"code":proof}).raise_for_status()
        return result.json()["recovery_codes"][0]

    config = Settings(SecretStr(""),tmp_path/"atlas.sqlite3",())
    with open_client(config) as owner, open_client(config) as recipient:
        claim(owner)
        uid = member_account(owner,recipient,"successor")
        owner_code = enroll(owner,OWNER["password"])
        recipient_code = enroll(recipient,PASSWORD)
        assert owner.post(PATH,json=OWNER).status_code==403
        owner.post(PATH,json={**OWNER,"code":owner_code}).raise_for_status()
        assert recipient.post(PATH+"/accept",json=ACCEPT).status_code==403
        with sqlite3.connect(config.database) as db:
            db.execute("INSERT INTO jobs(id,owner_id,spec,kind,run_at) VALUES('pending',?,'{}','agent',?)",
                       (uid,int(time())+3600))
        proof = {**ACCEPT,"code":recipient_code}
        assert recipient.post(PATH+"/accept",json=proof).status_code==409
        with sqlite3.connect(config.database) as db:
            db.execute("UPDATE jobs SET status='cancelled' WHERE id='pending'")
        recipient.post(PATH+"/accept",json=proof).raise_for_status()
