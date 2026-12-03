ALTER TABLE chat_artifacts ADD COLUMN size INTEGER CHECK (size BETWEEN 0 AND 100000000);
CREATE TABLE chat_artifact_parts (
    artifact_id TEXT NOT NULL REFERENCES chat_artifacts(id) ON DELETE CASCADE,
    part INTEGER NOT NULL,
    content BLOB NOT NULL,
    PRIMARY KEY (artifact_id, part)
) WITHOUT ROWID;
