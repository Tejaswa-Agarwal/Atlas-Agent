-- Rebuild the run table and its only dependent table in the same transaction.
-- Drop the original child first so deleting the original parent cannot cascade.
DROP TRIGGER run_approval_created;
DROP TRIGGER run_approval_decided;
CREATE TABLE chat_runs_compatible (
 id TEXT PRIMARY KEY, author TEXT NOT NULL REFERENCES users(id), project_id TEXT REFERENCES projects(id),
 conversation_id TEXT REFERENCES conversations(id) ON DELETE CASCADE,
 prompt TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'running',
 created_at INTEGER DEFAULT (CAST(strftime('%s','now') AS INTEGER)),
 source_turn INTEGER REFERENCES session_turns(id) ON DELETE SET NULL,
 file_id TEXT REFERENCES chat_files(id) ON DELETE SET NULL,
 result_turn INTEGER REFERENCES session_turns(id) ON DELETE SET NULL
);
INSERT INTO chat_runs_compatible(id,author,project_id,conversation_id,prompt,status,created_at,source_turn,file_id,result_turn)
SELECT id,author,project_id,conversation_id,prompt,status,created_at,source_turn,file_id,result_turn FROM chat_runs;
CREATE TABLE chat_events_compatible (
 id INTEGER PRIMARY KEY, run_id TEXT NOT NULL REFERENCES chat_runs_compatible(id) ON DELETE CASCADE,
 kind TEXT NOT NULL, value TEXT NOT NULL
);
INSERT INTO chat_events_compatible(id,run_id,kind,value)
SELECT id,run_id,kind,value FROM chat_events;
DROP TABLE chat_events;
DROP TABLE chat_runs;
ALTER TABLE chat_runs_compatible RENAME TO chat_runs;
ALTER TABLE chat_events_compatible RENAME TO chat_events;
CREATE INDEX runs_scope ON chat_runs(conversation_id, project_id, author);
CREATE UNIQUE INDEX run_result ON chat_runs(result_turn);
CREATE INDEX events_cursor ON chat_events(run_id,id);
CREATE TRIGGER run_approval_created AFTER INSERT ON write_proposals
WHEN EXISTS(SELECT 1 FROM chat_runs WHERE id=NEW.request_id) BEGIN
    INSERT INTO chat_events(run_id,kind,value) VALUES(NEW.request_id,'approval','Approval requested');
END;
CREATE TRIGGER run_approval_decided AFTER UPDATE OF status ON write_proposals
WHEN NEW.status!=OLD.status AND EXISTS(SELECT 1 FROM chat_runs WHERE id=NEW.request_id) BEGIN
    INSERT INTO chat_events(run_id,kind,value) VALUES(NEW.request_id,'approval',NEW.status);
END;
