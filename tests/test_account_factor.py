from base64 import b32decode
import sqlite3

from pydantic import SecretStr

from app.config import Settings
from app.core import account_factor
from test_account import claim
from test_browser_access import open_client

ORIGINAL="correct horse battery"


def test_totp_rfc6238_reference_value():
    assert account_factor.code(b"12345678901234567890",1)=="287082"


def test_totp_requires_factor_after_password_rotation_and_consumes_codes(tmp_path,monkeypatch):
    step=59_000
    monkeypatch.setattr(account_factor,"time",lambda:step*30)
    configuration=Settings(SecretStr(""),tmp_path/"atlas.sqlite3",())
    with open_client(configuration) as c,open_client(configuration) as guest:
        claim(c)
        path="/v1/account/factor"
        assert c.post(path+"/setup",json={"password":"incorrect"}).status_code==403
        result=c.post(path+"/setup",json={"password":ORIGINAL}).raise_for_status().json()
        secret=b32decode(result["secret"])
        supplied=account_factor.code(secret,step)
        assert c.post(path+"/enable",json={"password":ORIGINAL,"code":"invalid"}).status_code==403
        backup=c.post(path+"/enable",json={"password":ORIGINAL,"code":supplied}).raise_for_status().json()["recovery_codes"]
        assert len(set(backup))==8
        data={"login":"owner-login","password":ORIGINAL}
        signin="/v1/browser/login"
        assert guest.post(signin,json=data).json()["detail"]=="Two-factor code required"
        assert guest.post(signin,json={**data,"factor":supplied}).status_code==403
        step+=1
        code=account_factor.code(secret,step)
        assert guest.post(signin,json={**data,"factor":code}).is_success
        assert guest.post(signin,json={**data,"factor":code}).status_code==403
        assert guest.post(signin,json={**data,"factor":backup[0]}).is_success
        assert guest.post(signin,json={**data,"factor":backup[0]}).status_code==403
        c.put("/v1/account/password",json={"current":ORIGINAL,"password":"new fixture password"}).raise_for_status()
        assert guest.post(signin,json={**data,"password":"new fixture password"}).json()["detail"]=="Two-factor code required"
        assert guest.post(signin,json={**data,"password":"new fixture password","factor":backup[1]}).is_success
    with sqlite3.connect(configuration.database) as db:
        dump="\n".join(db.iterdump())
        assert all(private not in dump for private in (result["secret"],*backup))


def test_recovery_rate_limit_does_not_block_sign_in(tmp_path):
    configuration=Settings(SecretStr(""),tmp_path/"atlas.sqlite3",())
    with open_client(configuration) as c:
        claim(c)
        endpoint="/v1/browser/forgot-password"
        for _ in range(30):
            assert c.post(endpoint,json={"email":"missing@example.test"}).status_code==202
        assert c.post(endpoint,json={"email":"missing@example.test"}).status_code==429
        assert c.post("/v1/browser/login",json={"login":"owner-login","password":ORIGINAL}).status_code==200
