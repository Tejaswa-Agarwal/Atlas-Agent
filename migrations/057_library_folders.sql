CREATE TABLE library_folders (
    id TEXT PRIMARY KEY,
    author TEXT NOT NULL REFERENCES users(id),
    project_id TEXT REFERENCES projects(id) ON DELETE CASCADE,
    name TEXT NOT NULL COLLATE NOCASE
);
CREATE UNIQUE INDEX personal_folder ON library_folders(author,name) WHERE project_id IS NULL;
CREATE UNIQUE INDEX project_folder ON library_folders(project_id,name) WHERE project_id IS NOT NULL;
ALTER TABLE library_files ADD COLUMN folder_id TEXT REFERENCES library_folders(id);
ALTER TABLE library_files ADD COLUMN modified_at INTEGER;
UPDATE library_files SET modified_at=created_at;
CREATE INDEX library_folder ON library_files(folder_id);
CREATE TABLE library_operations (
    actor TEXT NOT NULL REFERENCES users(id),
    request_id TEXT NOT NULL,
    fingerprint TEXT NOT NULL,
    PRIMARY KEY(actor,request_id)
) WITHOUT ROWID;
