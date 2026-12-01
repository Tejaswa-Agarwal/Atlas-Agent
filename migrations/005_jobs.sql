CREATE TABLE job_schedules (
    id TEXT PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES users(id),
    project_id TEXT REFERENCES projects(id), spec TEXT NOT NULL,
    interval_seconds INTEGER NOT NULL CHECK(interval_seconds >= 60),
    next_run INTEGER NOT NULL, enabled INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX schedules_due ON job_schedules(enabled,next_run);
CREATE TABLE jobs (
    id TEXT PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES users(id), project_id TEXT REFERENCES projects(id),
    schedule_id TEXT REFERENCES job_schedules(id), spec TEXT NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('agent','text_stats')), run_at INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'queued' CHECK(status IN ('queued','running','waiting_approval','succeeded','failed','cancelled')),
    progress TEXT NOT NULL DEFAULT 'Queued', attempts INTEGER NOT NULL DEFAULT 0,
    turns INTEGER NOT NULL DEFAULT 0, calls INTEGER NOT NULL DEFAULT 0,
    checkpoint TEXT, waiting_for TEXT REFERENCES write_proposals(id), deadline INTEGER, lease TEXT, lease_until INTEGER,
    result TEXT, error TEXT, finished_at INTEGER,
    notified_proposal TEXT, notify_after INTEGER NOT NULL DEFAULT 0, notify_attempts INTEGER NOT NULL DEFAULT 0,
    UNIQUE(schedule_id,run_at)
);
CREATE INDEX jobs_due ON jobs(kind,status,run_at);
CREATE INDEX jobs_active ON jobs(status,deadline);
CREATE INDEX jobs_owner ON jobs(owner_id,run_at);
CREATE TRIGGER enqueue_scheduled_run AFTER UPDATE OF next_run ON job_schedules
WHEN NEW.enabled=1 AND NEW.next_run>OLD.next_run BEGIN
    INSERT INTO jobs(id,owner_id,project_id,schedule_id,spec,kind,run_at)
    VALUES(lower(hex(randomblob(16))),NEW.owner_id,NEW.project_id,NEW.id,NEW.spec,json_extract(NEW.spec,'$.kind'),OLD.next_run);
END;
CREATE TABLE job_tool_calls (
    job_id TEXT NOT NULL REFERENCES jobs(id), name TEXT NOT NULL, arguments TEXT NOT NULL,
    result TEXT, PRIMARY KEY(job_id,name,arguments)
);
CREATE TRIGGER close_job_proposals AFTER UPDATE OF status ON jobs
WHEN NEW.status IN ('failed','cancelled') BEGIN
    UPDATE write_proposals SET status='declined' WHERE request_id=NEW.id AND status='pending';
END;
CREATE TRIGGER guard_job_proposals BEFORE INSERT ON write_proposals
WHEN EXISTS(SELECT 1 FROM jobs WHERE id=NEW.request_id AND status!='running') BEGIN
    SELECT RAISE(ABORT,'job no longer running');
END;
CREATE TRIGGER reset_final_notification AFTER UPDATE OF status ON jobs
WHEN NEW.status IN ('failed','succeeded','cancelled') AND OLD.status!=NEW.status BEGIN
    UPDATE jobs SET notify_after=0,notify_attempts=0 WHERE id=NEW.id;
END;
