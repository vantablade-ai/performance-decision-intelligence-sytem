# Architecture

## System overview

```mermaid
flowchart LR
    P1[upstream data system normalized source export] --> I[Typed evidence import]
    S[Synthetic prescribed sets and references] --> I
    I --> V[(Versioned local SQLite evidence)]
    V --> A[Deterministic strength analytics]
    P[(Plan and coach policy versions)] --> A
    A --> SNAP[Immutable snapshot and eligible options]
    SNAP --> AI[Bounded reasoning provider]
    AI --> VALID[Strict schema and deterministic validation]
    VALID --> D[(Persisted proposal)]
    D --> H[Authorized human review]
    H --> X[Explicit execution request]
    V --> X
    P --> X
    X --> R{Final serialized revalidation}
    R -->|Valid| W[Atomic plan version and receipt]
    R -->|Invalid| B[Audited refusal]
    W --> AUDIT[(Persistent audit history)]
    B --> AUDIT
```

The local FastAPI/SQLite service owns the domain boundary. The CLI, tests, evaluation harness and browser all use `Engine` from `engine/service.py`. No browser actions bypass the backend. The UI is served as static HTML/CSS/JS and uses same-origin fetch.

| Module | Responsibility |
|---|---|
| `models.py` | Strict bounded upstream data system and local contracts. Source hash and cross-record/view consistency, finite numbers, units, aware timestamps, unique IDs. Separate typed measured facts, observations, actions, plans, policy, snapshots, approvals and receipts. |
| `canonical.py` | Application-defined canonical JSON and decision-relevant evidence fingerprints |
| `analytics.py` | Deterministic expected-set metrics, measurement quality and historical comparability |
| `policy.py` | Bounded deterministic eligibility, current synthetic coach policy |
| `reasoning.py` | Provider interface, mock, opt-in OpenAI, output and reference validation |
| `service.py` | Import, snapshot creation, reasoning lifecycle, authorization, exact review, execution, independent version changes, read queries |
| `schema.sql`, `persistence.py` | Referential constraints, immutable history, transition guards, short-lived connections, WAL and explicit transactions |
| `bootstrap.py` | Fixed synthetic registry, shared fixture loading, initial plan/policy and scope |
| `demo.py`, `evaluation.py` | Executable A–I scenarios, independent case manifest and state-based metrics |
| `api.py`, `config.py`, `web/` | Bounded transport, local identity, explicit provider configuration and responsive demonstration |

## Import stream and canonicalization

The local evidence stream is scoped to tenant/athlete and the historical session `session-01`. It consumes a full upstream data system export bundle. Its local import version is a positive monotonic ordering token for that bundle. Source revision identifiers independently order each upstream provider record. A bundle can contain many source revisions, including tombstones. Valid bundles must preserve previous accepted source-revision contents, and current source versions cannot move backward. The source revision fingerprint uses the upstream canonical representation with UTC ISO timestamps. Every live source reading has a corresponding matching view. Upstream measurement authority is carried in the view. Structural validation cannot independently establish that an authorized importer supplied the true upstream data.

| Import condition | Persisted behavior |
|---|---|
| First/newer valid bundle | Immutable row and atomic current pointer. Material change invalidates outstanding decisions. |
| Equivalent same-version replay | Existing current pointer preserved and duplicate audited. |
| Newer materially equivalent bundle | New local version, same material fingerprint. Existing eligible proposals remain valid unless a conflict was resolved. |
| Older unseen version | Audited stale disposition, no state change. A previously known equivalent version is reported duplicate. |
| Same version, materially conflicting bundle | Audit input version/fingerprint, keep first accepted history, mark current evidence disputed if the conflict concerns current version, invalidate outstanding decisions. A higher valid bundle can clear the dispute. |
| Newer local version but source regression or changed historical source revision | Rejected with bounded audit code. |
| Tombstone | Source record and history retained, deleted readings unavailable. Older bundle cannot restore the record. Only a higher valid source revision may restore. |
| Schema or unresolved identities | Strict validation or service rejection; no current pointer advance. API schema failures return 422. |

Canonical JSON uses UTF-8, sorted object keys, compact separators, finite numbers and normalized UTC timestamp strings. Evidence content identity includes source commit and contract, current records and views, upstream summary and provenance, and supplementary decision-relevant set/reference context. Unordered top-level records, views, summary provenance arrays, associations, prescribed slots and references are sorted canonically. Source record measurement arrays preserve source ordering. Local import version, export-method label, revision-delivery history and supplementary note are excluded from material content identity. The distinct import hash includes sorted immutable revision contents/fingerprints and import version, excluding delivery labels. This separates new transport/history information from changed current evidence.

The snapshot fingerprint contains the material evidence fingerprint, deterministic analytics (including evidence and reference IDs), plan, policy, options, constraints, methodology and limitations. The capture timestamp and full transport bundle are excluded from content identity, while the complete original bundle/version is retained in the immutable snapshot row and foreign key. Freshness eligibility can change the applicable fingerprint as time passes. A snapshot created after an equivalent import may have a new local import version and the same content fingerprint.

The SHA-256 values are deterministic comparisons and links, with no source-authentication or privileged-admin tamper-resistance guarantee.

## Persistence and failure boundaries

Each operation opens a connection with a ten-second busy timeout, foreign keys enabled and explicit `BEGIN` or `BEGIN IMMEDIATE`. WAL allows SQLite's supported reader/writer behavior. Authorized reads use short serialized transactions when they may need to record an authorization refusal. All mutable operations use the writer lock. The provider is called outside the transaction after an immutable snapshot and reasoning request are committed. The provider receives a deep copy of the immutable server snapshot, protecting local deterministic facts from in-process provider mutation. A second transaction checks authority and snapshot freshness before persisting a proposal. If the process disappears while a provider is in flight the snapshot/request remain inspectable; there is no automatic retry.

The schema stores tenant/athlete-scoped immutable evidence, version history for plans/policies, snapshots with composite references into those histories, decisions with immutable proposal body and mutable state, approvals, receipts and append-only audit. Composite foreign keys constrain identity and version references. Triggers guard immutable records, state transitions and approval/receipt presence. State transitions are checked in application code as well. Version pointer updates use `WHERE version=expected`; a failure rolls back.

Expected preflight refusals commit only bounded audit/invalidations. Integrity failures and unexpected exceptions roll back. Execution writes plan version, current pointer, receipt, lifecycle state and audit together. An authorized idempotent replay reads the original receipt in the serialized transaction. A completed historical receipt is retained through later evidence corrections and policies.

Audit stores ordered IDs, timestamp, actor, tenant, athlete, optional decision identity, controlled event/reason and bounded structured details such as version/fingerprint/reviewer. Evidence imports and conflict outcomes are traced, as are snapshot and proposal creation, approvals, rejections, expiry, revocation, attempts, policy/plan versions, replay, execution and rollback diagnostics. Historical inputs and normalized accepted provider output are reconstructed through linked records. Rejected raw provider text and credentials are deliberately omitted. Schema-rejected HTTP bodies are never persisted. See [decision lifecycle](decision-lifecycle.md) for binding and transitions.

## Provider boundary

The offline mock selects an available option or appropriate no-action/abstention output. Provider results have classification, observation/evidence references, constrained interpretation, selected action ID, uncertainty, limitations, known missing information and confidence. The real provider receives only deterministic observation objects, missing-slot labels, constraints and supplied options. No free-form supplementary note or unrelated credentials enter the prompt. IDs are treated as data. Local validation is mandatory even with a provider schema. Unknown or irrelevant evidence references, missing required references, extra numeric claims, unsupported interpretation codes and action IDs, and policy violations produce a durable non-actionable decision. Provider failures are audited with finite codes. Output is bounded to 65,536 bytes, and the optional OpenAI adapter requests JSON Schema output, one request with 20-second SDK timeout, retries disabled and max completion tokens. There are no tools or database mutation callbacks.

The constrained schema intentionally trades expressiveness for inspectable factual and authority boundaries. Semantic correctness beyond the implemented code vocabulary, model quality and factual accuracy in real athlete contexts require further evaluation.

## API and local interface

All athlete resources are under `/tenants/{tenant}/athletes/{athlete}`. Typed body models reject unknown fields and string-coerced numeric values. The API maps identity failures to 401/403, unknown scoped resources to 404, invalid semantics to 400, stale/conflict to 409, shape errors to 422, body limit to 413, and persistence failures to 503. New imports, proposals, plan/policy revisions and executions return 201. Duplicate/older imports and equivalent execution replays return 200. List limits are bounded to 100. Actual body bytes for POST/PUT/PATCH are bounded to 512,000.

The default server is loopback. Demo credentials are explicit synthetic keys with server-owned actor resolution. The UI displays current and snapshot state, real provenance, calculated observations and approval/receipt status. Its scenario control allocates a new synthetic temporary database with unique decision identities and swaps only the demo tenant context for the running app. The persistent base database and other tenant state are retained. Existing in-flight operations may finish against their prior isolated context. This control is for a single local user.

## Production evolution

SQLite and simple standard web assets are appropriate because the system's write target is exclusively a local versioned training plan, the domain is intentionally narrow, and reproducible offline execution is a primary requirement. Production would need governed upstream exports and synchronization watermarks, migrations and durable backups, real tenant identities/roles, privacy and retention controls, service authorization, monitoring, rate limits and model governance, concurrency/load testing, and usually a shared transactional relational store such as PostgreSQL. External workout synchronization introduces delivery/outbox and reconciliation requirements with distinct transaction boundaries. This engine's guarantee covers successfully imported evidence and local committed mutations only.

## Local interactive sandbox

The optional custom scenario builder uses an explicit `local-sandbox` source contract with no upstream commit attribution. The existing upstream fixtures remain unchanged. Custom prescriptions seed an isolated temporary database; subsequent measurement edits are bound to its instance and expected import version and pass through the same revision-aware evidence import and decision lifecycle. Only changed set records receive new source revisions. Prescription and policy changes in the editor require a new isolated scenario. The historical reference remains tied to its original 100 kg condition. This is a synthetic exploration tool, not a scientifically validated coaching system or a persistent multi-user workspace.
