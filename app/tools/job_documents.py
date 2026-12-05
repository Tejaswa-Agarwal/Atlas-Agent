"""Durable document source shared by deterministic PDF and Word exports."""
import json
import re
from typing import Literal

from pydantic import Field
from starlette.concurrency import run_in_threadpool

from app.core.team import row
from app.tools import artifacts, rich_output
from app.tools.artifact_batch import StorageLimit
from app.tools.registry import NoArguments, Tool, ToolFailure

INVALID = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")


class Section(NoArguments):
    number: int = Field(ge=1, le=32)
    text: str = Field(min_length=1, max_length=4500)


class Export(NoArguments):
    title: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9 _-]{0,63}$")
    formats: list[Literal["pdf", "docx"]] = Field(min_length=1, max_length=2)


def tools(state, job, actor, permit):
    jid = job["id"]

    async def validate(db):
        await permit(db)
        live = await row(db, "SELECT status,lease FROM jobs WHERE id=?", (jid,))
        if live != ("running", job["lease"]):
            raise ToolFailure("The task stopped before the draft could be saved")

    async def append(section):
        if not section.text.strip() or INVALID.search(section.text):
            raise ToolFailure("Use nonempty plain text")
        async with state.team.change(actor, "save_task_document_section", jid, ("owner", "admin", "member")) as db:
            await validate(db)
            current = await row(db, "SELECT content FROM job_drafts WHERE job_id=? AND position=?", (jid,section.number))
            if current:
                if current[0] != section.text:
                    raise ToolFailure("That section already contains different text")
                return f"Section {section.number} was already saved"
            count, = await row(db, "SELECT count(*) FROM job_drafts WHERE job_id=?", (jid,))
            if section.number != count + 1 or await row(db, "SELECT 1 FROM job_document_exports WHERE job_id=?", (jid,)):
                raise ToolFailure(f"Append in order. The next section is {count+1} until the document is finalized")
            await db.execute("INSERT INTO job_drafts VALUES(?,?,?)", (jid,section.number,section.text))
            await db.execute("UPDATE jobs SET progress=? WHERE id=?", (f"Saved document section {section.number}",jid))
        return f"Saved section {section.number}. Append the next section or finalize the document"

    async def export(config):
        formats = sorted(set(config.formats))
        async with state.team.change(actor, "prepare_task_document_exports", jid, ("owner", "admin", "member")) as db:
            await validate(db)
            if not await row(db, "SELECT 1 FROM job_drafts WHERE job_id=?", (jid,)):
                raise ToolFailure("Save at least one document section")
            values = (config.title, json.dumps(formats))
            previous = await row(db, "SELECT title,formats FROM job_document_exports WHERE job_id=?", (jid,))
            if previous and previous != values:
                raise ToolFailure("The document is already marked for export with different options")
            await db.execute("INSERT OR IGNORE INTO job_document_exports VALUES(?,?,?)", (jid,*values))
        return "Marked the saved sections for export when the task completes. Reply briefly when finished"

    return {tool.name: tool for tool in (
        Tool("save_document_section", "Save one original section of a long document, ordered from number 1. "
             "Generate it in several steps, then export both formats from the same source. One section begins a new page.",
             Section, "files.propose", append),
        Tool("export_task_document", "Finalize the saved sections and prepare PDF and/or DOCX downloads for this chat. "
             "Use only after all requested pages have been saved.", Export, "files.propose", export),
    )}


async def stage(db, job_id, batch):
    selected = await row(db, "SELECT title,formats FROM job_document_exports WHERE job_id=?", (job_id,))
    async with db.execute("SELECT content FROM job_drafts WHERE job_id=? ORDER BY position", (job_id,)) as cursor:
        pages = [content for content, in await cursor.fetchall()]
    if not pages:
        return False
    if not selected:
        return True

    title, formats = selected
    for format in json.loads(formats):
        name = f"{title}.{format}"
        render = rich_output.pdf if format == "pdf" else artifacts.word_document
        result = await run_in_threadpool(render, "", pages=pages)
        if batch.total() + len(result) > batch.limit:
            raise StorageLimit
        item = batch.add(name)
        await run_in_threadpool(item.file.write, result)
        item.size = len(result)
        item.complete = True
    return False
