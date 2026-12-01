CREATE TRIGGER memory_index_update AFTER UPDATE OF content ON memories
WHEN OLD.content != NEW.content BEGIN
    INSERT INTO memory_search(memory_search,rowid,content) VALUES('delete',old.id,old.content);
    INSERT INTO memory_search(rowid,content) VALUES(new.id,new.content);
END;
