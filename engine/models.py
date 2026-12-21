"""Strict local and Proof 01 wire contracts. All fixtures contain synthetic data."""

import hashlib
import json
from datetime import UTC, date, datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

ID = Annotated[str, Field(min_length=1, max_length=100, pattern=r"^[A-Za-z0-9_.:-]+$")]
RefID = Annotated[str, Field(min_length=1, max_length=350, pattern=r"^[A-Za-z0-9_.:-]+$")]
Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
Version = Annotated[int, Field(ge=1, le=2147483647)]
Load = Annotated[float, Field(ge=0, le=2000)]
Reps = Annotated[int, Field(ge=1, le=10000)]
Text = Annotated[str, Field(min_length=1, max_length=500)]


def timestamp(value: str) -> str:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None or parsed.utcoffset() is None or "T" not in value:
        raise ValueError("timezone_required")
    return parsed.astimezone(UTC).isoformat().replace("+00:00", "Z")


def calendar_date(value: str) -> str:
    return date.fromisoformat(value).isoformat()


Timestamp = Annotated[str, Field(max_length=40), AfterValidator(timestamp)]
Date = Annotated[str, Field(max_length=10), AfterValidator(calendar_date)]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, allow_inf_nan=False)


class Tenant(Model):
    tenant: ID


class Athlete(Tenant):
    athlete: ID
    name: Text


class Reviewer(Tenant):
    actor: ID
    active: bool


class Assignment(Reviewer):
    athlete: ID


class Exercise(Model):
    exercise: ID
    device: ID
    protocol: ID
    method: Literal["mean-concentric-set"]


class TrainingSession(Tenant):
    athlete: ID
    session: ID


class PrescribedSet(Model):
    set_id: ID
    reps: Reps
    load_kg: Load


Metric = Literal["external_load", "repetitions", "bar_velocity", "power", "heart_rate", "duration"]
Quality = Literal["measured", "estimated", "missing"]
QUALITY = Literal[
    "measured", "estimated", "missing", "conflicting", "excluded", "incomparable", "stale"
]
UNITS = dict(
    external_load=("kg", 2000),
    repetitions=("count", 10000),
    bar_velocity=("m/s", 20),
    power=("W", 10000),
    heart_rate=("bpm", 250),
    duration=("s", 86400),
)


class Measurement(Model):
    metric: Metric
    value: float | None
    unit: str = Field(max_length=10)
    quality: Quality

    @model_validator(mode="after")
    def check(self):
        unit, maximum = UNITS[self.metric]
        if unit != self.unit or (self.value is None) != (self.quality == "missing"):
            raise ValueError("invalid_unit_or_quality")
        if self.value is not None:
            if not (0 <= self.value <= maximum):
                raise ValueError("invalid_measurement_range")
            if self.metric == "repetitions" and self.value != int(self.value):
                raise ValueError("fractional_repetitions")
            if self.metric == "heart_rate" and self.value < 20:
                raise ValueError("invalid_heart_rate")
        return self


class Provenance(Model):
    provider: ID
    record: ID
    revision: Version
    device: ID
    protocol: ID


class MeasurementView(Provenance):
    timestamp: Timestamp
    measurement: Measurement
    authoritative: bool
    exclusion_reason: Literal["no_authority", "authority_mismatch"] | None

    @model_validator(mode="after")
    def authority(self):
        if self.authoritative != (self.exclusion_reason is None):
            raise ValueError("authority_mismatch")
        return self


class SourceRevision(Provenance):
    external_athlete: ID
    external_session: ID
    timestamp: Timestamp
    deleted: bool
    measurements: list[Measurement] = Field(max_length=12)

    @model_validator(mode="after")
    def check(self):
        unique([m.metric for m in self.measurements])
        if self.deleted and self.measurements:
            raise ValueError("tombstone_payload")
        return self


class CurrentRecord(TrainingSession):
    source: SourceRevision


class RevisionEntry(CurrentRecord):
    fingerprint: Digest
    delivery: ID

    @model_validator(mode="after")
    def check_fingerprint(self):
        content = json.dumps(
            self.source.model_dump(mode="json"),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        )
        if hashlib.sha256(content.encode()).hexdigest() != self.fingerprint:
            raise ValueError("source_fingerprint_mismatch")
        return self


class Summary(TrainingSession):
    volume_load_kg_reps: Annotated[float, Field(ge=0)] | None
    mean_bar_velocity_m_s: Annotated[float, Field(ge=0, le=20)] | None
    peak_bar_velocity_m_s: Annotated[float, Field(ge=0, le=20)] | None
    average_power_w: Annotated[float, Field(ge=0, le=10000)] | None
    duration_s: Annotated[float, Field(ge=0, le=86400)] | None
    quality_counts: dict[Quality, Annotated[int, Field(ge=0, le=10000)]]
    completeness: Annotated[float, Field(ge=0, le=1)] | None
    measured_fraction: Annotated[float, Field(ge=0, le=1)] | None
    excluded_measurements: int = Field(ge=0, le=10000)
    volume_sets_included: int = Field(ge=0, le=1000)
    volume_sets_incomplete: int = Field(ge=0, le=1000)
    provenance: dict[ID, Annotated[list[Provenance], Field(max_length=100)]] = Field(max_length=30)
    methodology: Text


class Association(Model):
    provider: ID
    record: ID
    set_id: ID


class IndividualReference(Exercise):
    reference_id: ID
    date: Date
    load_kg: Load
    velocity_m_s: float = Field(ge=0, le=20)


class Supplement(Exercise):
    session_date: Date
    associations: list[Association] = Field(max_length=50)
    prescribed: list[PrescribedSet] = Field(min_length=1, max_length=50)
    references: list[IndividualReference] = Field(max_length=100)
    note: Text

    @model_validator(mode="after")
    def check(self):
        unique([p.set_id for p in self.prescribed])
        unique([(a.provider, a.record) for a in self.associations])
        unique([r.reference_id for r in self.references])
        if not {a.set_id for a in self.associations} <= {p.set_id for p in self.prescribed}:
            raise ValueError("unknown_prescribed_set")
        return self


def unique(values):
    if len(values) != len(set(values)):
        raise ValueError("duplicate_identity")


class ImportedEvidence(Model):
    source_repository: Literal["vantablade-ai/performance-data-reliability-engine", "local-sandbox"]
    source_commit: Annotated[str, Field(pattern=r"^[0-9a-f]{40}$")] | None
    contract_version: Literal["proof01-summary-measurement-v1", "sandbox-measurement-v1"]
    export_method: Literal["scripts/export_evidence.py", "engine/sandbox.py"]
    import_version: Version
    summary: Summary
    views: list[MeasurementView] = Field(max_length=600)
    records: list[CurrentRecord] = Field(max_length=100)
    revisions: list[RevisionEntry] = Field(max_length=400)
    context: Supplement

    @model_validator(mode="after")
    def check(self):
        if self.source_repository == "local-sandbox":
            if (
                self.source_commit is not None
                or self.contract_version != "sandbox-measurement-v1"
                or self.export_method != "engine/sandbox.py"
            ):
                raise ValueError("invalid_sandbox_provenance")
        elif (
            self.source_commit is None
            or self.contract_version != "proof01-summary-measurement-v1"
            or self.export_method != "scripts/export_evidence.py"
        ):
            raise ValueError("invalid_upstream_provenance")
        identity = (self.summary.tenant, self.summary.athlete, self.summary.session)
        records = {(r.source.provider, r.source.record): r.source for r in self.records}
        unique([(r.source.provider, r.source.record) for r in self.records])
        history = {
            (r.source.provider, r.source.record, r.source.revision): r.source
            for r in self.revisions
        }
        unique([(r.source.provider, r.source.record, r.source.revision) for r in self.revisions])
        for r in [*self.records, *self.revisions]:
            if (r.tenant, r.athlete, r.session) != identity:
                raise ValueError("cross_context_record")
        for key, s in records.items():
            if history.get((*key, s.revision)) != s or any(
                k[:2] == key and k[2] > s.revision for k in history
            ):
                raise ValueError("unresolved_current_revision")
        if any(k[:2] not in records for k in history):
            raise ValueError("unresolved_history")
        expected = {
            (s.provider, s.record, m.metric): (s, m)
            for s in records.values()
            if not s.deleted
            for m in s.measurements
        }
        unique([(v.provider, v.record, v.measurement.metric) for v in self.views])
        for v in self.views:
            pair = expected.pop((v.provider, v.record, v.measurement.metric), None)
            if pair is None:
                raise ValueError("unresolved_measurement")
            s, m = pair
            if (v.revision, v.device, v.protocol, v.timestamp, v.measurement) != (
                s.revision,
                s.device,
                s.protocol,
                s.timestamp,
                m,
            ):
                raise ValueError("measurement_source_mismatch")
        if expected:
            raise ValueError("missing_measurement_views")
        for refs in self.summary.provenance.values():
            unique([(r.provider, r.record, r.revision) for r in refs])
            for ref in refs:
                s = records.get((ref.provider, ref.record))
                if s is None or (s.revision, s.device, s.protocol) != (
                    ref.revision,
                    ref.device,
                    ref.protocol,
                ):
                    raise ValueError("unresolved_summary_provenance")
        return self


class TrainingPlan(Tenant):
    athlete: ID
    session: ID
    exercise: ID
    version: Version
    load_kg: Load
    reps: Reps
    sets: int = Field(ge=1, le=50)


class Policy(Tenant):
    athlete: ID
    exercise: ID
    version: Version
    permitted_action: Literal["increase_external_load"]
    increment_kg: float = Field(ge=0.1, le=10)
    required_sets: int = Field(ge=1, le=50)
    required_reps: Reps
    max_evidence_age_days: int = Field(ge=1, le=90)
    expiry_seconds: int = Field(ge=1, le=86400)
    approval_required: Literal[True]
    device: ID
    protocol: ID
    require_measured_velocity: bool


class ObservedSet(Model):
    set_id: ID
    prescribed_reps: Reps
    prescribed_load_kg: Load
    reps: int | None
    load_kg: Load | None
    velocity_m_s: float | None
    quality: QUALITY
    measurement_quality: dict[Metric, QUALITY]
    status: Literal["complete", "incomplete", "missing", "unresolved"]
    evidence_ids: list[RefID]


class Observation(Model):
    observation_id: ID
    value: float | None
    unit: Literal["kg-reps", "count", "fraction", "m/s", "percent"]
    method: Text
    evidence_ids: list[RefID] = Field(max_length=700)


class AnalyticsResult(Model):
    sets: list[ObservedSet]
    observations: list[Observation]
    missing: list[RefID]
    reference_ids: list[RefID]
    evidence_ids: list[RefID]
    complete: bool
    comparable: bool


class Action(Model):
    action_id: Literal["increase-load"]
    action_type: Literal["increase_external_load"]
    before_kg: Load
    after_kg: Load

    @model_validator(mode="after")
    def increase(self):
        if self.after_kg <= self.before_kg:
            raise ValueError("nonincreasing_action")
        return self


class Snapshot(Model):
    tenant: ID
    athlete: ID
    evidence_fingerprint: Digest
    evidence: ImportedEvidence
    plan: TrainingPlan
    policy: Policy
    analytics: AnalyticsResult
    options: list[Action]
    constraints: list[ID]
    methodology: Literal["strength-v1"]
    limitations: list[Text]
    captured_at: Timestamp
    fingerprint: Digest


Classification = Literal["NO_CHANGE", "INVESTIGATE", "ABSTAIN", "PROPOSE_CHANGE", "NOT_ANALYZED"]
State = Literal[
    "PENDING_APPROVAL",
    "APPROVED",
    "REJECTED",
    "STALE",
    "EXPIRED",
    "APPLIED",
    "ABSTAINED",
    "NO_ACTION",
    "FAILED_VALIDATION",
    "NOT_ANALYZED",
]


class Interpretation(Model):
    classification: Classification
    observation_ids: list[ID] = Field(max_length=20)
    evidence_ids: list[RefID] = Field(max_length=700)
    interpretation: Literal[
        "completion_supports_policy_option",
        "completion_criteria_unmet",
        "insufficient_evidence",
        "review_context",
        "analysis_unavailable",
    ]
    action_id: Literal["increase-load"] | None
    uncertainty: Literal["limited", "substantial"]
    limitations: list[
        Literal[
            "synthetic_policy",
            "descriptive_only",
            "missing_measurements",
            "no_physiological_inference",
        ]
    ] = Field(max_length=4)
    missing_information: list[RefID] = Field(max_length=250)
    confidence: Literal["LOW", "MEDIUM", "HIGH"]

    @model_validator(mode="after")
    def check(self):
        unique(self.observation_ids)
        unique(self.evidence_ids)
        unique(self.missing_information)
        unique(self.limitations)
        if (self.classification == "PROPOSE_CHANGE") != (self.action_id is not None):
            raise ValueError("invalid_action_classification")
        return self


class Proposal(Model):
    decision_id: ID
    snapshot_fingerprint: Digest
    action: Action | None
    interpretation: Interpretation | None
    provider: ID
    provider_model: ID | None
    reason: ID
    created_at: Timestamp
    expires_at: Timestamp
    fingerprint: Digest


class Approval(Model):
    decision_id: ID
    reviewer: ID
    proposal_fingerprint: Digest
    snapshot_fingerprint: Digest
    approved_at: Timestamp
    expires_at: Timestamp
    fingerprint: Digest


class Decision(Model):
    tenant: ID
    athlete: ID
    proposal: Proposal
    state: State
    snapshot: Snapshot
    approval: Approval | None


class ExecutionRequest(Model):
    idempotency_key: ID
    approval_fingerprint: Digest


class Receipt(Model):
    decision_id: ID
    request_fingerprint: Digest
    idempotency_key: ID
    approval_fingerprint: Digest
    prior_version: Version
    plan: TrainingPlan
    executed_at: Timestamp
    actor: ID


class AuditDetails(Model):
    import_version: Version | None = None
    evidence_fingerprint: Digest | None = None
    plan_version: Version | None = None
    policy_version: Version | None = None
    snapshot_fingerprint: Digest | None = None
    proposal_fingerprint: Digest | None = None
    approval_fingerprint: Digest | None = None
    request_fingerprint: Digest | None = None
    reviewer: ID | None = None


class AuditEvent(Model):
    id: int
    tenant: ID
    athlete: ID
    actor: ID
    decision_id: ID | None
    event: ID
    code: ID
    at: Timestamp
    details: AuditDetails


class PlanRevision(Model):
    expected_version: Version
    load_kg: Load


class PolicyRevision(Model):
    expected_version: Version
    increment_kg: float = Field(ge=0.1, le=10)
    require_measured_velocity: bool


class ApprovalRequest(Model):
    proposal_fingerprint: Digest
