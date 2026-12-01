"""Run on a worker VPS using a private TLS endpoint or a loopback SSH tunnel."""
import asyncio
import logging
import os
from urllib.parse import urlsplit

import httpx
from dotenv import load_dotenv

logger = logging.getLogger("atlas.worker")


async def once(client):
    response = await client.post("/internal/worker/claim")
    response.raise_for_status()
    if response.status_code == 204:
        return False
    job = response.json()
    text = job["text"]
    counts = {"words":len(text.split()),"characters":len(text),"lines":len(text.splitlines())}
    response = await client.post(f"/internal/worker/{job['id']}/complete",json={"lease":job["lease"],"result":counts})
    if response.status_code != 409:
        response.raise_for_status()
    return True


async def main():
    load_dotenv()
    base = os.environ["ATLAS_CONTROLLER_URL"]
    url = urlsplit(base)
    if not url.hostname or url.username or url.query or url.fragment or not (
        url.scheme == "https" or url.scheme == "http" and url.hostname in {"127.0.0.1","::1","localhost"}
    ):
        raise ValueError("Use HTTPS or a loopback HTTP tunnel for ATLAS_CONTROLLER_URL")
    token = os.environ["ATLAS_WORKER_TOKEN"]
    async with httpx.AsyncClient(base_url=base,headers={"Authorization":"Bearer "+token},timeout=10) as client:
        delay = 1
        while True:
            try:
                busy = await once(client)
                delay = 1
                if not busy:
                    await asyncio.sleep(2)
            except httpx.HTTPError:
                logger.warning("Worker connection failed; retrying in %ss", delay)
                await asyncio.sleep(delay)
                delay = min(delay*2,30)


if __name__ == "__main__":
    asyncio.run(main())
