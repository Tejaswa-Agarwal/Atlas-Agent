"""RFC 6238 TOTP and transaction-bound one-time recovery codes."""
from hashlib import sha1
from hmac import digest as hmac_digest, compare_digest
import re
from time import time

from fastapi import HTTPException

from app.core.team import digest, row


def code(secret, step):
    token = hmac_digest(secret, step.to_bytes(8,"big"),sha1)
    offset = token[-1] & 15
    value = (int.from_bytes(token[offset:offset+4],"big") & 0x7fffffff) % 1_000_000
    return f"{value:06d}"


def matching_step(secret, supplied, last=-1):
    if not re.fullmatch(r"[0-9]{6}",supplied):
        return None
    now = int(time())//30
    for step in (now,now-1,now+1):
        if step>last and compare_digest(code(secret,step),supplied):
            return step
    return None


async def require(db,vault,uid,supplied,*,enrolled=False):
    current = await row(db,"SELECT encrypted_secret,last_step FROM account_totp WHERE user_id=? AND enabled=1",(uid,))
    if not current:
        if enrolled:
            raise HTTPException(409,"Two-factor authentication is not enabled")
        return
    if not supplied:
        raise HTTPException(403,"Two-factor code required")
    step = matching_step(vault.decrypt(current[0]),supplied,current[1])
    if step is not None:
        await db.execute("UPDATE account_totp SET last_step=? WHERE user_id=?",(step,uid))
        return
    if re.fullmatch(r"[0-9a-fA-F]{18}",supplied):
        cursor=await db.execute("DELETE FROM account_recovery_codes WHERE user_id=? AND digest=?",
                               (uid,digest("atlas/recovery-code/"+supplied.lower())))
        if cursor.rowcount==1:
            return
    raise HTTPException(403,"Two-factor code invalid or already used")
