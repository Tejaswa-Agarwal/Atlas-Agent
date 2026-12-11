from urllib.parse import parse_qs, urlsplit
import sqlite3

from app.config import Settings
from app.core import account_mail
from pydantic import SecretStr

from test_account import PASSWORD, NEW_PASSWORD, claim, login
from test_browser_access import open_client


def proof(message, key):
    return parse_qs(urlsplit(message.splitlines()[-1]).fragment)[key][0]


def test_encrypted_relay_verified_email_and_generic_recovery(tmp_path,monkeypatch):
    captures=[]
    relay_password="disposable mail app password"
    verified_email="member@example.test"

    def send(relay,secret,recipient,title,message):
        assert relay[0]=="smtp.gmail.com" and secret==relay_password
        captures.append((recipient,title,message))

    monkeypatch.setattr(account_mail,"send",send)
    config=Settings(SecretStr(""),tmp_path/"atlas.sqlite3",())
    with open_client(config) as owner, open_client(config) as member:
        claim(owner)
        invite=owner.post("/v1/browser/invitations",json={"name":"Member","confirm":True}).raise_for_status().json()
        member.post("/v1/browser/accept",json={"login":"mail-member","password":PASSWORD,"code":invite["code"]}).raise_for_status()
        login(member,"mail-member",PASSWORD).raise_for_status()
        endpoint="/v1/admin/account-mail"
        relay={"host":"smtp.gmail.com","mode":"tls","sender":"atlas@example.test","username":"atlas@example.test",
               "password":relay_password,"public_origin":"https://atlas.test","confirm":True}
        assert member.put(endpoint,json=relay).status_code==403
        assert owner.put(endpoint,json={**relay,"host":"elsewhere.test"}).status_code==422
        owner.put(endpoint,json=relay).raise_for_status()
        assert relay_password not in owner.get(endpoint).text
        assert owner.put(endpoint,json={**relay,"password":"","username":"different"}).status_code==422
        owner.post(endpoint+"/test",json={"recipient":"owner@example.test","confirm":True}).raise_for_status()
        assert len(captures)==1
        path="/v1/browser/forgot-password"
        assert member.post(path,json={"email":verified_email}).json()=={"accepted":True}
        assert member.post(path,json={"email":"unknown@example.test"}).json()=={"accepted":True}
        assert len(captures)==1
        member.put("/v1/account/email",json={"email":verified_email,"password":PASSWORD}).raise_for_status()
        assert member.get("/v1/account/email").json()=={"email":None,"pending":verified_email,"available":True}
        verify=proof(captures[-1][2],"verify")
        member.post("/v1/browser/verify-email",json={"code":verify}).raise_for_status()
        assert member.post("/v1/browser/verify-email",json={"code":verify}).status_code==400
        assert member.get("/v1/account/email").json()["email"]==verified_email
        assert member.post(path,json={"email":verified_email}).json()=={"accepted":True}
        reset=proof(captures[-1][2],"reset")
        sent=len(captures)
        assert member.post(path,json={"email":verified_email}).json()=={"accepted":True}
        assert len(captures)==sent
        member.post("/v1/browser/reset",json={"code":reset,"password":NEW_PASSWORD}).raise_for_status()
        assert member.get("/v1/me").status_code==401
        login(member,"mail-member",NEW_PASSWORD).raise_for_status()

    with sqlite3.connect(config.database) as db:
        added="\n".join(db.iterdump())
        assert all(secret not in added for secret in (relay_password,verify,reset))


def test_public_registration_default_policy_limit_and_single_use(tmp_path,monkeypatch):
    messages=[]
    monkeypatch.setattr(account_mail,"send",lambda relay,secret,address,title,message:messages.append((address,message)))
    configuration=Settings(SecretStr(""),tmp_path/"atlas.sqlite3",())
    accepted={"confirm":True}
    with open_client(configuration) as owner, open_client(configuration) as guest:
        claim(owner)
        request="/v1/browser/register-request"
        policy="/v1/admin/registration"
        first={"email":"first@example.test"}
        second={"email":"second@example.test"}
        assert not guest.get("/v1/browser/state").json().get("registration")
        assert guest.post(request,json=first).status_code==202 and not messages
        rule={**accepted,"enabled":True,"account_limit":2}
        assert owner.put(policy,json=rule).status_code==409
        assert guest.put(policy,json=rule).status_code==401
        owner.put("/v1/admin/account-mail",json={**accepted,"host":"smtp.gmail.com","mode":"tls",
            "sender":"atlas@example.test","username":"atlas@example.test","password":"fixture mail password",
            "public_origin":"https://atlas.test"}).raise_for_status()
        owner.put(policy,json=rule).raise_for_status()
        assert guest.get("/v1/browser/state").json()["registration"]
        for item in (first,first,second):
            assert guest.post(request,json=item).json()=={"accepted":True}
        assert [email for email,_ in messages]==[first["email"],second["email"]]
        code=proof(messages[0][1],"register")
        enroll="/v1/browser/register"
        payload={"code":code,"name":"Registered","login":"registered","password":PASSWORD}
        guest.post(enroll,json=payload).raise_for_status()
        assert guest.get("/v1/account/email").json()["email"]==first["email"]
        assert guest.post(enroll,json=payload).status_code==400
        assert guest.post(enroll,json={**payload,"code":proof(messages[1][1],"register"),"login":"second"}).status_code==400
        assert guest.get("/v1/admin/registration").status_code==403
        owner.put(policy,json={**rule,"enabled":False}).raise_for_status()
        assert not owner.get(policy).json()["enabled"]
        invite=owner.post("/v1/browser/invitations",json={**accepted,"name":"Email invite","email":"invite@example.test"}).raise_for_status().json()
        assert proof(messages[-1][1],"invite")==invite["code"]
