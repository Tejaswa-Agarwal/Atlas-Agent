CREATE TABLE controller_execution_limits (
    id INTEGER PRIMARY KEY CHECK(id=1),
    policy TEXT NOT NULL CHECK(json_valid(policy))
);

ALTER TABLE jobs ADD COLUMN chat_run TEXT REFERENCES chat_runs(id) ON DELETE SET NULL;
ALTER TABLE jobs ADD COLUMN active_remaining INTEGER;
ALTER TABLE jobs ADD COLUMN paused INTEGER NOT NULL DEFAULT 0 CHECK(paused IN (0,1));
ALTER TABLE jobs ADD COLUMN retries INTEGER NOT NULL DEFAULT 0;
ALTER TABLE jobs ADD COLUMN answer_checkpoint TEXT;
ALTER TABLE jobs ADD COLUMN permission_checkpoint TEXT;
CREATE UNIQUE INDEX job_chat_run ON jobs(chat_run) WHERE chat_run IS NOT NULL;
CREATE TRIGGER chat_task_terminal AFTER UPDATE OF status ON jobs
WHEN NEW.chat_run IS NOT NULL AND NEW.status IN ('failed','cancelled') AND OLD.status!=NEW.status BEGIN
    UPDATE chat_runs SET status=NEW.status WHERE id=NEW.chat_run AND status='running';
    INSERT INTO chat_events(run_id,kind,value)
    SELECT NEW.chat_run,'task_ended',coalesce(NEW.error,NEW.progress)
    WHERE EXISTS(SELECT 1 FROM chat_runs WHERE id=NEW.chat_run);
END;

CREATE TABLE job_drafts (
    job_id TEXT NOT NULL REFERENCES jobs(id),
    position INTEGER NOT NULL,
    content TEXT NOT NULL,
    PRIMARY KEY(job_id,position)
);

CREATE TABLE job_document_exports (
    job_id TEXT PRIMARY KEY REFERENCES jobs(id),
    title TEXT NOT NULL,
    formats TEXT NOT NULL CHECK(json_valid(formats))
);
