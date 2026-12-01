CREATE TABLE memories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_id TEXT NOT NULL REFERENCES users(id),
    scope TEXT NOT NULL CHECK(scope IN ('personal','team','project')),
    project_id TEXT REFERENCES projects(id),
    kind TEXT NOT NULL CHECK(kind IN ('fact','preference','decision','result','summary')),
    content TEXT NOT NULL CHECK(length(content) BETWEEN 1 AND 2000),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK((scope='project') = (project_id IS NOT NULL))
);
CREATE UNIQUE INDEX memory_duplicates ON memories(owner_id,scope,ifnull(project_id,''),kind,content);
CREATE INDEX memory_scope ON memories(scope,project_id,id);
CREATE VIRTUAL TABLE memory_search USING fts5(content,content='memories',content_rowid='id');
CREATE TRIGGER memory_index_insert AFTER INSERT ON memories BEGIN
    INSERT INTO memory_search(rowid,content) VALUES(new.id,new.content);
END;
CREATE TRIGGER memory_index_delete AFTER DELETE ON memories BEGIN
    INSERT INTO memory_search(memory_search,rowid,content) VALUES('delete',old.id,old.content);
END;
