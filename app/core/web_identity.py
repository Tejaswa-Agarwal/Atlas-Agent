import asyncio
from collections import defaultdict, deque
from hashlib import scrypt
import os
from pathlib import Path
from secrets import compare_digest, token_urlsafe, token_hex
import time

from cryptography.fernet import Fernet
from fastapi import HTTPException

from app.core import account_factor
from app.core.team import User, digest, row

COOKIE = "atlas_session"


def private_file(path: Path, generate, *, create=True):
    if create and not path.exists():
        temp = path.with_name("." + path.name + "." + token_hex(8))
        fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(fd, "wb") as out:
                out.write(generate())
                out.flush()
                os.fsync(out.fileno())
            try:
                os.link(temp, path)
            except FileExistsError:
                pass
        finally:
            temp.unlink(missing_ok=True)
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), "rb") as saved:
        if os.fstat(saved.fileno()).st_mode & 0o077:
            raise RuntimeError("Atlas secret file must have owner-only permissions")
        return saved.read().strip()


async def initialize(state):
    config = state.settings
    state.auth_attempts = defaultdict(deque)
    state.password_slots = asyncio.Semaphore(2)
    state.claim_path = Path(str(config.database) + ".claim")
    if config.token.get_secret_value():
        await state.db.execute("UPDATE installation SET state='legacy' WHERE state='unclaimed'")
    mode, = await row(state.db,"SELECT state FROM installation WHERE id=1")
    if mode == "legacy" and not config.token.get_secret_value():
        raise RuntimeError("Restore ATLAS_API_TOKEN for this existing installation")
    if mode == "unclaimed":
        private_file(state.claim_path,lambda:token_urlsafe(32).encode())
    else:
        state.claim_path.unlink(missing_ok=True)
    keyfile = Path(str(config.database) + ".key")
    existing = await row(state.db, """SELECT 1 FROM managed_providers WHERE encrypted_key IS NOT NULL
        UNION ALL SELECT 1 FROM discord_integration WHERE encrypted_token IS NOT NULL
        UNION ALL SELECT 1 FROM mcp_servers WHERE encrypted_credentials IS NOT NULL
        UNION ALL SELECT 1 FROM account_mail
        UNION ALL SELECT 1 FROM account_totp LIMIT 1""")
    state.vault = Fernet(private_file(keyfile,Fernet.generate_key,create=not existing))


def origin_check(request):
    url = request.url
    if url.scheme != "https" and url.hostname not in {"localhost","127.0.0.1","::1"}:
        raise HTTPException(403,"Use HTTPS or a loopback address")
    if request.headers.get("origin") != f"{url.scheme}://{url.netloc}":
        raise HTTPException(403,"Same-origin request required")


def csrf_value(raw):
    return digest("atlas/browser/csrf/" + raw)


async def cookie_user(request):
    raw = request.cookies.get(COOKIE,"")
    if raw:
        data = await row(request.app.state.db,"""SELECT u.id,u.role FROM web_sessions s JOIN users u ON u.id=s.user_id
            WHERE s.digest=? AND s.expires>? AND u.suspended_at IS NULL""",(digest(raw),int(time.time())))
        if data:
            if request.method not in {"GET","HEAD","OPTIONS"}:
                origin_check(request)
                if not compare_digest(request.headers.get("x-atlas-csrf","").encode(),csrf_value(raw).encode()):
                    raise HTTPException(403,"Invalid CSRF token")
            return User(*data)
    raise HTTPException(401,"Sign in required")


def session_digest(request):
    return digest(request.cookies.get(COOKIE,""))


async def require_current_session(db, request, user_id):
    if not await row(db, "SELECT 1 FROM web_sessions WHERE digest=? AND user_id=? AND expires>?",
                     (session_digest(request),user_id,int(time.time()))):
        raise HTTPException(401,"Sign in required")


def device_label(request):
    agent = request.headers.get("user-agent","")[:512].lower()
    platform = next((label for marker,label in (
        ("android","Android"),("iphone","iPhone"),("ipad","iPad"),
        ("windows","Windows"),("macintosh","macOS"),("linux","Linux"),
    ) if marker in agent),None)
    browser = next((label for marker,label in (
        ("edg/","Edge"),("firefox/","Firefox"),("chrome/","Chrome"),("safari/","Safari"),
    ) if marker in agent),"Browser")
    return f"{browser} on {platform}" if platform else browser


async def issue(request,response,user,*,remember=False,deployment=False,password_proof=None,bearer_proof=None,factor=""):
    raw = token_urlsafe(32)
    state = request.app.state
    now = int(time.time())
    lifetime = state.settings.remember_days*86400 if remember else state.settings.session_hours*3600
    async with state.team.change(user,"browser_sign_in",user.id,("owner","admin","member","viewer")) as db:
        if deployment and not await row(db,"SELECT 1 FROM installation WHERE token_retired=0"):
            raise HTTPException(401,"Invalid login")
        if password_proof and not await row(db, """SELECT 1 FROM web_accounts
            WHERE user_id=? AND login=? AND salt=? AND verifier=?""",(user.id,*password_proof)):
            raise HTTPException(401,"Invalid login")
        if bearer_proof and not await row(db,"SELECT 1 FROM users WHERE id=? AND token_hash=?",(user.id,bearer_proof)):
            raise HTTPException(401,"Invalid login")
        await account_factor.require(db,state.vault,user.id,factor)
        role, = await row(db,"SELECT role FROM users WHERE id=?",(user.id,))
        await db.execute("DELETE FROM web_sessions WHERE expires<=? OR digest=?",(now,session_digest(request)))
        await db.execute("""INSERT INTO web_sessions(digest,user_id,expires,public_id,issued_at,device)
            VALUES(?,?,?,?,?,?)""",(digest(raw),user.id,now+lifetime,token_hex(16),now,device_label(request)))
    response.set_cookie(COOKIE,raw,max_age=lifetime if remember else None,httponly=True,
                        secure=request.url.scheme=="https",samesite="strict",path="/")
    response.headers["Cache-Control"]="no-store"
    return {"id":user.id,"role":role,"csrf":csrf_value(raw),"version":request.app.version}


async def verifier(state,password,salt):
    async with state.password_slots:
        return await asyncio.to_thread(scrypt,password.encode(),salt=salt,n=2**15,r=8,p=1,maxmem=48*1024*1024,dklen=32)


def limit_login_attempts(request, *, purpose="login"):
    # Limit expensive password verifications before queueing them, including behind a proxy.
    attempts = request.app.state.auth_attempts[purpose]
    now = time.monotonic()
    while attempts and attempts[0][0] <= now - 60:
        attempts.popleft()
    host = request.client.host if request.client else "unknown"
    if len(attempts) >= 240 or sum(addr == host for _, addr in attempts) >= 30:
        raise HTTPException(429, "Too many account requests. Try again in a minute.", headers={"Retry-After":"60"})
    attempts.append((now,host))
