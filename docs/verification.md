# Verification record

Local verification on 2026-12-20. Python 3.14.4, Linux. All mandatory checks used synthetic fixtures and the deterministic mock, plus scripted adversarial outputs. No paid API or network was required.

| Command / check | Actual outcome |
|---|---|
| `PIP_RETRIES=0 make install` | Local virtualenv created. Fresh package installation failed with no matching distribution for fastapi==0.162.0 in the restricted package-index environment. |
| `PIP_NO_INDEX=1 make install` after recovery | Passed. All pinned mandatory dependencies were already satisfied in the local virtualenv; this verifies the recovered environment, with clean index installation still blocked. |
| Local environment recovery | Already installed third-party packages from the compatible upstream data system virtualenv and its Ruff binary were copied into this repository's ignored `.venv`. The files reside locally, and the runtime commands do not reference the sibling virtualenv. `.venv/bin/python -m pip check` reported no broken requirements. |
| `make check` | Ruff lint, Ruff format check, Python compilation and pytest passed. **87 passed, 0 failed, 0 skipped.** |
| `make demo` | All nine programmatically asserted A–I scenarios passed. Generated [demo-output.json](demo-output.json). |
| `make eval` | All **26/26** evaluation cases passed. Zero unauthorized plan modifications, all 5 expected abstentions, all 5 stale prevention cases and 3 positive execution cases passed. Generated [evaluation-results.json](evaluation-results.json). |
| Repeat export/demo/evaluation | SHA-256 checks of regenerated four evidence bundles, demo report and evaluation report matched byte-for-byte. Export ran the actual upstream data system implementation at the documented commit. |
| `node --check web/app.js` | Passed. |
| `PDIE_DATABASE=/tmp/pdie-run-smoke.db timeout 5 make run` | Uvicorn startup and application startup completion observed on 127.0.0.1:8000, followed by graceful shutdown on intentional timeout (exit 124). Repeated final startup with `PDIE_DATABASE=/tmp/pdie-final-run-smoke.db timeout 4 make run` and observed the same result. |
| Actual ASGI requests | Five API integration tests exercised health/ready, OpenAPI, authorization, evidence import/correction and history, approval, rejection by stale/current state, successful execution/replay, receipts and audit, revisions, request bounds, static HTML/CSS/JS, evaluation retrieval, and isolated reset. No sockets required. |
| Loopback request | Python TCP socket creation/connect returned `PermissionError: [Errno 1] Operation not permitted`. |
| Headless browser | Cached Chromium headless binary found, but launch failed due missing system libraries (`libnspr4.so`, `libnss3.so`, `libnssutil3.so`, `libasound.so.2`). Combined with socket restriction, a real browser render/interaction could not be verified. |
| GitHub Actions | Configured a fresh-install/verification matrix for Python 3.11, 3.12, 3.13 and 3.14. After the original push, [run #1](https://github.com/vantablade-ai/performance-decision-intelligence-engine/actions/runs/50652768441) succeeded on all four Python versions, including fresh installation, tests, demo, evaluation and committed-output checks. The selected mandatory dependencies match upstream data system's matrix-verified direct versions. |

## Local dependencies

| Direct dependency | Version |
|---|---|
| FastAPI | 0.162.0 |
| Pydantic | 2.14.1 |
| Uvicorn | 0.54.0 |
| pytest | 8.4.2 |
| HTTPX | 0.28.1 |
| Ruff | 0.17.3 |
| Optional OpenAI SDK | 2.8.1 pinned; SDK installation/live API unverified |

Relevant installed transitive versions: Starlette 1.10.0, AnyIO 4.15.1, pydantic-core 2.50.1, HTTPcore 1.0.9, uvloop 0.23.0, h11 0.16.0. Direct dependencies are pinned for reproducible installation on Linux/WSL. Fresh installation was subsequently confirmed in the original four-version CI run.

## Test inventory

Original implementation: 87 collected tests. 14 scripted-adversarial provider tests (including a fake OpenAI SDK test), 5 actual FastAPI ASGI integration tests, 1 independent evaluation harness test, 33 transactional lifecycle tests including A–I, and 34 contract and analytics tests. All passed. Key invariants include competing execution with a thread barrier, four equivalent concurrent executions, failure trigger after plan version insertion, persisted state after rollback and retry, immutable history and state transitions enforced in SQLite, reopen integrity/foreign key/WAL checks, and precise expected output for initial, corrected, tombstone and estimated-repetition exports.

ASGI tests use HTTPX transport and poll the task for worker completion in environments that restrict asyncio socketpair notification. All semantic assertions are on actual ASGI response and persisted state. The browser assets are local and the JavaScript uses DOM text insertion and real backend routes. No actual visual screenshot or browser automation result is claimed.

Original fresh installation and full CI matrix are confirmed by the linked run. A subsequent local browser screenshot showing the rendered dashboard and corrected evidence (2,200 kg-reps, 2/3 completed sets, unchanged 100 kg plan). Full interactive browser verification remains pending. Live model evaluation was not performed. All implemented mandatory safety scenarios are verified offline.

## Focused refinement pass

Added seven interpretation regression cases and one scoped reviewer-administration regression test. The original 87-test local result is retained as historical evidence; [CI run #13](https://github.com/vantablade-ai/performance-decision-intelligence-engine/actions/runs/50716312044) verified the refinement. The existing 26 evaluation cases and nine lifecycle scenarios remain unchanged. See the [Actions history](https://github.com/vantablade-ai/performance-decision-intelligence-engine/actions) for commit-specific verification. No live model calls were made.

## Interactive sandbox refinement

Added two API regression tests covering editable prescriptions, local evidence provenance, correction-driven invalidation, stale edit rejection, estimated velocity abstention, and isolated scenario reset. The original refinement run [#13](https://github.com/vantablade-ai/performance-decision-intelligence-engine/actions/runs/50716312044) passed before the sandbox extension. [CI run #27](https://github.com/vantablade-ai/performance-decision-intelligence-engine/actions/runs/50718062284) passed on Python 3.11–3.14, including fresh installation, lint/format/compilation, 97 tests, nine lifecycle scenarios, 26 evaluation cases and generated-output consistency. Full interactive browser verification of the expanded sandbox remains pending. No live model was evaluated.
