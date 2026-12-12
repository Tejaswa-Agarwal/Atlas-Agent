ALTER TABLE chat_files ADD COLUMN source_artifact TEXT REFERENCES chat_artifacts(id) ON DELETE SET NULL;
CREATE UNIQUE INDEX revision_input ON chat_files(source_artifact) WHERE source_artifact IS NOT NULL;
ALTER TABLE chat_artifacts ADD COLUMN parent_id TEXT REFERENCES chat_artifacts(id) ON DELETE SET NULL;
ALTER TABLE chat_artifacts ADD COLUMN version INTEGER NOT NULL DEFAULT 1;
CREATE TRIGGER artifact_lineage AFTER INSERT ON chat_artifacts
WHEN EXISTS (SELECT 1 FROM chat_runs r JOIN chat_files f ON f.id=r.file_id
             WHERE r.id=NEW.run_id AND f.source_artifact IS NOT NULL)
BEGIN
    UPDATE chat_artifacts SET (parent_id,version)=(
        SELECT a.id,a.version+1 FROM chat_runs r JOIN chat_files f ON f.id=r.file_id
        JOIN chat_artifacts a ON a.id=f.source_artifact WHERE r.id=NEW.run_id
    ) WHERE id=NEW.id;
END;
CREATE TABLE library_files (
    id TEXT PRIMARY KEY,
    author TEXT NOT NULL REFERENCES users(id),
    project_id TEXT REFERENCES projects(id) ON DELETE CASCADE,
    source_artifact TEXT UNIQUE REFERENCES chat_artifacts(id) ON DELETE SET NULL,
    name TEXT NOT NULL,
    size INTEGER NOT NULL,
    created_at INTEGER NOT NULL DEFAULT (CAST(strftime('%s','now') AS INTEGER))
);
CREATE INDEX library_scope ON library_files(project_id,author,created_at);
CREATE TABLE library_parts (
    file_id TEXT NOT NULL REFERENCES library_files(id) ON DELETE CASCADE,
    part INTEGER NOT NULL,
    content BLOB NOT NULL,
    PRIMARY KEY(file_id,part)
) WITHOUT ROWID;
