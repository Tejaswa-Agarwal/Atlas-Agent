"""Plain-text previews over an already authorized download."""
import asyncio
from urllib.parse import unquote

from fastapi import HTTPException
from starlette.concurrency import run_in_threadpool
from starlette.responses import StreamingResponse

from app.core import attachments, office_extract


async def preview(state, response, download):
    response.headers["Cache-Control"] = "no-store"
    name = unquote(download.headers["Content-Disposition"].split("''",1)[1])
    extension = office_extract.suffix(name)
    size = int(download.headers["Content-Length"])
    if size > 8 << 20 or extension not in {"pdf","docx","xlsx","pptx"}:
        raise HTTPException(422,"Choose a PDF or Office document up to 8 MiB")
    async with state.document_processing:
        with attachments.temporary_file(state.settings.database.parent) as file:
            if isinstance(download,StreamingResponse):
                async for chunk in download.body_iterator:
                    if file.tell()+len(chunk)>size:
                        raise HTTPException(409,"Document size changed")
                    await run_in_threadpool(file.write,chunk)
            else:
                await run_in_threadpool(file.write,download.body)
            if file.tell()!=size:
                raise HTTPException(409,"Document no longer available")
            task = asyncio.create_task(run_in_threadpool(office_extract.extract,file,extension,set(),16000))
            try:
                sections,partial = await asyncio.shield(task)
            except asyncio.CancelledError:
                await asyncio.gather(task,return_exceptions=True)
                raise
            except ValueError:
                raise HTTPException(422,"Text preview unavailable. Check the document and optional readers.") from None
    text = "\n\n".join(section.location[:160]+"\n"+section.text for section in sections)
    return {"text":text[:20000],"partial":partial or len(text)>20000}
