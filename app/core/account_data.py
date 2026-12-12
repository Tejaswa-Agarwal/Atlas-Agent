"""Prepare scoped personal archives and remove private workspace files."""
import asyncio
from hashlib import sha256
import json
import os
import re
import shutil
from time import time
from zipfile import ZipFile

from fastapi import HTTPException

from app.tools import workspace

EXPORT_LIMIT = 128 * 1024 * 1024
EXPORT_ENTRIES = 2048
EXPORT_QUERIES = {
    "folders": "SELECT id,name FROM library_folders WHERE author=? AND project_id IS NULL",
    "library": "SELECT id,name,size,created_at,folder_id,modified_at FROM library_files WHERE author=? AND project_id IS NULL",
    "profile": "SELECT u.name,a.login,e.email FROM users u LEFT JOIN web_accounts a ON a.user_id=u.id LEFT JOIN account_emails e ON e.user_id=u.id WHERE u.id=?",
    "conversations": "SELECT id,name,archived,agent_id FROM conversations WHERE creator=? AND project_id IS NULL",
    "messages": "SELECT id,prompt,reply,created_at,conversation_id FROM session_turns WHERE author=? AND project_id IS NULL",
    "memories": "SELECT id,kind,content,created_at FROM memories WHERE owner_id=? AND scope='personal'",
    "agent-memories": "SELECT agent_id,kind,content,updated_at FROM agent_memories WHERE user_id=?",
    "jobs": "SELECT id,spec,kind,status,result,finished_at FROM jobs WHERE owner_id=? AND project_id IS NULL",
    "files": """SELECT f.id,f.name,f.conversation_id FROM chat_files f JOIN conversations c ON c.id=f.conversation_id
        WHERE c.creator=? AND c.project_id IS NULL""",
    "artifacts": """SELECT f.id,f.name,f.run_id FROM chat_artifacts f JOIN chat_runs r ON r.id=f.run_id
        WHERE r.author=? AND r.project_id IS NULL""",
}


async def export_archive(db, database, uid, file, authorize):
    from app.core.team import row

    bytes_written=0
    entries=0
    with ZipFile(file,"w") as zipfile:
        def entry(name):
            nonlocal entries
            entries+=1
            if entries>EXPORT_ENTRIES:
                raise HTTPException(413,"The personal archive exceeds the file-count limit.")
            return zipfile.open(name,"w")

        def write(output, content):
            nonlocal bytes_written
            bytes_written+=len(content)
            if bytes_written>EXPORT_LIMIT:
                raise HTTPException(413,"The personal archive exceeds the size limit.")
            output.write(content)

        for name,query in EXPORT_QUERIES.items():
            await authorize()
            with entry(name+".jsonl") as output:
                async with db.execute(query,(uid,)) as cursor:
                    columns=[item[0] for item in cursor.description]
                    async for values in cursor:
                        write(output,(json.dumps(dict(zip(columns,values)),ensure_ascii=False)+"\n").encode())

        for name,table,parts,parent,fence in (
            ("library","library_files","library_parts","file_id","WHERE f.author=? AND f.project_id IS NULL"),
            ("attachments","chat_files","chat_file_parts","file_id",
             "JOIN conversations c ON c.id=f.conversation_id WHERE c.creator=? AND c.project_id IS NULL"),
            ("artifacts","chat_artifacts","chat_artifact_parts","artifact_id",
             "JOIN chat_runs r ON r.id=f.run_id WHERE r.author=? AND r.project_id IS NULL"),
        ):
            legacy_length = "0" if table=="library_files" else "length(f.content)"
            async with db.execute(f"SELECT f.id,f.size,{legacy_length} FROM {table} f {fence}",(uid,)) as files:
                async for fid,size,legacy_size in files:
                    await authorize()
                    with entry(f"{name}/{fid}") as output:
                        if size is None:
                            for offset in range(0,legacy_size,262144):
                                await authorize()
                                record=await row(db,f"SELECT substr(content,?,?) FROM {table} WHERE id=?",
                                                 (offset+1,262144,fid))
                                if record is None:
                                    raise HTTPException(409,"A file changed while the archive was being prepared.")
                                write(output,record[0])
                        else:
                            read=0
                            async with db.execute(f"SELECT content FROM {parts} WHERE {parent}=? ORDER BY part",(fid,)) as cursor:
                                async for chunk, in cursor:
                                    await authorize()
                                    read+=len(chunk)
                                    write(output,chunk)
                            if read!=size:
                                raise HTTPException(409,"A file changed while the archive was being prepared.")

        await authorize()
        with workspace.directory(database,uid,None) as fd:
            with os.scandir(fd) as items:
                for item in items:
                    if re.fullmatch(workspace.NAME,item.name) and item.is_file(follow_symlinks=False):
                        await authorize()
                        try:
                            content=workspace.read_text(fd,item.name)
                        except (OSError,ValueError):
                            raise HTTPException(409,"A workspace file could not be included in the archive.") from None
                        with entry("workspace/"+item.name) as output:
                            write(output,content.encode())

        avatar=await row(db,"SELECT image FROM account_avatars WHERE user_id=?",(uid,))
        if avatar:
            with entry("avatar.png") as output:
                write(output,avatar[0])



def erase_workspace(database, uid):
    if not re.fullmatch(r"[A-Za-z0-9-]+",uid):
        raise ValueError("Invalid private workspace owner")
    flags=os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd=os.open(database.parent,flags)
    try:
        for directory in ("workspaces",sha256(os.fsencode(database.name)).hexdigest()[:32]):
            child=os.open(directory,flags,dir_fd=fd)
            os.close(fd)
            fd=child
        # CPython on Linux uses descriptor-relative, symlink-resistant removal.
        if not shutil.rmtree.avoids_symlink_attacks:
            raise OSError("Safe directory removal is unavailable")
        shutil.rmtree("user-"+uid,dir_fd=fd)
    except FileNotFoundError:
        return
    finally:
        os.close(fd)


async def retire_access(db, uid, now):
    await db.execute("UPDATE users SET suspended_at=coalesce(suspended_at,?),token_hash=NULL,discord_id=NULL WHERE id=?",(now,uid))
    for table,key in (("web_sessions","user_id"),("invitations","user_id"),
                      ("discord_link_challenges","user_id"),("account_recovery","user_id"),
                      ("account_email_challenges","user_id"),("reusable_tool_reviews","owner_id")):
        await db.execute(f"DELETE FROM {table} WHERE {key}=?",(uid,))
    await db.execute("UPDATE job_schedules SET enabled=0 WHERE owner_id=?",(uid,))
    await db.execute("""UPDATE jobs SET status='cancelled',progress='Cancelled',finished_at=?,lease=NULL
        WHERE owner_id=? AND status IN ('queued','running','waiting_approval')""",(now,uid))
    await db.execute("UPDATE write_proposals SET status='declined' WHERE owner_id=? AND status='pending'",(uid,))
    async with db.execute("UPDATE chat_runs SET status='cancelled' WHERE author=? AND status='running' RETURNING id",(uid,)) as cursor:
        return [rid async for rid, in cursor]


def stop_runs(state, run_ids):
    for rid in run_ids:
        if task:=state.run_tasks.get(rid):
            task.cancel()


async def delete_private(db, uid):
    from app.core.team import row

    if not await row(db,"SELECT 1 FROM users WHERE id=? AND role!='owner'",(uid,)):
        raise HTTPException(403,"The installation owner is protected.")
    if await row(db,"SELECT 1 FROM account_deletions WHERE user_id=?",(uid,)):
        raise HTTPException(409,"This account was already deleted.")
    now=int(time())
    await db.execute("PRAGMA secure_delete=ON")
    stopped=await retire_access(db,uid,now)
    await db.execute("INSERT INTO account_deletions(user_id,requested_at) VALUES(?,?)",(uid,now))
    await db.execute("UPDATE users SET name='Deleted account' WHERE id=?",(uid,))
    await db.execute("DELETE FROM library_files WHERE author=? AND project_id IS NULL",(uid,))
    await db.execute("DELETE FROM library_folders WHERE author=? AND project_id IS NULL",(uid,))
    await db.execute("DELETE FROM library_operations WHERE actor=?",(uid,))
    await db.execute("DELETE FROM chat_runs WHERE author=? AND project_id IS NULL",(uid,))
    await db.execute("DELETE FROM conversations WHERE creator=? AND project_id IS NULL",(uid,))
    await db.execute("DELETE FROM session_turns WHERE author=? AND project_id IS NULL",(uid,))
    await db.execute("DELETE FROM memories WHERE owner_id=? AND scope='personal'",(uid,))
    for table in ("job_tool_calls","job_drafts","job_document_exports"):
        await db.execute(f"DELETE FROM {table} WHERE job_id IN (SELECT id FROM jobs WHERE owner_id=? AND project_id IS NULL)",(uid,))
    await db.execute("DELETE FROM jobs WHERE owner_id=? AND project_id IS NULL",(uid,))
    await db.execute("DELETE FROM job_schedules WHERE owner_id=? AND project_id IS NULL",(uid,))
    await db.execute("""UPDATE jobs SET waiting_for=NULL WHERE waiting_for IN
        (SELECT id FROM write_proposals WHERE owner_id=? AND project_id IS NULL)""",(uid,))
    await db.execute("DELETE FROM write_proposals WHERE owner_id=? AND project_id IS NULL",(uid,))
    for table in ("project_members","web_accounts","account_emails","account_totp","account_recovery_codes",
                  "account_avatars","agent_access","agent_memories","memory_pending","memory_preferences",
                  "tool_restrictions","execution_limits","agent_settings"):
        await db.execute(f"DELETE FROM {table} WHERE user_id=?",(uid,))
    for table in ("mcp_grants","skill_grants","custom_http_grants","executable_grants"):
        await db.execute(f"DELETE FROM {table} WHERE scope='personal' AND subject=?",(uid,))
    return stopped


async def erase_pending(state):
    if state.account_cleanup_slot.locked():
        return
    async with state.account_cleanup_slot:
        async with state.db.execute("""SELECT user_id FROM account_deletions WHERE completed_at IS NULL
            ORDER BY requested_at,user_id LIMIT 16""") as cursor:
            pending=await cursor.fetchall()
        for uid, in pending:
            try:
                await asyncio.to_thread(erase_workspace,state.settings.database,uid)
            except (OSError,ValueError):
                continue
            await state.db.execute("UPDATE account_deletions SET completed_at=? WHERE user_id=?",(int(time()),uid))
