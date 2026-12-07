CREATE TABLE discord_integration (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    enabled INTEGER NOT NULL CHECK (enabled IN (0,1)),
    encrypted_token BLOB
);
