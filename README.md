# Performance Decision Intelligence System

**AI-assisted performance analytics and coach-reviewed training decisions, grounded in reliable athlete data.**

An approved AI recommendation can become invalid when its underlying athlete evidence changes. A corrected set, an updated coach policy, a different training plan or a revoked reviewer can render a previously reasonable action unsuitable by the time a system attempts to apply it.

The Performance Decision Intelligence System combines deterministic sports analytics with evidence-grounded AI reasoning to support coach-reviewed training decisions. It checks whether a proposed action remains valid when the underlying measurements, training plan or coaching constraints change. This helps prevent outdated recommendations from becoming unintended changes to an athlete's program.

## Performance data foundation

The [Performance Data Reliability System](https://github.com/vantablade-ai/performance-data-reliability-engine) reconciles athlete measurements and preserves measurement quality, source revisions and provenance. This system consumes reproducible exports of those contracts and independently calculates strength-training observations. Both projects run independently; this is an export-based integration, not a live synchronization service.

## How AI is used

The reasoning provider receives calculated observations, missing information, coaching constraints and eligible options. It returns a structured interpretation, supporting evidence references, uncertainty and a selected option or abstention. Independent software validates the response; a coach authorizes the exact proposal, and execution rechecks current context. The default demo uses a deterministic mock provider. An optional OpenAI adapter implements structured LLM reasoning and is tested with a simulated client; live-model accuracy has not been evaluated.

VantaBlade's mission is advancing human performance through engineering and AI, grounded in performance science. Strength training provides a focused initial domain for demonstrating the engineering lifecycle.

## Flagship demonstration

A synthetic athlete completes three measured squat sets of eight at 100 kg. The coach's illustrative policy permits considering a 2.5 kg increase for a future session. The mock AI proposes the eligible option. A coach approves the exact proposal. Before execution, a source correction reduces the third set from eight repetitions to six.

| Stage | Actual offline result |
|---|---|
| Initial measured volume load | **2,400 kg-reps** |
| Bounded proposal | Increase future prescription from 100 kg to 102.5 kg |
| Coach approval | Recorded and bound to the exact decision context |
| Historical correction | Set 3 changes from 8 to 6 reps, **2,200 kg-reps** |
| Execution attempt | **Blocked · decision_stale** |
| Training plan | **100 kg, version 1** |
| Follow-up analysis | NO_ACTION under the coach's completion criteria |

In a fresh scenario with unchanged eligible evidence, approval and explicit execution produce plan version 2 at **102.5 kg** and a persisted receipt. The identical request returns the original receipt and the plan remains at version 2.

These are computed and asserted outcomes from [the generated demonstration](docs/demo-output.json), including independent plan modification, insufficient evidence, unsupported AI output, authorization revocation, tombstone replay, concurrent execution and injected rollback.

## 60-second local demonstration

Linux/WSL with Python 3.11+ and package-index access for installation.

```sh
make install
make demo
make eval
```

The CLI creates fresh temporary databases, runs nine lifecycle scenarios and prints JSON while regenerating the recorded output. The evaluation runs independently specified offline cases and writes a machine-readable report. No API key or external service is used.

### Visual interface

```sh
make run
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). Use **Historical evidence correction**, start an isolated scenario, generate analysis, approve the proposal, import the historical correction and attempt execution. Watch the evidence, decision state, unchanged future plan and audit timeline. Generate a new analysis to inspect the corrected evidence. For the valid scenario, select **Valid execution & replay**, generate, approve, execute and replay. The real backend updates the displayed receipt and version.

### Interactive training sandbox

Select **Customize training** to open the editor. Set the prescribed weight (0–500 kg), 1–12 sets, 1–100 prescribed repetitions per set, permitted increase and whether all velocities must be measured. Enter the actual load, reps, velocity and measurement quality for every set. **Start new custom scenario** creates an isolated synthetic plan and evidence stream; it does not alter the original Performance Data Reliability System exports. Use **Match prescribed load & reps** to populate a fully completed session, then vary individual measurements.

After analysis and approval, edit actual measurements and select **Apply measurement revision**. The backend preserves prior source revisions, recalculates observations and invalidates affected outstanding approvals. Changing prescribed sets, repetitions, weight or policy requires starting another custom scenario. The fixed historical velocity reference is at 100 kg; other loads do not get a fabricated baseline. A revised measurement does not automatically change the training plan.

The UI displays synthetic athlete session context, measured set completion, volume load and velocity, source revisions, deterministic reference observations, constrained AI interpretation and uncertainty, exact action, approval and proof of execution, audit and actual evaluation summary. All assets are local. The demo uses a visibly labeled fixed synthetic clock for repeatable results; freshness and expiry refer to that clock rather than wall-clock time. The active scenario is distinct from the dropdown selection until the user starts an isolated scenario.

## Architecture

```mermaid
flowchart LR
    E[Reliable athlete data export] --> V[(Versioned evidence)]
    V --> A[Deterministic sports analytics]
    P[Plan and policy versions] --> S[Immutable snapshot]
    A --> S
    S --> AI[Bounded AI interpretation]
    AI --> Q[Deterministic validation]
    Q --> H[Human approval]
    H --> X[Explicit execution]
    V --> X
    P --> X
    X --> R{Current context valid?}
    R -->|Yes| W[Atomic version and receipt]
    R -->|No| B[Audited refusal]
    W --> T[(Decision history)]
    B --> T
```

**Engineering invariants**

- Imported source revisions and local import versions are distinct. Equivalent duplicates and older replay preserve current state. Corrections, authority changes, tombstones and material conflicts invalidate outstanding dependent decisions.
- Every AI proposal is based on an immutable snapshot of evidence, derived observations, current plan and applicable policy. The provider can choose a bounded option or abstain; classification and interpretation must also be semantically consistent with the deterministic context.
- Eligibility, factual references and approval authority are validated independently of provider confidence. Required measured evidence, action bounds and exercise/device/protocol compatibility are enforced in code.
- The coach's explicit approval binds the exact proposal, snapshot, reviewer and expiry. Approval and execution are distinct operations.
- A serialized SQLite transaction rechecks authorization, current evidence, plan, policy, freshness and idempotency. The plan version, pointer, receipt, APPLIED state and audit commit atomically.
- Competing proposals cannot overwrite a changed plan. Equivalent authorized replay returns the original receipt.
- Historical approvals and applied decisions remain inspectable after subsequent changes.

See [architecture](docs/architecture.md), [decision lifecycle](docs/decision-lifecycle.md) and [domain methodology](docs/domain-methodology.md).

## Performance science and evidence provenance

The integration consumes the actual upstream `Summary`, `MeasurementView`, `CurrentRecord`, `RevisionEntry` and provenance shapes, including source commit, revision, device, protocol, canonical units, measurement quality and authority. Four verified JSON bundles are included. The export script can reproduce them from the actual sibling implementation. Runtime requires only the local fixtures.

Volume load is measured external kg × completed repetitions from explicitly associated sets. Completion uses expected prescribed slots, including missing/ambiguous slots. The measured mean concentric set velocity of 0.55 m/s is compared with a 0.57 m/s supplementary reference across three compatible synthetic observations in the preceding 28 days. The estimated third velocity is excluded from the mean. The relative difference is approximately −3.51%. These descriptive observations do not establish physiological fatigue, recovery, readiness or adaptation.

The increase rule is an illustrative synthetic coach policy. The engine calculates eligibility and provides the AI with permitted options. The accepted AI response contains constrained interpretation, observation/evidence references, uncertainty, limitations, selected option and confidence, with no generated numeric facts or execution privileges.

## Evaluation and verification

| Verification | Local result |
|---|---:|
| Ruff lint, formatting, compilation | Passed |
| pytest (interactive release, CI run #27) | **97 passed, 0 failed, 0 skipped** |
| Lifecycle scenarios | **9/9** |
| Independent evaluation | **26/26** |
| Expected abstentions | **5/5** |
| Invalid-reference and policy-violation cases | **2/2 each** |
| Stale execution cases blocked | **5/5** |
| Positive execution cases | **3/3** |
| Unauthorized plan modifications in evaluation | **0** |

The case manifest independently specifies expected outcomes and asserts actual persisted state. The provider is evaluated in conjunction with deterministic policy and execution controls using mock and adversarial scripted outputs. No live model was evaluated. Regenerated fixtures and JSON reports matched byte-for-byte. API contract tests exercised actual ASGI responses and persisted behavior. Uvicorn started. The package-index and socket restrictions prevented a clean local install and live loopback request, and missing Chromium system libraries prevented browser rendering. Locally installed packages were copied into this repository's own ignored virtualenv for offline verification. The subsequent [GitHub Actions run #1](https://github.com/vantablade-ai/performance-decision-intelligence-engine/actions/runs/50652768441) passed on Python 3.11–3.14, including fresh dependency installation and committed-output reproducibility. Dashboard rendering was confirmed locally with corrected evidence; full manual interaction of the expanded sandbox remains a separate check. See [interactive release CI run #27](https://github.com/vantablade-ai/performance-decision-intelligence-engine/actions/runs/50718062284) for the successful four-version sandbox verification.

[Evaluation methodology and metrics](docs/evaluation.md) · [Actual evaluation results](docs/evaluation-results.json) · [Verification record](docs/verification.md)

## API

Interactive OpenAPI documentation is available at `/docs`. All athlete paths below use the prefix `/tenants/{tenant}/athletes/{athlete}`.

| Method | Path relative to prefix | Purpose |
|---|---|---|
| GET | prefix itself | Athlete context |
| GET / POST | `/evidence` | Current evidence / typed import |
| GET | `/evidence/history`, `/observations` | Versioned evidence and deterministic current snapshot |
| GET / POST | `/plan`, `/policy` | Current plan/policy or explicit versioned coach revision |
| GET | `/plans`, `/policies` | Immutable version histories |
| POST | `/reviewers/{reviewer}/revoke` | Primary coach revokes another reviewer's athlete-scoped assignment |
| GET / POST | `/decisions` | List or generate decisions |
| GET | `/decisions/{id}` | Snapshot, proposal, approval, state |
| POST | `/decisions/{id}/approve` or `/reject` | Human review with proposal fingerprint |
| POST | `/decisions/{id}/execute` | Explicit execution with idempotency key and approval fingerprint |
| GET | `/decisions/{id}/receipt`, `/decisions/{id}/audit` | Receipt and trace |
| GET | `/audit` | Scoped audit history |

Global routes include `/health`, `/ready`, `/evaluation`, `/` and narrowly scoped synthetic demo controls. Demo identities are resolved server-side from `X-Demo-Key`: `demo-coach-key` and `demo-second-key` are assigned coaches in tenant `demo`, `demo-unassigned-key` is an unauthorized-for-athlete identity and `other-coach-key` belongs to tenant `other`. Use `athlete-01` in the synthetic tenant. These public local demo keys demonstrate the authorization boundary and have no production credential value.

### Developer commands

| Command | Behavior |
|---|---|
| `make install` | Create `.venv` and install pinned direct runtime/development dependencies |
| `make test` | pytest |
| `make check` | Ruff lint/format validation, compilation and tests |
| `make demo` | A–I synthetic lifecycle and JSON output |
| `make eval` | Independent evaluation and JSON output |
| `make run` | Uvicorn loopback server with visual demo |

Optional live reasoning is deliberately opt-in. Install `requirements-openai.txt` inside the local virtualenv and configure `PDIE_PROVIDER=openai`, `PDIE_OPENAI_MODEL` and `OPENAI_API_KEY` via the environment only when you intend to run a live model and accept its API costs. The mock is the default and mandatory commands use it independently. The real adapter uses structured outputs, strict local validation, a bounded timeout and disabled automatic retries. Live SDK installation and API behavior were not verified here.

## Repository organization

```text
engine/                 Typed contracts, analytics, policy, reasoning, lifecycle,
                        transactional persistence, API, demo and evaluation
fixtures/evidence/      Upstream data exports and supplementary synthetic context
fixtures/evaluations/   Independently specified evaluation cases
scripts/                Read-only upstream export procedure
tests/                  Unit, integration and adversarial verification
web/                    Responsive local HTML, CSS and JavaScript
docs/                   Architecture, methodology, audit, reports, limitations
.github/workflows/      Offline verification CI
```

## Industry applications and implementation scope

The engineering mechanisms support bounded integration work for AI coaching platforms, athlete-management software, strength and conditioning platforms, wearable-data products, performance analytics and sports technology providers. Changing athlete context is central to continued decision validity. The [industry context](docs/commercial-context.md) describes related public examples; no customer relationship or measured customer outcome is claimed.

A single local SQLite database and lightweight frontend keep the evidence/approval/execution relationship inspectable and reproducible. Production integration would require authenticated sources, reliable synchronization, real identity and privacy safeguards, migrations, monitoring, regulatory review, load tests and external action reconciliation. The safety guarantee covers current successfully imported evidence and local atomic plan modifications. Unseen source changes are outside that boundary.

This is a synthetic engineering implementation with explicit [scientific and production limitations](docs/limitations.md). No clinically validated recommendation, injury prediction, autonomous prescription, real wearable integration, live-model accuracy or scientifically validated performance improvement is claimed.

[Infrastructure audit](docs/infrastructure-audit.md) · [Complete implementation report](docs/implementation-report.md)
