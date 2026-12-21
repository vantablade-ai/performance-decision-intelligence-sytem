"""Decision orchestration and final serialized execution."""

import json
import sqlite3
from datetime import UTC, datetime, timedelta

from engine.analytics import analyze
from engine.canonical import digest, evidence_digest, import_digest
from engine.models import (
    Approval,
    AuditDetails,
    AuditEvent,
    Decision,
    ImportedEvidence,
    Policy,
    Proposal,
    Receipt,
    Snapshot,
    TrainingPlan,
    timestamp,
)
from engine.persistence import DomainError, Refusal, Store
from engine.policy import eligibility
from engine.reasoning import MockProvider, validate_output

TRANSITIONS = {
    "PENDING_APPROVAL": {"APPROVED", "REJECTED", "STALE", "EXPIRED"},
    "APPROVED": {"STALE", "EXPIRED", "APPLIED"},
}
LIMITATIONS = [
    "Synthetic coach policy; descriptive observations only.",
    "Velocity changes do not establish fatigue, readiness or adaptation.",
    "Freshness applies to successfully imported local evidence.",
]


def dump(model):
    return model.model_dump(mode="json")


class Engine:
    def __init__(self, path, clock=None, provider=None, decision_prefix="d"):
        self.store = Store(path)
        self.clock = clock or (lambda: datetime.now(UTC))
        self.provider = provider or MockProvider()
        self.decision_prefix = decision_prefix

    def now(self):
        return self.clock().astimezone(UTC)

    def audit(self, db, scope, actor, event, code, decision_id=None, **details):
        db.execute(
            "INSERT INTO audit(tenant,athlete,actor,decision_id,event,code,at,details) VALUES(?,?,?,?,?,?,?,?)",
            (
                *scope,
                actor,
                decision_id,
                event,
                code,
                timestamp(self.now().isoformat()),
                AuditDetails.model_validate(details).model_dump_json(exclude_none=True),
            ),
        )

    def authorize(self, db, scope, actor, decision_id=None):
        row = db.execute(
            "SELECT a.active FROM assignments s JOIN actors a USING(tenant,actor) "
            "WHERE s.tenant=? AND s.athlete=? AND s.actor=?",
            (*scope, actor),
        ).fetchone()
        if not row or not row[0]:
            if db.execute("SELECT 1 FROM athletes WHERE tenant=? AND athlete=?", scope).fetchone():
                self.audit(
                    db,
                    scope,
                    actor,
                    "authorization_failure",
                    "actor_not_assigned_or_revoked",
                    decision_id,
                )
            raise Refusal("actor_not_authorized", 403)

    def transition(self, db, scope, decision_id, state, actor, code):
        previous = db.execute(
            "SELECT state FROM decisions WHERE tenant=? AND athlete=? AND decision_id=?",
            (*scope, decision_id),
        ).fetchone()
        if not previous or state not in TRANSITIONS.get(previous[0], set()):
            raise DomainError("invalid_transition")
        db.execute(
            "UPDATE decisions SET state=? WHERE tenant=? AND athlete=? AND decision_id=? AND state=?",
            (state, *scope, decision_id, previous[0]),
        )
        self.audit(db, scope, actor, "decision_" + state.lower(), code, decision_id)

    def invalidate(self, db, scope, actor, reason, exclude=None):
        rows = db.execute(
            "SELECT decision_id FROM decisions WHERE tenant=? AND athlete=? AND state IN ('PENDING_APPROVAL','APPROVED')",
            scope,
        )
        for row in rows.fetchall():
            if row[0] != exclude:
                self.transition(db, scope, row[0], "STALE", actor, reason)

    def current(self, db, table, scope):
        row = db.execute(
            f"SELECT h.* FROM {table}_current c JOIN "
            f"{'evidence' if table == 'evidence' else {'plan': 'plans', 'policy': 'policies'}[table]} h USING(tenant,athlete,version) "
            "WHERE c.tenant=? AND c.athlete=?",
            scope,
        ).fetchone()
        if not row:
            raise Refusal("context_not_found", 404)
        return row

    def import_evidence(self, scope, actor, evidence):
        with self.store.connection(write=True) as db:
            self.authorize(db, scope, actor)
            if (
                evidence.summary.tenant,
                evidence.summary.athlete,
            ) != scope or evidence.summary.session != "session-01":
                self.audit(db, scope, actor, "evidence_rejected", "identity_mismatch")
                raise Refusal("identity_mismatch", 400)
            fp = evidence_digest(evidence)
            import_hash = import_digest(evidence)
            version = evidence.import_version
            old = db.execute(
                "SELECT e.*,c.disputed FROM evidence_current c JOIN evidence e USING(tenant,athlete,version) WHERE c.tenant=? AND c.athlete=?",
                scope,
            ).fetchone()
            same = db.execute(
                "SELECT * FROM evidence WHERE tenant=? AND athlete=? AND version=?",
                (*scope, version),
            ).fetchone()
            if same:
                if same["import_hash"] == import_hash:
                    self.audit(
                        db,
                        scope,
                        actor,
                        "evidence_duplicate",
                        "equivalent_import",
                        import_version=version,
                        evidence_fingerprint=fp,
                    )
                    return {"status": "duplicate", "fingerprint": fp}
                if old["version"] == version:
                    db.execute(
                        "UPDATE evidence_current SET disputed=1 WHERE tenant=? AND athlete=?", scope
                    )
                    self.invalidate(db, scope, actor, "evidence_conflict")
                self.audit(
                    db,
                    scope,
                    actor,
                    "evidence_conflict",
                    "same_version_different_content",
                    import_version=version,
                    evidence_fingerprint=fp,
                )
                raise Refusal("evidence_conflict")
            if old and version < old["version"]:
                self.audit(
                    db,
                    scope,
                    actor,
                    "evidence_stale",
                    "older_import",
                    import_version=version,
                    evidence_fingerprint=fp,
                )
                return {"status": "stale", "fingerprint": old["fingerprint"]}
            if old:
                prior = ImportedEvidence.model_validate_json(old["body"])
                if prior.source_repository != evidence.source_repository:
                    self.audit(db, scope, actor, "evidence_rejected", "source_stream_mismatch")
                    raise Refusal("source_stream_mismatch")
                history = {
                    (r.source.provider, r.source.record, r.source.revision): r.source
                    for r in evidence.revisions
                }
                current = {(r.source.provider, r.source.record): r.source for r in evidence.records}
                # Preserve source revision ordering independently of local import version.
                if any(
                    history.get((r.source.provider, r.source.record, r.source.revision)) != r.source
                    for r in prior.revisions
                ) or any(
                    (r.source.provider, r.source.record) not in current
                    or current[(r.source.provider, r.source.record)].revision < r.source.revision
                    for r in prior.records
                ):
                    self.audit(
                        db,
                        scope,
                        actor,
                        "evidence_rejected",
                        "source_revision_regression_or_conflict",
                        import_version=version,
                        evidence_fingerprint=fp,
                    )
                    raise Refusal("source_revision_conflict")
            db.execute(
                "INSERT INTO evidence VALUES(?,?,?,?,?,?)",
                (*scope, version, fp, import_hash, evidence.model_dump_json()),
            )
            db.execute(
                "INSERT INTO evidence_current VALUES(?,?,?,0) ON CONFLICT(tenant,athlete) DO UPDATE SET version=excluded.version,disputed=0",
                (*scope, version),
            )
            if old and (old["fingerprint"] != fp or old["disputed"]):
                self.invalidate(db, scope, actor, "evidence_changed")
            self.audit(
                db,
                scope,
                actor,
                "evidence_import",
                "material_change" if not old or old["fingerprint"] != fp else "equivalent_content",
                import_version=version,
                evidence_fingerprint=fp,
            )
            return {"status": "accepted", "fingerprint": fp}

    def snapshot(self, db, scope, now):
        evidence_row = self.current(db, "evidence", scope)
        disputed = db.execute(
            "SELECT disputed FROM evidence_current WHERE tenant=? AND athlete=?", scope
        ).fetchone()[0]
        evidence = ImportedEvidence.model_validate_json(evidence_row["body"])
        plan = TrainingPlan.model_validate_json(self.current(db, "plan", scope)["body"])
        policy = Policy.model_validate_json(self.current(db, "policy", scope)["body"])
        analytics = analyze(evidence)
        options, reasons = eligibility(evidence, analytics, plan, policy, now, disputed)
        body = dict(
            tenant=scope[0],
            athlete=scope[1],
            evidence_fingerprint=evidence_row["fingerprint"],
            evidence=dump(evidence),
            plan=dump(plan),
            policy=dump(policy),
            analytics=dump(analytics),
            options=[dump(o) for o in options],
            constraints=reasons,
            methodology="strength-v1",
            limitations=LIMITATIONS,
            captured_at=timestamp(now.isoformat()),
        )
        identity = {k: v for k, v in body.items() if k not in ("evidence", "captured_at")}
        return Snapshot.model_validate(body | {"fingerprint": digest(identity)})

    def generate(self, scope, actor):
        with self.store.connection(write=True) as db:
            self.authorize(db, scope, actor)
            snap = self.snapshot(db, scope, self.now())
            cursor = db.execute(
                "INSERT INTO snapshots(tenant,athlete,fingerprint,evidence_version,plan_version,policy_version,body) VALUES(?,?,?,?,?,?,?)",
                (
                    *scope,
                    snap.fingerprint,
                    snap.evidence.import_version,
                    snap.plan.version,
                    snap.policy.version,
                    snap.model_dump_json(),
                ),
            )
            sid = cursor.lastrowid
            decision_id = f"{self.decision_prefix}-{sid}"
            self.audit(
                db,
                scope,
                actor,
                "snapshot_created",
                "captured",
                decision_id,
                snapshot_fingerprint=snap.fingerprint,
                import_version=snap.evidence.import_version,
                plan_version=snap.plan.version,
                policy_version=snap.policy.version,
            )
            self.audit(db, scope, actor, "reasoning_request", "started", decision_id)
        # Never hold SQLite's writer lock during a provider call.
        interpretation = None
        action = None
        try:
            raw = self.provider.analyze(snap.model_copy(deep=True))
        except Exception:
            state, reason = "NOT_ANALYZED", "provider_failure"
        else:
            try:
                interpretation = validate_output(raw, snap)
                state = {
                    "PROPOSE_CHANGE": "PENDING_APPROVAL",
                    "NO_CHANGE": "NO_ACTION",
                    "ABSTAIN": "ABSTAINED",
                    "INVESTIGATE": "ABSTAINED",
                    "NOT_ANALYZED": "NOT_ANALYZED",
                }[interpretation.classification]
                action = snap.options[0] if state == "PENDING_APPROVAL" else None
                reason = "valid_output"
            except Exception as exc:
                state = "FAILED_VALIDATION"
                reason = (
                    str(exc)
                    if str(exc)
                    in {
                        "oversized_output",
                        "invalid_reference",
                        "policy_violation",
                        "missing_references",
                        "unsupported_claim",
                    }
                    else "invalid_schema"
                )
        with self.store.connection(write=True) as db:
            self.authorize(db, scope, actor, decision_id)
            current = self.snapshot(db, scope, self.now())
            if state == "PENDING_APPROVAL" and current.fingerprint != snap.fingerprint:
                state, reason = "STALE", "context_changed_during_reasoning"
            body = dict(
                decision_id=decision_id,
                snapshot_fingerprint=snap.fingerprint,
                action=dump(action) if action else None,
                interpretation=dump(interpretation) if interpretation else None,
                provider=self.provider.name,
                provider_model=getattr(self.provider, "model", None),
                reason=reason,
                created_at=snap.captured_at,
                expires_at=timestamp(
                    (
                        datetime.fromisoformat(snap.captured_at)
                        + timedelta(seconds=snap.policy.expiry_seconds)
                    ).isoformat()
                ),
            )
            proposal = Proposal.model_validate(body | {"fingerprint": digest(body)})
            db.execute(
                "INSERT INTO decisions VALUES(?,?,?,?,?,?)",
                (*scope, decision_id, sid, proposal.model_dump_json(), state),
            )
            self.audit(db, scope, actor, "reasoning_outcome", reason, decision_id)
            self.audit(
                db,
                scope,
                actor,
                "policy_validation",
                "eligible" if action and state == "PENDING_APPROVAL" else "non_actionable",
                decision_id,
            )
            self.audit(
                db,
                scope,
                actor,
                "proposal_created",
                state,
                decision_id,
                proposal_fingerprint=proposal.fingerprint,
            )
            return self.decision(db, scope, decision_id)

    def decision(self, db, scope, decision_id):
        row = db.execute(
            "SELECT d.*,s.body AS snapshot,a.body AS approval FROM decisions d JOIN snapshots s ON d.snapshot_id=s.id "
            "LEFT JOIN approvals a USING(tenant,athlete,decision_id) WHERE d.tenant=? AND d.athlete=? AND d.decision_id=?",
            (*scope, decision_id),
        ).fetchone()
        if not row:
            raise Refusal("decision_not_found", 404)
        return Decision(
            tenant=scope[0],
            athlete=scope[1],
            proposal=Proposal.model_validate_json(row["proposal"]),
            state=row["state"],
            snapshot=Snapshot.model_validate_json(row["snapshot"]),
            approval=Approval.model_validate_json(row["approval"]) if row["approval"] else None,
        )

    def freshness(self, db, scope, decision, actor):
        did = decision.proposal.decision_id
        now = self.now()
        if now >= datetime.fromisoformat(decision.proposal.expires_at):
            self.transition(db, scope, did, "EXPIRED", actor, "proposal_expired")
            raise Refusal("proposal_expired")
        snap = self.snapshot(db, scope, now)
        if (
            snap.fingerprint != decision.snapshot.fingerprint
            or not snap.options
            or snap.options[0] != decision.proposal.action
        ):
            self.transition(db, scope, did, "STALE", actor, "context_changed")
            raise Refusal("stale_context")
        return snap

    def review(self, scope, actor, decision_id, fingerprint, approve=True):
        with self.store.connection(write=True) as db:
            self.authorize(db, scope, actor, decision_id)
            d = self.decision(db, scope, decision_id)
            if (
                d.state != "PENDING_APPROVAL"
                or fingerprint != d.proposal.fingerprint
                or fingerprint
                != digest(d.proposal.model_dump(mode="json", exclude={"fingerprint"}))
            ):
                self.audit(
                    db, scope, actor, "review_conflict", "proposal_binding_or_state", decision_id
                )
                raise Refusal("proposal_binding_or_state")
            if not approve:
                self.transition(db, scope, decision_id, "REJECTED", actor, "coach_rejected")
                return self.decision(db, scope, decision_id)
            self.freshness(db, scope, d, actor)
            body = dict(
                decision_id=decision_id,
                reviewer=actor,
                proposal_fingerprint=fingerprint,
                snapshot_fingerprint=d.snapshot.fingerprint,
                approved_at=timestamp(self.now().isoformat()),
                expires_at=d.proposal.expires_at,
            )
            approval = Approval.model_validate(body | {"fingerprint": digest(body)})
            db.execute(
                "INSERT INTO approvals VALUES(?,?,?,?,?)",
                (*scope, decision_id, actor, approval.model_dump_json()),
            )
            self.transition(db, scope, decision_id, "APPROVED", actor, "exact_proposal_approved")
            self.audit(
                db,
                scope,
                actor,
                "approval_recorded",
                "bound",
                decision_id,
                approval_fingerprint=approval.fingerprint,
                reviewer=actor,
                proposal_fingerprint=fingerprint,
            )
            return self.decision(db, scope, decision_id)

    def execute(self, scope, actor, decision_id, request):
        try:
            return self._execute(scope, actor, decision_id, request)
        except sqlite3.Error:
            try:
                with self.store.connection(write=True) as db:
                    self.authorize(db, scope, actor, decision_id)
                    self.audit(
                        db, scope, actor, "execution_failure", "storage_rollback", decision_id
                    )
            except (sqlite3.Error, DomainError):
                pass
            raise

    def _execute(self, scope, actor, decision_id, request):
        with self.store.connection(write=True) as db:
            self.authorize(db, scope, actor, decision_id)
            d = self.decision(db, scope, decision_id)
            self.audit(db, scope, actor, "execution_attempt", "requested", decision_id)
            request_hash = digest(
                {
                    "tenant": scope[0],
                    "athlete": scope[1],
                    "decision_id": decision_id,
                    "actor": actor,
                    **dump(request),
                }
            )
            prior = db.execute(
                "SELECT * FROM receipts WHERE tenant=? AND athlete=? AND idempotency_key=?",
                (*scope, request.idempotency_key),
            ).fetchone()
            if prior:
                if prior["request_hash"] != request_hash:
                    self.audit(
                        db, scope, actor, "execution_conflict", "idempotency_conflict", decision_id
                    )
                    raise Refusal("idempotency_conflict")
                self.audit(db, scope, actor, "idempotent_replay", "original_receipt", decision_id)
                return Receipt.model_validate_json(prior["body"]), False
            if d.state != "APPROVED" or d.approval is None:
                self.audit(db, scope, actor, "execution_conflict", d.state.lower(), decision_id)
                raise Refusal("decision_" + d.state.lower())
            approval = d.approval
            if (
                d.proposal.fingerprint
                != digest(d.proposal.model_dump(mode="json", exclude={"fingerprint"}))
                or approval.decision_id != decision_id
                or d.proposal.decision_id != decision_id
                or approval.expires_at != d.proposal.expires_at
                or approval.fingerprint != request.approval_fingerprint
                or approval.proposal_fingerprint != d.proposal.fingerprint
                or approval.snapshot_fingerprint != d.snapshot.fingerprint
                or approval.fingerprint
                != digest(approval.model_dump(mode="json", exclude={"fingerprint"}))
            ):
                self.audit(db, scope, actor, "execution_conflict", "approval_binding", decision_id)
                raise Refusal("approval_binding")
            now = self.now()
            if now < datetime.fromisoformat(approval.approved_at):
                self.audit(
                    db, scope, actor, "execution_conflict", "approval_from_future", decision_id
                )
                raise Refusal("approval_from_future")
            if now >= datetime.fromisoformat(approval.expires_at):
                self.transition(db, scope, decision_id, "EXPIRED", actor, "approval_expired")
                raise Refusal("proposal_expired")
            try:
                self.authorize(db, scope, approval.reviewer, decision_id)
            except DomainError:
                self.transition(db, scope, decision_id, "STALE", actor, "reviewer_revoked")
                raise
            snap = self.freshness(db, scope, d, actor)
            plan = TrainingPlan.model_validate(
                dump(snap.plan)
                | {"version": snap.plan.version + 1, "load_kg": d.proposal.action.after_kg}
            )
            self.write_version(db, scope, "plan", plan, snap.plan.version)
            receipt = Receipt(
                decision_id=decision_id,
                request_fingerprint=request_hash,
                idempotency_key=request.idempotency_key,
                approval_fingerprint=approval.fingerprint,
                prior_version=snap.plan.version,
                plan=plan,
                executed_at=timestamp(self.now().isoformat()),
                actor=actor,
            )
            db.execute(
                "INSERT INTO receipts VALUES(?,?,?,?,?,?,?)",
                (
                    *scope,
                    decision_id,
                    request.idempotency_key,
                    request_hash,
                    receipt.model_dump_json(),
                    plan.version,
                ),
            )
            self.transition(db, scope, decision_id, "APPLIED", actor, "execution_committed")
            self.audit(db, scope, actor, "plan_version_change", "approved_action", decision_id)
            self.audit(
                db,
                scope,
                actor,
                "execution_success",
                "applied",
                decision_id,
                approval_fingerprint=approval.fingerprint,
                plan_version=plan.version,
                request_fingerprint=request_hash,
            )
            self.invalidate(db, scope, actor, "plan_changed", exclude=decision_id)
            return receipt, True

    def write_version(self, db, scope, table, model, expected):
        db.execute(
            f"INSERT INTO {'plans' if table == 'plan' else 'policies'} VALUES(?,?,?,?)",
            (*scope, model.version, model.model_dump_json()),
        )
        cursor = db.execute(
            f"UPDATE {table}_current SET version=? WHERE tenant=? AND athlete=? AND version=?",
            (model.version, *scope, expected),
        )
        if cursor.rowcount != 1:
            raise RuntimeError("guarded_version_update_failed")

    def revise(self, scope, actor, table, request):
        with self.store.connection(write=True) as db:
            self.authorize(db, scope, actor)
            cls = TrainingPlan if table == "plan" else Policy
            current = cls.model_validate_json(self.current(db, table, scope)["body"])
            if current.version != request.expected_version:
                self.audit(db, scope, actor, "revision_conflict", "stale_version")
                raise Refusal("stale_version")
            changes = request.model_dump(exclude={"expected_version"})
            revised = cls.model_validate(dump(current) | changes | {"version": current.version + 1})
            self.write_version(db, scope, table, revised, current.version)
            self.audit(
                db,
                scope,
                actor,
                table + "_version_change",
                "explicit_coach_revision",
                **{table + "_version": revised.version},
            )
            self.invalidate(db, scope, actor, table + "_changed")
            return revised

    def revoke(self, scope, actor, reviewer):
        with self.store.connection(write=True) as db:
            self.authorize(db, scope, actor)
            # Only the primary synthetic coach administers assignments, not every reviewer.
            if actor != "coach" or actor == reviewer:
                self.audit(db, scope, actor, "authorization_failure", "revocation_not_authorized")
                raise Refusal("revocation_not_authorized", 403)
            if not db.execute(
                "SELECT 1 FROM assignments WHERE tenant=? AND athlete=? AND actor=?",
                (*scope, reviewer),
            ).fetchone():
                raise Refusal("reviewer_not_found", 404)
            db.execute(
                "DELETE FROM assignments WHERE tenant=? AND athlete=? AND actor=?",
                (*scope, reviewer),
            )
            self.audit(db, scope, actor, "reviewer_revocation", "revoked", reviewer=reviewer)
            for row in db.execute(
                "SELECT athlete,decision_id FROM approvals WHERE tenant=? AND athlete=? AND reviewer=?",
                (*scope, reviewer),
            ).fetchall():
                target = (scope[0], row["athlete"])
                if self.decision(db, target, row["decision_id"]).state == "APPROVED":
                    self.transition(
                        db, target, row["decision_id"], "STALE", actor, "reviewer_revoked"
                    )

    def read(self, scope, actor, resource, decision_id=None, limit=100):
        with self.store.connection(write=True) as db:
            self.authorize(db, scope, actor, decision_id)
            if resource == "athlete":
                return dict(
                    db.execute(
                        "SELECT * FROM athletes WHERE tenant=? AND athlete=?", scope
                    ).fetchone()
                )
            if resource == "context":
                return self.snapshot(db, scope, self.now())
            if resource in ("plan", "policy", "evidence"):
                cls = {"plan": TrainingPlan, "policy": Policy, "evidence": ImportedEvidence}[
                    resource
                ]
                return cls.model_validate_json(self.current(db, resource, scope)["body"])
            if resource == "evidences":
                return [
                    ImportedEvidence.model_validate_json(r[0])
                    for r in db.execute(
                        "SELECT body FROM evidence WHERE tenant=? AND athlete=? ORDER BY version DESC LIMIT ?",
                        (*scope, limit),
                    )
                ]
            if resource in ("plans", "policies"):
                cls = TrainingPlan if resource == "plans" else Policy
                return [
                    cls.model_validate_json(r[0])
                    for r in db.execute(
                        f"SELECT body FROM {resource} WHERE tenant=? AND athlete=? ORDER BY version DESC LIMIT ?",
                        (*scope, limit),
                    )
                ]
            if resource == "decision":
                return self.decision(db, scope, decision_id)
            if resource == "decisions":
                return [
                    self.decision(db, scope, r[0])
                    for r in db.execute(
                        "SELECT decision_id FROM decisions WHERE tenant=? AND athlete=? ORDER BY snapshot_id DESC LIMIT ?",
                        (*scope, limit),
                    )
                ]
            if resource == "receipt":
                row = db.execute(
                    "SELECT body FROM receipts WHERE tenant=? AND athlete=? AND decision_id=?",
                    (*scope, decision_id),
                ).fetchone()
                if not row:
                    raise Refusal("receipt_not_found", 404)
                return Receipt.model_validate_json(row[0])
            if resource == "audit":
                return [
                    AuditEvent.model_validate(dict(r) | {"details": json.loads(r["details"])})
                    for r in db.execute(
                        "SELECT * FROM audit WHERE tenant=? AND athlete=? AND (? IS NULL OR decision_id=?) ORDER BY id DESC LIMIT ?",
                        (*scope, decision_id, decision_id, limit),
                    )
                ]
            raise Refusal("resource_not_found", 404)
