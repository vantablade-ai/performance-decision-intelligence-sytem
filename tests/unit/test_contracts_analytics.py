from copy import deepcopy
from datetime import timedelta

import pytest
from pydantic import ValidationError

from engine.analytics import analyze
from engine.bootstrap import COACH, SCOPE, load_evidence
from engine.canonical import evidence_digest
from engine.models import ImportedEvidence, Measurement, SourceRevision


def values(evidence):
    return {o.observation_id: o.value for o in analyze(evidence).observations}


@pytest.mark.parametrize(
    "change",
    [
        {"unit": "lb"},
        {"value": float("nan")},
        {"value": float("inf")},
        {"value": -1},
        {"quality": "missing"},
        {"value": None},
        {"value": "100"},
        {"unknown": 1},
        {"value": True},
    ],
)
def test_strict_measurement(change):
    with pytest.raises(ValidationError):
        Measurement.model_validate(
            dict(metric="external_load", value=100, unit="kg", quality="measured") | change
        )


@pytest.mark.parametrize(
    "metric,value,unit",
    [
        ("repetitions", 2.5, "count"),
        ("bar_velocity", 21, "m/s"),
        ("heart_rate", 19, "bpm"),
        ("duration", 90000, "s"),
    ],
)
def test_metric_bounds(metric, value, unit):
    with pytest.raises(ValidationError):
        Measurement(metric=metric, value=value, unit=unit, quality="measured")


def test_timestamp_and_tombstone():
    source = load_evidence().records[0].source.model_dump()
    for patch in (
        {"timestamp": "2026-12-01T08:00:00"},
        {"timestamp": "2026-02-31T08:00:00Z"},
        {"deleted": True},
        {"measurements": source["measurements"] * 2},
    ):
        with pytest.raises(ValidationError):
            SourceRevision.model_validate(source | patch)


@pytest.mark.parametrize(
    "mutation",
    [
        "cross_tenant",
        "duplicate_record",
        "missing_view",
        "bad_provenance",
        "tampered_history",
        "unresolved_current",
        "duplicate_set",
    ],
)
def test_evidence_relationships(mutation):
    data = load_evidence().model_dump()
    if mutation == "cross_tenant":
        data["records"][0]["tenant"] = "other"
    elif mutation == "duplicate_record":
        data["records"].append(deepcopy(data["records"][0]))
    elif mutation == "missing_view":
        data["views"].pop()
    elif mutation == "bad_provenance":
        data["summary"]["provenance"]["volume_load"][0]["revision"] = 999
    elif mutation == "tampered_history":
        data["revisions"][0]["fingerprint"] = "0" * 64
    elif mutation == "unresolved_current":
        data["revisions"].pop(0)
    else:
        data["context"]["prescribed"].append(deepcopy(data["context"]["prescribed"][0]))
    with pytest.raises(ValidationError):
        ImportedEvidence.model_validate(data)


@pytest.mark.parametrize(
    "fixture,volume,sets,coverage",
    [("initial", 2400, 3, 1), ("corrected", 2200, 2, 1), ("deleted", 1600, 2, 2 / 3)],
)
def test_volume_and_completion(fixture, volume, sets, coverage):
    result = values(load_evidence(fixture))
    assert result["volume-load"] == volume
    assert result["completed-sets"] == sets
    assert result["known-set-coverage"] == pytest.approx(coverage)


def test_velocity_distinctions_and_reference():
    evidence = load_evidence()
    result = values(evidence)
    assert result["mean-set-velocity"] == 0.55
    assert result["max-set-mean-velocity"] == 0.6
    assert result["reference-velocity"] == 0.57
    assert result["reference-count"] == 3
    assert result["velocity-difference"] == -0.02
    assert result["velocity-relative-change"] == pytest.approx(-3.5087719298)
    sets = analyze(evidence).sets
    assert (
        sets[2].velocity_m_s is None and sets[2].measurement_quality["bar_velocity"] == "estimated"
    )


@pytest.mark.parametrize(
    "change,expected",
    [
        ({"protocol": "unrelated"}, None),
        ({"load_kg": 101}, None),
        ({"date": "2026-10-01"}, None),
        ({"velocity_m_s": 0}, 0),
    ],
)
def test_reference_comparability_and_zero(change, expected):
    data = load_evidence().model_dump()
    for ref in data["context"]["references"]:
        ref.update(change)
    result = values(ImportedEvidence.model_validate(data))
    assert result["reference-velocity"] == expected
    assert result["velocity-relative-change"] is None


def test_measurement_authority_excluded(engine):
    data = load_evidence().model_dump()
    data["import_version"] = 2
    view = next(
        v
        for v in data["views"]
        if v["record"] == "set-3" and v["measurement"]["metric"] == "repetitions"
    )
    view.update(authoritative=False, exclusion_reason="authority_mismatch")
    evidence = ImportedEvidence.model_validate(data)
    observed = analyze(evidence)
    assert (
        observed.sets[2].reps is None
        and observed.sets[2].measurement_quality["repetitions"] == "excluded"
    )
    assert values(evidence)["volume-load"] == 1600
    engine.import_evidence(SCOPE, COACH, evidence)
    assert engine.generate(SCOPE, COACH).state == "ABSTAINED"


def test_explicit_associations_no_aggregate_inference():
    data = load_evidence().model_dump()
    data["context"]["associations"].pop()
    evidence = ImportedEvidence.model_validate(data)
    result = analyze(evidence)
    assert not result.complete and result.sets[2].status == "unresolved"
    assert values(evidence)["volume-load"] == 1600
    data["context"]["associations"][1]["set_id"] = "set-1"
    assert analyze(ImportedEvidence.model_validate(data)).sets[0].status == "unresolved"


def test_canonical_equivalence():
    evidence = load_evidence()
    data = evidence.model_dump()
    for name in ("records", "views", "revisions"):
        data[name].reverse()
    for name in ("associations", "prescribed", "references"):
        data["context"][name].reverse()
    data["context"]["note"] = "A harmless transport note"
    data["import_version"] = 2
    assert evidence_digest(evidence) == evidence_digest(ImportedEvidence.model_validate(data))
    assert evidence_digest(evidence) != evidence_digest(load_evidence("corrected"))


def test_stale_evidence(engine, clock):
    clock.now += timedelta(days=31)
    d = engine.generate(SCOPE, COACH)
    assert d.state == "ABSTAINED"
    assert "evidence_stale" in d.snapshot.constraints


def test_estimated_repetitions_are_excluded_from_measured_completion(engine):
    evidence = load_evidence("estimated")
    result = analyze(evidence)
    assert result.sets[2].reps is None
    assert result.sets[2].measurement_quality["repetitions"] == "estimated"
    assert values(evidence)["volume-load"] == 1600
    engine.import_evidence(SCOPE, COACH, evidence)
    assert engine.generate(SCOPE, COACH).state == "ABSTAINED"
