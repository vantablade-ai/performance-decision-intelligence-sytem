"""Local authenticated demo API; all changes use the same service as the CLI."""

import json
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import Depends, FastAPI, Header, Query, Request
from fastapi import Path as ApiPath
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from engine.bootstrap import DEMO_TIME, ROOT, SCOPE, create_engine, load_evidence
from engine.config import configured_provider
from engine.models import (
    ApprovalRequest,
    Athlete,
    AuditEvent,
    Decision,
    ExecutionRequest,
    ImportedEvidence,
    PlanRevision,
    Policy,
    PolicyRevision,
    Receipt,
    Snapshot,
    TrainingPlan,
)
from engine.persistence import DomainError
from engine.sandbox import SandboxEdit, SandboxStart, build_evidence

ID = Annotated[str, ApiPath(min_length=1, max_length=100, pattern=r"^[A-Za-z0-9_.:-]+$")]
Limit = Annotated[int, Query(ge=1, le=100)]
# Public synthetic credential mapping, deliberately unsuitable for production.
CREDENTIALS = {
    "demo-coach-key": ("demo", "coach"),
    "demo-second-key": ("demo", "coach-2"),
    "demo-unassigned-key": ("demo", "unassigned"),
    "other-coach-key": ("other", "coach"),
}


class BodyLimit:
    def __init__(self, app, limit=512000):
        self.app, self.limit = app, limit

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] not in ("POST", "PUT", "PATCH"):
            return await self.app(scope, receive, send)
        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            body.extend(message.get("body", b""))
            if len(body) > self.limit:
                return await JSONResponse(status_code=413, content={"code": "body_too_large"})(
                    scope, receive, send
                )
            if not message.get("more_body", False):
                break
        sent = False

        async def replay():
            nonlocal sent
            if not sent:
                sent = True
                return {"type": "http.request", "body": bytes(body), "more_body": False}
            return await receive()

        await self.app(scope, replay, send)


def create_app(path=None, clock=None, provider=None):
    import os
    from functools import lru_cache

    app = FastAPI(
        title="Performance Decision Intelligence System",
        version="1.0.0",
        description="Synthetic strength-training decision lifecycle.",
    )
    app.add_middleware(BodyLimit)
    demo_dir = TemporaryDirectory(prefix="pdie-demo-")
    app.state.demo_directory = demo_dir
    app.state.demo_engine = None
    app.state.demo_instance = None
    app.state.demo_scenario = None
    scenario_lock = Lock()

    @lru_cache(maxsize=1)
    def base_engine():
        target = Path(path or os.environ.get("PDIE_DATABASE", "decision.db"))
        return create_engine(
            target, clock=clock or (lambda: DEMO_TIME), provider=provider or configured_provider()
        )

    def engine(tenant="demo"):
        return (app.state.demo_engine if tenant == "demo" else None) or base_engine()

    def identity(tenant: ID, x_demo_key: Annotated[str | None, Header(max_length=100)] = None):
        principal = CREDENTIALS.get(x_demo_key or "")
        if principal is None:
            raise DomainError("invalid_identity", 401)
        if principal[0] != tenant:
            source = engine(principal[0])
            with source.store.connection(write=True) as db:
                source.audit(
                    db,
                    (principal[0], "athlete-01"),
                    principal[1],
                    "authorization_failure",
                    "tenant_access_denied",
                )
            raise DomainError("tenant_access_denied", 403)
        return principal[1]

    Actor = Annotated[str, Depends(identity)]
    prefix = "/tenants/{tenant}/athletes/{athlete}"

    @app.exception_handler(DomainError)
    async def error(request: Request, exc: DomainError):
        return JSONResponse(status_code=exc.status, content={"code": exc.code})

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, exc: RequestValidationError):
        return JSONResponse(status_code=422, content={"code": "invalid_request"})

    @app.exception_handler(sqlite3.Error)
    async def storage(request: Request, exc: sqlite3.Error):
        return JSONResponse(status_code=503, content={"code": "storage_unavailable"})

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/ready")
    def ready():
        with engine().store.connection() as db:
            db.execute("SELECT 1 FROM tenants").fetchone()
        return {"status": "ready"}

    @app.get(prefix, response_model=Athlete)
    def athlete_get(tenant: ID, athlete: ID, actor: Actor):
        return engine(tenant).read((tenant, athlete), actor, "athlete")

    @app.get(prefix + "/evidence", response_model=ImportedEvidence)
    def evidence_get(tenant: ID, athlete: ID, actor: Actor):
        return engine(tenant).read((tenant, athlete), actor, "evidence")

    @app.get(prefix + "/evidence/history", response_model=list[ImportedEvidence])
    def evidence_history(tenant: ID, athlete: ID, actor: Actor, limit: Limit = 20):
        return engine(tenant).read((tenant, athlete), actor, "evidences", limit=limit)

    @app.post(prefix + "/evidence", status_code=201)
    def evidence_import(tenant: ID, athlete: ID, actor: Actor, evidence: ImportedEvidence):
        result = engine(tenant).import_evidence((tenant, athlete), actor, evidence)
        return JSONResponse(
            status_code=201 if result["status"] == "accepted" else 200, content=result
        )

    @app.get(prefix + "/observations", response_model=Snapshot)
    def observations(tenant: ID, athlete: ID, actor: Actor):
        return engine(tenant).read((tenant, athlete), actor, "context")

    @app.get(prefix + "/plan", response_model=TrainingPlan)
    def plan(tenant: ID, athlete: ID, actor: Actor):
        return engine(tenant).read((tenant, athlete), actor, "plan")

    @app.get(prefix + "/plans", response_model=list[TrainingPlan])
    def plans(tenant: ID, athlete: ID, actor: Actor, limit: Limit = 100):
        return engine(tenant).read((tenant, athlete), actor, "plans", limit=limit)

    @app.post(prefix + "/plan", status_code=201, response_model=TrainingPlan)
    def revise_plan(tenant: ID, athlete: ID, actor: Actor, revision: PlanRevision):
        return engine(tenant).revise((tenant, athlete), actor, "plan", revision)

    @app.get(prefix + "/policy", response_model=Policy)
    def policy(tenant: ID, athlete: ID, actor: Actor):
        return engine(tenant).read((tenant, athlete), actor, "policy")

    @app.get(prefix + "/policies", response_model=list[Policy])
    def policies(tenant: ID, athlete: ID, actor: Actor, limit: Limit = 100):
        return engine(tenant).read((tenant, athlete), actor, "policies", limit=limit)

    @app.post(prefix + "/policy", status_code=201, response_model=Policy)
    def revise_policy(tenant: ID, athlete: ID, actor: Actor, revision: PolicyRevision):
        return engine(tenant).revise((tenant, athlete), actor, "policy", revision)

    @app.post(prefix + "/reviewers/{reviewer}/revoke")
    def revoke(tenant: ID, athlete: ID, reviewer: ID, actor: Actor):
        engine(tenant).revoke((tenant, athlete), actor, reviewer)
        return {"status": "revoked"}

    @app.get(prefix + "/decisions", response_model=list[Decision])
    def decisions(tenant: ID, athlete: ID, actor: Actor, limit: Limit = 20):
        return engine(tenant).read((tenant, athlete), actor, "decisions", limit=limit)

    @app.post(prefix + "/decisions", status_code=201, response_model=Decision)
    def generate(tenant: ID, athlete: ID, actor: Actor):
        return engine(tenant).generate((tenant, athlete), actor)

    @app.get(prefix + "/decisions/{decision_id}", response_model=Decision)
    def decision(tenant: ID, athlete: ID, decision_id: ID, actor: Actor):
        return engine(tenant).read((tenant, athlete), actor, "decision", decision_id)

    @app.post(prefix + "/decisions/{decision_id}/approve", response_model=Decision)
    def approve(tenant: ID, athlete: ID, decision_id: ID, actor: Actor, review: ApprovalRequest):
        return engine(tenant).review(
            (tenant, athlete), actor, decision_id, review.proposal_fingerprint
        )

    @app.post(prefix + "/decisions/{decision_id}/reject", response_model=Decision)
    def reject(tenant: ID, athlete: ID, decision_id: ID, actor: Actor, review: ApprovalRequest):
        return engine(tenant).review(
            (tenant, athlete), actor, decision_id, review.proposal_fingerprint, approve=False
        )

    @app.post(prefix + "/decisions/{decision_id}/execute", response_model=Receipt, status_code=201)
    def execute(
        tenant: ID, athlete: ID, decision_id: ID, actor: Actor, execution: ExecutionRequest
    ):
        receipt, created = engine(tenant).execute((tenant, athlete), actor, decision_id, execution)
        return JSONResponse(
            status_code=201 if created else 200, content=receipt.model_dump(mode="json")
        )

    @app.get(prefix + "/decisions/{decision_id}/receipt", response_model=Receipt)
    def receipt(tenant: ID, athlete: ID, decision_id: ID, actor: Actor):
        return engine(tenant).read((tenant, athlete), actor, "receipt", decision_id)

    @app.get(prefix + "/audit", response_model=list[AuditEvent])
    def audit(tenant: ID, athlete: ID, actor: Actor, limit: Limit = 100):
        return engine(tenant).read((tenant, athlete), actor, "audit", limit=limit)

    @app.get(prefix + "/decisions/{decision_id}/audit", response_model=list[AuditEvent])
    def decision_audit(tenant: ID, athlete: ID, decision_id: ID, actor: Actor, limit: Limit = 100):
        return engine(tenant).read((tenant, athlete), actor, "audit", decision_id, limit)

    @app.get("/evaluation")
    def evaluation():
        report = ROOT / "docs/evaluation-results.json"
        if not report.exists():
            raise DomainError("evaluation_not_generated", 404)
        return json.loads(report.read_text())

    def demo_coach(x_demo_key: Annotated[str | None, Header(max_length=100)] = None):
        if x_demo_key != "demo-coach-key":
            raise DomainError("demo_coach_required", 403)
        current = engine()
        with current.store.connection(write=True) as db:
            current.authorize(db, SCOPE, "coach")
        return "coach"

    @app.post("/demo/scenarios/{scenario}", status_code=201)
    def reset(
        scenario: Literal["correction", "success"], actor: Annotated[str, Depends(demo_coach)]
    ):
        # Allocate a separate synthetic store; never delete or reset caller databases.
        instance_id = uuid4().hex
        fresh = create_engine(
            Path(demo_dir.name) / f"{instance_id}.db",
            clock=lambda: DEMO_TIME,
            decision_prefix=instance_id,
        )
        with scenario_lock:
            app.state.demo_engine = fresh
            app.state.demo_instance = instance_id
            app.state.demo_scenario = scenario
        return {"scenario": scenario, "status": "isolated_synthetic_context"}

    @app.get("/demo/context")
    def demo_context(actor: Annotated[str, Depends(demo_coach)]):
        with scenario_lock:
            return {
                "scenario": app.state.demo_scenario,
                "instance_id": app.state.demo_instance,
            }

    @app.post("/demo/sandbox/start", status_code=201)
    def sandbox_start(config: SandboxStart, actor: Annotated[str, Depends(demo_coach)]):
        instance_id = uuid4().hex
        fresh = create_engine(
            Path(demo_dir.name) / f"{instance_id}.db",
            clock=lambda: DEMO_TIME,
            decision_prefix=instance_id,
            sandbox=config,
        )
        with scenario_lock:
            app.state.demo_engine = fresh
            app.state.demo_instance = instance_id
            app.state.demo_scenario = "sandbox"
        return {"scenario": "sandbox", "instance_id": instance_id}

    @app.post("/demo/sandbox/evidence")
    def sandbox_edit(edit: SandboxEdit, actor: Annotated[str, Depends(demo_coach)]):
        with scenario_lock:
            if app.state.demo_scenario != "sandbox" or edit.instance_id != app.state.demo_instance:
                raise DomainError("sandbox_instance_changed")
            current = engine()
            prior = current.read(SCOPE, actor, "evidence")
            if prior.import_version != edit.expected_version:
                raise DomainError("stale_evidence_version")
            slots = prior.context.prescribed
            if len(edit.rows) != len(slots):
                raise DomainError("start_new_sandbox_to_change_prescription", 400)
            if len(prior.revisions) + len(edit.rows) > 400:
                raise DomainError("sandbox_history_limit", 409)
            policy = current.read(SCOPE, actor, "policy")
            config = SandboxStart(
                load_kg=slots[0].load_kg,
                reps=slots[0].reps,
                increment_kg=policy.increment_kg,
                require_velocity=policy.require_measured_velocity,
                rows=edit.rows,
            )
            evidence = build_evidence(config, prior=prior)
            return current.import_evidence(SCOPE, actor, evidence)

    @app.post("/demo/correction", status_code=201)
    def correct(actor: Annotated[str, Depends(demo_coach)]):
        return engine().import_evidence(SCOPE, actor, load_evidence("corrected"))

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(ROOT / "web/index.html")

    app.mount("/assets", StaticFiles(directory=ROOT / "web"), name="assets")
    return app


app = create_app()
