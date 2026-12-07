ALTER TABLE chat_files ADD COLUMN size INTEGER CHECK (size BETWEEN 0 AND 50000000);
CREATE TABLE chat_file_parts (
    file_id TEXT NOT NULL REFERENCES chat_files(id) ON DELETE CASCADE,
    part INTEGER NOT NULL,
    content BLOB NOT NULL,
    PRIMARY KEY (file_id, part)
) WITHOUT ROWID;
