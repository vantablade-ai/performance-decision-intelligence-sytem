# Performance Decision Intelligence System · implementation report

**2026-12-20 · local implementation and offline verification**

## A. Executive summary

Implemented a performance decision system combining reliable athlete evidence, deterministic analytics and controlled AI. The functioning engine consumes typed actual exports from the Performance Data Reliability System, computes explicit deterministic strength-training observations, captures immutable decision contexts, asks a bounded AI provider to interpret or select an option, validates and records proposals, authenticates human review, and revalidates and executes an exact approved action transactionally.

The flagship result demonstrates the differentiator. The initial synthetic athlete produces 2,400 kg-reps, the system proposes 100 → 102.5 kg for a future squat session, and the coach approves it. A historical correction changes the third set to six repetitions and volume load to 2,200 kg-reps. Execution is refused as stale, the historical approval is retained, and the plan remains at 100 kg. A separate valid scenario applies the adjustment once and returns its original receipt on replay.

**87 automated tests passed, 9/9 lifecycle scenarios passed, and 26/26 independent evaluation cases passed.** No unauthorized plan modifications occurred in the evaluation cases. All four generated upstream evidence exports and both generated reports reproduced byte-for-byte. Uvicorn startup and actual ASGI behavior passed. Clean dependency installation and live browser rendering remain environment-blocked. The optional live-model adapter is implemented and fake-client tested. No paid APIs, deployment, pushes or sibling repository changes were performed.

## B. Implemented capability inventory

| Capability | Implementation |
|---|---|
| Upstream integration | Strict imported upstream data system summary, measurement view, current record, source revision and provenance contracts. Four reproducibly exported synthetic bundles, including correction, tombstone and estimated-repetition variant. |
| Evidence versioning | Local import versions, canonical content/import fingerprints, source-revision consistency and ordering, duplicate/stale handling, conflicting-version dispute, tombstone behavior, history and material invalidation. |
| Performance analytics | Matched measured external volume load, explicit prescribed/observed set completion and coverage, assessed authority/quality, mean and maximum measured set means, compatible individual reference, absolute/relative differences. |
| Coach policy | Versioned athlete/exercise-scoped external load increase, measured evidence and completion requirements, protocol/device compatibility, freshness, optional measured velocity, bounded increment, expiry and mandatory approval. |
| Snapshot | Immutable persisted full evidence, observations, references, plan/policy versions, constraints, options and methodology with canonical SHA-256 fingerprint. |
| Applied AI | Deterministic mock, optional explicit OpenAI adapter, constrained interpretation vocabulary, typed references, selected action ID, uncertainty, limitations, missing-information and confidence. Unknown references, missing required refs, fabricated numeric fields/actions/claims, malformed and oversized output and exceptions fail closed. |
| Decision lifecycle | PENDING_APPROVAL, APPROVED, REJECTED, STALE, EXPIRED, APPLIED, ABSTAINED, NO_ACTION, FAILED_VALIDATION and NOT_ANALYZED. Central transitions and persistence guards. |
| Authorization | Server-resolved synthetic keys, tenant-scoped athlete/actor assignments, active reviewer checks and revocation. |
| Approval | Immutable separate approval exact to proposal, snapshot, reviewer, timestamp and expiry; distinct explicit execution. |
| Execution | Serialized final transaction, current context revalidation, guarded plan version comparison, immutable plan history and atomic receipt/state/audit. Stable idempotency key and request fingerprint; authorized replay; conflict and rollback. |
| Auditing | Bounded named events, scope, actor, time, decision and version/fingerprint metadata, immutable lineage. Source import and conflict, reasoning, policy validation, approval, rejection, expiry, authorization, plan/policy changes, attempts, refusal, replay, execution and best-effort rollback diagnostics. |
| Evaluation | Typed independent case manifest, isolated databases, actual persisted-state assertions, positive and adversarial cases, JSON metrics. |
| Interfaces | Typed FastAPI routes, OpenAPI, local identity, bounded bodies/lists, stable errors, responsive HTML/CSS/JS and isolated demo scenario control. |
| Verification | Offline pytest, Ruff, compilation, repeatable generated data and reports, actual ASGI requests, Uvicorn startup, CI matrix configured. |

## C. Actual architecture

```mermaid
flowchart LR
    U[upstream data system evidence export + synthetic context] --> I[Typed import]
    I --> E[(Evidence versions)]
    E --> C[Deterministic analysis]
    P[(Plan and policy versions)] --> C
    C --> S[(Immutable snapshot)]
    S --> M[Mock or optional real provider]
    M --> V[Deterministic validation]
    V --> D[(Proposal)]
    D --> A[Authorized approval]
    A --> X[Explicit execute]
    E --> X
    P --> X
    X --> R{Serialized validation}
    R -->|Allowed| W[(Plan v+1, receipt, state and audit)]
    R -->|Blocked| B[(Refusal audit)]
```

`engine/service.py` coordinates the lifecycle. Pure analytics and policy are separated from provider reasoning and persistence. The provider call takes place after the immutable snapshot and request audit commit, outside the database writer transaction. A new transaction validates the current context when persisting a proposal. The final execution transaction rechecks the exact approval, current imported evidence, current plan and policy, reviewer and requester authorization, expiry, eligibility and idempotency. SQLite WAL, foreign keys, ten-second busy timeout, operation-scoped connections, guarded writes and immutable-history triggers enforce the local transaction model.

## D. Related engineering work inspected

All seven related local repositories were available. The actual inspected commit references are below. No remote repository action occurred.

| Repository | Local HEAD |
|---|---|
| performance-data-reliability-engine | `c93373b3847a8998e1c35effe0c39c4070ffec0f` |
| controlled-ai-decision-pipeline | `72e970ba955a979f3d24af8ae0a180519717d3f0` |
| backend-reliability-case-study | `bfc121cc7cbc28fbeefeb49460a47f7f7d52cc14` |
| reliable-data-intake-pipeline | `f4c8aabee5357d7738223000621ec5f07a08f0ff` |
| reliable-webhook-workflow | `a6489bf78a9aa615dc177cbb51fc02f4b001b9ff` |
| signal-to-content-automation-pipeline | `c8323ff5014d5745003e3baff4f95d52a4a4505a` |
| engineering-portfolio | `bd18ce06eb29c028fa56a6335816e1c32d0cf8ff` |

The upstream data system's actual models, analytics, ingestion, repository, schema, API, bootstrap, demo, fixtures, architecture, recorded output and verification were inspected closely. The Controlled AI Decision Pipeline's models, snapshot, policy, reasoning service, providers, audit repository, schema, architecture and test definitions were inspected. The related implementations supplied source patterns for revision-aware idempotency, transaction and retry control, state transitions, canonical hashes and provenance. See [infrastructure audit](infrastructure-audit.md) for individual paths, findings and pre-existing local worktree context.

## E. Reused engineering patterns

- Strict typed evidence and provider contracts with bounded stable errors.
- Explicit identity, source revisions, canonical fingerprints and conservative authority selection from upstream data system.
- Deterministic observations and immutable snapshot content hashing before provider invocation from the Controlled AI Decision Pipeline.
- Short-lived SQLite connections, explicit serialized transactions, immutable history and guarded compare-and-update.
- Request fingerprint/idempotency key, provider interface and deterministic test doubles.
- Temporary-database demonstration, actual-output JSON artifacts, Ruff/pytest/CI conventions and source-specific audit provenance.

## F. New engineering mechanisms

The system introduces explicit expected set completion and comparable individual reference context into performance-domain decision making. It maintains an independent, versioned imported-evidence stream while retaining actual upstream revision provenance. AI is constrained to specific coach-authorized options, with a vocabulary separating descriptive interpretation from physiological claims. Human approval is a separately persisted, exact cryptographic content link to the proposal, context and reviewer.

The new capability relative to the earlier Controlled AI Decision Pipeline is the continued validity check at execution and the actual local plan-state mutation. Historical corrections, policy change, direct coach revision and authorization revocation can invalidate a previously approved proposal. Concurrent and conflicting approved actions cannot both independently apply a change against the same plan version. A successful new plan version, current pointer, receipt, APPLIED transition and audit event commit together, and an injected failure after version insertion rolls everything back. Historical completion remains durable through later changes.

## G. Domain methodology and scientific boundaries

The initial synthetic prescription is three sets of eight repetitions at 100 kg. Matched measured load and reps yield 2,400 kg-reps. The corrected third set of six yields 2,200. The deleted or estimated-rep third set yields 1,600 from the remaining two eligible pairs. Set completion explicitly compares expected slot identity, measured load and measured reps. Missing, estimated, excluded, conflicting, incomparable and stale context are represented through per-reading quality, slot state and eligibility constraints.

Measured source velocities 0.60 and 0.50 m/s yield equal-weight mean 0.55 m/s and maximum observed set mean 0.60 m/s. Estimated third velocity is excluded. The explicitly compatible supplementary references 0.58, 0.56 and 0.57 m/s yield 0.57 m/s mean in a preceding 28-day window, absolute difference −0.02 m/s and relative difference approximately −3.51%. Zero denominators and unavailable comparisons yield null. Volume load is kg-reps, distinct from mechanical work or physiological stress. Descriptive velocity and completion do not determine fatigue, readiness or adaptation.

The initial coach-defined policy allows a 2.5 kg increase with complete measured load/rep slots at the current prescription, compatible exercise/device/protocol, no unresolved conflict, and fresh evidence. Measured velocity is optional in the flagship rule and can be required by versioned policy. The rule is illustrative synthetic policy. See [domain methodology](domain-methodology.md).

## H. Executable demonstration results

| Scenario | Verified outcome |
|---|---|
| A · correction after approval | 2,400 → 2,200 kg-reps; stale execution blocked; original approval preserved; plan v1 / 100 kg; regenerated decision NO_ACTION |
| B · unchanged eligible evidence | APPLIED; plan v2 / 102.5 kg; persisted receipt; identical replay returned original receipt |
| C · independent coach change | Coach changed load to 97.5 kg, v2; original approved execution blocked stale |
| D · insufficient measured evidence | Required third-set velocity estimated; ABSTAINED; plan v1 / 100 kg |
| E · unsupported model output | Fabricated reference rejected; FAILED_VALIDATION; no mutation |
| F · reviewer revocation | Prior approval retained; decision STALE; new execution refused |
| G · tombstone and stale replay | Current volume 1,600 kg-reps; older source export cannot restore; stale execution refused |
| H · concurrent same request | Four synchronized requests; one logical mutation, three equivalent replays; version 2 |
| I · transactional rollback | Trigger fails receipt insert after attempted version write; plan history, current pointer, receipt and lifecycle preserved; subsequent retry succeeds |

The demo code executes these operations and asserts each result against stored state. [Actual machine-readable demo output](demo-output.json).

## I. Test and evaluation results

| Check | Actual result |
|---|---|
| Ruff lint / formatting | Passed |
| Compilation | Passed |
| Pytest | **87 passed, 0 failed, 0 skipped** |
| Demo | **9/9 verified** |
| Evaluation | **26/26 passed**, all 10 categories represented |
| Expected and observed abstentions | 5 and 5 |
| Incorrect abstentions / incorrectly authorized actions | 0 / 0 |
| Invalid-reference handling / policy violations handled | 2/2 / 2/2 |
| Unauthorized plan modifications | 0 |
| Stale execution attempts blocked | 5/5 |
| Positive execution cases | 3/3 |
| Deterministic reproduction | Four evidence fixtures and two reports byte-identical after regeneration |
| ASGI API | Five tests passed |
| Uvicorn | Startup and graceful shutdown observed |
| JS | Syntax check passed |

Local runtime Python 3.14.4, FastAPI 0.162.0, Pydantic 2.14.1, Uvicorn 0.54.0, pytest 8.4.2, HTTPX 0.28.1 and Ruff 0.17.3. `pip check` reported no broken requirements. Package installation failed due restricted index access. Compatible installed packages were copied into this repository's independent ignored `.venv`; the subsequent `PIP_NO_INDEX=1 make install` completed with all pinned dependencies satisfied. Clean install and CI matrix 3.11–3.14 remain to be executed remotely. Actual loopback requests were blocked by sandbox socket permissions, and Chromium launch failed due missing shared libraries. No live model accuracy evaluation or paid API call. The adapter's request construction and local validation were tested with a fake SDK client.

[Verification record and environment details](verification.md) · [Evaluation methodology](evaluation.md) · [Actual evaluation JSON](evaluation-results.json).

## J. API endpoints

Base: `/tenants/{tenant}/athletes/{athlete}`. Tenant/actor resolution uses the `X-Demo-Key` header. The public demo keys map to server-owned identities and assignments.

| Method | Path |
|---|---|
| GET | `/health`, `/ready`, `/evaluation` |
| GET | base, base + `/evidence`, `/evidence/history`, `/observations` |
| POST | base + `/evidence` |
| GET | base + `/plan`, `/plans`, `/policy`, `/policies` |
| POST | base + `/plan`, `/policy`, `/reviewers/{reviewer}/revoke` |
| GET/POST | base + `/decisions` |
| GET | base + `/decisions/{decision_id}`, `/receipt` and `/audit` under that decision |
| POST | base + `/decisions/{decision_id}/approve`, `/reject`, `/execute` |
| GET | base + `/audit` |
| GET | `/`, `/assets/*`, `/docs`, `/openapi.json` |
| POST | `/demo/scenarios/{correction\|success}`, `/demo/correction` |

New writes return 201, equivalent replay 200, structured refusal 400/401/403/404/409/422/503 as applicable. Oversized request returns 413. API schema and authentication, state and receipt behavior are tested through actual ASGI calls.

## K. Visual interface

The FastAPI-served interface uses local HTML, CSS and JavaScript with responsive panels, set completion bars, quality-aware table, source references, performance metric cards, versioned plan, deterministic observations, constrained AI interpretation, proposal/review controls and explicit execution/replay controls. It displays the actual backend audit and generated evaluation summary. The correction control imports the actual newer upstream data system export. Scenario selection allocates a separate synthetic temporary store and preserves the base database. Decisions have unique identities across isolated resets. Every control uses the underlying API and text-safe DOM insertion. Browser asset delivery and API flow are verified, with rendering verification blocked by the local environment.

## L. Commands

```sh
make install    # fresh local venv install when package index is available
make check      # Ruff lint/format, compile, pytest
make test       # pytest
make demo       # A–I, docs/demo-output.json
make eval       # cases and docs/evaluation-results.json
make run        # http://127.0.0.1:8000
```

The repository-local environment is already populated for offline verification in this workspace. Reproduce source export from the same clean upstream data system commit with `.venv/bin/python scripts/export_evidence.py ../performance-data-reliability-engine`. Optional provider configuration is documented in the README.

## M. Repository organization

`engine/models.py` (contracts), `canonical.py` (fingerprints), `analytics.py` (calculations), `policy.py` (eligibility), `reasoning.py` (provider validation), `service.py` (lifecycle and execution), `schema.sql` and `persistence.py` (durable transaction boundaries), `api.py`/ `config.py` (transport and explicit provider setup), `bootstrap.py`, `demo.py`, `evaluation.py` (synthetic scenarios and harness).

`fixtures/evidence/` (source exports), `fixtures/evaluations/` (independent expected cases), `scripts/` (upstream export procedure), `tests/unit/`, `tests/integration/`, `tests/adversarial/` (behavioral verification), `web/` (local UI), `docs/` (technical documentation and reports), `.github/workflows/ci.yml` (configured offline checks).

## N. Engineering trade-offs

A synchronous service with a serialized local SQLite writer is inspectable and sufficient for the narrow synthetic plan-mutation surface. Provider invocation outside the transaction prevents external latency from holding a database lock. Full immutable snapshots simplify reconstruction at a storage cost. Strict output codes and server-owned numbers trade narrative flexibility for precise validation and factual provenance. A complete session export with separate source/import versions is straightforward to reason about, although production would require governed, authenticated synchronization and explicit watermarks. The fixed clock and demo identity mapping make repeatable local exploration possible. A production identity system, transactional store, deployment, privacy governance and real performance-science validation would require dedicated work.

## O. Remaining limitations and blocked verification

No known failing deterministic test or evaluation case. The local browser could not launch due missing shared libraries and loopback requests were denied by the sandbox. Clean dependency installation was prevented by index access. The configured CI matrix was not run remotely. Optional OpenAI installation and live model behavior were not verified, and real-model accuracy is not claimed. The local safety boundary covers latest successfully imported evidence and local SQLite state. It does not establish external data authenticity or distributed atomicity. The demo excludes clinical recommendations, diagnosis, injury/physiological readiness/fatigue prediction, causal adaptation inference, autonomous prescription, model training, real wearable/customer data, production authentication/deployment/load guarantees and validated performance improvement. See [limitations](limitations.md).

## P. Suggested inspection sequence

1. Read the README and run `make demo`. Inspect scenario A's original approval, stale state, 2,200 kg-reps and unchanged plan.
2. Inspect B, H and I in the generated JSON to understand replay, contention and rollback. Run `make eval` to see all independent case outcomes.
3. Inspect `fixtures/evidence/initial.json`, `corrected.json`, `deleted.json` and the source export script. Follow source revision 1 → 3 → 4 for set 3.
4. Read the typed boundary in `models.py`, material hash in `canonical.py`, and analytics/policy calculations. Compare reference outputs manually.
5. Read `service.py` methods `import_evidence`, `snapshot`, `generate`, `review`, `freshness`, `_execute` and `write_version`. Follow their SQLite constraints in `schema.sql`.
6. Read lifecycle and adversarial tests, especially barrier races, trigger-driven rollback, authorization and equivalent import behavior.
7. Run `make run` on a local system that permits loopback/browser access. Step through both isolated scenarios and inspect `/docs`.
8. Review the scientific limitations and commercial context to understand the implementation scope.

## Q. Industry applications

This implementation demonstrates reliable athlete-data consumption, performance analytics, constrained applied AI, human authorization and evidence-aware decision execution. Related performance products could implement similar version-aware review for an athlete-management platform, coaching workflow, strength and conditioning application, wearable integration, sports data product or performance analytics system. Adaptations require the real product's data, policies, scientific methodology, authentication, retention and integration contracts. The public industry examples inform the problem category. No customer relationship, funded demand, software defect or partnership is inferred. The implemented work advances VantaBlade's broader goal of improving human performance through engineering and AI.

## R. Engineering concepts

**Evidence versioning.** A source revision belongs to a particular provider record; the local import version orders the full evidence bundle. Source revisions 1, 3 and 4 for set 3 respectively establish the initial, corrected and tombstoned facts. `import_evidence` validates history and prevents a later local import token from rolling back an upstream tombstone. Content identity allows an equivalent higher import version to keep an existing approval valid. Inspect `canonical.py`, `ImportedEvidence` and the evidence/current tables.

**Decision context.** The snapshot is the complete decision-relevant environment at analysis time, including derived facts, reference, plan and policy. Its fingerprint excludes volatile capture time and equivalent delivery metadata. This lets `freshness` compare what was analyzed with what is locally current, independently of the provider's prose or confidence.

**Approval binding.** The proposal fingerprint includes exact action, snapshot, decision identity and lifetime. The approval fingerprint binds that proposal to the resolved reviewer and time. The request must match this approval before execution. Two decisions proposing the same nominal weight increase have distinct proposal identities. Inspect `review`, `Approval` and `_execute`.

**Time-of-check versus time-of-use.** An analysis can be correct when made and invalid when acted on. Scenario A makes this concrete. Approval-time verification is insufficient because the correction arrives afterward. The important check is inside the same local transaction that applies the action.

**Optimistic concurrency control.** Each immutable plan has a version. Approved proposals expect a particular version. The guarded current-pointer update includes `WHERE version=expected`; the engine also compares entire context before writing. SQLite's writer lock serializes final operations. A concurrent competing proposal is invalidated after the first commit. Scenario C and the competing-proposals race show the version guard.

**Idempotency.** The request key is stable and its fingerprint includes scope, resolved actor, decision identity, key and approval. A uniqueness constraint protects receipt identity. Equivalent authorized replay reads the original receipt, and a materially different request reusing a key conflicts. Scenario H exercises this with simultaneous requests.

**Transactional execution.** The plan version, pointer, receipt, state transition and audit are one local commit. Scenario I creates a database trigger that aborts receipt insertion after the plan write. SQLite rollback restores the pre-execution state. The valid retry can succeed without double adjustment. This is the difference between merely recording an approved intent and atomically applying a local state change.

**Evidence grounding.** Measurements have explicit provenance, quality and authority. Observations are server-calculated and link supporting evidence IDs. Interpretation can reference those observations and choose a permitted action. Unknown and inappropriate references, new numeric fields and unsupported interpretation codes are rejected. The narrow code vocabulary reduces arbitrary natural-language claims.

**Deterministic policy.** Eligibility is controlled by the versioned coach rule in `policy.py`. The provider cannot change the measured completion requirement, increment, protocol, freshness or mandatory approval. Even a HIGH confidence proposal with missing required measured velocity fails validation.

**Abstention.** Evidence may be insufficient or unsuitable for a proposed action. The provider can return ABSTAIN or INVESTIGATE, with a non-actionable state; known complete-but-ineligible work can return NO_CHANGE. Provider failures are separately represented as NOT_ANALYZED or FAILED_VALIDATION. This preserves the reason and permits later human review or reanalysis.

**AI evaluation.** The case manifest specifies independent expected outcomes before running the provider and service. Each case checks actual persisted plan version, load, receipt count, decision state and reason. Positive cases prevent a system that always abstains from passing. Adversarial cases test grounding, policy, stale context, authority and resilience. The metrics evaluate deterministic controls and mock behavior within these synthetic cases, without estimating real-model or coaching accuracy.

---

Implementation artifacts and documentation are present entirely within this repository. No external deployment, publication, push, sibling modification, real athlete data or paid-model call occurred.

## Subsequent verification and interface refinements

The original implementation results above are historical. Later refinements added stronger interpretation validation, scoped reviewer revocation and an interactive synthetic training sandbox. [CI run #27](https://github.com/vantablade-ai/performance-decision-intelligence-engine/actions/runs/50718062284) passed all four Python versions with 97 tests, nine lifecycle scenarios and 26 offline evaluation cases. Local dashboard rendering was confirmed before the expanded sandbox; full manual interaction with the expanded interface and live-model evaluation remain unverified. See [verification](verification.md) for the current record.
