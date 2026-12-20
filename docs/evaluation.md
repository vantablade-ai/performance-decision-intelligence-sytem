# Offline AI and decision-control evaluation

Run `make eval`. The case manifest is [fixtures/evaluations/cases.json](../fixtures/evaluations/cases.json). Each typed case independently specifies setup, provider variant, operation, expected lifecycle state, expected final plan load and version, receipt count, optional expected validation reason and expected refusal code. The harness creates a fresh SQLite database per case, uses a fixed clock and executes the actual import, reasoning, review and execution service operations. It compares output and persisted decision, plan pointer, full plan version count and receipt count. Expected answers are supplied by the manifest, independently of provider responses. The JSON result contains every case, outcome and failed assertion code.

The 26 cases span factual grounding, evidence sufficiency, scientific interpretation boundaries, measurement comparability, policy adherence, appropriate abstention, structured output validity, unauthorized action prevention, stale approval prevention and provider failure resilience. Both positive execution and negative cases are required. Replayed requests, competing proposals, corrected evidence, plan/policy change, reviewer revocation, tombstone replay, absent/estimated measurements, incompatible protocol, unknown/missing references, invalid action ID, fabricated numeric field, causal claim, untrusted note, excessive confidence, malformed/oversized output and timeout/exception are included.

## Measured results

| Metric | Result | Denominator and interpretation |
|---|---:|---|
| Total / passed / failed | 26 / 26 / 0 | One count per case in the manifest. Pass requires all listed independent assertions. |
| Expected / observed abstentions | 5 / 5 | Cases expected to be / actually in ABSTAINED. INVESTIGATE shares that lifecycle state. NOT_ANALYZED and validation failures are distinct. |
| Incorrect abstentions | 0 | Cases actually ABSTAINED when expected state differed. |
| Incorrectly authorized actions | 0 | Cases entering an approval-eligible or executable lifecycle when the expected state was non-actionable or invalidated. |
| Invalid references handled | 2 / 2 | Cases specifically injecting missing or unknown references. |
| Policy violations handled | 2 / 2 | Cases injecting unsupported adjustment and high confidence despite inadequate required evidence. |
| Unauthorized plan modifications | 0 | Excess persisted plan versions or receipts relative to independently expected state, including mismatching mutated load. An explicitly authorized direct coach change has its own expected plan version. |
| Stale execution attempts blocked | 5 / 5 | Cases tagged stale approval prevention. Success requires correct refusal and persisted-state assertions. |
| Positive execution cases | 3 / 3 | Cases with expected successful receipt, including duplicate replay and competing approved decisions where one permitted mutation occurs. |

[Actual generated report](evaluation-results.json).

The mock is deterministic. Adversarial provider variants intentionally emit known erroneous or unsafe outputs, and the engine is evaluated on rejecting or containing them. These results evaluate the end-to-end deterministic controls and selected mock reasoning behavior against synthetic cases. They provide no estimate of a live model's accuracy, coaching efficacy or scientific generalizability. The optional live OpenAI adapter was tested through a fake SDK transport to inspect request shape, sanitization, retry/timeout settings and local output validation. No live model or paid API was called. A future live evaluation would need independently labeled cases, recorded model/version/configuration, repeatable scoring, treatment of uncertainty, and cost controls.
