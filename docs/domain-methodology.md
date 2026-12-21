# Domain methodology · strength-v1

All data are synthetic. The system distinguishes source facts, calculated observations, coach policy, constrained AI interpretation, approved proposal and executed action. The future squat prescription and historical session are distinct contexts.

## Measurements and quality

upstream data system supplies measurement values in canonical units and a per-reading authority decision. decision system validates units, bounds, quality/null correspondence, source identities, revision fingerprints and view-to-source equality. Authority remains upstream's stated authority. Source summary values are retained as provenance, and the decision layer independently computes the specified strength observations using explicit set associations.

Each prescribed set is a known expected slot. An association maps one upstream provider/source record to one prescribed set. Several records mapping to one slot or no association produce unresolved status. A deleted record or absent measured pair produces missing status. A required reading must be authoritative, measured and from the policy-compatible device and protocol. Estimated, absent, excluded and incomparable readings remain null in numeric observations and are identified by measurement-specific quality. Unassociated authoritative strength readings prevent full completion. Import conflict and age constraints are visible in the snapshot policy status. A measured zero remains zero.

## Formula and scope

| Observation | Formula and supporting evidence |
|---|---|
| External volume load | Sum of measured authorized external load in kg × measured completed repetitions from the same explicitly associated set record. A missing pair is excluded. The sum is null when no pair contributes. The initial export is 2,400 kg-reps, correction 2,200, tombstone or estimated repetitions 1,600. |
| Completed sets | Count of explicitly prescribed slots whose measured repetitions meet or exceed prescribed reps and where the observed load equals prescribed load. Each slot has complete, incomplete, missing or unresolved status. An observed 6/8 set is incomplete. |
| Known set coverage | Count of expected slots with measured comparable load/repetition pairs divided by known expected slots. Coverage 100% can coexist with incomplete work. Missing whole records lower coverage. Completeness cannot establish the existence of unregistered sessions or sets outside the supplementary prescription. |
| Mean set velocity | Arithmetic mean, equal weight per eligible observed set-mean concentric velocity, from the expected device/protocol with observed load equal to the slot's prescribed load. No time or rep weighting. |
| Maximum set mean | Maximum eligible set-level mean concentric velocity. This is distinct from instantaneous peak velocity. |
| Reference | Arithmetic mean of explicitly supplied past observations matching exercise, common external load, device, protocol and mean-concentric-set method, dated 1–28 days before the synthetic session date. References are individual context supplied by decision system. The sample count and dates are inspectable. |
| Absolute difference | Observed mean minus reference mean, when comparable single prescribed load and both means exist. |
| Relative difference | 100 × absolute difference / reference mean. Null at zero or absent denominator or when comparison is unavailable. |

`math.fsum` handles aggregation. Display values are rounded to nine decimals. Volume load is expressed in kg-reps. It is an operational training measure, with no inference of mechanical work, internal stress or adaptation.

The initial mean is (0.60 + 0.50) / 2 = 0.55 m/s. The estimated 0.45 m/s reading remains visible as estimated in the imported data and excluded from the measured mean. The maximum observed set mean is 0.60 m/s. The three supplementary references are 0.58, 0.56 and 0.57 m/s, producing 0.57 m/s baseline, −0.02 m/s absolute difference and approximately −3.51% relative difference. The reference window is a transparent synthetic design choice for inspectability. No causal inference follows.

## Coach-defined progression rule

The initial plan is 3 × 8 at 100 kg and the synthetic future action is exactly +2.5 kg. Eligibility requires the exercise and expected protocol/device to match, the three prescribed slots to each have a measured authoritative load/repetition pair satisfying the completion criteria at the current plan's load, no unassociated strength records, no unresolved conflict, and freshness of relevant measured strength readings under a 30-day limit. All required slots must be present. The plan and policy must remain current. The policy optionally requires measured velocity in every set. The flagship policy does not require velocity because the third velocity reading is estimated. Approval/proposal lifetime is 3,600 seconds from snapshot capture. The demo uses a fixed clock, 2026-12-02 12:00 UTC.

The increment and conditions are illustrative coach constraints for the synthetic athlete. The engine implements their semantics without representing them as validated biological thresholds. There are no inference rules for fatigue, clinical status, injury risk, physiological readiness, recovery, adaptation or overtraining.

The AI chooses a constrained interpretation code, references and a supplied option. Server-owned observation values and methods carry the factual claims. There is no generated narrative or provider-supplied numerical fact in the accepted schema. Provider confidence cannot improve deterministic evidence quality. 
