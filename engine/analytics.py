"""Pure calculations over authoritative, explicitly associated measurements."""

from datetime import date
from math import fsum

from engine.models import AnalyticsResult, ImportedEvidence, Observation, ObservedSet


def evidence_id(view):
    return f"m:{len(view.provider)}:{view.provider}:{len(view.record)}:{view.record}:{view.revision}:{view.measurement.metric}"


def analyze(evidence: ImportedEvidence) -> AnalyticsResult:
    context = evidence.context
    observations, sets, missing, volumes, velocities = [], [], [], [], []
    completion_refs = []
    by_record = {}
    for view in evidence.views:
        by_record.setdefault((view.provider, view.record), []).append(view)
    all_refs = sorted(evidence_id(v) for v in evidence.views)
    comparable = True
    for prescribed in sorted(context.prescribed, key=lambda p: p.set_id):
        matches = [a for a in context.associations if a.set_id == prescribed.set_id]
        views = (
            by_record.get((matches[0].provider, matches[0].record), []) if len(matches) == 1 else []
        )
        refs = sorted(evidence_id(v) for v in views)
        metrics = {v.measurement.metric: v for v in views}
        values = {}
        qualities = {}
        quality = "measured"
        if len(matches) > 1:
            quality = "conflicting"
            missing.append(f"{prescribed.set_id}:ambiguous-association")
        elif not matches:
            quality = "conflicting"
            missing.append(f"{prescribed.set_id}:unresolved-association")
        for metric in ("external_load", "repetitions", "bar_velocity"):
            view = metrics.get(metric)
            if view is None:
                issue = "missing"
            elif not view.authoritative:
                issue = "excluded"
            elif (view.device, view.protocol) != (context.device, context.protocol):
                issue = "incomparable"
                comparable = False
            else:
                issue = view.measurement.quality
            qualities[metric] = issue
            if issue == "measured":
                values[metric] = view.measurement.value
            else:
                values[metric] = None
                missing.append(f"{prescribed.set_id}:{metric}:{issue}")
                if metric != "bar_velocity" and quality != "conflicting":
                    quality = issue
        load, reps, velocity = (values[k] for k in ("external_load", "repetitions", "bar_velocity"))
        if quality == "conflicting":
            status = "unresolved"
        elif load is None or reps is None:
            status = "missing"
        else:
            status = (
                "complete"
                if reps >= prescribed.reps and load == prescribed.load_kg
                else "incomplete"
            )
            volumes.append(
                (
                    load * reps,
                    [evidence_id(metrics[key]) for key in ("external_load", "repetitions")],
                )
            )
        if velocity is not None and load == prescribed.load_kg:
            velocities.append(
                (
                    velocity,
                    [evidence_id(metrics["bar_velocity"]), evidence_id(metrics["external_load"])],
                )
            )
        completion_refs.extend(
            evidence_id(metrics[key]) for key in ("external_load", "repetitions") if key in metrics
        )
        sets.append(
            ObservedSet(
                set_id=prescribed.set_id,
                prescribed_reps=prescribed.reps,
                prescribed_load_kg=prescribed.load_kg,
                reps=int(reps) if reps is not None else None,
                load_kg=load,
                velocity_m_s=velocity,
                quality=quality,
                measurement_quality=qualities,
                status=status,
                evidence_ids=refs,
            )
        )
    # Unassociated authoritative strength readings make set coverage unresolved.
    assigned = {(a.provider, a.record) for a in context.associations}
    if any(
        v.authoritative
        and v.measurement.metric in ("external_load", "repetitions")
        and (v.provider, v.record) not in assigned
        for v in evidence.views
    ):
        missing.append("unassociated-strength-record")

    def add(name, value, unit, method, refs):
        observations.append(
            Observation(
                observation_id=name,
                value=round(value, 9) if value is not None else None,
                unit=unit,
                method=method,
                evidence_ids=sorted(set(refs)),
            )
        )

    volume_refs = [ref for _, refs in volumes for ref in refs]
    velocity_refs = [ref for _, refs in velocities for ref in refs]
    add(
        "volume-load",
        fsum(v for v, _ in volumes) if volumes else None,
        "kg-reps",
        "Sum of matched authorized measured external load × completed repetitions.",
        volume_refs,
    )
    add(
        "completed-sets",
        sum(s.status == "complete" for s in sets),
        "count",
        "Expected prescribed set slots with measured load and sufficient repetitions.",
        completion_refs,
    )
    add(
        "known-set-coverage",
        sum(s.reps is not None and s.load_kg is not None for s in sets) / len(sets),
        "fraction",
        "Measured paired slots divided by explicitly prescribed slots.",
        completion_refs,
    )
    mean = fsum(v for v, _ in velocities) / len(velocities) if velocities else None
    add(
        "mean-set-velocity",
        mean,
        "m/s",
        "Equal weight mean of comparable measured set means.",
        velocity_refs,
    )
    add(
        "max-set-mean-velocity",
        max((v for v, _ in velocities), default=None),
        "m/s",
        "Maximum observed set mean; not instantaneous peak velocity.",
        velocity_refs,
    )
    loads = {p.load_kg for p in context.prescribed}
    refs = sorted(
        [
            r
            for r in context.references
            if (r.exercise, r.device, r.protocol, r.method)
            == (context.exercise, context.device, context.protocol, context.method)
            and loads == {r.load_kg}
            and 0
            < (date.fromisoformat(context.session_date) - date.fromisoformat(r.date)).days
            <= 28
        ],
        key=lambda r: r.reference_id,
    )
    ref_ids = ["r:" + r.reference_id for r in refs]
    baseline = fsum(r.velocity_m_s for r in refs) / len(refs) if refs else None
    add(
        "reference-velocity",
        baseline,
        "m/s",
        "Equal weight mean of compatible reference observations in preceding 28 days.",
        ref_ids,
    )
    add(
        "reference-count",
        len(refs),
        "count",
        "Compatible supplementary synthetic reference sample count.",
        ref_ids,
    )
    delta = (
        mean - baseline if mean is not None and baseline is not None and len(loads) == 1 else None
    )
    add(
        "velocity-difference",
        delta,
        "m/s",
        "Observed set-mean average minus individual reference mean.",
        velocity_refs + ref_ids,
    )
    add(
        "velocity-relative-change",
        100 * delta / baseline if delta is not None and baseline else None,
        "percent",
        "100 × difference / reference mean; undefined at zero.",
        velocity_refs + ref_ids,
    )
    return AnalyticsResult(
        sets=sets,
        observations=observations,
        missing=sorted(set(missing)),
        reference_ids=ref_ids,
        evidence_ids=sorted(set(all_refs + ref_ids)),
        complete=all(s.status == "complete" for s in sets)
        and "unassociated-strength-record" not in missing,
        comparable=comparable,
    )
