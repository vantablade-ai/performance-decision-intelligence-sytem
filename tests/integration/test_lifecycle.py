import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier

import pytest

from engine.bootstrap import COACH, SCOPE, SECOND, load_evidence
from engine.demo import approve, execute, generate, plan, request, scenario, state, stored
from engine.models import PlanRevision, PolicyRevision
from engine.persistence import DomainError
from engine.service import Engine


@pytest.mark.parametrize("name", list("ABCDEFGHI"))
def test_flagship_scenarios(engine, name):
    assert scenario(name, engine)


def test_duplicate_and_equivalent_new_import_preserve_approval(engine):
    d = approve(engine)
    initial = load_evidence()
    assert engine.import_evidence(SCOPE, COACH, initial)["status"] == "duplicate"
    equivalent = initial.model_copy(update={"import_version": 2})
    assert engine.import_evidence(SCOPE, COACH, equivalent)["status"] == "accepted"
    assert state(engine, d) == "APPROVED"
    assert engine.read(SCOPE, COACH, "context").fingerprint == d.snapshot.fingerprint
    assert execute(engine, d)[0].plan.load_kg == 102.5


def test_same_version_conflict_blocks_and_preserves_history(engine):
    d = approve(engine)
    correction = load_evidence("corrected").model_copy(update={"import_version": 1})
    with pytest.raises(DomainError, match="evidence_conflict"):
        engine.import_evidence(SCOPE, COACH, correction)
    assert state(engine, d) == "STALE"
    assert stored(engine, d).approval == d.approval
    assert engine.read(SCOPE, COACH, "evidence") == load_evidence()
    assert engine.generate(SCOPE, COACH).state == "ABSTAINED"
    engine.import_evidence(SCOPE, COACH, load_evidence("corrected"))
    assert engine.generate(SCOPE, COACH).state == "NO_ACTION"


def test_new_import_cannot_roll_back_source_tombstone(engine):
    engine.import_evidence(SCOPE, COACH, load_evidence("deleted"))
    older = load_evidence("initial").model_copy(update={"import_version": 4})
    with pytest.raises(DomainError, match="source_revision_conflict"):
        engine.import_evidence(SCOPE, COACH, older)
    assert engine.read(SCOPE, COACH, "evidence").import_version == 3


def test_older_conflict_does_not_invalidate_current(engine):
    initial = load_evidence()
    engine.import_evidence(SCOPE, COACH, initial.model_copy(update={"import_version": 2}))
    d = approve(engine)
    correction = load_evidence("corrected").model_copy(update={"import_version": 1})
    with pytest.raises(DomainError, match="evidence_conflict"):
        engine.import_evidence(SCOPE, COACH, correction)
    assert state(engine, d) == "APPROVED"
    assert execute(engine, d)[1]


def test_approval_expiry(engine, clock):
    d = approve(engine)
    clock.now += timedelta(hours=1)
    with pytest.raises(DomainError, match="proposal_expired"):
        execute(engine, d)
    assert stored(engine, d).state == "EXPIRED" and stored(engine, d).approval == d.approval
    assert plan(engine).version == 1


def test_wrong_proposal_and_approval_binding(engine):
    pending = generate(engine)
    with pytest.raises(DomainError, match="proposal_binding_or_state"):
        engine.review(SCOPE, COACH, pending.proposal.decision_id, "0" * 64)
    assert state(engine, pending) == "PENDING_APPROVAL"
    d = approve(engine, pending)
    with pytest.raises(DomainError, match="approval_binding"):
        engine.execute(
            SCOPE,
            COACH,
            d.proposal.decision_id,
            request(d).model_copy(update={"approval_fingerprint": "0" * 64}),
        )
    assert plan(engine).version == 1


def test_reject_state_is_terminal(engine):
    d = generate(engine)
    rejected = engine.review(
        SCOPE, COACH, d.proposal.decision_id, d.proposal.fingerprint, approve=False
    )
    assert rejected.state == "REJECTED"
    with pytest.raises(DomainError):
        engine.review(SCOPE, COACH, d.proposal.decision_id, d.proposal.fingerprint)
    assert plan(engine).version == 1


def test_actor_isolation_and_receipt_auth(engine):
    d = approve(engine)
    receipt, _ = execute(engine, d)
    with pytest.raises(DomainError, match="actor_not_authorized"):
        execute(engine, d, actor="unassigned")
    with pytest.raises(DomainError, match="actor_not_authorized"):
        engine.read(SCOPE, "unassigned", "receipt", d.proposal.decision_id)
    with pytest.raises(DomainError, match="decision_not_found"):
        engine.read(("other", "athlete-01"), COACH, "decision", d.proposal.decision_id)
    assert engine.read(("other", "athlete-01"), COACH, "plan").version == 1
    assert engine.read(SCOPE, COACH, "receipt", d.proposal.decision_id) == receipt


def test_idempotency_conflicts_and_applied_history(engine):
    d = approve(engine)
    receipt, _ = execute(engine, d)
    with pytest.raises(DomainError, match="idempotency_conflict"):
        engine.execute(
            SCOPE,
            COACH,
            d.proposal.decision_id,
            request(d).model_copy(update={"approval_fingerprint": "0" * 64}),
        )
    with pytest.raises(DomainError, match="decision_applied"):
        execute(engine, d, key="different")
    engine.import_evidence(SCOPE, COACH, load_evidence("corrected"))
    assert stored(engine, d).state == "APPLIED"
    assert execute(engine, d) == (receipt, False)


def test_competing_approved_decisions_race(engine):
    first, second = approve(engine), approve(engine)
    barrier = Barrier(2)

    def worker(d):
        barrier.wait(timeout=10)
        try:
            return execute(engine, d, key=d.proposal.decision_id)[1]
        except DomainError as exc:
            assert exc.code == "decision_stale"
            return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sum(pool.map(worker, [first, second])) == 1
    assert {state(engine, first), state(engine, second)} == {"APPLIED", "STALE"}
    assert len(engine.read(SCOPE, COACH, "plans")) == 2


def test_reopen_and_database_integrity(engine, clock):
    d = approve(engine)
    receipt, _ = execute(engine, d)
    reopened = Engine(engine.store.path, clock=clock)
    assert reopened.read(SCOPE, COACH, "receipt", d.proposal.decision_id) == receipt
    with reopened.store.connection() as db:
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        assert db.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
        assert db.execute("PRAGMA foreign_keys").fetchone()[0] == 1


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE snapshots SET fingerprint='altered'",
        "DELETE FROM audit",
        "UPDATE evidence SET body='altered'",
        "UPDATE plans SET body='altered'",
        "DELETE FROM policies",
        "UPDATE approvals SET body='altered'",
        "DELETE FROM receipts",
        "UPDATE decisions SET proposal='altered'",
        "UPDATE decisions SET state='PENDING_APPROVAL'",
    ],
)
def test_immutable_history_and_state_constraints(engine, sql):
    d = approve(engine)
    execute(engine, d)
    with pytest.raises(sqlite3.IntegrityError):
        with engine.store.connection(write=True) as db:
            db.execute(sql)
    assert state(engine, d) == "APPLIED"


def test_invalid_cross_tenant_import(engine):
    with pytest.raises(DomainError, match="identity_mismatch"):
        engine.import_evidence(SCOPE, COACH, load_evidence(tenant="other"))


def test_policy_revision_and_stale_plan_guard(engine):
    d = approve(engine)
    engine.revise(
        SCOPE,
        COACH,
        "policy",
        PolicyRevision(expected_version=1, increment_kg=5, require_measured_velocity=False),
    )
    assert state(engine, d) == "STALE"
    engine.revise(SCOPE, COACH, "plan", PlanRevision(expected_version=1, load_kg=97.5))
    with pytest.raises(DomainError, match="stale_version"):
        engine.revise(SCOPE, COACH, "plan", PlanRevision(expected_version=1, load_kg=95))
    assert plan(engine).load_kg == 97.5


def test_context_change_during_provider_call(engine):
    from engine.reasoning import MockProvider

    class CorrectingProvider(MockProvider):
        def analyze(self, snapshot):
            engine.import_evidence(SCOPE, COACH, load_evidence("corrected"))
            return super().analyze(snapshot)

    engine.provider = CorrectingProvider()
    d = generate(engine)
    assert d.state == "STALE" and d.proposal.reason == "context_changed_during_reasoning"
    assert plan(engine).version == 1


def test_revoked_approver_rechecked_at_execution(engine):
    d = approve(engine, actor=SECOND)
    # Simulate an independent authorization administration update.
    with engine.store.connection(write=True) as db:
        db.execute("UPDATE actors SET active=0 WHERE tenant=? AND actor=?", ("demo", SECOND))
    with pytest.raises(DomainError, match="actor_not_authorized"):
        execute(engine, d)
    assert state(engine, d) == "STALE"
    assert plan(engine).version == 1


def test_reviewer_revocation_is_primary_coach_only_and_athlete_scoped(engine):
    d = approve(engine, actor=SECOND)
    with engine.store.connection(write=True) as db:
        db.execute("INSERT INTO athletes VALUES('demo','athlete-02','Second synthetic athlete')")
        db.execute("INSERT INTO assignments VALUES('demo','athlete-02',?)", (SECOND,))
    for actor, target in ((SECOND, COACH), (COACH, COACH)):
        with pytest.raises(DomainError, match="revocation_not_authorized"):
            engine.revoke(SCOPE, actor, target)
    assert state(engine, d) == "APPROVED"
    engine.revoke(SCOPE, COACH, SECOND)
    assert state(engine, d) == "STALE"
    with pytest.raises(DomainError, match="actor_not_authorized"):
        engine.read(SCOPE, SECOND, "athlete")
    assert engine.read(("demo", "athlete-02"), SECOND, "athlete")["athlete"] == "athlete-02"
    assert engine.read(("other", "athlete-01"), SECOND, "athlete")["tenant"] == "other"
    assert stored(engine, d).approval == d.approval
    assert plan(engine).version == 1
