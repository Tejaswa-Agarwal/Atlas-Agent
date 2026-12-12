"""Plain-text previews over an already authorized download."""
import asyncio
from urllib.parse import unquote

from fastapi import HTTPException, Response
from starlette.concurrency import run_in_threadpool
from starlette.responses import StreamingResponse

from app.core import attachments, image_preview, office_extract


async def preview(state, response, download):
    response.headers["Cache-Control"] = "no-store"
    name = unquote(download.headers["Content-Disposition"].split("''",1)[1])
    extension = office_extract.suffix(name)
    size = int(download.headers["Content-Length"])
    if size > 8 << 20 or extension not in {"pdf","docx","xlsx","pptx","png","jpg","jpeg"}:
        raise HTTPException(422,"Choose an image, PDF or Office document up to 8 MiB")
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
            image = extension in {"png","jpg","jpeg"}
            file.seek(0)
            if image and not image_preview.available():
                raise HTTPException(503,"Install Pillow for image previews")
            operation = (image_preview.prepare,file,512*1024) if image else (office_extract.extract,file,extension,set(),16000)
            task = asyncio.create_task(run_in_threadpool(*operation))
            try:
                result = await asyncio.shield(task)
                if image:
                    return Response(result,media_type="image/jpeg",headers={"Cache-Control":"no-store","X-Content-Type-Options":"nosniff"})
                sections, partial = result
            except image_preview.ImagePreparationError:
                raise HTTPException(422,"Check the image type and 16 megapixel limit") from None
            except asyncio.CancelledError:
                await asyncio.gather(task,return_exceptions=True)
                raise
            except ValueError:
                raise HTTPException(422,"Text preview unavailable. Check the document and optional readers.") from None
    text = "\n\n".join(section.location[:160]+"\n"+section.text for section in sections)
    return {"text":text[:20000],"partial":partial or len(text)>20000}
