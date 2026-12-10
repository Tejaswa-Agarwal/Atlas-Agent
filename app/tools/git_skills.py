"""Read bounded skill packages from deployment-managed bare Git mirrors."""
import asyncio
from io import BytesIO
from pathlib import Path, PurePosixPath
import re
from zipfile import ZipFile

from starlette.concurrency import run_in_threadpool

from app.tools import skills

OID = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")
GIT = Path("/usr/bin/git")


def approved(spec):
    if not isinstance(spec,dict) or set(spec) - {"mirror","commit","path"}:
        raise ValueError("Configure an approved bare Git mirror and full commit ID.")
    mirror, commit, path = spec.get("mirror"), spec.get("commit"), spec.get("path","")
    if (not isinstance(mirror,str) or not Path(mirror).is_absolute()
            or not isinstance(commit,str) or not OID.fullmatch(commit)
            or not isinstance(path,str) or (path and (len(path)>200 or len(path.split("/"))>5
                or not all(skills.PART.fullmatch(part) for part in path.split("/"))))):
        raise ValueError("Configure an absolute mirror, full commit ID and optional safe package directory.")
    return mirror,commit,path


async def git(mirror, *arguments, limit):
    env = {"LANG":"C","PATH":"/usr/bin:/bin","GIT_CONFIG_NOSYSTEM":"1","GIT_CONFIG_GLOBAL":"/dev/null",
           "GIT_NO_REPLACE_OBJECTS":"1","GIT_NO_LAZY_FETCH":"1","GIT_TERMINAL_PROMPT":"0"}
    launch = asyncio.create_task(asyncio.create_subprocess_exec(
        str(GIT),"--git-dir="+mirror,"-c","protocol.allow=never","-c","core.hooksPath=/dev/null",
        *arguments,env=env,stdin=asyncio.subprocess.DEVNULL,stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,limit=limit+1,
    ))
    try:
        process = await asyncio.shield(launch)
    except asyncio.CancelledError:
        process = await launch
        if process.returncode is None:
            process.kill()
        await process.communicate()
        raise
    output = bytearray()
    try:
        while chunk := await process.stdout.read(min(8192,limit+1-len(output))):
            output.extend(chunk)
            if len(output)>limit:
                raise ValueError("The pinned Git package exceeds its size or entry limit.")
        if await process.wait():
            raise ValueError("The pinned Git object is unavailable. Check the approved mirror and commit.")
        return bytes(output)
    finally:
        if process.returncode is None:
            try:
                process.kill()
            except ProcessLookupError:
                pass
            await process.communicate()


async def load(spec):
    mirror,commit,path = approved(spec)
    if not GIT.is_file():
        raise ValueError("Install system Git to import skills from approved mirrors.")
    try:
        async with asyncio.timeout(8):
            if await git(mirror,"rev-parse","--is-bare-repository",limit=8) != b"true\n":
                raise ValueError("The approved mirror must be a bare Git repository.")
            if await git(mirror,"cat-file","-t",commit,limit=16) != b"commit\n":
                raise ValueError("Pin a full Git commit ID.")
            tree = f"{commit}:{path}" if path else f"{commit}^{{tree}}"
            if await git(mirror,"cat-file","-t",tree,limit=16) != b"tree\n":
                raise ValueError("Choose a directory inside the pinned commit.")
            listing = await git(mirror,"ls-tree","-rtz",tree,limit=8192)
            rows = listing.split(b"\0")[:-1]
            if len(rows)>skills.MAX_FILES:
                raise ValueError("This Git package has too many entries.")
            files = {}
            for row in rows:
                fields,name = row.split(b"\t",1)
                mode,kind,oid = fields.decode("ascii").split()
                name = name.decode("utf-8")
                if (len(name.split("/"))>4 or not all(skills.PART.fullmatch(part) for part in name.split("/"))
                        or not OID.fullmatch(oid)):
                    raise ValueError("The Git package contains an unsafe path.")
                if mode == "040000" and kind == "tree":
                    continue
                script = skills.package_script(name)
                if (kind != "blob" or mode not in ({"100644","100755"} if script else {"100644"})
                        or (not script and not skills.package_image(name) and PurePosixPath(name).suffix.lower() not in skills.SUPPORTED)):
                    raise ValueError("Use text references, PNG assets or supported scripts. Git links and submodules are unsupported.")
                files[name] = oid
            if "SKILL.md" not in files:
                raise ValueError("The pinned Git directory must contain a root SKILL.md.")
            archive = BytesIO()
            total = 0
            with ZipFile(archive,"w") as bundle:
                for name,oid in files.items():
                    blob = await git(mirror,"cat-file","blob",oid,limit=skills.FILE_LIMIT)
                    total += len(blob)
                    if total>skills.TOTAL_LIMIT:
                        raise ValueError("The pinned Git package exceeds the expanded text limit.")
                    bundle.writestr(name,blob)
            return await run_in_threadpool(skills.archive,archive.getvalue())
    except TimeoutError:
        raise ValueError("The approved Git mirror did not respond in time.") from None
    except (UnicodeError,OSError):
        raise ValueError("System Git could not read the approved mirror or package.") from None
