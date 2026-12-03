ALTER TABLE discord_integration ADD COLUMN message_mode TEXT NOT NULL DEFAULT 'slash'
    CHECK (message_mode IN ('slash', 'dm', 'mentions'));
