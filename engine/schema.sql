PRAGMA journal_mode=WAL;
BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS tenants (tenant TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS athletes (
 tenant TEXT NOT NULL REFERENCES tenants, athlete TEXT NOT NULL, name TEXT NOT NULL,
 PRIMARY KEY(tenant,athlete)
);
CREATE TABLE IF NOT EXISTS actors (
 tenant TEXT NOT NULL REFERENCES tenants, actor TEXT NOT NULL, active INTEGER NOT NULL CHECK(active IN (0,1)),
 PRIMARY KEY(tenant,actor)
);
CREATE TABLE IF NOT EXISTS assignments (
 tenant TEXT NOT NULL, athlete TEXT NOT NULL, actor TEXT NOT NULL,
 PRIMARY KEY(tenant,athlete,actor),
 FOREIGN KEY(tenant,athlete) REFERENCES athletes,
 FOREIGN KEY(tenant,actor) REFERENCES actors
);
CREATE TABLE IF NOT EXISTS evidence (
 tenant TEXT NOT NULL, athlete TEXT NOT NULL, version INTEGER NOT NULL CHECK(version>0),
 fingerprint TEXT NOT NULL, import_hash TEXT NOT NULL, body TEXT NOT NULL,
 PRIMARY KEY(tenant,athlete,version), FOREIGN KEY(tenant,athlete) REFERENCES athletes
);
CREATE TABLE IF NOT EXISTS evidence_current (
 tenant TEXT NOT NULL, athlete TEXT NOT NULL, version INTEGER NOT NULL,
 disputed INTEGER NOT NULL CHECK(disputed IN (0,1)), PRIMARY KEY(tenant,athlete),
 FOREIGN KEY(tenant,athlete,version) REFERENCES evidence
);
CREATE TABLE IF NOT EXISTS plans (
 tenant TEXT NOT NULL, athlete TEXT NOT NULL, version INTEGER NOT NULL CHECK(version>0),
 body TEXT NOT NULL, PRIMARY KEY(tenant,athlete,version),
 FOREIGN KEY(tenant,athlete) REFERENCES athletes
);
CREATE TABLE IF NOT EXISTS plan_current (
 tenant TEXT NOT NULL, athlete TEXT NOT NULL, version INTEGER NOT NULL,
 PRIMARY KEY(tenant,athlete), FOREIGN KEY(tenant,athlete,version) REFERENCES plans
);
CREATE TABLE IF NOT EXISTS policies (
 tenant TEXT NOT NULL, athlete TEXT NOT NULL, version INTEGER NOT NULL CHECK(version>0),
 body TEXT NOT NULL, PRIMARY KEY(tenant,athlete,version),
 FOREIGN KEY(tenant,athlete) REFERENCES athletes
);
CREATE TABLE IF NOT EXISTS policy_current (
 tenant TEXT NOT NULL, athlete TEXT NOT NULL, version INTEGER NOT NULL,
 PRIMARY KEY(tenant,athlete), FOREIGN KEY(tenant,athlete,version) REFERENCES policies
);
CREATE TABLE IF NOT EXISTS snapshots (
 id INTEGER PRIMARY KEY, tenant TEXT NOT NULL, athlete TEXT NOT NULL,
 fingerprint TEXT NOT NULL, evidence_version INTEGER NOT NULL, plan_version INTEGER NOT NULL,
 policy_version INTEGER NOT NULL, body TEXT NOT NULL,
 UNIQUE(tenant,athlete,id),
 FOREIGN KEY(tenant,athlete,evidence_version) REFERENCES evidence,
 FOREIGN KEY(tenant,athlete,plan_version) REFERENCES plans,
 FOREIGN KEY(tenant,athlete,policy_version) REFERENCES policies
);
CREATE TABLE IF NOT EXISTS decisions (
 tenant TEXT NOT NULL, athlete TEXT NOT NULL, decision_id TEXT NOT NULL, snapshot_id INTEGER NOT NULL,
 proposal TEXT NOT NULL, state TEXT NOT NULL CHECK(state IN
 ('PENDING_APPROVAL','APPROVED','REJECTED','STALE','EXPIRED','APPLIED','ABSTAINED','NO_ACTION','FAILED_VALIDATION','NOT_ANALYZED')),
 PRIMARY KEY(tenant,athlete,decision_id), UNIQUE(snapshot_id),
 FOREIGN KEY(tenant,athlete,snapshot_id) REFERENCES snapshots(tenant,athlete,id)
);
CREATE TABLE IF NOT EXISTS approvals (
 tenant TEXT NOT NULL, athlete TEXT NOT NULL, decision_id TEXT NOT NULL, reviewer TEXT NOT NULL, body TEXT NOT NULL,
 PRIMARY KEY(tenant,athlete,decision_id),
 FOREIGN KEY(tenant,athlete,decision_id) REFERENCES decisions,
 FOREIGN KEY(tenant,reviewer) REFERENCES actors
);
CREATE TABLE IF NOT EXISTS receipts (
 tenant TEXT NOT NULL, athlete TEXT NOT NULL, decision_id TEXT NOT NULL, idempotency_key TEXT NOT NULL,
 request_hash TEXT NOT NULL, body TEXT NOT NULL, plan_version INTEGER NOT NULL,
 PRIMARY KEY(tenant,athlete,decision_id), UNIQUE(tenant,athlete,idempotency_key),
 FOREIGN KEY(tenant,athlete,decision_id) REFERENCES approvals,
 FOREIGN KEY(tenant,athlete,plan_version) REFERENCES plans
);
CREATE TABLE IF NOT EXISTS audit (
 id INTEGER PRIMARY KEY, tenant TEXT NOT NULL, athlete TEXT NOT NULL, actor TEXT NOT NULL,
 decision_id TEXT, event TEXT NOT NULL, code TEXT NOT NULL, at TEXT NOT NULL, details TEXT NOT NULL,
 FOREIGN KEY(tenant,athlete) REFERENCES athletes
);
CREATE TRIGGER IF NOT EXISTS decision_immutable BEFORE UPDATE ON decisions
WHEN NEW.tenant!=OLD.tenant OR NEW.athlete!=OLD.athlete OR NEW.decision_id!=OLD.decision_id
 OR NEW.snapshot_id!=OLD.snapshot_id OR NEW.proposal!=OLD.proposal
BEGIN SELECT RAISE(ABORT,'immutable_proposal'); END;
CREATE TRIGGER IF NOT EXISTS decision_transition BEFORE UPDATE OF state ON decisions
WHEN NOT (
 (OLD.state='PENDING_APPROVAL' AND NEW.state IN ('APPROVED','REJECTED','STALE','EXPIRED'))
 OR (OLD.state='APPROVED' AND NEW.state IN ('STALE','EXPIRED','APPLIED'))
)
BEGIN SELECT RAISE(ABORT,'invalid_transition'); END;
CREATE TRIGGER IF NOT EXISTS approval_state BEFORE INSERT ON approvals
WHEN (SELECT state FROM decisions WHERE tenant=NEW.tenant AND athlete=NEW.athlete AND decision_id=NEW.decision_id)!='PENDING_APPROVAL'
BEGIN SELECT RAISE(ABORT,'invalid_approval_state'); END;
CREATE TRIGGER IF NOT EXISTS applied_receipt BEFORE UPDATE OF state ON decisions
WHEN NEW.state='APPLIED' AND NOT EXISTS (SELECT 1 FROM receipts WHERE tenant=NEW.tenant AND athlete=NEW.athlete AND decision_id=NEW.decision_id)
BEGIN SELECT RAISE(ABORT,'receipt_required'); END;
CREATE TRIGGER IF NOT EXISTS decision_initial_state BEFORE INSERT ON decisions
WHEN NEW.state IN ('APPROVED','APPLIED','REJECTED','EXPIRED')
BEGIN SELECT RAISE(ABORT,'invalid_initial_state'); END;
CREATE TRIGGER IF NOT EXISTS approved_binding BEFORE UPDATE OF state ON decisions
WHEN NEW.state='APPROVED' AND NOT EXISTS (
 SELECT 1 FROM approvals WHERE tenant=NEW.tenant AND athlete=NEW.athlete AND decision_id=NEW.decision_id)
BEGIN SELECT RAISE(ABORT,'approval_required'); END;
CREATE TRIGGER IF NOT EXISTS receipt_approved BEFORE INSERT ON receipts
WHEN (SELECT state FROM decisions WHERE tenant=NEW.tenant AND athlete=NEW.athlete AND decision_id=NEW.decision_id)!='APPROVED'
BEGIN SELECT RAISE(ABORT,'approved_decision_required'); END;
CREATE INDEX IF NOT EXISTS audit_scope ON audit(tenant,athlete,id);
COMMIT;
