
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS campaigns(
 id TEXT PRIMARY KEY, org TEXT NOT NULL, title TEXT NOT NULL, zone TEXT NOT NULL,
 destination TEXT NOT NULL, message TEXT NOT NULL, basis TEXT NOT NULL,
 status TEXT NOT NULL DEFAULT 'DRAFT' CHECK(status IN ('DRAFT','APPROVED','RUNNING','PAUSED','CANCELLED','COMPLETE')),
 creator TEXT NOT NULL, created_at TEXT NOT NULL, approved_by TEXT, approved_at TEXT, expires_at TEXT,
 snapshot_hash TEXT, max_attempts INTEGER NOT NULL DEFAULT 2 CHECK(max_attempts=2));
CREATE TABLE IF NOT EXISTS participants(
 id TEXT PRIMARY KEY, campaign_id TEXT NOT NULL REFERENCES campaigns(id), label TEXT NOT NULL,
 contact_id TEXT NOT NULL, zone TEXT NOT NULL, need TEXT NOT NULL DEFAULT '', shared INTEGER NOT NULL DEFAULT 0,
 contact TEXT NOT NULL DEFAULT 'NOT_STARTED' CHECK(contact IN ('NOT_STARTED','WAITING','RESPONDED','NO_ANSWER','FAILED')),
 evacuation TEXT NOT NULL DEFAULT 'UNCONFIRMED' CHECK(evacuation IN ('UNCONFIRMED','DEPARTED','ARRIVAL_CONFIRMED')),
 support TEXT NOT NULL DEFAULT 'NONE' CHECK(support IN ('NONE','REQUESTED','ASSIGNED','ACCEPTED','DECLINED','COMPLETED')),
 helper_id TEXT, identity_verified INTEGER NOT NULL DEFAULT 0, conflict INTEGER NOT NULL DEFAULT 0,
 version INTEGER NOT NULL DEFAULT 0, arrived_at TEXT, evidence TEXT,
 UNIQUE(campaign_id,label));
CREATE TABLE IF NOT EXISTS helpers(
 id TEXT PRIMARY KEY, org TEXT NOT NULL, label TEXT NOT NULL, zone TEXT NOT NULL, capacity INTEGER NOT NULL CHECK(capacity>0));
CREATE TABLE IF NOT EXISTS jobs(
 id TEXT PRIMARY KEY, campaign_id TEXT NOT NULL REFERENCES campaigns(id),
 participant_id TEXT NOT NULL REFERENCES participants(id), attempt INTEGER NOT NULL CHECK(attempt BETWEEN 1 AND 2),
 status TEXT NOT NULL DEFAULT 'PENDING' CHECK(status IN ('PENDING','DONE','CANCELLED')), result TEXT, created_at TEXT NOT NULL, sent_at TEXT,
 UNIQUE(participant_id,attempt));
CREATE TABLE IF NOT EXISTS events(
 id TEXT PRIMARY KEY, campaign_id TEXT NOT NULL REFERENCES campaigns(id), participant_id TEXT,
 kind TEXT NOT NULL, actor TEXT NOT NULL, occurred_at TEXT NOT NULL, received_at TEXT NOT NULL, detail TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS conflicts(
 id TEXT PRIMARY KEY, participant_id TEXT NOT NULL REFERENCES participants(id), campaign_id TEXT NOT NULL,
 payload TEXT NOT NULL, created_at TEXT NOT NULL, resolved_at TEXT, resolution TEXT);
CREATE TABLE IF NOT EXISTS sessions(
 token TEXT PRIMARY KEY, csrf TEXT NOT NULL, org TEXT NOT NULL, actor TEXT NOT NULL, role TEXT NOT NULL, expires REAL NOT NULL);
CREATE INDEX IF NOT EXISTS pending_jobs ON jobs(status,campaign_id);
CREATE INDEX IF NOT EXISTS event_campaign ON events(campaign_id,received_at);
CREATE INDEX IF NOT EXISTS resident_campaign ON participants(campaign_id);
CREATE TABLE IF NOT EXISTS households(
 id TEXT PRIMARY KEY, campaign_id TEXT NOT NULL REFERENCES campaigns(id), label TEXT NOT NULL, area TEXT NOT NULL DEFAULT '',
 home_phone TEXT, guardian_id TEXT);
CREATE INDEX IF NOT EXISTS household_campaign ON households(campaign_id);
CREATE TABLE IF NOT EXISTS guardian_alerts(
 id TEXT PRIMARY KEY, campaign_id TEXT NOT NULL REFERENCES campaigns(id), participant_id TEXT NOT NULL REFERENCES participants(id),
 guardian_id TEXT, reason TEXT NOT NULL, created_at TEXT NOT NULL, UNIQUE(participant_id,reason));
