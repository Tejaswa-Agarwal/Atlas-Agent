import asyncio
import json
import platform
import sys
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

import httpx
from pydantic import Field

from app.tools.registry import NoArguments


class Repository(NoArguments):
    owner: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9-]{0,38}$")
    repo: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")


class Search(NoArguments):
    query: str = Field(min_length=1, max_length=256)


class Diagnostic(NoArguments):
    operation: Literal["architecture", "uptime"]


async def get_json(client, url, params=None):
    async with client.stream("GET", url, params=params, headers={"Accept":"application/json"}) as response:
        response.raise_for_status()
        buf = bytearray()
        async for chunk in response.aiter_bytes(chunk_size=16384):
            buf.extend(chunk)
            if len(buf) > 512 * 1024:
                raise ValueError("Response too large")
    return json.loads(buf)


async def repository(client, args):
    obj = await get_json(client, f"https://api.github.com/repos/{args.owner}/{args.repo}")
    return json.dumps({key: obj[key] for key in ("full_name", "description", "html_url", "default_branch",
                                                   "open_issues_count", "archived")}, ensure_ascii=False)


async def search(client, endpoint, args):
    obj = await get_json(client, endpoint, {"q": args.query, "format": "json", "categories": "general"})
    hits = obj["results"]
    if not isinstance(hits, list) or any(not isinstance(hit, dict) for hit in hits):
        raise ValueError("Invalid search results")
    results = []
    for hit in hits:
        url = hit.get("url", "")
        if urlsplit(url).scheme in {"https", "http"}:
            results.append({"title": str(hit.get("title", ""))[:200], "url": url[:1024],
                            "snippet": str(hit.get("content", ""))[:400]})
        if len(results) == 5:
            break
    return json.dumps(results, ensure_ascii=False)


async def system_info(args):
    return json.dumps({"os": platform.system(), "architecture": platform.machine(),
                       "python": platform.python_version()})


async def diagnostic(args):
    proc = await asyncio.create_subprocess_exec(
        sys.executable, "-I", "-S", str(Path(__file__).with_name("diagnostic_process.py")), args.operation,
        cwd="/", env={}, stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL, close_fds=True)
    try:
        stdout, _ = await proc.communicate()
    finally:
        if proc.returncode is None:
            proc.kill()
            await proc.wait()
    if proc.returncode:
        raise RuntimeError("Isolated diagnostic unavailable")
    return stdout.decode("ascii")
