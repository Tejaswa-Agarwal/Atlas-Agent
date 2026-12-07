CREATE TABLE provider_sampling (
    name TEXT PRIMARY KEY,
    base_url TEXT NOT NULL,
    model TEXT NOT NULL,
    temperature REAL CHECK (temperature BETWEEN 0 AND 2),
    top_p REAL CHECK (top_p > 0 AND top_p <= 1),
    CHECK (temperature IS NOT NULL OR top_p IS NOT NULL)
);
