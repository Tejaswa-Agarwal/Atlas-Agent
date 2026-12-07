CREATE TABLE chat_document_index (
    file_id TEXT PRIMARY KEY REFERENCES chat_files(id) ON DELETE CASCADE,
    partial INTEGER NOT NULL CHECK(partial IN (0,1)),
    indexed_at INTEGER NOT NULL DEFAULT (CAST(strftime('%s','now') AS INTEGER))
);
CREATE TABLE chat_document_sections (
    id INTEGER PRIMARY KEY,
    file_id TEXT NOT NULL REFERENCES chat_document_index(file_id) ON DELETE CASCADE,
    ordinal INTEGER NOT NULL,
    location TEXT NOT NULL,
    content TEXT NOT NULL,
    UNIQUE(file_id,ordinal)
);
CREATE VIRTUAL TABLE chat_document_search USING fts5(content,content='chat_document_sections',content_rowid='id');
CREATE TRIGGER chat_document_section_insert AFTER INSERT ON chat_document_sections BEGIN
    INSERT INTO chat_document_search(rowid,content) VALUES(new.id,new.content);
END;
CREATE TRIGGER chat_document_section_delete AFTER DELETE ON chat_document_sections BEGIN
    INSERT INTO chat_document_search(chat_document_search,rowid,content) VALUES('delete',old.id,old.content);
END;
CREATE TABLE memory_pending (
    turn_id INTEGER PRIMARY KEY REFERENCES session_turns(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE
);
CREATE INDEX memory_pending_user ON memory_pending(user_id,turn_id);
