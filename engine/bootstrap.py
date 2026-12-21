import json
from datetime import UTC, datetime
from pathlib import Path

from engine.canonical import evidence_digest, import_digest
from engine.models import Assignment, Athlete, ImportedEvidence, Policy, Reviewer, TrainingPlan
from engine.service import Engine

ROOT = Path(__file__).resolve().parents[1]
SCOPE = ("demo", "athlete-01")
COACH = "coach"
SECOND = "coach-2"
DEMO_TIME = datetime(2026, 12, 2, 12, tzinfo=UTC)


def load_evidence(name="initial", tenant="demo"):
    body = json.loads((ROOT / "fixtures/evidence" / f"{name}.json").read_text())
    for item in [body["summary"], *body["records"], *body["revisions"]]:
        item["tenant"] = tenant
    return ImportedEvidence.model_validate(body)


def seed(engine, tenant="demo", sandbox=None):
    athlete = Athlete(tenant=tenant, athlete="athlete-01", name="Alex Synthetic")
    scope = (athlete.tenant, athlete.athlete)
    with engine.store.connection(write=True) as db:
        if db.execute("SELECT 1 FROM athletes WHERE tenant=? AND athlete=?", scope).fetchone():
            return
        db.execute("INSERT OR IGNORE INTO tenants VALUES(?)", (tenant,))
        db.execute("INSERT INTO athletes VALUES(?,?,?)", (*scope, athlete.name))
        for actor in (COACH, SECOND, "unassigned"):
            reviewer = Reviewer(tenant=tenant, actor=actor, active=True)
            db.execute(
                "INSERT INTO actors VALUES(?,?,?)",
                (reviewer.tenant, reviewer.actor, reviewer.active),
            )
        for actor in (COACH, SECOND):
            assignment = Assignment(
                tenant=tenant, athlete=athlete.athlete, actor=actor, active=True
            )
            db.execute(
                "INSERT INTO assignments VALUES(?,?,?)",
                (assignment.tenant, assignment.athlete, assignment.actor),
            )
        plan = TrainingPlan(
            tenant=tenant,
            athlete=scope[1],
            session="future-session-02",
            exercise="back-squat",
            version=1,
            load_kg=sandbox.load_kg if sandbox else 100,
            reps=sandbox.reps if sandbox else 8,
            sets=len(sandbox.rows) if sandbox else 3,
        )
        policy = Policy(
            tenant=tenant,
            athlete=scope[1],
            exercise="back-squat",
            version=1,
            permitted_action="increase_external_load",
            increment_kg=sandbox.increment_kg if sandbox else 2.5,
            required_sets=plan.sets,
            required_reps=plan.reps,
            max_evidence_age_days=30,
            expiry_seconds=3600,
            approval_required=True,
            device="rack-1",
            protocol="squat-mean-concentric",
            require_measured_velocity=sandbox.require_velocity if sandbox else False,
        )
        for table, model in (("plan", plan), ("policy", policy)):
            db.execute(
                f"INSERT INTO {'plans' if table == 'plan' else 'policies'} VALUES(?,?,?,?)",
                (*scope, 1, model.model_dump_json()),
            )
            db.execute(f"INSERT INTO {table}_current VALUES(?,?,1)", scope)
        # Seed evidence in this same transaction to avoid exposing an incomplete registry.
        if sandbox:
            from engine.sandbox import build_evidence

            evidence = build_evidence(sandbox, tenant)
        else:
            evidence = load_evidence(tenant=tenant)
        db.execute(
            "INSERT INTO evidence VALUES(?,?,?,?,?,?)",
            (
                *scope,
                1,
                evidence_digest(evidence),
                import_digest(evidence),
                evidence.model_dump_json(),
            ),
        )
        db.execute("INSERT INTO evidence_current VALUES(?,?,1,0)", scope)
        engine.audit(
            db,
            scope,
            COACH,
            "evidence_import",
            "synthetic_seed",
            import_version=1,
            evidence_fingerprint=evidence_digest(evidence),
        )


def create_engine(path, clock=None, provider=None, decision_prefix="d", sandbox=None):
    engine = Engine(path, clock=clock, provider=provider, decision_prefix=decision_prefix)
    seed(engine, sandbox=sandbox)
    seed(engine, "other")
    return engine
