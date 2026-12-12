"""Disposable Linux capacity check. Run with the document dependencies installed."""
from pathlib import Path
import resource
import secrets
import sys
import tempfile
import time
from uuid import uuid4

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))


def main():
    # This is a per-process ceiling. It cannot model whole-machine memory pressure.
    limit = 512 << 20
    if resource.getrlimit(resource.RLIMIT_AS)[1] not in (-1,limit):
        raise RuntimeError("Use a fresh process with the default address space limit")
    resource.setrlimit(resource.RLIMIT_AS,(limit,limit))
    from fastapi.testclient import TestClient
    from pydantic import SecretStr
    from app.config import Settings
    from app.main import create_app
    from app.tools.rich_output import pdf

    token = secrets.token_urlsafe(32)
    with tempfile.TemporaryDirectory() as root:
        settings = Settings(SecretStr(token),Path(root)/"test.sqlite3",())
        with TestClient(create_app(settings),headers={"Authorization":"Bearer "+token}) as client:
            def upload(name, content):
                response = client.post("/v1/library",params={"name":name},content=content)
                return response.raise_for_status().json()["id"]

            def queue(action, files, name=None):
                data = dict(confirm=True,request_id=uuid4().hex,action=action,files=files,name=name)
                return client.post("/v1/library-jobs",json=data).raise_for_status().json()["id"]

            files = [upload(f"data-{index}.txt",b"x"*(4<<20)) for index in range(6)]
            document = upload("report.pdf",pdf("",pages=[f"Page {n}" for n in range(100)]))
            start = time.monotonic()
            pending = {queue("zip",files,"selected.zip"), queue("pdf",[document],"copy.pdf"),queue("copy",files)}
            reads = []
            while pending:
                if time.monotonic()-start>60:
                    raise TimeoutError("File workload exceeded one minute")
                current = time.monotonic()
                client.get("/v1/library").raise_for_status()
                reads.append(time.monotonic()-current)
                for jid in list(pending):
                    job = client.get("/v1/jobs/"+jid).raise_for_status().json()
                    if job["status"]=="succeeded":
                        pending.remove(jid)
                    elif job["status"] not in ("queued","running"):
                        raise RuntimeError("Unexpected file job failure")
                time.sleep(.05)
            saved = client.get("/v1/library").raise_for_status().json()
            if len(saved)!=15:
                raise RuntimeError("Expected exactly 15 saved files")
            archive, = (file for file in saved if file["name"]=="selected.zip")
            if archive["size"]<24<<20:
                raise RuntimeError("Incomplete archive")
            print(f"Elapsed {time.monotonic()-start:.2f}s, {len(reads)} reads, slowest {max(reads):.3f}s")
    print("Controller and TestClient peak RSS (KiB)",resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    print("Largest child peak RSS (KiB)",resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)


if __name__=="__main__":
    main()
