CREATE TABLE job_artifact_sources (
    job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
    name TEXT NOT NULL COLLATE NOCASE,
    content TEXT NOT NULL,
    PRIMARY KEY(job_id,name)
);

CREATE TRIGGER delete_linked_chat_task BEFORE DELETE ON chat_runs
WHEN EXISTS(SELECT 1 FROM jobs WHERE chat_run=OLD.id) BEGIN
    DELETE FROM job_tool_calls WHERE job_id IN (SELECT id FROM jobs WHERE chat_run=OLD.id);
    DELETE FROM job_drafts WHERE job_id IN (SELECT id FROM jobs WHERE chat_run=OLD.id);
    DELETE FROM job_document_exports WHERE job_id IN (SELECT id FROM jobs WHERE chat_run=OLD.id);
    DELETE FROM jobs WHERE chat_run=OLD.id;
END;
