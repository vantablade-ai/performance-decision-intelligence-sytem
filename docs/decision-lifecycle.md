# Decision lifecycle and authorization

## States

```mermaid
stateDiagram-v2
    [*] --> PENDING_APPROVAL: Valid eligible proposal
    [*] --> ABSTAINED: ABSTAIN / INVESTIGATE
    [*] --> NO_ACTION: NO_CHANGE
    [*] --> FAILED_VALIDATION: Invalid provider payload
    [*] --> NOT_ANALYZED: Provider failure / NOT_ANALYZED
    [*] --> STALE: Changed during reasoning
    PENDING_APPROVAL --> APPROVED: Authorized exact review
    PENDING_APPROVAL --> REJECTED: Coach rejects exact proposal
    PENDING_APPROVAL --> STALE: Context changed
    PENDING_APPROVAL --> EXPIRED: Deadline reached
    APPROVED --> STALE: Context / reviewer changed
    APPROVED --> EXPIRED: Deadline reached
    APPROVED --> APPLIED: Atomic execution
```

The application transition map and SQLite triggers reject unsupported transitions. The proposal and snapshot are immutable. The approval is inserted as its own immutable record before the state advances to APPROVED. A receipt must exist for APPLIED and is inserted only while the decision is APPROVED. Non-actionable outcomes never receive an approval or execution receipt. Expiration is checked on approval and execution. An otherwise expired decision may still display its last persisted state until one of those operations occurs.

## Identity and binding

The synthetic API resolves an `X-Demo-Key` to a server-side tenant/actor pair. The repository checks active actor and coach-to-athlete assignment inside the service transaction. Caller-provided reviewer names are not accepted for approval. The approving reviewer and requesting actor may differ, provided each is authorized as required. Assignment scope is tenant and athlete. Only the primary synthetic coach (`coach`) may revoke another reviewer's assignment, and only for the athlete in the request. Self-revocation and administration by ordinary reviewers are refused and audited. Revocation removes the scoped assignment, invalidates outstanding approved decisions by that reviewer for that athlete and leaves unrelated assignments and tenants unchanged. A tenant-wide actor deactivation, if independently performed, is still checked at execution. Known cross-tenant attempts are rejected before accessing foreign data and audited under the caller's own demo tenant. Unauthenticated requests have no trusted actor to attribute.

Snapshot fingerprints contain current imported evidence content identity, observations, references, plan and policy including versions, methodology, options, constraints and limitations. The proposal fingerprint binds snapshot, decision identity, exact before/after action, interpretation and expiry. The approval fingerprint binds proposal, snapshot, reviewer and timestamps. The execution request references the approval fingerprint and an idempotency key. Execution rechecks proposal/approval binding, active reviewer, current decision state, deadline, context, eligibility and guarded plan version within one serialized transaction.

## Execution

```mermaid
sequenceDiagram
    participant C as Authorized coach
    participant E as Decision service
    participant D as SQLite
    C->>E: Execute decision + approval fingerprint + key
    E->>D: BEGIN IMMEDIATE
    E->>D: Resolve actor, decision, receipt key
    alt Existing equivalent key
        D-->>E: Original receipt
        E-->>C: 200 replay
    else New approved request
        E->>D: Validate reviewer, expiry, proposal and current context
        alt Stale / invalid
            E->>D: Record refusal / stale transition
            E-->>C: 409 / 403
        else Eligible
            E->>D: Insert plan v+1, guarded pointer update, receipt, APPLIED and audit
            E->>D: COMMIT
            E-->>C: 201 receipt
        end
    end
```

Request fingerprints include scope, resolved actor, decision ID, key and approval fingerprint. Same key and same request returns the persisted receipt after requester authorization. Changed request with same scoped key conflicts. A different key for an applied decision conflicts with its terminal state. The historical receipt remains valid after a later evidence change. Reviewer revocation does not undo a completed operation. Reviewer authorization is checked for each new execution, while historical receipt access is controlled by current requesting-actor authorization.

A concurrent same-key request waits for the SQLite writer, then observes the original receipt. Competing approved decisions from the same plan version cannot both update the plan: the first successful transaction advances current plan, and marks other outstanding decisions stale. Direct independent coach revision is an explicit authorized human write with expected plan version, recorded separately from AI-mediated execution. No external resource is mutated.

An injected SQLite trigger failure before receipt insertion rolls back the already-attempted plan version and pointer update. A best-effort separate bounded failure audit is written after rollback if persistence remains available. Retrying the original approved request can then complete. The guarantee is local to the SQLite database.
