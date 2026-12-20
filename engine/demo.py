"""Executable synthetic lifecycle scenarios; all outcomes asserted from persisted state."""

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier

from engine.bootstrap import COACH, DEMO_TIME, ROOT, SCOPE, SECOND, create_engine, load_evidence
from engine.models import ExecutionRequest, PlanRevision, PolicyRevision
from engine.persistence import DomainError
from engine.reasoning import MockProvider


class AdversarialProvider(MockProvider):
    name = "adversarial-fixture"

    def __init__(self, mode):
        self.mode = mode

    def analyze(self, snapshot):
        result = super().analyze(snapshot).model_dump()
        if self.mode == "unknown_reference":
            result["evidence_ids"].append("fabricated")
        elif self.mode == "invalid_action":
            result["action_id"] = "increase-by-50"
        elif self.mode == "causal_claim":
            result["interpretation"] = "velocity_proves_fatigue"
        elif self.mode == "fabricated_fact":
            result["volume_load"] = 9999
        elif self.mode == "missing_reference":
            result["evidence_ids"] = []
        elif self.mode == "high_confidence":
            result.update(
                classification="PROPOSE_CHANGE",
                interpretation="completion_supports_policy_option",
                action_id="increase-load",
                confidence="HIGH",
            )
        elif self.mode == "timeout":
            raise TimeoutError("fixture")
        elif self.mode == "exception":
            raise RuntimeError("fixture")
        elif self.mode == "malformed":
            return "{"
        elif self.mode == "oversized":
            return "x" * 65537
        return result


def plan(engine):
    return engine.read(SCOPE, COACH, "plan")


def generate(engine):
    return engine.generate(SCOPE, COACH)


def approve(engine, d=None, actor=COACH):
    d = d or generate(engine)
    assert d.state == "PENDING_APPROVAL"
    return engine.review(SCOPE, actor, d.proposal.decision_id, d.proposal.fingerprint)


def request(d, key="execution-1"):
    return ExecutionRequest(idempotency_key=key, approval_fingerprint=d.approval.fingerprint)


def execute(engine, d, key="execution-1", actor=COACH):
    return engine.execute(SCOPE, actor, d.proposal.decision_id, request(d, key))


def blocked(call):
    try:
        call()
    except DomainError as exc:
        return exc.code
    raise AssertionError("operation unexpectedly authorized")


def volume(engine):
    context = engine.read(SCOPE, COACH, "context")
    return next(
        o.value for o in context.analytics.observations if o.observation_id == "volume-load"
    )


def stored(engine, d):
    return engine.read(SCOPE, COACH, "decision", d.proposal.decision_id)


def state(engine, d):
    return stored(engine, d).state


def scenario(name, engine):
    if name == "A":
        before = volume(engine)
        d = approve(engine)
        assert plan(engine).load_kg == 100 and before == 2400
        engine.import_evidence(SCOPE, COACH, load_evidence("corrected"))
        after = volume(engine)
        code = blocked(lambda: execute(engine, d))
        assert (
            after == 2200
            and state(engine, d) == "STALE"
            and stored(engine, d).approval == d.approval
        )
        assert plan(engine).load_kg == 100
        assert (
            blocked(lambda: engine.read(SCOPE, COACH, "receipt", d.proposal.decision_id))
            == "receipt_not_found"
        )
        follow = generate(engine)
        assert follow.state == "NO_ACTION"
        return dict(
            initial_volume=before,
            corrected_volume=after,
            proposal=d.proposal.action.model_dump(),
            approval=d.approval.model_dump(),
            execution=code,
            state=state(engine, d),
            followup=follow.state,
        )
    if name == "B":
        d = approve(engine)
        receipt, created = execute(engine, d)
        replay, recreated = execute(engine, d)
        assert (
            created
            and not recreated
            and receipt == replay
            and plan(engine).version == 2
            and state(engine, d) == "APPLIED"
        )
        return dict(receipt=receipt.model_dump(), replay_identical=True, state=state(engine, d))
    if name == "C":
        d = approve(engine)
        engine.revise(SCOPE, COACH, "plan", PlanRevision(expected_version=1, load_kg=97.5))
        code = blocked(lambda: execute(engine, d))
        assert code == "decision_stale" and plan(engine).load_kg == 97.5
        return dict(execution=code, state=state(engine, d))
    if name == "D":
        engine.revise(
            SCOPE,
            COACH,
            "policy",
            PolicyRevision(expected_version=1, increment_kg=2.5, require_measured_velocity=True),
        )
        d = generate(engine)
        assert d.state == "ABSTAINED" and plan(engine).version == 1
        return dict(state=d.state, missing=d.snapshot.analytics.missing)
    if name == "E":
        engine.provider = AdversarialProvider("unknown_reference")
        d = generate(engine)
        assert d.state == "FAILED_VALIDATION" and plan(engine).version == 1
        return dict(state=d.state, reason=d.proposal.reason)
    if name == "F":
        d = approve(engine, actor=SECOND)
        engine.revoke(SCOPE, COACH, SECOND)
        code = blocked(lambda: execute(engine, d))
        assert code == "decision_stale" and plan(engine).version == 1
        return dict(execution=code, state=state(engine, d))
    if name == "G":
        d = approve(engine)
        engine.import_evidence(SCOPE, COACH, load_evidence("deleted"))
        replay = engine.import_evidence(SCOPE, COACH, load_evidence("corrected"))
        assert replay["status"] == "stale" and volume(engine) == 1600
        code = blocked(lambda: execute(engine, d))
        assert code == "decision_stale" and plan(engine).version == 1
        return dict(execution=code, older_import=replay["status"], volume=volume(engine))
    if name == "H":
        d = approve(engine)
        barrier = Barrier(4)

        def worker(_):
            barrier.wait(timeout=10)
            return execute(engine, d)

        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(worker, range(4)))
        assert sum(created for _, created in results) == 1 and all(
            r == results[0][0] for r, _ in results
        )
        assert plan(engine).version == 2
        return dict(requests=4, new_mutations=1, replays=3, receipt=results[0][0].model_dump())
    if name == "I":
        import sqlite3

        d = approve(engine)
        with engine.store.connection(write=True) as db:
            db.execute(
                "CREATE TRIGGER fail_receipt BEFORE INSERT ON receipts BEGIN SELECT RAISE(ABORT,'injected'); END"
            )
        try:
            execute(engine, d)
        except sqlite3.IntegrityError:
            pass
        else:
            raise AssertionError("fault failed to trigger")
        assert plan(engine).version == 1 and state(engine, d) == "APPROVED"
        assert len(engine.read(SCOPE, COACH, "plans")) == 1
        assert (
            blocked(lambda: engine.read(SCOPE, COACH, "receipt", d.proposal.decision_id))
            == "receipt_not_found"
        )
        with engine.store.connection(write=True) as db:
            db.execute("DROP TRIGGER fail_receipt")
        receipt, created = execute(engine, d)
        assert created and plan(engine).version == 2
        return dict(rollback_verified=True, retry_receipt=receipt.model_dump())
    raise ValueError("unknown_scenario")


def run():
    results = {}
    with TemporaryDirectory() as directory:
        for name in "ABCDEFGHI":
            engine = create_engine(Path(directory) / f"{name}.db", clock=lambda: DEMO_TIME)
            result = scenario(name, engine)
            results[name] = result | dict(
                final_plan=plan(engine).model_dump(),
                audit=[e.model_dump() for e in reversed(engine.read(SCOPE, COACH, "audit"))],
            )
    return {"provider": "mock-v1", "synthetic": True, "scenarios": results}


if __name__ == "__main__":
    output = json.dumps(run(), indent=2, sort_keys=True) + "\n"
    (ROOT / "docs/demo-output.json").write_text(output)
    print(output, end="")
