# Related engineering work and integration audit

Inspected on 2026-12-20 before and during implementation. All seven named sibling repositories were available read-only. The target checkout began at `ed03847b88f5ac3a61dc482d1f1fe7603a3abf44` with a minimal README. Repository history, private visibility and sibling working trees were left alone.

| Local checkout under `../` | HEAD observed | Inspected implementation and relevance |
|---|---|---|
| performance-data-reliability-engine | `c93373b3847a8998e1c35effe0c39c4070ffec0f` | `engine/models.py`, adapters via ingestion, `services/analytics.py`, `services/ingestion.py`, repository, schema, API, bootstrap, demo, fixtures, architecture, demo output, verification and tests. Actual Summary, MeasurementView, CurrentRecord, RevisionEntry and Provenance contracts exported. |
| controlled-ai-decision-pipeline | `72e970ba955a979f3d24af8ae0a180519717d3f0` | Models, snapshot, policy, reasoning service, mock/OpenAI/base providers, audit repository, schema, architecture and test cases. |
| backend-reliability-case-study | `bfc121cc7cbc28fbeefeb49460a47f7f7d52cc14` | README, architecture and verification conventions, `examples/idempotency.py` and source module/test inventory. Revision-aware completion, guarded claim/settlement, durable attempt accounting and bounded diagnostics. |
| reliable-data-intake-pipeline | `f4c8aabee5357d7738223000621ec5f07a08f0ff` | README, architecture, ingestion and repository source. Request fingerprint, non-fuzzy identity decisions, transactional import records. |
| reliable-webhook-workflow | `a6489bf78a9aa615dc177cbb51fc02f4b001b9ff` | README, architecture, workflow repository source, schema/test inventory. `BEGIN IMMEDIATE`, guarded worker states, durable attempts, duplicate event key conflict. |
| signal-to-content-automation-pipeline | `c8323ff5014d5745003e3baff4f95d52a4a4505a` | README, architecture, `app/pipeline.py` source. Stage fingerprints over material inputs, bounded mock provider interface, immutable artifact and manifest provenance. |
| engineering-portfolio | `bd18ce06eb29c028fa56a6335816e1c32d0cf8ff` | README and product system document inventory. Portfolio convention of implemented systems and independently inspectable implementations. |

The controlled AI checkout already contained an untracked nested directory, and the backend case study an untracked `tests/test_postgres_runner.py`. These pre-existing local files were left untouched. Commit references describe the tracked code inspected. No remote repository actions were used.

## upstream data system integration observations

- `Summary` is session-scoped and includes measured volume pairs, mean and maximum reported set-mean velocity, quality counts, completeness, excluded count and provenance. The field `peak_bar_velocity_m_s` describes maximum **set mean** for the configured protocol.
- `MeasurementView` contains provider, record, revision, device, protocol, timestamp, canonical metric/value/unit/quality, authority boolean and exclusion reason. Authority comes from a registry matching provider/device/protocol for session and metric. decision system imports the outcome of that authority decision.
- `CurrentRecord.source` is a full normalized source revision, including deletion flag and source-native athlete/session mapping. `Repository.history` emits revision, source fingerprint and delivery identity. Tombstones remain current records while their measurements disappear from views. Source revision numbers are per logical record.
- Forge supplies three 100 kg squat set records, eight reps each, measured velocities 0.60 and 0.50 m/s plus a third estimated 0.45 m/s. Stride and Pulse provide other session measurements. upstream data system includes 2,400 kg-reps initially, 2,200 after source revision 3 corrects set 3 to six reps, and 1,600 after source revision 4 deletes it. Its recorded completeness concerns known reading slots, so wholly absent sets can be missed.
- Missing pieces for decisions are explicit exercise/prescription mapping, expected sets, individual reference observations, versioned training plan and coach policy, authenticated review, approval binding, stale-context checks and guarded plan mutation.

The exporter invokes the actual upstream data system seed, ingestion, analytics and repository APIs in a subprocess with bytecode disabled, an isolated temporary database and a clean-checkout commit check. The four exported bundles retain raw canonical summary, views, current records and revision entries. The estimated-repetition variant adds a source revision 5 through the same ingestion path after deletion. Supplementary prescribed sets, exercise and synthetic historical references are clearly inside `context`. A local contract identifier describes the adapter version because the upstream wire contracts lack a published version field. The other tenant in the local demonstration uses a namespaced synthetic copy of the fixture with tenant fields deliberately changed for isolation testing.

Reproduction from this repository, using the same upstream revision:

```sh
.venv/bin/python scripts/export_evidence.py ../performance-data-reliability-engine
```

The independent engine uses JSON fixtures from this repository. No sibling repository import or installed sibling environment is required at runtime.

## Controlled AI Decision Pipeline

The previous implementation derives generic observations before model invocation, hashes snapshots with compact sorted JSON, validates structured outputs, restricts authority according to deterministic evidence quality and uses compare-and-update approval transitions. It has deterministic mock and optional OpenAI providers, persistence and tests for invalid output and evidence references. Its approval is a synthetic caller reviewer label and updates actionability. It does not mutate a versioned domain resource in a final transaction, recheck evidence/policy/plan changes, or authenticate reviewer assignments.

## Reused patterns and new mechanisms

Reuse the tested architectural patterns of strict schemas, canonical fingerprints, pure deterministic logic, narrow provider boundary, finite errors, per-operation SQLite connections, serialized writes, append-only records and reproducible fixture scenarios. The strongest new mechanism is the durable link between exact imported evidence history, derived domain observations, snapshot identity, proposal, approval and current plan version at execution. The decision system also adds explicit expected set coverage, compatible historical reference context, versioned policy, authenticated synthetic actor/assignment, immutable plan versions, atomic receipt and plan write, idempotent replay, race/fault tests and independently specified evaluation cases. These fit VantaBlade's broader performance engineering mission and extend beyond the prior generic approval workflow.
