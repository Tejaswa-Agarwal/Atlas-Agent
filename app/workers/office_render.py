"""Opt-in local conversion with a fresh, network-free mount namespace."""
import asyncio
import os
import re
from pathlib import Path
from zipfile import ZipFile, BadZipFile
from xml.etree.ElementTree import ParseError

from fastapi import HTTPException
from starlette.concurrency import run_in_threadpool

from app.core import attachments, office_extract
from app.tools.library_zip import transfer


def preflight(source, ext):
    main = {"docx":"word/document.xml","xlsx":"xl/workbook.xml","pptx":"ppt/presentation.xml"}
    try:
        office_extract.check_directory(source)
        with ZipFile(source) as archive:
            entries = office_extract.validated_entries(archive)
            if main[ext] not in entries:
                raise ValueError
            for name, info in entries.items():
                if re.fullmatch(r"(ppt|xl|word)/printerSettings/printerSettings[0-9]+[.]bin",name):
                    continue
                if name.lower().endswith((".bin",".vba",".exe")) or "embeddings/" in name.lower():
                    raise ValueError
                if name.endswith((".xml",".rels")):
                    root = office_extract.xml(archive, info)
                    if name=="[Content_Types].xml" and any(
                        any(key in part.get("ContentType","").lower() for key in ("macroenabled","vba","activex"))
                        for part in root
                    ):
                        raise ValueError
                    if name.endswith(".rels") and any(
                        rel.get("TargetMode","").lower()=="external" for rel in root
                    ):
                        raise ValueError
    except (BadZipFile, ParseError, ValueError, NotImplementedError, EOFError) as exc:
        raise HTTPException(422,"Choose a valid Office package without macros, embedded objects or external links") from exc
    source.seek(0)


def command(root, fd, ext, slide, limit):
    # All arguments to the fixed shell program are positional and validated.
    script = """
    /opt/office/program/soffice.bin -env:UserInstallation=file:///tmp/profile --headless --norestore \
      --convert-to pdf "input.$1" >/dev/null || exit 1
    if [ "$2" -gt 0 ]; then
      exec /bin/pdftoppm -png -singlefile -scale-to 1400 -f "$2" -l "$2" input.pdf
    fi
    exec /bin/cat input.pdf
    """
    args = ["/usr/bin/prlimit","--as=805306368","--cpu=10","--nofile=128",
            f"--fsize={limit}","--core=0","--","/usr/bin/bwrap","--unshare-all","--die-with-parent",
            "--cap-drop","ALL","--ro-bind","/usr/lib","/usr/lib","--ro-bind-try","/usr/lib64","/usr/lib64",
            "--symlink","usr/lib","/lib","--symlink","usr/lib64","/lib64","--ro-bind",str(root),"/opt/office",
            "--ro-bind","/usr/share/fonts","/usr/share/fonts","--ro-bind","/etc/fonts","/etc/fonts"]
    for binary in ["prlimit","dash","cat"] + (["pdftoppm"] if slide else []):
        args.extend(["--ro-bind","/usr/bin/"+binary,"/bin/"+("sh" if binary=="dash" else binary)])
    return args + ["--dev","/dev","--proc","/proc","--size","67108864","--tmpfs","/tmp",
                   "--chdir","/tmp","--ro-bind-data",str(fd),"/tmp/input."+ext,"--clearenv",
                   "--setenv","SAL_DISABLE_OPENCL","1","--setenv","MAX_CONCURRENCY","1",
                   "--setenv","MALLOC_ARENA_MAX","2","--setenv","HOME","/tmp","--setenv","PATH","/bin",
                   "--setenv","SAL_USE_VCLPLUGIN","svp","--setenv","OMP_THREAD_LIMIT","1",
                   "--","/bin/prlimit","--nproc=32","--","/bin/sh","-c",script,"render",ext,str(slide)]


async def render(queue, data, sources, stack, emit):
    settings = queue.state.settings
    root = Path(settings.office_root)
    if not root.is_absolute() or not (root/"program/soffice.bin").is_file():
        raise HTTPException(503,"Configure ATLAS_OFFICE_ROOT, Bubblewrap, util-linux and Poppler for rendering")
    slide = data.slide if data.action=="slide" else 0
    ext = office_extract.suffix(sources[0][1])
    if len(sources)!=1 or ext not in {"docx","pptx","xlsx"} or (slide and ext!="pptx"):
        raise HTTPException(422,"Choose one supported Office document")
    limit = min(24 << 20,settings.attachment_limit_bytes)
    if sources[0][2]>limit or not data.name or not data.name.lower().endswith(".png" if slide else ".pdf"):
        raise HTTPException(422,"Check the output extension and 24 MiB file limit")
    attachments.upload_format(data.name)
    source, output = [stack.enter_context(attachments.temporary_file(queue.state.team.path.parent)) for _ in range(2)]
    await transfer(queue.db,sources[0][0],sources[0][2],source)
    await run_in_threadpool(preflight,source,ext)
    fd = source.fileno()
    try:
        child = await asyncio.create_subprocess_exec(*command(root,fd,ext,slide,limit),pass_fds=(fd,),
            stdin=asyncio.subprocess.DEVNULL,stdout=output,stderr=asyncio.subprocess.DEVNULL,env={})
        try:
            status = await asyncio.wait_for(child.wait(),18)
        finally:
            if child.returncode is None:
                child.kill()
                await child.wait()
    except (OSError,asyncio.TimeoutError) as exc:
        raise HTTPException(503,"Check the rendering worker installation and execution deadline") from exc
    size = os.fstat(output.fileno()).st_size
    output.seek(0)
    if status or size>limit or not output.read(8).startswith(b"\x89PNG\r\n\x1a\n" if slide else b"%PDF-"):
        raise HTTPException(422,"Rendering failed. Check slide number, namespace support, fonts and size limits")
    await emit(data.name,output,size)
