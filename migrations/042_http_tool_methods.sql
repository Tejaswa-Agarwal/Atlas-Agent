ALTER TABLE custom_http_tools ADD COLUMN method TEXT NOT NULL DEFAULT 'POST'
    CHECK (method IN ('GET','POST','PUT','PATCH','DELETE'));
