ALTER TABLE conversations ADD COLUMN preferred_provider TEXT;
ALTER TABLE conversations ADD COLUMN preferred_model TEXT;
CREATE TABLE chat_runs (
 id TEXT PRIMARY KEY, author TEXT NOT NULL REFERENCES users(id), project_id TEXT REFERENCES projects(id),
 conversation_id TEXT REFERENCES conversations(id) ON DELETE CASCADE,
 prompt TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'running', created_at INTEGER DEFAULT (CAST(strftime('%s','now') AS INTEGER))
);
CREATE INDEX runs_scope ON chat_runs(conversation_id, project_id, author);
CREATE TABLE chat_events (
 id INTEGER PRIMARY KEY, run_id TEXT NOT NULL REFERENCES chat_runs(id) ON DELETE CASCADE,
 kind TEXT NOT NULL, value TEXT NOT NULL
);
CREATE INDEX events_cursor ON chat_events(run_id,id);
CREATE TABLE chat_files (
 id TEXT PRIMARY KEY, conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
 author TEXT NOT NULL REFERENCES users(id), name TEXT NOT NULL, content BLOB NOT NULL
);
CREATE TRIGGER run_approval_created AFTER INSERT ON write_proposals
WHEN EXISTS(SELECT 1 FROM chat_runs WHERE id=NEW.request_id) BEGIN
    INSERT INTO chat_events(run_id,kind,value) VALUES(NEW.request_id,'approval','Approval requested');
END;
CREATE TRIGGER run_approval_decided AFTER UPDATE OF status ON write_proposals
WHEN NEW.status!=OLD.status AND EXISTS(SELECT 1 FROM chat_runs WHERE id=NEW.request_id) BEGIN
    INSERT INTO chat_events(run_id,kind,value) VALUES(NEW.request_id,'approval',NEW.status);
END;
CREATE TABLE job_events (
 id INTEGER PRIMARY KEY, job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE, description TEXT NOT NULL
);
CREATE INDEX job_events_job ON job_events(job_id,id);
CREATE TRIGGER chat_job_created AFTER INSERT ON jobs BEGIN
 INSERT INTO job_events(job_id,description) VALUES(NEW.id,NEW.progress);
END;
CREATE TRIGGER chat_job_changed AFTER UPDATE OF progress,status ON jobs
WHEN NEW.status!=OLD.status OR NEW.progress!=OLD.progress BEGIN
 INSERT INTO job_events(job_id,description) VALUES(NEW.id,NEW.status || ' · ' || NEW.progress);
END;
ALTER TABLE chat_runs ADD COLUMN source_turn INTEGER REFERENCES session_turns(id) ON DELETE SET NULL;
ALTER TABLE chat_runs ADD COLUMN file_id TEXT REFERENCES chat_files(id) ON DELETE SET NULL;
ALTER TABLE chat_runs ADD COLUMN result_turn INTEGER REFERENCES session_turns(id) ON DELETE SET NULL;
CREATE UNIQUE INDEX run_result ON chat_runs(result_turn);
