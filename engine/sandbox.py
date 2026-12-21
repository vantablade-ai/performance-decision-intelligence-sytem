"""Synthetic, explicitly local scenario builder; never impersonates Proof 01 exports."""

from math import fsum
from typing import Annotated, Literal

from pydantic import Field

from engine.canonical import digest
from engine.models import ImportedEvidence, Model

Quality = Literal["measured", "estimated", "missing"]


class SandboxRow(Model):
    load_kg: float = Field(ge=0, le=500)
    reps: int = Field(ge=0, le=100)
    velocity_m_s: float = Field(ge=0, le=5)
    load_quality: Quality = "measured"
    reps_quality: Quality = "measured"
    velocity_quality: Quality = "measured"


Rows = Annotated[list[SandboxRow], Field(min_length=1, max_length=12)]


class SandboxStart(Model):
    load_kg: float = Field(ge=0, le=500)
    reps: int = Field(ge=1, le=100)
    increment_kg: float = Field(ge=0.1, le=10)
    require_velocity: bool = False
    rows: Rows


class SandboxEdit(Model):
    instance_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    expected_version: int = Field(ge=1, le=2147483646)
    rows: Rows


def build_evidence(config, tenant="demo", prior=None):
    identity = dict(tenant=tenant, athlete="athlete-01", session="session-01")
    device = dict(device="rack-1", protocol="squat-mean-concentric")
    old = {r.source.record: r.source for r in prior.records} if prior else {}
    history = [r.model_dump(mode="json") for r in prior.revisions] if prior else []
    records, views, associations, prescribed = [], [], [], []
    for index, row in enumerate(config.rows, 1):
        slot = f"set-{index:02d}"
        prescribed.append(dict(set_id=slot, reps=config.reps, load_kg=config.load_kg))
        associations.append(dict(provider="sandbox", record=slot, set_id=slot))
        measurements = [
            dict(
                metric=metric,
                unit=unit,
                value=None if quality == "missing" else float(value),
                quality=quality,
            )
            for metric, unit, value, quality in (
                ("external_load", "kg", row.load_kg, row.load_quality),
                ("repetitions", "count", row.reps, row.reps_quality),
                ("bar_velocity", "m/s", row.velocity_m_s, row.velocity_quality),
            )
        ]
        previous = old.get(slot)
        source = dict(
            provider="sandbox",
            record=slot,
            revision=previous.revision if previous else 1,
            external_athlete="synthetic-lifter",
            external_session="synthetic-session",
            timestamp="2026-12-01T14:00:00Z",
            deleted=False,
            measurements=measurements,
            **device,
        )
        if not previous or source != previous.model_dump(mode="json"):
            if previous:
                source["revision"] += 1
            history.append(
                dict(
                    **identity,
                    source=source,
                    fingerprint=digest(source),
                    delivery=f"{slot}-rev-{source['revision']}",
                )
            )
        records.append(dict(**identity, source=source))
        for measurement in measurements:
            views.append(
                dict(
                    provider="sandbox",
                    record=slot,
                    revision=source["revision"],
                    **device,
                    timestamp=source["timestamp"],
                    measurement=measurement,
                    authoritative=True,
                    exclusion_reason=None,
                )
            )
    counts = {
        q: sum(v["measurement"]["quality"] == q for v in views)
        for q in ("measured", "estimated", "missing")
    }
    pairs = [
        row.load_kg * row.reps
        for row in config.rows
        if row.load_quality == row.reps_quality == "measured"
    ]
    speeds = [row.velocity_m_s for row in config.rows if row.velocity_quality == "measured"]
    # These summary values describe the local input, not a real provider or physiological state.
    summary = dict(
        **identity,
        volume_load_kg_reps=fsum(pairs) if pairs else None,
        mean_bar_velocity_m_s=fsum(speeds) / len(speeds) if speeds else None,
        peak_bar_velocity_m_s=max(speeds, default=None),
        average_power_w=None,
        duration_s=None,
        quality_counts=counts,
        completeness=1 - counts["missing"] / len(views),
        measured_fraction=counts["measured"] / len(views),
        excluded_measurements=0,
        volume_sets_included=len(pairs),
        volume_sets_incomplete=len(config.rows) - len(pairs),
        provenance={},
        methodology="Local synthetic inputs; decision analytics recomputed.",
    )
    return ImportedEvidence.model_validate(
        dict(
            source_repository="local-sandbox",
            source_commit=None,
            contract_version="sandbox-measurement-v1",
            export_method="engine/sandbox.py",
            import_version=prior.import_version + 1 if prior else 1,
            summary=summary,
            views=views,
            records=records,
            revisions=history,
            context=dict(
                **device,
                exercise="back-squat",
                method="mean-concentric-set",
                session_date="2026-12-01",
                associations=associations,
                prescribed=prescribed,
                references=[
                    dict(
                        **device,
                        exercise="back-squat",
                        method="mean-concentric-set",
                        reference_id=f"ref-{i}",
                        date=f"2026-11-{day}",
                        load_kg=100.0,
                        velocity_m_s=velocity,
                    )
                    for i, day, velocity in ((1, 24, 0.58), (2, 26, 0.56), (3, 28, 0.57))
                ],
                note="Locally authored synthetic scenario; not an upstream export.",
            ),
        )
    )
