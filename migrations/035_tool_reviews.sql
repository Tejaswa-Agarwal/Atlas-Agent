ALTER TABLE write_proposals ADD COLUMN kind TEXT NOT NULL DEFAULT 'file' CHECK(kind IN ('file','tool'));
ALTER TABLE write_proposals ADD COLUMN permission TEXT;
